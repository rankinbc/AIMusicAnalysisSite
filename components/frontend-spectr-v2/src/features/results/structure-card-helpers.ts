// Pure helpers for the report's Structure card + its default-view teaser
// (PRPs/archive/2026-11-25_arrange-m1-m3.md Task A10, brief §8). Every value shown is measured
// by the worker's song map — nothing here invents a number or a score.
import { fmtTime } from '../arrange/sectionKinds';
import type { ArrangeMapDto, CheckId, SongMap, StructureCheck } from '../arrange/types';

export type StructureCardState = 'hidden' | 'detecting' | 'empty' | 'ready';

/** Checks that hold for any genre. Length + contrast ranges are tuned for
 *  trance, so outside trance only these show (brief §8 "States"). */
export const GENRE_NEUTRAL_CHECKS: ReadonlySet<CheckId> = new Set<CheckId>([
  'phrases',
  'first_drop',
  'dj_intro',
  'dj_outro',
]);

/** Fewer than this many sections = "no clear sections" (a flat master
 *  collapses to one section covering the whole song). */
export const MIN_SECTIONS = 2;

/**
 * Which face the card shows.
 * - no data yet / no prep and none can start → hidden (anon or guest with no prep)
 * - pending/processing → detecting
 * - failed, or ready with < 2 sections → empty ("No clear sections…")
 * - ready → ready
 */
export function structureCardState(dto: ArrangeMapDto | null | undefined): StructureCardState {
  if (!dto) return 'hidden';
  if (dto.status === 'pending' || dto.status === 'processing') return 'detecting';
  if (dto.status === 'failed') return 'empty';
  const map = dto.songMap;
  if (!map || map.sections.length < MIN_SECTIONS) return 'empty';
  return 'ready';
}

export function isTrance(map: SongMap): boolean {
  return map.song.is_trance === true;
}

/** Green/yellow only — any unexpected tone renders green (never red/orange). */
export function checkTone(check: StructureCheck): 'green' | 'yellow' {
  return check.tone === 'yellow' ? 'yellow' : 'green';
}

/** The rows the card shows: genre-neutral only outside trance. */
export function visibleChecks(map: SongMap): StructureCheck[] {
  const checks = map.checks ?? [];
  return isTrance(map) ? checks : checks.filter((c) => GENRE_NEUTRAL_CHECKS.has(c.id));
}

export function yellowChecks(map: SongMap): StructureCheck[] {
  return visibleChecks(map).filter((c) => checkTone(c) === 'yellow');
}

/** Section ids a yellow check points at — highlighted on the strip so the
 *  question and the block it is about read together. */
export function flaggedSectionIds(map: SongMap): Set<string> {
  const out = new Set<string>();
  const secs = map.sections;
  if (secs.length === 0) return out;
  for (const c of yellowChecks(map)) {
    if (c.id === 'phrases') {
      for (const s of secs) if (s.bars % 16 !== 0) out.add(s.id);
    } else if (c.id === 'dj_intro') {
      out.add(secs[0]!.id);
    } else if (c.id === 'dj_outro') {
      out.add(secs[secs.length - 1]!.id);
    } else if (c.id === 'first_drop') {
      const drop = secs.find((s) => s.kind_guess === 'drop');
      if (drop) out.add(drop.id);
    }
  }
  return out;
}

/** Polyline points for the 0–1 per-bar energy curve in a `w × h` viewBox
 *  (y grows downward; a 2-unit margin keeps the stroke inside). */
export function energyPoints(energy: readonly number[], w = 1000, h = 40): string {
  if (energy.length === 0) return '';
  const n = energy.length;
  const pad = 2;
  const toY = (v: number) => {
    const c = Math.max(0, Math.min(1, Number.isFinite(v) ? v : 0));
    return +(h - pad - c * (h - pad * 2)).toFixed(2);
  };
  if (n === 1) return `0,${toY(energy[0]!)} ${w},${toY(energy[0]!)}`;
  return energy.map((v, i) => `${+((i / (n - 1)) * w).toFixed(2)},${toY(v)}`).join(' ');
}

/** Header numbers: "7:46 · 268 bars · 8 sections". */
export function structureSummary(map: SongMap): { time: string; bars: number; sections: number } {
  return { time: fmtTime(map.song.seconds), bars: map.song.bars, sections: map.sections.length };
}

/** Display name for the non-trance header ("house · 4 checks"). */
export function genreLabel(map: SongMap): string {
  const g = map.song.genre?.trim();
  return g && g !== 'other' ? g.toLowerCase() : 'this genre';
}

export const STRUCTURE_ANCHOR_ID = 'structure';

/** Scroll the Structure card into view once the Track Info tab has rendered
 *  it (the tab switch is a state update, so the node appears a frame or two
 *  later). Gives up after ~1 s. */
export function scrollToStructureCard(): void {
  if (typeof window === 'undefined') return;
  const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false;
  let tries = 0;
  const tick = () => {
    const el = document.getElementById(STRUCTURE_ANCHOR_ID);
    if (el) {
      el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' });
      return;
    }
    if (++tries < 60) window.requestAnimationFrame(tick);
  };
  window.requestAnimationFrame(tick);
}
