// Section kind → visual treatment, shared by the Arrange stage and the report's
// Structure card so the two read as one system (brief §4.1, §8). SPECTR's own
// colours only: grey intro/outro, cyan groove/build/drop (drop brightest),
// violet breakdown. The kind is a measured GUESS — it drives colour, never the
// label (labels are neutral ids or the user's rename).
import type { SectionKind, SongMap, SongMapSection } from './types';

import styles from './SectionStrip.module.css';

const KIND_CLASS: Record<SectionKind, string> = {
  intro: styles.kIntro,
  outro: styles.kIntro,
  groove: styles.kGroove,
  build: styles.kBuild,
  drop: styles.kDrop,
  breakdown: styles.kBreakdown,
};

export function kindClass(kind: SectionKind | 'cut' | 'none'): string {
  if (kind === 'cut') return styles.kCut;
  if (kind === 'none') return '';
  return KIND_CLASS[kind] ?? styles.kIntro;
}

/** 1-indexed inclusive bar range as the UI shows it: "97–112". */
export function barRange(startBar: number, bars: number): string {
  return `${startBar + 1}–${startBar + bars}`;
}

/** m:ss for a time in seconds (floor), e.g. 223.4 → "3:43". */
export function fmtTime(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

/** Absolute time (s) of a 0-indexed bar in the ORIGINAL audio. */
export function barTime(map: SongMap, bar: number): number {
  return map.song.downbeat_s + bar * map.song.bar_s;
}

/** "bars 97–112 · 2:47–3:14" hover line for an original section. */
export function sectionHover(map: SongMap, s: SongMapSection): string {
  const t0 = barTime(map, s.start_bar);
  const t1 = barTime(map, s.start_bar + s.bars);
  return `bars ${barRange(s.start_bar, s.bars)} · ${fmtTime(t0)}–${fmtTime(t1)}`;
}

/** "D min" → "D minor": in the mono font the short form reads like "0 min". */
export function keyText(k: string): string {
  return k.replace(/ min$/, ' minor').replace(/ maj$/, ' major');
}
