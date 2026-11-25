// Manual edits on the Proposal row (PRP Task C10, brief §4.6): drag a block to
// reorder, drag its right edge to resize (snapped to whole units), duplicate,
// remove. Each commit hands the caller a full new `order` (OrderItem[]) — the
// caller POSTs it as a user_edit proposal. Hard rules are NOT enforced here
// (the server stores them as status-line notes); only the unit grid and "a
// piece never runs past its source section" are, because the UI snaps to them.
import { useEffect, useRef, useState, type PointerEvent as ReactPointerEvent, type RefObject } from 'react';

import type { StageBlock } from './proposalDiff';
import type { CutPiece, OrderItem, SongMap } from './types';

/** One stage block as order items (a block can hold several pieces). */
export type EditBlock = OrderItem[];

export function editBlocksOf(map: SongMap, blocks: StageBlock[], pieces: CutPiece[]): EditBlock[] {
  const byId = new Map(map.sections.map((s) => [s.id, s]));
  return blocks.map((b) =>
    b.pieceIndices.map((i) => {
      const p = pieces[i]!;
      const s = byId.get(p.section);
      return { section: p.section, offset: s ? p.src_bar - s.start_bar : 0, bars: p.bars };
    }),
  );
}

export function blocksToOrder(blocks: EditBlock[]): OrderItem[] {
  return blocks.flatMap((b) => b.map((it) => ({ section: it.section, offset: it.offset, bars: it.bars })));
}

/** Round to the nearest multiple of `unit`, clamped to [min, max] (both
 *  already multiples of unit). */
export function snapBars(raw: number, unit: number, min: number, max: number): number {
  const u = Math.max(1, unit);
  const snapped = Math.round(raw / u) * u;
  return Math.min(max, Math.max(min, snapped));
}

/** Bars a block can be resized to: at least one unit, at most what its pieces
 *  can play without running past the LAST piece's source section. */
export function resizeLimits(map: SongMap, block: EditBlock): { min: number; max: number } {
  const unit = Math.max(1, map.song.unit_bars);
  const last = block[block.length - 1];
  if (!last) return { min: unit, max: unit };
  const s = map.sections.find((x) => x.id === last.section);
  const before = block.slice(0, -1).reduce((n, it) => n + it.bars, 0);
  const lastMax = s ? Math.max(unit, s.bars - last.offset) : last.bars;
  return { min: unit, max: before + lastMax };
}

/** Resize a block to `total` bars: keep pieces in order, trim from the end,
 *  and let only the last piece grow (up to its section's end). */
export function resizeBlock(map: SongMap, blocks: EditBlock[], index: number, total: number): EditBlock[] {
  const block = blocks[index];
  if (!block) return blocks;
  const { min, max } = resizeLimits(map, block);
  const target = snapBars(total, map.song.unit_bars, min, max);
  const byId = new Map(map.sections.map((s) => [s.id, s]));
  const out: EditBlock = [];
  let remaining = target;
  block.forEach((it, k) => {
    if (remaining <= 0) return;
    const isLast = k === block.length - 1;
    const s = byId.get(it.section);
    const cap = isLast && s ? s.bars - it.offset : it.bars;
    const take = Math.min(cap, remaining);
    out.push({ ...it, bars: take });
    remaining -= take;
  });
  return blocks.map((b, i) => (i === index ? out : b));
}

/** Move block `from` to insertion index `to` (0..n, before the block at `to`). */
export function moveBlock(blocks: EditBlock[], from: number, to: number): EditBlock[] {
  if (from < 0 || from >= blocks.length) return blocks;
  const dest = Math.max(0, Math.min(blocks.length, to));
  if (dest === from || dest === from + 1) return blocks;
  const next = blocks.slice();
  const [b] = next.splice(from, 1);
  next.splice(dest > from ? dest - 1 : dest, 0, b!);
  return next;
}

export function duplicateBlock(blocks: EditBlock[], index: number): EditBlock[] {
  const b = blocks[index];
  if (!b) return blocks;
  const next = blocks.slice();
  next.splice(index + 1, 0, b.map((it) => ({ ...it })));
  return next;
}

/** Remove a block; the last remaining block can't go (empty order is invalid). */
export function removeBlock(blocks: EditBlock[], index: number): EditBlock[] {
  if (blocks.length <= 1 || !blocks[index]) return blocks;
  return blocks.filter((_, i) => i !== index);
}

/** Insertion index for a pointer at fractional bar `bar`: before the first
 *  block whose midpoint lies right of it. */
export function dropIndexAt(blocks: Pick<StageBlock, 'dstBar' | 'bars'>[], bar: number): number {
  let i = 0;
  while (i < blocks.length && blocks[i]!.dstBar + blocks[i]!.bars / 2 < bar) i++;
  return i;
}

