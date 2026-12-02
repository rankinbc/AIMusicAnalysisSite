// Pure logic for the Arranger chat (PRP C5/C6/C9): mode mapping, starter
// chips, thread assembly, history (Undo) targets and proposal chips. Kept
// out of the components so it is unit-testable and Fast-Refresh friendly.
import { fmtTime } from './sectionKinds';
import type {
  ArrangeMessageDto,
  ArrangeMode,
  ArrangeSessionDto,
  Finding,
  ProposalDto,
  SongMap,
} from './types';

// ── Modes ─────────────────────────────────────────────────────────────────
export type ArrangerModeLabel = 'Concise' | 'Normal' | 'Teach';
export const MODE_LABELS: readonly ArrangerModeLabel[] = ['Concise', 'Normal', 'Teach'];
export const MODE_WIRE: Record<ArrangerModeLabel, ArrangeMode> = {
  Concise: 'concise',
  Normal: 'qa',
  Teach: 'teach',
};

// ── Starter chips (brief §4.4 — a chip sends right away) ──────────────────
export interface StarterChip {
  label: string;
  /** The request actually sent (and shown as the user's line). */
  request: string;
}

export const STARTER_CHIPS: readonly StarterChip[] = [
  { label: 'Club mix', request: 'Make a club mix: a DJ-friendly intro and outro, full-length drops.' },
  { label: 'Radio edit', request: 'Make a radio edit: get to the first drop sooner and keep it short.' },
  { label: 'DJ intro/outro', request: 'Give it a DJ intro and outro: 32 bars of drums at each end.' },
  { label: 'Tighten', request: 'Tighten it: cut whatever drags, keep the best parts.' },
  { label: 'Bigger last drop', request: 'Make the last drop the biggest moment, with a lean section before it.' },
  { label: 'Classic 90s structure', request: 'Give it a classic 90s trance structure.' },
];

export function tryAnotherText(ordinal: number): string {
  return `Try another arrangement, meaningfully different from proposal ${ordinal}.`;
}

// ── Session state ─────────────────────────────────────────────────────────
export function pendingAssistant(session: ArrangeSessionDto): ArrangeMessageDto | null {
  return session.messages.find((m) => m.role === 'assistant' && m.status === 'pending') ?? null;
}

/** The last assistant turn failed (AI unavailable / out of budget) → the
 *  quiet banner. A later successful turn clears it. */
export function arrangerUnavailable(session: ArrangeSessionDto): boolean {
  const last = [...session.messages].reverse().find((m) => m.role === 'assistant' && m.status !== 'cancelled');
  return last?.status === 'failed';
}

/** The failed assistant turn that can be retried: only the LATEST one (an
 *  older failure has been answered since). */
export function retryableMessageId(session: ArrangeSessionDto): string | null {
  const last = [...session.messages].reverse().find((m) => m.role === 'assistant' && m.status !== 'cancelled');
  return last?.status === 'failed' ? last.id : null;
}

/** What "Try again" re-sends for a failed assistant turn: the nearest user
 *  message before it, in that message's own mode. */
export function retryRequestFor(
  session: ArrangeSessionDto, failedId: string,
): { content: string; mode: ArrangeMode } | null {
  if (retryableMessageId(session) !== failedId) return null;
  const at = session.messages.findIndex((m) => m.id === failedId);
  for (let i = at - 1; i >= 0; i--) {
    const m = session.messages[i]!;
    if (m.role === 'user' && m.content.trim()) return { content: m.content, mode: m.mode };
  }
  return null;
}

export function byOrdinal(proposals: readonly ProposalDto[]): ProposalDto[] {
  return [...proposals].sort((a, b) => a.ordinal - b.ordinal);
}

/** The card shown in full: the stage's selection, else the newest proposal. */
export function activeProposalId(proposals: readonly ProposalDto[], selectedId: string | null): string | null {
  if (selectedId && proposals.some((p) => p.id === selectedId)) return selectedId;
  const sorted = byOrdinal(proposals);
  return sorted[sorted.length - 1]?.id ?? null;
}

/** Undo on a card selects its parent, else the previous ordinal, else the
 *  Original (`null`). */
export function undoTarget(proposals: readonly ProposalDto[], p: ProposalDto): string | null {
  if (p.parentId && proposals.some((x) => x.id === p.parentId)) return p.parentId;
  const prev = byOrdinal(proposals).filter((x) => x.ordinal < p.ordinal);
  return prev[prev.length - 1]?.id ?? null;
}

// ── Thread ────────────────────────────────────────────────────────────────
export type ThreadItem =
  | { kind: 'message'; message: ArrangeMessageDto; proposal: ProposalDto | null }
  | { kind: 'proposal'; proposal: ProposalDto };

/** Messages in time order, each carrying the proposal it produced; proposals
 *  no message produced (manual edits) slot in at their createdAt, so every
 *  card stays where it was made (brief §4.7). */
export function buildThread(session: ArrangeSessionDto): ThreadItem[] {
  const byId = new Map(session.proposals.map((p) => [p.id, p]));
  const claimed = new Set<string>();
  const items: { at: number; seq: number; item: ThreadItem }[] = [];
  let seq = 0;
  for (const m of session.messages) {
    const proposal = m.proposalId ? byId.get(m.proposalId) ?? null : null;
    if (proposal) claimed.add(proposal.id);
    items.push({ at: Date.parse(m.createdAt) || 0, seq: seq++, item: { kind: 'message', message: m, proposal } });
  }
  for (const p of byOrdinal(session.proposals)) {
    if (claimed.has(p.id)) continue;
    items.push({ at: Date.parse(p.createdAt) || 0, seq: seq++, item: { kind: 'proposal', proposal: p } });
  }
  items.sort((a, b) => a.at - b.at || a.seq - b.seq);
  return items.map((x) => x.item);
}

/** The reply the user picked for a question (the user turn answering it). */
export function answerFor(messages: readonly ArrangeMessageDto[], questionMessageId: string): string | null {
  return messages.find((m) => m.role === 'user' && m.answerTo === questionMessageId)?.content ?? null;
}

/** Only the newest assistant question is answerable. */
export function openQuestionId(messages: readonly ArrangeMessageDto[]): string | null {
  const last = [...messages].reverse().find((m) => m.role === 'assistant' && m.status === 'complete');
  if (!last?.question || last.question.answers.length === 0) return null;
  return answerFor(messages, last.id) == null ? last.id : null;
}

// ── Proposal chips ────────────────────────────────────────────────────────
/** "7:53 → 7:25" from the measured stats (never from the model's words). */
export function lengthChip(p: ProposalDto, map: SongMap | null): string | null {
  const oldS = p.stats?.old_seconds ?? map?.song.seconds ?? null;
  const newS = p.stats?.new_seconds ?? p.render?.seconds ?? p.cutList?.seconds ?? null;
  if (oldS == null || newS == null) return null;
  return `${fmtTime(oldS)} → ${fmtTime(newS)}`;
}

export function proposalSeconds(p: ProposalDto, map: SongMap | null): number | null {
  return p.stats?.new_seconds ?? p.render?.seconds ?? p.cutList?.seconds ?? map?.song.seconds ?? null;
}

/** Hard findings survive only on manual edits (the Arranger's are rejected
 *  before they reach here). Shown as calm notes, never as errors. */
export function hardFindings(p: ProposalDto): Finding[] {
  return (p.findings ?? []).filter((f) => f.kind === 'hard');
}

export function softFindings(p: ProposalDto): Finding[] {
  return (p.findings ?? []).filter((f) => f.kind === 'soft');
}
