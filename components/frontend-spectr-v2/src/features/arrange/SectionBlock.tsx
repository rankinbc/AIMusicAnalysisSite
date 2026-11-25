// One interactive section block on the stage rows (brief §4.1). Built on the
// shared SectionStrip.module.css primitive (same look as the Structure card),
// absolutely placed on the stage's shared bar scale so Original and Proposal
// line up bar-for-bar. Click / Enter = play from here; hover = bars + time.
import * as Tooltip from '@radix-ui/react-tooltip';
import type { KeyboardEvent, PointerEvent as ReactPointerEvent, ReactNode } from 'react';

import { ArrangeIcon } from './arrangeIcons';
import { kindClass } from './sectionKinds';
import type { SectionKind } from './types';

import strip from './SectionStrip.module.css';
import s from './SectionBlock.module.css';

interface Props {
  startBar: number;
  bars: number;
  scaleBars: number;
  kind: SectionKind | 'cut';
  label: string;
  /** Main .mono figure (bar count). */
  barsText: string;
  /** Change marker in .mono ("+16", "−32", "from 97–112"). */
  note?: string | null;
  hover: string;
  changed?: boolean;
  best?: boolean;
  locked?: boolean;
  dragging?: boolean;
  shimmer?: boolean;
  ariaLabel: string;
  /** Click (when no pointer handler) and Enter/Space. */
  onActivate?: () => void;
  /** Manual-edit drag start (Proposal row). Owns click-vs-drag itself. */
  onPointerDown?: (e: ReactPointerEvent<HTMLDivElement>) => void;
  /** Overlay controls (edit menu trigger, duplicate/remove, resize handle). */
  children?: ReactNode;
}

const pct = (bar: number, scale: number) => `${(bar / Math.max(1, scale)) * 100}%`;

export function SectionBlock(p: Props) {
  const cls = [strip.block, kindClass(p.kind), p.changed ? strip.changed : '', s.block,
    p.dragging ? s.dragging : '', p.shimmer ? strip.shimmer : ''].filter(Boolean).join(' ');
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      e.stopPropagation();
      p.onActivate?.();
    }
  };
  return (
    <div className={s.slot} style={{ left: pct(p.startBar, p.scaleBars), width: pct(p.bars, p.scaleBars) }}>
      <Tooltip.Root>
        <Tooltip.Trigger asChild>
          <div role="button" tabIndex={0} aria-label={p.ariaLabel} className={cls}
            onClick={p.onPointerDown ? undefined : p.onActivate}
            onPointerDown={p.onPointerDown} onKeyDown={onKey}>
            <span className={`${strip.name} ${s.name}`}>
              {p.best && <span className={s.mark} aria-label="best part"><ArrangeIcon name="starFill" size={10} /></span>}
              {p.locked && <span className={s.mark} aria-label="locked"><ArrangeIcon name="lock" size={10} /></span>}
              {p.label}
            </span>
            <span className={`mono ${strip.bars}`}>
              {p.barsText}
              {p.note && <b className={s.note}>{p.note}</b>}
            </span>
          </div>
        </Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content className={s.tip} side="top" sideOffset={6}>
            <span className="mono">{p.hover}</span>
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
      {p.children}
    </div>
  );
}

/** Small square icon button for a block's hover controls. */
export function BlockControl({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" className={s.ctl} aria-label={label} title={label}
      onPointerDown={(e) => e.stopPropagation()}
      onClick={(e) => { e.stopPropagation(); onClick(); }}>
      {children}
    </button>
  );
}
