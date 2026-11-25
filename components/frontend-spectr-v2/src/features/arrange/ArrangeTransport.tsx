// Transport docked under the stage (PRP Tasks B6 + C8, brief §3 + §4.5):
// play / pause, .mono clock, "bar N · <label>", the ORIGINAL | PROPOSAL
// switch (flips at the same musical spot), ⇤ section / section ⇥.
// Keys: Space plays / pauses, A flips.
import { useEffect } from 'react';

import { Icon } from '../results/Icon';
import { ArrangeIcon } from './arrangeIcons';
import {
  originalBarAt, originalTimeOfBar, pieceAt, proposalBarAt, proposalBodySeconds, proposalTimeOfBar, sectionAt,
} from './positionMap';
import { fmtTime } from './sectionKinds';
import type { CutList, SongMap } from './types';
import { usePlayheadTime, type AbPlayer } from './useAbPlayer';

import s from './ArrangeStage.module.css';

interface Props {
  ab: AbPlayer;
  map: SongMap | null;
  cut: CutList | null;
  labels: (sectionId: string, fallback: string) => string;
  proposalOrdinal: number | null;
}

function typingTarget(t: EventTarget | null): boolean {
  if (!(t instanceof HTMLElement)) return false;
  const tag = t.tagName;
  return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || t.isContentEditable;
}

export function ArrangeTransport({ ab, map, cut, labels, proposalOrdinal }: Props) {
  const t = usePlayheadTime(ab);
  const side = ab.side;
  const canFlip = ab.canFlip;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.metaKey || e.ctrlKey || e.altKey || typingTarget(e.target)) return;
      if (e.code === 'Space' || e.key === ' ') {
        const el = e.target instanceof HTMLElement ? e.target : null;
        if (el && (el.tagName === 'BUTTON' || el.getAttribute('role') === 'button')) return; // it activates itself
        e.preventDefault();
        if (ab.playing) ab.pause(); else void ab.play();
      } else if (e.key === 'a' || e.key === 'A') {
        if (!canFlip) return;
        e.preventDefault();
        void ab.flip();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [ab, canFlip]);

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

  const jump = (dir: -1 | 1) => {
    if (!starts.length) return;
    const now = ab.getTime();
    const target = dir < 0
      ? [...starts].reverse().find((x) => x < now - 1) ?? 0
      : starts.find((x) => x > now + 0.05);
    if (target == null) return;
    if (ab.playing) void ab.playFrom(side, target); else ab.seek(target);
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
      <span className={`mono ${s.flipHint}`}>
        {canFlip ? 'A flips at the same musical spot' : 'the original plays until a proposal is ready'}
      </span>
      <span className={s.spacer} />
      <button type="button" className={`btn sm ghost mono ${s.jump}`} onClick={() => jump(-1)} disabled={!starts.length}
        aria-label="Previous section">
        <ArrangeIcon name="prev" size={11} /> section
      </button>
      <button type="button" className={`btn sm ghost mono ${s.jump}`} onClick={() => jump(1)} disabled={!starts.length}
        aria-label="Next section">
        section <ArrangeIcon name="next" size={11} />
      </button>
    </div>
  );
}
