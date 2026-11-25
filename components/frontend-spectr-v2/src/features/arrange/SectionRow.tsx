// Stage rows (brief §4.1, §4.5): a row shell (label column + bar-scaled
// track), the Original row, and the per-row playhead. The audible row is
// dominant (live Dot, full opacity); the other is dimmed, like the song
// page's A/B player. Both rows carry a playhead — the audible one bright, the
// other a ghost at the SAME musical spot, so a flip visibly lands in place.
import type { ReactNode, RefObject } from 'react';

import { SectionBlock } from './SectionBlock';
import { originalBarAt, originalToProposal, proposalBarAt, proposalToOriginal } from './positionMap';
import { barRange, sectionHover } from './sectionKinds';
import type { CutList, SongMap, SongMapSection } from './types';
import { usePlayheadTime, type AbPlayer, type AbSide } from './useAbPlayer';

import s from './ArrangeStage.module.css';

interface RowProps {
  label: string;
  live: boolean;
  dimmed: boolean;
  accent?: boolean;
  tag?: ReactNode;
  trackRef?: RefObject<HTMLDivElement | null>;
  children: ReactNode;
}

export function StageRow({ label, live, dimmed, accent = false, tag, trackRef, children }: RowProps) {
  return (
    <div className={`${s.row} ${dimmed ? s.dim : ''}`} data-live={live || undefined}>
      <div className={s.rowLabel}>
        {live ? <span className="dot" aria-label="playing" /> : <span className={s.dotSpace} aria-hidden="true" />}
        <span className={`mono ${s.rowName} ${accent ? s.rowNameAccent : ''}`}>{label}</span>
        {tag}
      </div>
      <div className={s.track} ref={trackRef}>{children}</div>
    </div>
  );
}

interface OriginalRowProps {
  map: SongMap;
  scaleBars: number;
  live: boolean;
  dimmed: boolean;
  cut: ReadonlySet<string>;
  labels: (sec: SongMapSection) => string;
  onPlayFrom: (bar: number) => void;
  /** Edit-menu trigger for a block (Task B5); null = read-only. */
  menu?: ((sec: SongMapSection, index: number) => ReactNode) | null;
  playhead?: ReactNode;
}

export function OriginalRow({ map, scaleBars, live, dimmed, cut, labels, onPlayFrom, menu, playhead }: OriginalRowProps) {
  return (
    <StageRow label="ORIGINAL" live={live} dimmed={dimmed}>
      {map.sections.map((sec, i) => {
        const isCut = cut.has(sec.id);
        const label = labels(sec);
        return (
          <SectionBlock key={sec.id} startBar={sec.start_bar} bars={sec.bars} scaleBars={scaleBars}
            kind={isCut ? 'cut' : sec.kind_guess} label={isCut ? `${label} · cut` : label}
            barsText={String(sec.bars)} hover={isCut ? `${sectionHover(map, sec)} · not in the proposal` : sectionHover(map, sec)}
            best={sec.best} locked={sec.locked}
            ariaLabel={`Play the original from ${label}, bars ${barRange(sec.start_bar, sec.bars)}`}
            onActivate={() => onPlayFrom(sec.start_bar)}>
            {menu?.(sec, i)}
          </SectionBlock>
        );
      })}
      {playhead}
    </StageRow>
  );
}

interface PlayheadProps {
  ab: Pick<AbPlayer, 'subscribe' | 'getTime'>;
  side: AbSide;
  row: AbSide;
  map: SongMap;
  cut: CutList | null;
  scaleBars: number;
}

/** Playhead for one row: bright when this row is audible, a ghost at the
 *  mapped position otherwise. Subscribes itself so only it re-renders. */
export function RowPlayhead({ ab, side, row, map, cut, scaleBars }: PlayheadProps) {
  const t = usePlayheadTime(ab);
  let bar: number | null;
  if (row === side) {
    bar = row === 'original' ? originalBarAt(map.song, t) : proposalBarAt(map.song, t);
  } else if (!cut) {
    bar = null;
  } else if (row === 'proposal') {
    bar = proposalBarAt(map.song, originalToProposal(map.song, cut, t));
  } else {
    bar = originalBarAt(map.song, proposalToOriginal(map.song, cut, t));
  }
  if (bar == null || !Number.isFinite(bar)) return null;
  const left = Math.max(0, Math.min(100, (Math.max(0, bar) / Math.max(1, scaleBars)) * 100));
  return (
    <span className={`${s.playhead} ${row === side ? '' : s.playheadGhost}`} style={{ left: `${left}%` }}
      aria-hidden="true" />
  );
}
