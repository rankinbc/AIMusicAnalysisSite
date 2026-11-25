// Shared wire-shaped fixtures for the Arrange + Structure-card tests.
import type {
  ArrangeMapDto,
  ArrangeMessageDto,
  ArrangeSessionDto,
  ProposalDto,
  SongMap,
  SongMapSection,
  StructureCheck,
} from '../types';

export function section(over: Partial<SongMapSection> & { id: string }): SongMapSection {
  return {
    label: over.id,
    kind_guess: 'groove',
    start_bar: 0,
    bars: 32,
    energy: 0.5,
    drums: 0.8,
    lufs: -9,
    alike: [],
    best: false,
    locked: false,
    ...over,
  };
}

export function check(over: Partial<StructureCheck> & { id: StructureCheck['id'] }): StructureCheck {
  return {
    tone: 'green',
    name: over.id,
    value: '—',
    note: 'fine',
    approx: false,
    fix_request: null,
    ...over,
  };
}

export function songMap(over: { song?: Partial<SongMap['song']> } & Partial<Omit<SongMap, 'song'>> = {}): SongMap {
  const { song, ...rest } = over;
  return {
    prep_version: 1,
    song: {
      tempo: 138,
      downbeat_s: 0.25,
      bars: 128,
      bar_s: 1.73913,
      seconds: 466,
      key: 'A min',
      genre: 'trance',
      is_trance: true,
      kick_agreement: 0.9,
      cycle_bars: 8,
      cycle_source: 'detected',
      unit_bars: 8,
      cut_mode: 'full',
      capability: 'mix_only',
      stem_count: 0,
      track_count: 0,
      edit_scope: 'sections',
      ...song,
    },
    sections: [
      section({ id: 'A', kind_guess: 'intro', start_bar: 0, bars: 16, energy: 0.2, drums: 0.6 }),
      section({ id: 'B', kind_guess: 'breakdown', start_bar: 16, bars: 32, energy: 0.3, drums: 0 }),
      section({ id: 'C', kind_guess: 'drop', start_bar: 48, bars: 52, energy: 0.95, drums: 1 }),
      section({ id: 'D', kind_guess: 'outro', start_bar: 100, bars: 28, energy: 0.3, drums: 0.7 }),
    ],
    energy_bars: [0.1, 0.3, 0.9, 1, 0.4],
    harmonic_bars: [0, 0, 0.5, 0.6, 0],
    boundaries: { used: 'novelty', novelty: [0, 16, 48, 100], loudness: [], user: null },
    checks: [
      check({ id: 'phrases', tone: 'yellow', name: 'Phrases on 16/32 bars', value: '2 of 4 sections',
        note: 'The outro is 28 bars.', fix_request: 'make the outro 32 bars' }),
      check({ id: 'first_drop', name: 'First drop', value: 'bar 49 · 1:24', note: 'Early.' }),
      check({ id: 'dj_intro', tone: 'yellow', name: 'DJ intro', value: '16 bars', note: 'Aim for 32.',
        fix_request: 'make the intro 32 bars of drums' }),
      check({ id: 'dj_outro', name: 'DJ outro', value: '28 bars · drums only', note: 'Clean bed.' }),
      check({ id: 'contrast', name: 'Breakdown → drop contrast', value: '+7.2 dB', note: 'In range.' }),
      check({ id: 'length', name: 'Length', value: '7:46', note: 'In range (6–9 min).' }),
    ],
    version_diff: [],
    ...rest,
  };
}

export function mapDto(over: Partial<ArrangeMapDto> = {}): ArrangeMapDto {
  return {
    versionId: 'ver-1',
    status: 'ready',
    error: null,
    songMap: songMap(),
    userEdits: {},
    updatedAt: '2026-11-24T10:00:00Z',
    ...over,
  };
}

export function proposal(over: Partial<ProposalDto> & { id: string; ordinal: number }): ProposalDto {
  return {
    parentId: null,
    source: 'arranger',
    request: null,
    summary: 'Intro is now 32 bars of drums only.',
    status: 'ready',
    error: null,
    order: [],
    cutList: null,
    changes: [{ label: 'intro +16', reason: 'DJs need 32 bars of drums to mix in.' }],
    findings: [],
    stats: { old_bars: 128, new_bars: 144, old_seconds: 466, new_seconds: 494, sections_changed: 1 },
    dawPlan: null,
    dawTicks: [],
    targetSeconds: null,
    render: { id: 'r1', status: 'ready', seconds: 494, renderVersion: 1, joinScores: [] },
    createdAt: '2026-11-24T10:05:00Z',
    ...over,
  };
}

export function message(over: Partial<ArrangeMessageDto> & { id: string; role: ArrangeMessageDto['role'] }): ArrangeMessageDto {
  return {
    status: 'complete',
    mode: 'qa',
    content: '',
    question: null,
    answerTo: null,
    proposalId: null,
    error: null,
    createdAt: '2026-11-24T10:00:00Z',
    completedAt: null,
    ...over,
  };
}

export function session(over: Partial<ArrangeSessionDto> = {}): ArrangeSessionDto {
  return {
    arrangement: { id: 'arr-1', versionId: 'ver-1', keptProposalId: null },
    prep: mapDto(),
    proposals: [],
    messages: [],
    price: 3,
    creditsEnabled: false,
    ...over,
  };
}
