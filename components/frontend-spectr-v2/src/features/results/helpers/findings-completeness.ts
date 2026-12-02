/* Are all the findings in yet? — the ONE derivation every "still analyzing"
 * surface on the report reads (page notice, Findings placeholder, tab badge,
 * "so far" counts), so they can never disagree with each other or with the
 * live analysis page (both sit on deriveSpecialistStage).
 *
 * Owner principle 2026-12-02: if the user is on the results page while
 * specialists are still running, the page must show that and make clear that
 * not all findings are in. A findings list that looks final while more are on
 * the way is a bug. */
import type { SpecialistStatus } from '../../../api/types';
import { SPECIALIST_CATALOG } from './specialists';
import type { SpecialistStage } from './specialist-stage';

export interface SpecialistRef {
  slug: string;
  label: string;
}

export type CompletenessState =
  /** Nothing is coming (no specialists routed, or degraded) — say nothing. */
  | 'none'
  /** Triage is still choosing which specialists to consult. */
  | 'planning'
  /** At least one specialist is queued or running. */
  | 'running'
  /** Every specialist reported. */
  | 'complete'
  /** Everything settled, but at least one specialist did not finish. */
  | 'partial';

export interface FindingsCompleteness {
  state: CompletenessState;
  /** More findings may still arrive (planning | running). */
  incomplete: boolean;
  /** Specialists that reported findings (or "no issues"). */
  ok: number;
  /** Specialists that settled either way (ok + failed). */
  done: number;
  total: number;
  /** Queued or running right now. */
  pending: SpecialistRef[];
  failed: SpecialistRef[];
  /** True when only user-started runs are in flight (the routed set settled). */
  manualOnly: boolean;
}

export interface CompletenessInput {
  stage: SpecialistStage;
  /** Running set from useSpecialistRuns (client dispatches + server in-flight). */
  running: ReadonlySet<string>;
  specialists: readonly SpecialistStatus[] | undefined;
  /** Triage has not produced a plan yet and has not given up. */
  triagePending: boolean;
}

function label(slug: string): string {
  return SPECIALIST_CATALOG.find((m) => m.slug === slug)?.label ?? slug;
}

export function deriveFindingsCompleteness(input: CompletenessInput): FindingsCompleteness {
  const { stage, running } = input;
  // A routed row that is neither settled nor running was never dispatched
  // (a refused run — e.g. a guest's cap). It is NOT "still working": counting
  // it would keep the page saying "still analyzing" forever.
  const rows = stage.rows.filter((r) => r.state !== 'queued');
  const routed = new Set(stage.rows.map((r) => r.slug));

  const pending: SpecialistRef[] = rows
    .filter((r) => r.state === 'running')
    .map((r) => ({ slug: r.slug, label: r.label }));
  // User-started runs outside the routed set ("run more specialists").
  const extra: SpecialistRef[] = [...running]
    .filter((slug) => !routed.has(slug))
    .sort()
    .map((slug) => ({ slug, label: label(slug) }));

  const failed: SpecialistRef[] = rows
    .filter((r) => r.state === 'failed')
    .map((r) => ({ slug: r.slug, label: r.label }));
  for (const sp of input.specialists ?? []) {
    if (sp.status === 'failed' && !routed.has(sp.slug) && !running.has(sp.slug)) {
      failed.push({ slug: sp.slug, label: label(sp.slug) });
    }
  }
  const extraFailed = failed.length - rows.filter((r) => r.state === 'failed').length;

  const total = rows.length + extra.length + extraFailed;
  const done = rows.filter((r) => r.state === 'done' || r.state === 'failed').length + extraFailed;
  const ok = done - failed.length;
  const allPending = [...pending, ...extra];
  const base = { ok, done, total, pending: allPending, failed };

  if (allPending.length > 0) {
    return { ...base, state: 'running', incomplete: true, manualOnly: pending.length === 0 };
  }
  if (input.triagePending) {
    return { ...base, state: 'planning', incomplete: true, manualOnly: false };
  }
  if (failed.length > 0) return { ...base, state: 'partial', incomplete: false, manualOnly: false };
  if (stage.planReady && total > 0) {
    return { ...base, state: 'complete', incomplete: false, manualOnly: false };
  }
  return { ...base, state: 'none', incomplete: false, manualOnly: false };
}

const plural = (n: number, one: string, many = `${one}s`) => (n === 1 ? one : many);

/** "Low End", "Low End and Dynamics", "Low End, Dynamics and Stereo". */
export function nameList(refs: readonly SpecialistRef[]): string {
  const names = refs.map((r) => r.label);
  if (names.length <= 1) return names[0] ?? '';
  return `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

/** The page-level notice's sentence ('' = show nothing). */
export function completenessMessage(c: FindingsCompleteness): string {
  switch (c.state) {
    case 'planning':
      return 'Still analyzing — choosing which specialists to consult. Findings will appear here as they finish.';
    case 'running':
      return c.manualOnly
        ? `${c.pending.length} ${plural(c.pending.length, 'specialist')} running — new findings will appear here as they finish.`
        : `Still analyzing — ${c.done} of ${c.total} specialists have reported. More findings will appear here as they finish.`;
    case 'complete':
      return c.total === 1
        ? 'The specialist has reported — all findings are in.'
        : `All ${c.total} specialists have reported — all findings are in.`;
    case 'partial':
      return `${c.ok} of ${c.total} specialists reported — ${c.failed.length} didn’t finish (${nameList(c.failed)}), so some findings may be missing.`;
    default:
      return '';
  }
}

/** The "still working" row at the end of the findings list ('' = none). */
export function pendingRowText(c: FindingsCompleteness): string {
  if (c.state === 'planning') return 'Choosing which specialists to consult — more findings may follow.';
  if (c.state !== 'running') return '';
  const n = c.pending.length;
  return `${n} more ${plural(n, 'specialist')} still working: ${nameList(c.pending)}`;
}

/** "8 findings so far" while incomplete, "8 findings" once everything is in. */
export function countLabel(n: number, noun: string, c: Pick<FindingsCompleteness, 'incomplete'>): string {
  return `${n} ${plural(n, noun)}${c.incomplete ? ' so far' : ''}`;
}

/** Tab badge while incomplete: "8+" (or "…" when nothing has landed yet). */
export function incompleteBadge(n: number, incomplete: boolean): string | number | null {
  if (!incomplete) return n > 0 ? n : null;
  return n > 0 ? `${n}+` : '…';
}
