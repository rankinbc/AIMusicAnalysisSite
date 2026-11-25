// Pure helpers for the Original-row section edits (PRP Task B5). Boundaries are
// 0-indexed section START bars including 0 (wire contract `user_edits`);
// every section keeps at least one unit of bars.
import type { SongMap, SongMapSection } from './types';

export function currentBoundaries(map: SongMap): number[] {
  return map.sections.map((s) => s.start_bar);
}

const unitOf = (map: SongMap) => Math.max(1, map.song.unit_bars);

/** Move section `index`'s START (`which='start'`, index > 0) or END
 *  (`which='end'`, index < last) by `delta` bars. Null when the move would
 *  squeeze a section below one unit or leave the song. */
export function moveBoundary(map: SongMap, index: number, which: 'start' | 'end', delta: number): number[] | null {
  const b = currentBoundaries(map);
  const k = which === 'start' ? index : index + 1;
  if (k <= 0 || k >= b.length) return null;
  const next = b.slice();
  next[k] = b[k]! + delta;
  const unit = unitOf(map);
  const end = map.song.bars;
  const prev = next[k - 1]!;
  const after = k + 1 < next.length ? next[k + 1]! : end;
  if (next[k]! - prev < unit || after - next[k]! < unit) return null;
  return next;
}

/** Bars (0-indexed) a section can be split at: its inner unit lines. */
export function splitCandidates(map: SongMap, section: SongMapSection): number[] {
  const unit = unitOf(map);
  const out: number[] = [];
  for (let bar = section.start_bar + unit; bar <= section.start_bar + section.bars - unit; bar += unit) out.push(bar);
  return out;
}

export function splitAt(map: SongMap, bar: number): number[] | null {
  const b = currentBoundaries(map);
  if (b.includes(bar) || bar <= 0 || bar >= map.song.bars) return null;
  return [...b, bar].sort((x, y) => x - y);
}

export function toggleLocked(locked: string[] | undefined, id: string): string[] {
  const cur = locked ?? [];
  return cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id];
}

/** Grid nudge limits (BFF validates tempo 60–200). */
export const TEMPO_STEP = 0.01;
export const DOWNBEAT_STEP_S = 0.005;

export function clampTempo(t: number): number {
  return Math.round(Math.min(200, Math.max(60, t)) * 100) / 100;
}

export function clampDownbeat(s: number, bar_s: number): number {
  return Math.round(Math.min(bar_s, Math.max(0, s)) * 1000) / 1000;
}
