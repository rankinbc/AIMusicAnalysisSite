// The Proposal row (PRP Tasks C7 + C10): blocks with change markers, the
// abrupt-join "!" ticks, the shimmer while the proposal is being arranged or
// rendered, and the manual edits (drag reorder, right-edge resize snapped to
// the unit, hover duplicate / remove).
import * as Tooltip from '@radix-ui/react-tooltip';
import { useRef, type ReactNode } from 'react';

import { ArrangeIcon } from './arrangeIcons';
import type { ProposalDiff } from './proposalDiff';
import { BlockControl, SectionBlock } from './SectionBlock';
import { StageRow } from './SectionRow';
import { barRange } from './sectionKinds';
import type { CutPiece, OrderItem, SongMap } from './types';
import { useManualEdit } from './useManualEdit';

import blockStyles from './SectionBlock.module.css';
import s from './ArrangeStage.module.css';

interface Props {
  map: SongMap;
  scaleBars: number;
  diff: ProposalDiff;
  pieces: CutPiece[];
  live: boolean;
  dimmed: boolean;
  shimmer: boolean;
  editable: boolean;
  labels: (sectionId: string, fallback: string) => string;
  tag?: ReactNode;
  onPlayFrom: (dstBar: number) => void;
  onCommitOrder: (order: OrderItem[]) => void;
  playhead?: ReactNode;
  /** Ears First: the proposal hasn't been heard yet — ticks are dimmed, never hidden. */
  earsFirst?: boolean;
  /** Click / Enter on an abrupt tick (starts the Seam Reel at that change). */
  onTickClick?: ((bar: number) => void) | undefined;
}

const pct = (bar: number, scale: number) => `${(bar / Math.max(1, scale)) * 100}%`;

export function ProposalRow(p: Props) {
  const trackRef = useRef<HTMLDivElement | null>(null);
  const canResize = p.map.song.cut_mode !== 'whole_sections';
  const unit = p.map.song.unit_bars;
  const edit = useManualEdit({
    map: p.map,
    blocks: p.diff.blocks,
    pieces: p.pieces,
    scaleBars: p.scaleBars,
    trackRef,
    enabled: p.editable,
    canResize,
    onCommit: p.onCommitOrder,
    onTap: (i) => {
      const b = p.diff.blocks[i];
      if (b) p.onPlayFrom(b.dstBar);
    },
  });
  const drag = edit.drag;
  const insertAt = drag?.kind === 'move'
    ? (p.diff.blocks[drag.to]?.dstBar ?? p.diff.totalBars)
    : null;

  return (
    <StageRow label="PROPOSAL" accent live={p.live} dimmed={p.dimmed} tag={p.tag} trackRef={trackRef}>
      {p.diff.blocks.map((b, i) => {
        const resizing = drag?.kind === 'resize' && drag.index === i;
        const bars = resizing ? drag.bars : b.bars;
        const label = p.labels(b.section.id, b.section.label);
        return (
          <SectionBlock key={b.key} startBar={b.dstBar} bars={bars} scaleBars={p.scaleBars}
            kind={b.section.kind_guess} label={label} barsText={String(bars)} note={resizing ? null : b.note}
            hover={b.hover} changed={b.changed} shimmer={p.shimmer}
            dragging={drag?.kind === 'move' && drag.from === i}
            ariaLabel={`Play the proposal from ${label}, bars ${barRange(b.dstBar, b.bars)}`}
            onActivate={() => p.onPlayFrom(b.dstBar)}
            onPointerDown={edit.blockPointerDown(i)}>
            {p.editable && (
              <div className={blockStyles.controls}>
                <BlockControl label={`Duplicate ${label}`} onClick={() => edit.duplicate(i)}>
                  <ArrangeIcon name="dup" size={11} />
                </BlockControl>
                {p.diff.blocks.length > 1 && (
                  <BlockControl label={`Remove ${label}`} onClick={() => edit.remove(i)}>
                    <ArrangeIcon name="trash" size={11} />
                  </BlockControl>
                )}
              </div>
            )}
            {p.editable && canResize && (
              <span className={blockStyles.resize} role="presentation" onPointerDown={edit.resizePointerDown(i)} />
            )}
            {resizing && (
              <span className={`mono ${blockStyles.resizeTip}`}>{unit}-bar cycle · {bars} bars</span>
            )}
          </SectionBlock>
        );
      })}
      {insertAt != null && <span className={s.insert} style={{ left: pct(insertAt, p.scaleBars) }} aria-hidden="true" />}
      {p.diff.abruptBars.map((bar) => (
        <Tooltip.Root key={`abrupt-${bar}`}>
          <Tooltip.Trigger asChild>
            <span className={s.abrupt} style={{ left: pct(bar, p.scaleBars) }} tabIndex={0}
              data-ears={p.earsFirst ? 'pending' : 'shown'} data-clickable={p.onTickClick ? '' : undefined}
              role={p.onTickClick ? 'button' : undefined}
              onClick={p.onTickClick ? () => p.onTickClick?.(bar) : undefined}
              onKeyDown={p.onTickClick ? (e) => {
                if (e.key === 'Enter') { e.preventDefault(); p.onTickClick?.(bar); }
              } : undefined}
              aria-label={`Bar ${bar + 1}: this jump may sound abrupt`}>!</span>
          </Tooltip.Trigger>
          <Tooltip.Portal>
            <Tooltip.Content className={blockStyles.tip} side="top" sideOffset={6}>
              <span className="mono">bar {bar + 1}</span> · this jump may sound abrupt
            </Tooltip.Content>
          </Tooltip.Portal>
        </Tooltip.Root>
      ))}
      {p.playhead}
    </StageRow>
  );
}
