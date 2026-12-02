// The Original / Proposal A/B player (PRP Task C8, brief §4.5 + §10.1 — THE
// core interaction of the page).
//
// Two <audio preload="auto" crossOrigin="anonymous"> elements (the original
// stream and the proposal's server render) → MediaElementSource → GainNode →
// destination, all in ONE AudioContext created on the first user gesture.
//
// A flip, while playing:
//   1. seek the hidden element to the positionMap-mapped time of where the
//      audible one WILL be after the expected switch latency (`lead`),
//   2. await 'seeked' (≤ 150 ms), wait out any remaining lead, play() it,
//   3. 20 ms equal-power gain crossfade, then pause the old side.
// The audible side never stops during 1–2, so there is no gap; `lead` is an
// EWMA of the measured seek+play latency so the new side lands on the same
// musical spot instead of a few tens of ms behind. With "on the beat" the
// lead is stretched to the next beat, so the switch lands on it.
//
// The Seam Reel ("Hear the changes") lives here too: a list of clips in
// PROPOSAL seconds, played one after another with a short breath between
// them. Flipping inside a clip keeps the clip's remaining length on the other
// side. Any manual seek, play-from, pause or proposal change stops it.
//
// Token rotation: the `?t=` src is set ONCE per resource (never re-mounted on
// a silent refresh). If the stream later errors (expired token on a Range
// request) createMediaRetry rebuilds the src with a fresh token and restores
// the position + play state.
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { toast } from 'sonner';

import { fetcher, getAccessToken } from '../../api/fetcher';
import { createMediaRetry } from '../listen/media-retry';
import { equalPowerCurves, reelStep, type Reel, type ReelClipS } from './abReel';
import { HEARD_S } from './earsFirst';
import { nextBeatDelay, originalToProposal, proposalToOriginal } from './positionMap';
import { REEL_GAP_MS } from './seamReel';
import type { CutList, SongMap } from './types';

export type AbSide = 'original' | 'proposal';

export const XFADE_MS = 20;
export const SEEK_TIMEOUT_MS = 150;
const LEAD_MIN_S = 0.02;
const LEAD_MAX_S = 0.15;

interface Args {
  map: SongMap | null;
  /** Cut list of the selected proposal (null → no proposal side). */
  cut: CutList | null;
  /** Untokenized audio paths (the hook appends `?t=`). */
  originalUrl: string | null;
  proposalUrl: string | null;
  /** Land a flip on the next beat while playing (default on). */
  flipOnBeat?: boolean;
  /** Fires once per loaded proposal, after HEARD_S of it actually played. */
  onProposalHeard?: (() => void) | undefined;
}

const other = (s: AbSide): AbSide => (s === 'original' ? 'proposal' : 'original');
const sleep = (ms: number) => new Promise<void>((r) => setTimeout(r, ms));
const now = () => (typeof performance !== 'undefined' ? performance.now() : Date.now());

export function withToken(url: string): string {
  const tok = getAccessToken();
  return `${url}${url.includes('?') ? '&' : '?'}t=${encodeURIComponent(tok ?? '')}`;
}

function waitSeeked(el: HTMLMediaElement, timeoutMs: number): Promise<void> {
  if (!el.seeking) return Promise.resolve();
  return new Promise((resolve) => {
    const done = () => { clearTimeout(timer); el.removeEventListener('seeked', done); resolve(); };
    const timer = setTimeout(done, timeoutMs);
    el.addEventListener('seeked', done);
  });
}

function clampTime(el: HTMLMediaElement, t: number): number {
  const d = Number.isFinite(el.duration) && el.duration > 0 ? el.duration - 0.05 : Number.POSITIVE_INFINITY;
  return Math.max(0, Math.min(d, t));
}

