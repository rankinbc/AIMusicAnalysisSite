// Transport docked under the stage (PRP Tasks B6 + C8, brief §3 + §4.5):
// play / pause, .mono clock, "bar N · <label>", the ORIGINAL | PROPOSAL
// switch (flips at the same musical spot), ⇤ section / section ⇥.
// Keys (transportKeys.ts): Space plays / pauses, A flips, R starts / stops the
// Seam Reel, [ ] step a section (or a reel clip), 1–9 jump to a section.
import { useEffect, useRef } from 'react';

import { Icon } from '../results/Icon';
import { ArrangeIcon } from './arrangeIcons';
import {
  originalBarAt, originalTimeOfBar, pieceAt, proposalBarAt, proposalBodySeconds, proposalTimeOfBar, sectionAt,
} from './positionMap';
import { fmtTime } from './sectionKinds';
import { keyAction } from './transportKeys';
import type { CutList, SongMap } from './types';
import { usePlayheadTime, useReelIndex, type AbPlayer } from './useAbPlayer';

import s from './ArrangeStage.module.css';

interface Props {
  ab: AbPlayer;
  map: SongMap | null;
  cut: CutList | null;
  labels: (sectionId: string, fallback: string) => string;
  proposalOrdinal: number | null;
  reel?: ReelControls | null;
  flipOnBeat?: boolean;
  onFlipOnBeat?: ((on: boolean) => void) | undefined;
}

/** The Seam Reel of the playable proposal, as the transport and stage use it. */
export interface ReelControls {
  /** Proposal bar (0-indexed) of each clip's change. */
  bars: number[];
  start: (from?: number) => void;
  /** Start at the clip covering a change at `bar` (an abrupt tick). */
  startAtBar: (bar: number) => void;
}

function typingTarget(t: EventTarget | null): boolean {
  if (!(t instanceof HTMLElement)) return false;
  const tag = t.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || t.isContentEditable;
}

