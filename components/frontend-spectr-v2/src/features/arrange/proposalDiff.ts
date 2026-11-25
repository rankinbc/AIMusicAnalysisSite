// Change markers for the Proposal row (PRP Task C7, brief §4.1). Pure.
//
// The proposal's pieces are grouped into stage BLOCKS: consecutive pieces of
// the same section read as one block (a 32-bar intro made of A(0,16)+A(0,16)
// is "intro 32 +16", not two intros). Per block:
//   moved      — first appearance of a section whose source start is NOT on
//                the longest increasing subsequence of source starts (so one
//                section jumping forward marks only that section, not every
//                block it overtook)
//   delta      — total bars − the section's bars (lengthened / shortened)
//   reused     — a later appearance of a section, or a bar range that starts
//                inside it ("from bars 97–112"; hover "plays as at bars …")
//   changed    — any of the above (white outline)
// Sections no piece uses are CUT (striped gap marker on the Original row).
// Joins the render scored `abrupt` become "!" ticks at their dst bar.
import { proposalTimeOfBar } from './positionMap';
import { barRange, barTime, fmtTime } from './sectionKinds';
import type { CutPiece, JoinScore, OrderItem, ProposalDto, SongMap, SongMapSection } from './types';

export interface StageBlock {
  key: string;
  /** Indices into the proposal's pieces that make up this block. */
  pieceIndices: number[];
  section: SongMapSection;
  srcBar: number;
  bars: number;
  dstBar: number;
  delta: number;
  moved: boolean;
  reused: boolean;
  changed: boolean;
  /** Short .mono marker text: "+16", "−32", "from 97–112" (null = quiet). */
  note: string | null;
  hover: string;
}

export interface ProposalDiff {
  blocks: StageBlock[];
  /** Original section ids no piece uses. */
  cut: Set<string>;
  /** 0-indexed dst bars of joins the render flagged abrupt. */
  abruptBars: number[];
  totalBars: number;
  sectionsChanged: number;
}

const MINUS = '−';

/** Indices (into `values`) of one longest strictly increasing subsequence. */
export function lisIndices(values: number[]): Set<number> {
  const tailIdx: number[] = [];
  const prev: number[] = new Array<number>(values.length).fill(-1);
  for (let i = 0; i < values.length; i++) {
    const v = values[i]!;
    let lo = 0;
    let hi = tailIdx.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (values[tailIdx[mid]!]! < v) lo = mid + 1;
      else hi = mid;
    }
    if (lo > 0) prev[i] = tailIdx[lo - 1]!;
    tailIdx[lo] = i;
  }
  const out = new Set<number>();
  let k = tailIdx.length ? tailIdx[tailIdx.length - 1]! : -1;
  while (k >= 0) {
    out.add(k);
    k = prev[k]!;
  }
  return out;
}

/** Pieces from a normalized order (used before the cut list exists, e.g. a
 *  user edit that is still pending). Unknown sections are dropped. */
export function piecesFromOrder(map: SongMap, order: OrderItem[]): CutPiece[] {
  const byId = new Map(map.sections.map((s) => [s.id, s]));
  const out: CutPiece[] = [];
  let dst = 0;
  for (const it of order) {
    const s = byId.get(it.section);
    if (!s) continue;
    const offset = Math.max(0, it.offset ?? 0);
    const bars = Math.max(0, Math.min(it.bars ?? s.bars, s.bars - offset));
    if (bars <= 0) continue;
    out.push({ section: s.id, src_bar: s.start_bar + offset, bars, dst_bar: dst });
    dst += bars;
  }
  return out;
}

/** The pieces the Proposal row draws: the cut list when built, else the order. */
export function proposalPieces(map: SongMap, proposal: Pick<ProposalDto, 'cutList' | 'order'>): CutPiece[] {
  if (proposal.cutList && proposal.cutList.pieces.length > 0) return proposal.cutList.pieces;
  return piecesFromOrder(map, proposal.order ?? []);
}

export function diffProposal(map: SongMap, pieces: CutPiece[], joinScores: JoinScore[] = []): ProposalDiff {
  const byId = new Map(map.sections.map((s) => [s.id, s]));
  type Group = { section: SongMapSection; idx: number[] };
  const groups: Group[] = [];
  pieces.forEach((p, i) => {
    const s = byId.get(p.section);
    if (!s) return;
    const last = groups[groups.length - 1];
    const lastPiece = last ? pieces[last.idx[last.idx.length - 1]!] : undefined;
    // Merge only when contiguous in the destination (always true for a valid
    // cut list; guards a hand-built list with gaps).
    if (last && last.section.id === s.id && lastPiece && lastPiece.dst_bar + lastPiece.bars === p.dst_bar) {
      last.idx.push(i);
    } else {
      groups.push({ section: s, idx: [i] });
    }
  });

  const seen = new Set<string>();
  const firstFlags = groups.map((g) => {
    const first = !seen.has(g.section.id);
    seen.add(g.section.id);
    return first;
  });
  const firstGroupIdx = groups.map((_, i) => i).filter((i) => firstFlags[i]);
  const lis = lisIndices(firstGroupIdx.map((gi) => groups[gi]!.section.start_bar));
  const onLis = new Set([...lis].map((k) => firstGroupIdx[k]!));

  let changedCount = 0;
  const blocks: StageBlock[] = groups.map((g, gi) => {
    const ps = g.idx.map((i) => pieces[i]!);
    const head = ps[0]!;
    const bars = ps.reduce((n, p) => n + p.bars, 0);
    const offset = head.src_bar - g.section.start_bar;
    const first = firstFlags[gi]!;
    const reused = !first || offset > 0;
    const moved = first && !onLis.has(gi);
    const delta = bars - g.section.bars;
    const changed = moved || reused || delta !== 0;
    if (changed) changedCount += 1;
    const srcRange = barRange(head.src_bar, Math.min(bars, g.section.start_bar + g.section.bars - head.src_bar));
    let note: string | null = null;
    if (reused) note = `from ${srcRange}`;
    else if (delta > 0) note = `+${delta}`;
    else if (delta < 0) note = `${MINUS}${-delta}`;
    const t0 = barTime(map, head.src_bar);
    const where = `bars ${barRange(head.dst_bar, bars)}`;
    const hover = moved || reused
      ? `${where} · plays as at bars ${srcRange} (${fmtTime(t0)})`
      : `${where} · ${fmtTime(proposalTimeOfBar(map.song, head.dst_bar))}–${fmtTime(proposalTimeOfBar(map.song, head.dst_bar + bars))}`;
    return {
      key: `${gi}:${g.section.id}:${head.src_bar}`,
      pieceIndices: g.idx,
      section: g.section,
      srcBar: head.src_bar,
      bars,
      dstBar: head.dst_bar,
      delta,
      moved,
      reused,
      changed,
      note,
      hover,
    };
  });

  const used = new Set(pieces.map((p) => p.section));
  const cut = new Set(map.sections.filter((s) => !used.has(s.id)).map((s) => s.id));
  const last = pieces[pieces.length - 1];
  const totalBars = last ? last.dst_bar + last.bars : 0;
  const abruptBars = joinScores.filter((j) => j.abrupt).map((j) => j.at_dst_bar);
  return { blocks, cut, abruptBars, totalBars, sectionsChanged: changedCount + cut.size };
}