export function sameOrder(a: OrderItem[], b: OrderItem[]): boolean {
  return a.length === b.length
    && a.every((x, i) => x.section === b[i]!.section && x.offset === b[i]!.offset && x.bars === b[i]!.bars);
}

// ── Hook ──────────────────────────────────────────────────────────────────

export type ManualDrag =
  | { kind: 'move'; from: number; to: number; dxPx: number }
  | { kind: 'resize'; index: number; bars: number };

interface Args {
  map: SongMap;
  blocks: StageBlock[];
  pieces: CutPiece[];
  scaleBars: number;
  trackRef: RefObject<HTMLElement | null>;
  enabled: boolean;
  canResize: boolean;
  onCommit: (order: OrderItem[]) => void;
  onTap: (index: number) => void;
}

const DRAG_THRESHOLD_PX = 4;

export function useManualEdit(args: Args) {
  const [drag, setDrag] = useState<ManualDrag | null>(null);
  const argsRef = useRef(args);
  argsRef.current = args;
  const cleanupRef = useRef<(() => void) | null>(null);

  useEffect(() => () => cleanupRef.current?.(), []);

  const editBlocks = () => {
    const a = argsRef.current;
    return editBlocksOf(a.map, a.blocks, a.pieces);
  };

  const commit = (next: EditBlock[]) => {
    const a = argsRef.current;
    const before = blocksToOrder(editBlocksOf(a.map, a.blocks, a.pieces));
    const order = blocksToOrder(next);
    if (!sameOrder(before, order)) a.onCommit(order);
  };

  const barsPerPx = () => {
    const el = argsRef.current.trackRef.current;
    const w = el?.getBoundingClientRect().width ?? 0;
    return w > 0 ? argsRef.current.scaleBars / w : 0;
  };

  const listen = (onMove: (e: PointerEvent) => void, onUp: (e: PointerEvent) => void) => {
    cleanupRef.current?.();
    const up = (e: PointerEvent) => { cleanup(); onUp(e); };
    const cancel = () => { cleanup(); setDrag(null); };
    function cleanup() {
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', up);
      window.removeEventListener('pointercancel', cancel);
      cleanupRef.current = null;
    }
    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', up);
    window.addEventListener('pointercancel', cancel);
    cleanupRef.current = cleanup;
  };

  const blockPointerDown = (index: number) => (e: ReactPointerEvent<HTMLElement>) => {
    if (e.button !== 0) return;
    const a = argsRef.current;
    const startX = e.clientX;
    let moving = false;
    let current: ManualDrag | null = null;
    if (!a.enabled) {
      listen(() => undefined, () => argsRef.current.onTap(index));
      return;
    }
    listen(
      (ev) => {
        const dx = ev.clientX - startX;
        if (!moving && Math.abs(dx) < DRAG_THRESHOLD_PX) return;
        moving = true;
        const el = argsRef.current.trackRef.current;
        const rect = el?.getBoundingClientRect();
        const bpp = barsPerPx();
        const bar = rect ? (ev.clientX - rect.left) * bpp : 0;
        current = { kind: 'move', from: index, to: dropIndexAt(argsRef.current.blocks, bar), dxPx: dx };
        setDrag(current);
      },
      () => {
        setDrag(null);
        if (!moving) { argsRef.current.onTap(index); return; }
        if (current?.kind === 'move') commit(moveBlock(editBlocks(), current.from, current.to));
      },
    );
  };

  const resizePointerDown = (index: number) => (e: ReactPointerEvent<HTMLElement>) => {
    const a = argsRef.current;
    if (e.button !== 0 || !a.enabled || !a.canResize) return;
    e.stopPropagation();
    e.preventDefault();
    const start = editBlocks();
    const block = start[index];
    if (!block) return;
    const startBars = block.reduce((n, it) => n + it.bars, 0);
    const { min, max } = resizeLimits(a.map, block);
    const startX = e.clientX;
    let bars = startBars;
    setDrag({ kind: 'resize', index, bars });
    listen(
      (ev) => {
        bars = snapBars(startBars + (ev.clientX - startX) * barsPerPx(), argsRef.current.map.song.unit_bars, min, max);
        setDrag({ kind: 'resize', index, bars });
      },
      () => {
        setDrag(null);
        if (bars !== startBars) commit(resizeBlock(argsRef.current.map, start, index, bars));
      },
    );
  };

  const duplicate = (index: number) => {
    if (!argsRef.current.enabled) return;
    commit(duplicateBlock(editBlocks(), index));
  };

  const remove = (index: number) => {
    if (!argsRef.current.enabled) return;
    commit(removeBlock(editBlocks(), index));
  };

  return { drag, blockPointerDown, resizePointerDown, duplicate, remove };
}
