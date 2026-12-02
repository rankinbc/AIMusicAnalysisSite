// Musical-position mapping between the ORIGINAL mix and a proposal render
// (PRP Task C8, brief §4.5). Pure — the A/B flip and the stage playheads use
// it so "drop 1 ↔ drop 1" holds, not "same second ↔ same second".
//
// Time bases:
//   original t = downbeat_s + bar × bar_s     (the upload keeps its pickup)
//   proposal t = PROPOSAL_LEAD_S + dst_bar × bar_s   (the render starts on
//                its own bar 0 — the renderer cuts on the downbeat)
// Bars are 0-indexed and fractional here.
import type { CutList, CutPiece, SongMap, SongMapSection } from './types';

/** Seconds of audio before the proposal's bar 0 in the render (none: the
 *  renderer starts on the source downbeat). One constant so a renderer change
 *  is a one-line fix. */
export const PROPOSAL_LEAD_S = 0;

type Song = Pick<SongMap['song'], 'downbeat_s' | 'bar_s' | 'bars' | 'seconds'>;
type Cut = Pick<CutList, 'pieces' | 'total_bars'>;

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v));

/** Fractional 0-indexed bar of an ORIGINAL time (negative = pickup). */
export function originalBarAt(song: Song, t: number): number {
  return (t - song.downbeat_s) / song.bar_s;
}

/** Fractional 0-indexed bar of a PROPOSAL time. */
export function proposalBarAt(song: Song, t: number): number {
  return (t - PROPOSAL_LEAD_S) / song.bar_s;
}

export function originalTimeOfBar(song: Song, bar: number): number {
  return song.downbeat_s + bar * song.bar_s;
}

export function proposalTimeOfBar(song: Song, bar: number): number {
  return PROPOSAL_LEAD_S + bar * song.bar_s;
}

/** Seconds from `t` (on `side`) until that side's next beat that is at least
 *  `minLead` away — where a beat-quantized flip lands. Sides map bar to bar, so
 *  a beat on one is a beat on the other. */
export function nextBeatDelay(
  song: Pick<SongMap['song'], 'downbeat_s' | 'bar_s'>, side: 'original' | 'proposal', t: number, minLead: number,
): number {
  const beat = song.bar_s / 4;
  if (!(beat > 0)) return minLead;
  const origin = side === 'original' ? song.downbeat_s : PROPOSAL_LEAD_S;
  const k = Math.ceil((t + minLead - origin) / beat - 1e-9);
  return Math.max(minLead, origin + k * beat - t);
}

/** Proposal length in seconds without the renderer's ring-out tail. */
export function proposalBodySeconds(song: Song, cut: Cut): number {
  return proposalTimeOfBar(song, cut.total_bars);
}

/** The piece playing at a fractional proposal bar (null past the end). */
export function pieceAt(cut: Cut, propBar: number): { piece: CutPiece; index: number } | null {
  for (let i = 0; i < cut.pieces.length; i++) {
    const p = cut.pieces[i]!;
    if (propBar >= p.dst_bar && propBar < p.dst_bar + p.bars) return { piece: p, index: i };
  }
  return null;
}

/** The original section containing a fractional original bar. */
export function sectionAt(sections: SongMapSection[], bar: number): SongMapSection | null {
  for (const s of sections) if (bar >= s.start_bar && bar < s.start_bar + s.bars) return s;
  return null;
}

/** Proposal time → the ORIGINAL time playing the same material.
 *  Before bar 0 → the original downbeat; in the ring-out tail → the source
 *  continues past the last piece (what the tail rings out of), clamped to the
 *  original's length. */
export function proposalToOriginal(song: Song, cut: Cut, tProp: number): number {
  const pieces = cut.pieces;
  if (pieces.length === 0) return clamp(tProp, 0, song.seconds);
  const pb = proposalBarAt(song, tProp);
  if (pb <= 0) return originalTimeOfBar(song, pieces[0]!.src_bar);
  const hit = pieceAt(cut, pb);
  if (hit) {
    return originalTimeOfBar(song, hit.piece.src_bar + (pb - hit.piece.dst_bar));
  }
  const last = pieces[pieces.length - 1]!;
  const over = pb - (last.dst_bar + last.bars);
  return clamp(originalTimeOfBar(song, last.src_bar + last.bars + Math.max(0, over)), 0, song.seconds);
}

/** Original time → the PROPOSAL time playing the same material.
 *  A source bar used more than once maps to its FIRST appearance; a bar the
 *  proposal cut maps to the start of the next surviving material (the piece
 *  with the smallest later source start); after every surviving piece → the
 *  end. The pickup before the downbeat maps to proposal 0. */
export function originalToProposal(song: Song, cut: Cut, tOrig: number): number {
  const pieces = cut.pieces;
  const end = proposalBodySeconds(song, cut);
  if (pieces.length === 0) return 0;
  const ob = originalBarAt(song, tOrig);
  if (ob < 0) return PROPOSAL_LEAD_S;
  for (const p of pieces) {
    if (ob >= p.src_bar && ob < p.src_bar + p.bars) {
      return proposalTimeOfBar(song, p.dst_bar + (ob - p.src_bar));
    }
  }
  let next: CutPiece | null = null;
  for (const p of pieces) {
    if (p.src_bar > ob && (next === null || p.src_bar < next.src_bar)) next = p;
  }
  if (next) return proposalTimeOfBar(song, next.dst_bar);
  return end;
}
