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
//   3. 20 ms gain crossfade, then pause the old side.
// The audible side never stops during 1–2, so there is no gap; `lead` is an
// EWMA of the measured seek+play latency so the new side lands on the same
// musical spot instead of a few tens of ms behind.
//
// Token rotation: the `?t=` src is set ONCE per resource (never re-mounted on
// a silent refresh). If the stream later errors (expired token on a Range
// request) createMediaRetry rebuilds the src with a fresh token and restores
// the position + play state.
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from 'react';
import { toast } from 'sonner';

import { fetcher, getAccessToken } from '../../api/fetcher';
import { createMediaRetry } from '../listen/media-retry';
import { originalToProposal, proposalToOriginal } from './positionMap';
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

export function useAbPlayer({ map, cut, originalUrl, proposalUrl }: Args) {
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
    const tick = () => {
      notify();
      rafRef.current = playingRef.current ? requestAnimationFrame(tick) : null;
    };
    rafRef.current = requestAnimationFrame(tick);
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
    for (const [g, v] of [[gIn, 1], [gOut, 0]] as const) {
      g.gain.cancelScheduledValues(t);
      g.gain.setValueAtTime(g.gain.value, t);
      g.gain.linearRampToValueAtTime(v, t + d);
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
      const lead = wasPlaying ? leadRef.current : 0;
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
    const onEnded = () => { if (sideRef.current === s) setPlaying(false); notify(); };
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
      return switchTo(dest, (lead) => mapAcross(from, (a?.currentTime ?? 0) + lead), false);
    },
    /** Play `s` from `seconds` (click on a block = play from here). */
    playFrom(s: AbSide, seconds: number) {
      return switchTo(s, () => seconds, true);
    },
    seek(seconds: number) {
      const el = elOf(sideRef.current);
      if (el) el.currentTime = clampTime(el, seconds);
      notify();
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps -- every method closes over refs only
  }), []);

  return { ...api, side, playing, canFlip, durations };
}

export type AbPlayer = ReturnType<typeof useAbPlayer>;

/** Re-render with the audible time, quantized to 1/20 s (playhead + clock). */
export function usePlayheadTime(ab: Pick<AbPlayer, 'subscribe' | 'getTime'>): number {
  return useSyncExternalStore(
    ab.subscribe,
    () => Math.round(ab.getTime() * 20) / 20,
    () => 0,
  );
}
