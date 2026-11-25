// Shared SongMap / proposal fixtures for the Arrange tests.
// Song: 138 BPM, downbeat 0.25 s, 144 bars, six sections:
//   A intro 0–16 · B groove 16–48 · C breakdown 48–80 · D build 80–96
//   E drop 96–128 · F outro 128–144
import type { CutList, CutPiece, OrderItem, ProposalDto, SectionKind, SongMap, SongMapSection } from '../types';

export const BAR_S = (4 * 60) / 138;

function sec(id: string, kind: SectionKind, start: number, bars: number, extra: Partial<SongMapSection> = {}): SongMapSection {
  return {
    id, label: id, kind_guess: kind, start_bar: start, bars, energy: 0.5, drums: 0.5, lufs: -10,
    alike: [], best: false, locked: false, ...extra,
  };
}

export function makeMap(over: Partial<SongMap['song']> = {}, sections?: SongMapSection[]): SongMap {
  const secs = sections ?? [
    sec('A', 'intro', 0, 16),
    sec('B', 'groove', 16, 32),
    sec('C', 'breakdown', 48, 32),
    sec('D', 'build', 80, 16),
    sec('E', 'drop', 96, 32),
    sec('F', 'outro', 128, 16),
  ];
  const bars = secs.reduce((n, s) => Math.max(n, s.start_bar + s.bars), 0);
  return {
    prep_version: 1,
    song: {
      tempo: 138, downbeat_s: 0.25, bars, bar_s: BAR_S, seconds: 0.25 + bars * BAR_S + 1,
      key: 'A min', genre: 'trance', is_trance: true, kick_agreement: 0.9, cycle_bars: 8,
      cycle_source: 'detected', unit_bars: 8, cut_mode: 'full', capability: 'mix_only',
      stem_count: 0, track_count: 0, edit_scope: 'sections', ...over,
    },
    sections: secs,
    energy_bars: Array.from({ length: bars }, (_, i) => (i % 32) / 32),
    harmonic_bars: Array.from({ length: bars }, () => 0.1),
    boundaries: { used: 'novelty', novelty: secs.map((s) => s.start_bar), loudness: [], user: null },
    checks: [],
    version_diff: [],
  };
}

/** Pieces for an order of [sectionId, offset, bars] laid end to end. */
export function piecesOf(map: SongMap, items: Array<[string, number, number]>): CutPiece[] {
  let dst = 0;
  return items.map(([id, offset, bars]) => {
    const s = map.sections.find((x) => x.id === id)!;
    const p = { section: id, src_bar: s.start_bar + offset, bars, dst_bar: dst };
    dst += bars;
    return p;
  });
}

export function cutOf(pieces: CutPiece[]): CutList {
  const last = pieces[pieces.length - 1];
  const total = last ? last.dst_bar + last.bars : 0;
  return {
    pieces,
    joins: pieces.slice(1).map((p) => ({
      at_dst_bar: p.dst_bar, crossfade_ms: 20, tail_beats: 1, tail_gain_db: -3, reverse_swell: false,
    })),
    total_bars: total,
    seconds: total * BAR_S,
  };
}

export function identityOrder(map: SongMap): OrderItem[] {
  return map.sections.map((s) => ({ section: s.id, offset: 0, bars: s.bars }));
}

export function makeProposal(over: Partial<ProposalDto> = {}): ProposalDto {
  return {
    id: 'p1', ordinal: 1, parentId: null, source: 'arranger', request: 'DJ intro/outro', summary: 'Longer intro.',
    status: 'ready', error: null, order: [], cutList: null, changes: [], findings: [], stats: null,
    dawPlan: null, dawTicks: [], targetSeconds: null, render: null, createdAt: '2026-11-24T10:00:00Z', ...over,
  };
}