export function ArrangeTransport({
  ab, map, cut, labels, proposalOrdinal, reel = null, flipOnBeat = true, onFlipOnBeat,
}: Props) {
  const t = usePlayheadTime(ab);
  const side = ab.side;
  const canFlip = ab.canFlip;
  const reelIndex = useReelIndex(ab);
  const reelOn = reelIndex >= 0;
  const reelCount = reel?.bars.length ?? 0;
  // The key handler reads the latest closures through a ref, so the listener
  // is bound once per player instead of on every playhead tick.
  const actRef = useRef<(e: KeyboardEvent) => void>(() => undefined);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => actRef.current(e);
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  let where = '';
  let total = 0;
  let starts: number[] = [];
  if (map) {
    if (side === 'original') {
      const bar = originalBarAt(map.song, t);
      const sec = sectionAt(map.sections, bar);
      where = bar < 0 ? 'pickup' : `bar ${Math.floor(bar) + 1}${sec ? ` · ${labels(sec.id, sec.label)}` : ''}`;
      total = ab.durations.original || map.song.seconds;
      starts = map.sections.map((x) => originalTimeOfBar(map.song, x.start_bar));
    } else if (cut) {
      const bar = proposalBarAt(map.song, t);
      const hit = pieceAt(cut, bar);
      const sec = hit ? map.sections.find((x) => x.id === hit.piece.section) : null;
      where = `bar ${Math.floor(Math.max(0, bar)) + 1}${sec ? ` · ${labels(sec.id, sec.label)}` : ''}`;
      total = ab.durations.proposal || proposalBodySeconds(map.song, cut);
      starts = cut.pieces.map((p) => proposalTimeOfBar(map.song, p.dst_bar));
    }
  }

  const toggleReel = () => {
    if (reelOn) ab.pause(); // pausing stops the reel
    else if (reel && reelCount > 0) reel.start(0);
  };

  const jump = (dir: -1 | 1) => {
    if (reelOn) { ab.stepReel(dir); return; }
    if (!starts.length) return;
    const now = ab.getTime();
    const target = dir < 0
      ? [...starts].reverse().find((x) => x < now - 1) ?? 0
      : starts.find((x) => x > now + 0.05);
    if (target == null) return;
    if (ab.playing) void ab.playFrom(side, target); else ab.seek(target);
  };

  actRef.current = (e: KeyboardEvent) => {
    if (e.defaultPrevented) return;
    const el = e.target instanceof HTMLElement ? e.target : null;
    const action = keyAction({
      key: e.key, code: e.code, meta: e.metaKey, ctrl: e.ctrlKey, alt: e.altKey,
      typing: typingTarget(e.target),
      onButton: Boolean(el && (el.tagName === 'BUTTON' || el.getAttribute('role') === 'button')),
    }, { canFlip });
    if (!action) return;
    e.preventDefault();
    if (action.t === 'toggle') { if (ab.playing) ab.pause(); else void ab.play(); }
    else if (action.t === 'flip') void ab.flip();
    else if (action.t === 'reel') toggleReel();
    else if (action.t === 'step') jump(action.dir);
    else {
      const target = starts[action.n - 1];
      if (target == null) return;
      if (ab.playing) void ab.playFrom(side, target); else ab.seek(target);
    }
  };

  return (
    <div className={s.transport}>
      <button type="button" className={s.playBtn} aria-label={ab.playing ? 'Pause' : 'Play'}
        onClick={() => (ab.playing ? ab.pause() : void ab.play())} disabled={!map}>
        <Icon name={ab.playing ? 'pause' : 'play'} size={14} />
      </button>
      <span className={`mono ${s.clock}`}>
        {fmtTime(t)} <span className={s.clockTotal}>/ {fmtTime(total)}</span>
      </span>
      <span className={`mono ${s.where}`}>{where}</span>
      <div className={s.seg} role="group" aria-label="What you hear">
        <button type="button" className="mono" aria-pressed={side === 'original'}
          onClick={() => void ab.flip('original')} disabled={side === 'original'}>
          ORIGINAL
        </button>
        <button type="button" className="mono" aria-pressed={side === 'proposal'}
          onClick={() => void ab.flip('proposal')} disabled={!canFlip || side === 'proposal'}
          title={canFlip ? undefined : 'No proposal to hear yet'}>
          PROPOSAL{proposalOrdinal != null ? ` ${proposalOrdinal}` : ''}
        </button>
      </div>
      {canFlip && (
        <button type="button" className={`mono ${s.beatToggle}`} aria-pressed={flipOnBeat}
          title="Flip on the next beat instead of right away" onClick={() => onFlipOnBeat?.(!flipOnBeat)}>
          on the beat
        </button>
      )}
      <span className={`mono ${s.flipHint}`}>
        {canFlip ? 'A flip · R changes · [ ] step' : 'the original plays until a proposal is ready'}
      </span>
      <span className={s.spacer} />
      {canFlip && reel && reelCount > 0 && (reelOn ? (
        <span className={`mono ${s.reel}`} role="status">
          change {reelIndex + 1} / {reelCount} · bar {(reel.bars[reelIndex] ?? 0) + 1}
          <button type="button" className={`btn sm ghost ${s.reelStop}`} onClick={() => ab.pause()}
            aria-label="Stop hearing the changes">
            ✕
          </button>
        </span>
      ) : (
        <button type="button" className={`btn sm mono ${s.jump}`} onClick={() => reel.start(0)}
          title="Plays the bars around every change, back to back (R)">
          changes · {reelCount}
        </button>
      ))}
      <button type="button" className={`btn sm ghost mono ${s.jump}`} onClick={() => jump(-1)}
        disabled={!starts.length && !reelOn} aria-label={reelOn ? 'Previous change' : 'Previous section'}>
        <ArrangeIcon name="prev" size={11} /> {reelOn ? 'change' : 'section'}
      </button>
      <button type="button" className={`btn sm ghost mono ${s.jump}`} onClick={() => jump(1)}
        disabled={!starts.length && !reelOn} aria-label={reelOn ? 'Next change' : 'Next section'}>
        {reelOn ? 'change' : 'section'} <ArrangeIcon name="next" size={11} />
      </button>
    </div>
  );
}