export function useAbPlayer({ map, cut, originalUrl, proposalUrl, flipOnBeat = true, onProposalHeard }: Args) {
  const origRef = useRef<HTMLAudioElement | null>(null);
  const propRef = useRef<HTMLAudioElement | null>(null);
  const [side, setSideState] = useState<AbSide>('original');
  const [playing, setPlayingState] = useState(false);
  const [durations, setDurations] = useState<Record<AbSide, number>>({ original: 0, proposal: 0 });

  const sideRef = useRef<AbSide>('original');
  const playingRef = useRef(false);
  const mapRef = useRef(map);
  mapRef.current = map;
  const cutRef = useRef(cut);
  cutRef.current = cut;
  /** The cut list the proposal element's CURRENT src was rendered from. */
  const loadedCutRef = useRef<CutList | null>(null);
  const ctxRef = useRef<AudioContext | null>(null);
  const gainRef = useRef<Record<AbSide, GainNode | null>>({ original: null, proposal: null });
  const flipping = useRef(false);
  const leadRef = useRef(0.04);
  const playLatRef = useRef(0.015);
  const lastFlipMsRef = useRef<number | null>(null);
  const listeners = useRef(new Set<() => void>());
  const rafRef = useRef<number | null>(null);
  const quantizeRef = useRef(flipOnBeat);
  quantizeRef.current = flipOnBeat;
  const heardCbRef = useRef(onProposalHeard);
  heardCbRef.current = onProposalHeard;
  const heardRef = useRef({ seconds: 0, fired: false, last: 0 });
  const reelRef = useRef<Reel | null>(null);

  const elOf = (s: AbSide) => (s === 'original' ? origRef.current : propRef.current);
  const notify = () => listeners.current.forEach((l) => l());
  const setSide = (s: AbSide) => { sideRef.current = s; setSideState(s); };
  const setPlaying = (p: boolean) => {
    playingRef.current = p;
    setPlayingState(p);
    if (p) startRaf();
  };

  function startRaf() {
    if (rafRef.current != null || typeof requestAnimationFrame !== 'function') return;
    heardRef.current.last = now();
    const tick = () => {
      tickHeard();
      tickReel();
      notify();
      rafRef.current = playingRef.current ? requestAnimationFrame(tick) : null;
    };
    rafRef.current = requestAnimationFrame(tick);
  }

  /** Ears First: count the seconds the proposal side has really played. */
  function tickHeard() {
    const h = heardRef.current;
    const t = now();
    const dt = Math.min(0.25, Math.max(0, (t - h.last) / 1000));
    h.last = t;
    if (h.fired || sideRef.current !== 'proposal' || !playingRef.current || reelRef.current?.waiting) return;
    const el = propRef.current;
    if (!el || el.paused) return;
    h.seconds += dt;
    if (h.seconds >= HEARD_S) { h.fired = true; heardCbRef.current?.(); }
  }

  function stopReel() {
    const r = reelRef.current;
    if (!r) return;
    if (r.timer != null) clearTimeout(r.timer);
    reelRef.current = null;
    notify();
  }

  /** `on` forces a side (the reel opens on the proposal); later clips stay where the listener flipped to. */
  function playClip(i: number, on?: AbSide) {
    const r = reelRef.current;
    if (!r) return;
    if (flipping.current) { r.timer = setTimeout(() => playClip(i, on), 30); return; }
    const c = r.clips[i];
    const s = on ?? sideRef.current;
    const start = c ? (s === 'proposal' ? c.startS : mapAcross('proposal', c.startS)) : null;
    if (!c || start == null) { stopReel(); return; }
    r.index = i;
    r.end = start + (c.endS - c.startS);
    r.waiting = false;
    r.timer = null;
    notify();
    void switchTo(s, () => start, true);
  }

  function tickReel() {
    const r = reelRef.current;
    if (!r) return;
    const t = elOf(sideRef.current)?.currentTime ?? 0;
    const step = reelStep({ index: r.index, count: r.clips.length, end: r.end, waiting: r.waiting }, t, flipping.current);
    if (step === 'continue') return;
    if (step === 'end') {
      origRef.current?.pause();
      propRef.current?.pause();
      stopReel();
      setPlaying(false);
      return;
    }
    r.waiting = true; // a short breath, then the next clip
    elOf(sideRef.current)?.pause();
    r.timer = setTimeout(() => playClip(r.index + 1), REEL_GAP_MS);
  }

  function ensureGraph() {
    const ctx = ctxRef.current;
    if (ctx) {
      if (ctx.state === 'suspended') void ctx.resume();
      return;
    }
    const w = window as unknown as { AudioContext?: typeof AudioContext; webkitAudioContext?: typeof AudioContext };
    const Ctor = w.AudioContext ?? w.webkitAudioContext;
    const o = origRef.current;
    const p = propRef.current;
    if (!Ctor || !o || !p) return;
    try {
      const c = new Ctor();
      (['original', 'proposal'] as const).forEach((s) => {
        const el = s === 'original' ? o : p;
        const g = c.createGain();
        g.gain.value = s === sideRef.current ? 1 : 0;
        c.createMediaElementSource(el).connect(g).connect(c.destination);
        el.volume = 1;
        gainRef.current[s] = g;
      });
      ctxRef.current = c;
    } catch {
      ctxRef.current = null; // fall back to element volume switching
    }
  }

  function setGainsInstant(to: AbSide) {
    const ctx = ctxRef.current;
    (['original', 'proposal'] as const).forEach((s) => {
      const v = s === to ? 1 : 0;
      const g = gainRef.current[s];
      if (ctx && g) {
        g.gain.cancelScheduledValues(ctx.currentTime);
        g.gain.setValueAtTime(v, ctx.currentTime);
      } else {
        const el = elOf(s);
        if (el) el.volume = v;
      }
    });
  }

  function crossfade(to: AbSide) {
    const ctx = ctxRef.current;
    const gIn = gainRef.current[to];
    const gOut = gainRef.current[other(to)];
    if (!ctx || !gIn || !gOut) { setGainsInstant(to); return; }
    const t = ctx.currentTime;
    const d = XFADE_MS / 1000;
    const { fadeIn, fadeOut } = equalPowerCurves();
    for (const [g, v, curve] of [[gIn, 1, fadeIn], [gOut, 0, fadeOut]] as const) {
      g.gain.cancelScheduledValues(t);
      try {
        // No setValueAtTime at the same `t`: Safari rejects a curve that overlaps another event.
        g.gain.setValueCurveAtTime(curve, t, d);
      } catch {
        g.gain.setValueAtTime(g.gain.value, t);
        g.gain.linearRampToValueAtTime(v, t + d);
      }
    }
  }

  /** Map a time on `from` to the same musical spot on the other side. */
  function mapAcross(from: AbSide, t: number): number | null {
    const m = mapRef.current;
    if (!m) return null;
    if (from === 'original') {
      const c = loadedCutRef.current ?? cutRef.current;
      return c ? originalToProposal(m.song, c, t) : null;
    }
    const c = loadedCutRef.current ?? cutRef.current;
    return c ? proposalToOriginal(m.song, c, t) : null;
  }

  async function switchTo(to: AbSide, target: (leadS: number) => number | null, startPlaying: boolean) {
    if (flipping.current) return;
    const b = elOf(to);
    if (!b || !b.getAttribute('src')) return;
    flipping.current = true;
    const t0 = now();
    try {
      ensureGraph();
      const from = sideRef.current;
      const a = elOf(from);
      const wasPlaying = playingRef.current;
      const willPlay = wasPlaying || startPlaying;
      if (to === from) {
        const tt = target(0);
        if (tt != null) b.currentTime = clampTime(b, tt);
        if (willPlay && b.paused) { await b.play(); setPlaying(true); }
        return;
      }
      const song = mapRef.current?.song;
      const lead = !wasPlaying ? 0
        : quantizeRef.current && song && a ? nextBeatDelay(song, from, a.currentTime, leadRef.current)
          : leadRef.current;
      const tgt = target(lead);
      if (tgt == null) return;
      b.currentTime = clampTime(b, tgt);
      await waitSeeked(b, SEEK_TIMEOUT_MS);
      const seekS = (now() - t0) / 1000;
      if (!willPlay) {
        setGainsInstant(to);
        setSide(to);
        return;
      }
      if (wasPlaying) {
        const wait = lead - seekS - playLatRef.current;
        if (wait > 0.003) await sleep(wait * 1000);
      }
      const p0 = now();
      try {
        await b.play();
      } catch {
        return; // autoplay / network refusal: stay on the side that plays
      }
      const playS = (now() - p0) / 1000;
      playLatRef.current = playLatRef.current * 0.7 + playS * 0.3;
      crossfade(to);
      setSide(to);
      setTimeout(() => { if (sideRef.current === to) a?.pause(); }, XFADE_MS + 15);
      if (wasPlaying) {
        const measured = seekS + playS;
        leadRef.current = Math.min(LEAD_MAX_S, Math.max(LEAD_MIN_S, leadRef.current * 0.6 + measured * 0.4));
      } else {
        setPlaying(true);
      }
    } finally {
      lastFlipMsRef.current = now() - t0;
      flipping.current = false;
      notify();
    }
  }

  // ── src management (one src per resource; retried with a fresh token) ──
  useEffect(() => {
    const el = origRef.current;
    if (!el) return undefined;
    if (!originalUrl) { el.removeAttribute('src'); return undefined; }
    el.src = withToken(originalUrl);
    el.load();
    return bindElement(el, 'original', originalUrl);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- bound to the resource only
  }, [originalUrl]);

  useEffect(() => {
    const el = propRef.current;
    if (!el) return undefined;
    // Changing the proposal under the listener: drop back to the original at
    // the same musical spot first, then swap the proposal's src.
    stopReel();
    heardRef.current = { seconds: 0, fired: false, last: now() };
    if (sideRef.current === 'proposal') {
      const o = origRef.current;
      const t = mapAcross('proposal', el.currentTime);
      if (o && t != null) {
        o.currentTime = clampTime(o, t);
        if (playingRef.current) void o.play().catch(() => setPlaying(false));
      }
      setGainsInstant('original');
      setSide('original');
    }
    el.pause();
    if (!proposalUrl) {
      el.removeAttribute('src');
      loadedCutRef.current = null;
      return undefined;
    }
    el.src = withToken(proposalUrl);
    el.load();
    loadedCutRef.current = cutRef.current;
    return bindElement(el, 'proposal', proposalUrl);
    // eslint-disable-next-line react-hooks/exhaustive-deps -- bound to the resource only
  }, [proposalUrl]);

  // The cut list can arrive a poll after the URL (same render id) — keep the
  // mapping in step with what is loaded.
  useEffect(() => {
    if (proposalUrl && cut) loadedCutRef.current = cut;
  }, [cut, proposalUrl]);

  function bindElement(el: HTMLAudioElement, s: AbSide, url: string) {
    const retry = createMediaRetry({
      getSrc: async () => {
        try { await fetcher<unknown>({ url: '/auth/me', method: 'GET' }); } catch { /* give up below */ }
        return getAccessToken() ? withToken(url) : null;
      },
      onGiveUp: () => {
        if (sideRef.current === s) setPlaying(false);
        toast.error(s === 'original' ? 'Could not load the original audio. Try refreshing.' : 'Could not load the proposal audio. Try refreshing.');
      },
      onResumeBlocked: () => { if (sideRef.current === s) setPlaying(false); },
    });
    const onDur = () => {
      if (Number.isFinite(el.duration)) setDurations((d) => (d[s] === el.duration ? d : { ...d, [s]: el.duration }));
    };
    const onEnded = () => { if (sideRef.current === s) { stopReel(); setPlaying(false); } notify(); };
    const onErr = () => { void retry.handleError(el); };
    el.addEventListener('durationchange', onDur);
    el.addEventListener('loadedmetadata', onDur);
    el.addEventListener('ended', onEnded);
    el.addEventListener('seeked', notify);
    el.addEventListener('timeupdate', notify);
    el.addEventListener('error', onErr);
    return () => {
      el.removeEventListener('durationchange', onDur);
      el.removeEventListener('loadedmetadata', onDur);
      el.removeEventListener('ended', onEnded);
      el.removeEventListener('seeked', notify);
      el.removeEventListener('timeupdate', notify);
      el.removeEventListener('error', onErr);
      retry.dispose();
    };
  }

  useEffect(() => () => {
    if (rafRef.current != null && typeof cancelAnimationFrame === 'function') cancelAnimationFrame(rafRef.current);
    if (reelRef.current?.timer != null) clearTimeout(reelRef.current.timer);
    reelRef.current = null;
    origRef.current?.pause();
    propRef.current?.pause();
    void ctxRef.current?.close().catch(() => undefined);
    ctxRef.current = null;
  }, []);

  const canFlip = Boolean(proposalUrl && cut && map);

  // Stable API object: every method closes over refs only (same reasoning as
  // useAudioGraph's frozen handle — a fresh object per render would re-fire
  // every effect that depends on the player).
  const api = useMemo(() => ({
    origRef,
    propRef,
    getTime: () => elOf(sideRef.current)?.currentTime ?? 0,
    getSide: () => sideRef.current,
    subscribe: (cb: () => void) => { listeners.current.add(cb); return () => { listeners.current.delete(cb); }; },
    lastFlipMs: () => lastFlipMsRef.current,
    async play() {
      ensureGraph();
      const el = elOf(sideRef.current);
      if (!el || !el.getAttribute('src')) return;
      setGainsInstant(sideRef.current);
      try { await el.play(); setPlaying(true); } catch { setPlaying(false); }
    },
    pause() {
      stopReel();
      origRef.current?.pause();
      propRef.current?.pause();
      setPlaying(false);
      notify();
    },
    /** Flip to the other side at the same musical spot. */
    flip(to?: AbSide) {
      const from = sideRef.current;
      const dest = to ?? other(from);
      if (dest === from) return Promise.resolve();
      const a = elOf(from);
      return switchTo(dest, (lead) => {
        const at = (a?.currentTime ?? 0) + lead;
        const d = mapAcross(from, at);
        const r = reelRef.current; // inside a reel clip: keep its remaining length on the new side
        if (r && d != null && !r.waiting) r.end = d + Math.max(0, r.end - at);
        return d;
      }, false).then(() => { if (reelRef.current && sideRef.current !== dest) stopReel(); });
    },
    /** Play `s` from `seconds` (click on a block = play from here). */
    playFrom(s: AbSide, seconds: number) {
      stopReel();
      return switchTo(s, () => seconds, true);
    },
    /** Seam Reel: play `clips` (PROPOSAL seconds) one after another, starting at `from`. */
    startReel(clips: readonly ReelClipS[], from = 0) {
      stopReel();
      if (!clips.length || !propRef.current?.getAttribute('src') || !(loadedCutRef.current ?? cutRef.current)) return;
      reelRef.current = { clips: [...clips], index: 0, end: 0, waiting: false, timer: null };
      playClip(Math.max(0, Math.min(clips.length - 1, from)), 'proposal');
    },
    stopReel,
    /** Step the running reel by one clip (clamped). */
    stepReel(dir: -1 | 1) {
      const r = reelRef.current;
      if (!r) return;
      if (r.timer != null) clearTimeout(r.timer);
      playClip(Math.max(0, Math.min(r.clips.length - 1, r.index + dir)));
    },
    /** Index of the clip the reel is on, or -1 when it is not running. */
    getReelIndex: () => reelRef.current?.index ?? -1,
    getReelCount: () => reelRef.current?.clips.length ?? 0,
    seek(seconds: number) {
      stopReel();
      const el = elOf(sideRef.current);
      if (el) el.currentTime = clampTime(el, seconds);
      notify();
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- every method closes over refs only
  }), []);

  return { ...api, side, playing, canFlip, durations };
}

export type AbPlayer = ReturnType<typeof useAbPlayer>;

/** Re-render when the reel moves: the clip index, or -1 when it is off. */
export function useReelIndex(ab: Pick<AbPlayer, 'subscribe' | 'getReelIndex'>): number {
  return useSyncExternalStore(ab.subscribe, ab.getReelIndex, () => -1);
}

/** Re-render with the audible time, quantized to 1/20 s (playhead + clock). */
export function usePlayheadTime(ab: Pick<AbPlayer, 'subscribe' | 'getTime'>): number {
  return useSyncExternalStore(
    ab.subscribe,
    () => Math.round(ab.getTime() * 20) / 20,
    () => 0,
  );
}
