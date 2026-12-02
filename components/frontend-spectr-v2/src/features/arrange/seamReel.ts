// The Seam Reel ("Hear the changes"): the bars around every place a proposal
// differs from the original's own flow, as clips to play back to back. Pure.
import type { CutList, JoinScore, SongMap } from './types';

export type ReelClipKind = 'opening' | 'join' | 'ending';

export interface ReelClip {
  kind: ReelClipKind;
  /** Proposal bar of the change (0-indexed); opening → 0, ending → total_bars. */
  atBar: number;
  startBar: number;
  /** Exclusive. */
  endBar: number;
  joinIndex: number | null;
  /** Any merged join the render flagged abrupt. */
  abrupt: boolean;
  /** Every change bar this clip covers (after merging). */
  bars: number[];
}

export const REEL_PRE_BARS = 4;
export const REEL_POST_BARS = 4;
export const REEL_EDGE_BARS = 8;
export const REEL_GAP_MS = 250;
/** The renderer's ring-out after the last piece (FINAL_RINGOUT_BARS). */
const RINGOUT_BARS = 1;

export function reelClips(
  song: Pick<SongMap['song'], 'bars'>, cut: Pick<CutList, 'pieces' | 'total_bars'>,
  joinScores: readonly JoinScore[] = [],
): ReelClip[] {
  const pieces = cut.pieces;
  const total = cut.total_bars;
  if (!pieces.length || total <= 0) return [];
  const abruptAt = (bar: number) => joinScores.some((j) => j.at_dst_bar === bar && j.abrupt);
  const clips: ReelClip[] = [];
  const first = pieces[0]!;
  if (first.src_bar !== 0) {
    clips.push({ kind: 'opening', atBar: 0, startBar: 0, endBar: Math.min(total, REEL_EDGE_BARS), joinIndex: null,
      abrupt: false, bars: [0] });
  }
  for (let i = 0; i + 1 < pieces.length; i++) {
    const a = pieces[i]!;
    const b = pieces[i + 1]!;
    if (b.src_bar === a.src_bar + a.bars) continue; // the original already flows like this
    const at = b.dst_bar;
    clips.push({ kind: 'join', atBar: at, startBar: Math.max(0, at - REEL_PRE_BARS),
      endBar: Math.min(total + RINGOUT_BARS, at + REEL_POST_BARS), joinIndex: i, abrupt: abruptAt(at), bars: [at] });
  }
  const last = pieces[pieces.length - 1]!;
  if (last.src_bar + last.bars !== song.bars) {
    clips.push({ kind: 'ending', atBar: total, startBar: Math.max(0, total - REEL_EDGE_BARS),
      endBar: total + RINGOUT_BARS, joinIndex: null, abrupt: false, bars: [total] });
  }
  clips.sort((x, y) => x.startBar - y.startBar);
  const merged: ReelClip[] = [];
  for (const c of clips) {
    const prev = merged[merged.length - 1];
    if (prev && c.startBar <= prev.endBar) {
      prev.endBar = Math.max(prev.endBar, c.endBar);
      prev.abrupt = prev.abrupt || c.abrupt;
      prev.bars.push(...c.bars);
    } else {
      merged.push({ ...c, bars: [...c.bars] });
    }
  }
  return merged;
}

/** The clip that covers a change at `bar` (an abrupt tick), or -1. */
export function clipIndexForBar(clips: readonly ReelClip[], bar: number): number {
  return clips.findIndex((c) => c.bars.includes(bar));
}
