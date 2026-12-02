// SPECTR Arrange — FROZEN wire contract (PRPs/archive/2026-11-25_arrange-m1-m3.md "Wire contract").
// DTO envelope fields are camelCase (BFF). Every jsonb blob the worker writes
// (songMap, order, cutList, changes, findings, stats, dawPlan, joinScores,
// question) passes through VERBATIM in snake_case — do not re-case it.
// Bars are 0-indexed in data; the UI shows bar + 1.

// ── Song map (arrange_preps.song_map) ─────────────────────────────────────

export type SectionKind = 'intro' | 'groove' | 'build' | 'breakdown' | 'drop' | 'outro';
export type Capability = 'mix_only' | 'stems' | 'als' | 'als_stems';
export type CutMode = 'full' | 'whole_sections';
export type CycleSource = 'detected' | 'fallback' | 'user';

export interface SongMapSong {
  tempo: number;
  downbeat_s: number;
  bars: number;
  bar_s: number;
  seconds: number;
  key: string | null;
  genre: string | null;
  is_trance: boolean;
  kick_agreement: number;
  cycle_bars: number;
  cycle_source: CycleSource;
  unit_bars: number;
  cut_mode: CutMode;
  capability: Capability;
  stem_count: number;
  track_count: number;
  edit_scope: 'sections';
}

export interface SongMapSection {
  id: string;
  /** User rename (BFF overlay) or the neutral id. */
  label: string;
  kind_guess: SectionKind;
  start_bar: number;
  bars: number;
  energy: number;
  drums: number;
  lufs: number | null;
  alike: string[];
  best: boolean;
  locked: boolean;
}

export type CheckId = 'phrases' | 'first_drop' | 'dj_intro' | 'dj_outro' | 'contrast' | 'length';

export interface StructureCheck {
  id: CheckId;
  tone: 'green' | 'yellow';
  name: string;
  value: string;
  note: string;
  approx: boolean;
  fix_request: string | null;
}

export interface VersionDiffNote {
  kind: 'duration' | 'low_end' | 'sections';
  message: string;
  numbers: Record<string, number | string>;
}

export interface SongMap {
  prep_version: number;
  song: SongMapSong;
  sections: SongMapSection[];
  energy_bars: number[];
  harmonic_bars: number[];
  /** Kick share per bar (0–1); maps prepped before prep_version 2 lack it. */
  kick_bars?: number[];
  boundaries: { used: 'novelty' | 'loudness' | 'user'; novelty: number[]; loudness: number[]; user: number[] | null };
  checks: StructureCheck[];
  version_diff: VersionDiffNote[];
}

export interface PrepUserEdits {
  renames?: Record<string, string>;
  boundaries?: number[] | null;
  grid?: { tempo: number; downbeat_s: number } | null;
  best?: string | null;
  locked?: string[];
}

export type PrepStatus = 'pending' | 'processing' | 'ready' | 'failed';

export interface ArrangeMapDto {
  versionId: string;
  status: PrepStatus;
  error: string | null;
  songMap: SongMap | null;
  userEdits: PrepUserEdits;
  updatedAt: string;
}

// ── Proposals ─────────────────────────────────────────────────────────────

export interface OrderItem {
  section: string;
  offset: number;
  bars: number;
  reason?: string;
}

export interface CutPiece {
  section: string;
  src_bar: number;
  bars: number;
  dst_bar: number;
}

export interface JoinSettings {
  at_dst_bar: number;
  crossfade_ms: number;
  tail_beats: number;
  tail_gain_db: number;
  reverse_swell: boolean;
}

export interface CutList {
  pieces: CutPiece[];
  joins: JoinSettings[];
  total_bars: number;
  seconds: number;
}

export interface JoinScore {
  index: number;
  at_dst_bar: number;
  raw: number;
  baseline: number;
  excess: number;
  abrupt: boolean;
  level_db: number;
  centroid_oct: number;
  low_db: number;
  /** Key clash, 0–1 (render v2+; older renders lack it). */
  chroma_dist?: number;
}

export interface Finding {
  rule: string;
  kind: 'hard' | 'soft';
  section: string | null;
  message: string;
  numbers: Record<string, unknown>;
}

export interface ProposalChange {
  label: string;
  reason: string;
}

export interface ProposalStats {
  old_bars: number;
  new_bars: number;
  old_seconds: number;
  new_seconds: number;
  sections_changed: number;
}

export interface DawStep {
  n: number;
  text: string;
}

export type ProposalStatus = 'pending' | 'rendering' | 'ready' | 'failed';

export interface ProposalRenderDto {
  id: string;
  status: 'ready' | 'failed';
  seconds: number | null;
  renderVersion: number;
  joinScores: JoinScore[];
}

export interface ProposalDto {
  id: string;
  ordinal: number;
  parentId: string | null;
  source: 'arranger' | 'user_edit';
  request: string | null;
  summary: string;
  status: ProposalStatus;
  error: string | null;
  order: OrderItem[];
  cutList: CutList | null;
  changes: ProposalChange[];
  findings: Finding[];
  stats: ProposalStats | null;
  dawPlan: DawStep[] | null;
  dawTicks: number[];
  targetSeconds: number | null;
  render: ProposalRenderDto | null;
  createdAt: string;
}

// ── Chat ──────────────────────────────────────────────────────────────────

export type ArrangeMode = 'concise' | 'qa' | 'teach';
export type ArrangeMessageStatus = 'pending' | 'complete' | 'failed' | 'cancelled';

export interface ArrangeQuestion {
  text: string;
  answers: string[];
}

export interface ArrangeMessageDto {
  id: string;
  role: 'user' | 'assistant';
  status: ArrangeMessageStatus;
  mode: ArrangeMode;
  content: string;
  question: ArrangeQuestion | null;
  answerTo: string | null;
  proposalId: string | null;
  error: string | null;
  createdAt: string;
  completedAt: string | null;
}

export interface ArrangeSessionDto {
  arrangement: { id: string; versionId: string; keptProposalId: string | null };
  prep: ArrangeMapDto;
  proposals: ProposalDto[];
  messages: ArrangeMessageDto[];
  price: number;
  creditsEnabled: boolean;
}

// ── Request bodies ────────────────────────────────────────────────────────

export interface SendArrangeMessageBody {
  content: string;
  mode: ArrangeMode;
  answerTo?: string;
}

export interface PrepEditsBody {
  renames?: Record<string, string>;
  boundaries?: number[];
  grid?: { tempo: number; downbeatS: number };
  best?: string | null;
  locked?: string[];
}

export interface JoinOverrideBody {
  joinIndex: number;
  settings: { crossfadeMs?: number; tailBeats?: number; tailGainDb?: number; reverseSwell?: boolean };
}
