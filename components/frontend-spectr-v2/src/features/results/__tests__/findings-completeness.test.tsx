// @vitest-environment jsdom
// Owner principle (2026-12-02): a report opened while specialists are still
// running must SAY that not all findings are in. These cover the one
// derivation every surface reads, the early-open rule, the page notice, the
// Findings list's "still working" row / honest empty state, and the tab badge.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { RoutingPlanDto, SpecialistStatus, VerdictDto } from '../../../api/types';
import { FindingsStatusNotice, COMPLETE_NOTICE_MS } from '../FindingsStatusNotice';
import { FixBoard } from '../FixBoard';
import {
  completenessMessage,
  countLabel,
  deriveFindingsCompleteness,
  incompleteBadge,
  pendingRowText,
  type FindingsCompleteness,
} from '../helpers/findings-completeness';
import { EARLY_OPEN_MS, isReportReady } from '../helpers/report-ready';
import { deriveSpecialistStage, hasSpecialistVerdict } from '../helpers/specialist-stage';
import { buildResultsTabs } from '../results-tabs-model';

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  sessionStorage.clear();
});

const plan: RoutingPlanDto = {
  specialistsToRun: [
    { name: 'low_end', priority: 1, focus: '' },
    { name: 'dynamics', priority: 2, focus: '' },
    { name: 'loudness', priority: 3, focus: '' },
  ],
  skip: [],
  rationale: '',
  estimatedTotalTokens: 0,
};
const st = (slug: string, status: SpecialistStatus['status']): SpecialistStatus => ({ slug, status });
const verdict = (specialist: string, headline = 'x'): VerdictDto =>
  ({ id: `${specialist}:${headline}`, specialist, headline, severity: 'moderate', source: 'rule_engine' }) as unknown as VerdictDto;

function derive(opts: {
  specialists?: SpecialistStatus[];
  running?: string[];
  verdicts?: VerdictDto[];
  routingPlan?: RoutingPlanDto | undefined;
  triagePending?: boolean;
}): FindingsCompleteness {
  const running = new Set(opts.running ?? []);
  const routingPlan = 'routingPlan' in opts ? opts.routingPlan : plan;
  const stage = deriveSpecialistStage({
    routingPlan,
    specialists: opts.specialists,
    verdicts: opts.verdicts,
    running,
    hasStems: false,
  });
  return deriveFindingsCompleteness({
    stage,
    running,
    specialists: opts.specialists,
    triagePending: opts.triagePending ?? false,
  });
}

describe('isReportReady', () => {
  const stage = (settled: number, total: number, planReady = true) => ({
    planReady,
    settled,
    total,
    complete: planReady && settled === total,
  });
  it('never before static analysis is complete', () => {
    expect(isReportReady({ complete: false, stage: stage(3, 3), sinceCompleteMs: 10 * 60_000 })).toBe(false);
  });
  it('unlocks when the first specialist reports', () => {
    expect(isReportReady({ complete: true, stage: stage(0, 3), sinceCompleteMs: 1000 })).toBe(false);
    expect(isReportReady({ complete: true, stage: stage(1, 3), sinceCompleteMs: 1000 })).toBe(true);
  });
  it('unlocks immediately when nothing needs to run, or everything settled', () => {
    expect(isReportReady({ complete: true, stage: stage(0, 0), sinceCompleteMs: 0 })).toBe(true);
    expect(isReportReady({ complete: true, stage: stage(3, 3), sinceCompleteMs: 0 })).toBe(true);
  });
  it('unlocks after EARLY_OPEN_MS even with no plan and nobody back', () => {
    const noPlan = stage(0, 0, false);
    expect(isReportReady({ complete: true, stage: noPlan, sinceCompleteMs: EARLY_OPEN_MS - 1 })).toBe(false);
    expect(isReportReady({ complete: true, stage: noPlan, sinceCompleteMs: EARLY_OPEN_MS })).toBe(true);
    expect(isReportReady({ complete: true, stage: stage(0, 3), sinceCompleteMs: EARLY_OPEN_MS })).toBe(true);
  });
});

describe('deriveFindingsCompleteness', () => {
  it('running: counts who reported and names who is still working', () => {
    const c = derive({
      specialists: [st('low_end', 'cached'), st('dynamics', 'idle'), st('loudness', 'idle')],
      running: ['dynamics', 'loudness'],
      verdicts: [verdict('low_end')],
    });
    expect(c).toMatchObject({ state: 'running', incomplete: true, done: 1, total: 3, manualOnly: false });
    expect(c.pending.map((p) => p.label)).toEqual(['Dynamics', 'Loudness']);
    expect(completenessMessage(c)).toBe(
      'Still analyzing — 1 of 3 specialists have reported. More findings will appear here as they finish.',
    );
    expect(pendingRowText(c)).toBe('2 more specialists still working: Dynamics and Loudness');
    expect(countLabel(8, 'finding', c)).toBe('8 findings so far');
  });

  it('planning: Triage is still choosing', () => {
    const c = derive({ routingPlan: undefined, triagePending: true });
    expect(c).toMatchObject({ state: 'planning', incomplete: true });
    expect(completenessMessage(c)).toContain('choosing which specialists to consult');
    expect(pendingRowText(c)).not.toBe('');
  });

  it('complete: everything reported', () => {
    const c = derive({
      specialists: [st('low_end', 'cached'), st('dynamics', 'cached'), st('loudness', 'cached')],
      verdicts: [verdict('low_end')],
    });
    expect(c).toMatchObject({ state: 'complete', incomplete: false, done: 3, total: 3 });
    expect(completenessMessage(c)).toBe('All 3 specialists have reported — all findings are in.');
    expect(pendingRowText(c)).toBe('');
    expect(countLabel(1, 'finding', c)).toBe('1 finding');
  });

  it('partial: a failed specialist is named, never silently dropped', () => {
    const c = derive({
      specialists: [st('low_end', 'cached'), st('dynamics', 'failed'), st('loudness', 'cached')],
      verdicts: [verdict('low_end'), verdict('dynamics', 'Specialist failed')],
    });
    expect(c).toMatchObject({ state: 'partial', incomplete: false, ok: 2, total: 3 });
    expect(c.failed).toEqual([{ slug: 'dynamics', label: 'Dynamics' }]);
    expect(completenessMessage(c)).toBe(
      '2 of 3 specialists reported — 1 didn’t finish (Dynamics), so some findings may be missing.',
    );
  });

  it('none: no specialists routed / no plan and nothing pending → say nothing', () => {
    expect(derive({ routingPlan: { ...plan, specialistsToRun: [] } }).state).toBe('none');
    expect(derive({ routingPlan: undefined }).state).toBe('none'); // degraded / timed out
    expect(completenessMessage(derive({ routingPlan: undefined }))).toBe('');
  });

  it('a routed specialist nobody dispatched is not "still working" (no eternal notice)', () => {
    // e.g. a guest whose runs were refused: rows sit queued, nothing is running.
    const c = derive({ specialists: [st('low_end', 'idle'), st('dynamics', 'idle'), st('loudness', 'idle')] });
    expect(c.incomplete).toBe(false);
    expect(c.state).toBe('none');
  });

  it('a manual run on a finished report reads "N specialists running"', () => {
    const c = derive({
      specialists: [st('low_end', 'cached'), st('dynamics', 'cached'), st('loudness', 'cached'), st('clarity', 'idle')],
      running: ['clarity'],
      verdicts: [verdict('low_end')],
    });
    expect(c).toMatchObject({ state: 'running', manualOnly: true });
    expect(completenessMessage(c)).toBe('1 specialist running — new findings will appear here as they finish.');
  });

  it('a failure marker is not an AI verdict (the other specialists still get to run)', () => {
    expect(hasSpecialistVerdict([verdict('dynamics', 'Specialist failed')])).toBe(false);
    expect(hasSpecialistVerdict([verdict('dynamics', 'Pumping on the master')])).toBe(true);
  });

  it('tab badge: "8+" / "…" while incomplete, plain count after', () => {
    expect(incompleteBadge(8, true)).toBe('8+');
    expect(incompleteBadge(0, true)).toBe('…');
    expect(incompleteBadge(8, false)).toBe(8);
    expect(incompleteBadge(0, false)).toBeNull();
    const base = {
      findingCount: 8, hasProject: false, projectTrackCount: 0, hasReference: false,
      hasStems: false, noteCount: 0, actionableCount: 0, planLogCount: 0,
    };
    const tab = (incomplete: boolean) =>
      buildResultsTabs({ ...base, findingsIncomplete: incomplete }, false).find((t) => t.id === 'coach')!;
    expect(tab(true).badge).toBe('8+');
    expect(tab(true).tooltip).toMatch(/still analyzing/i);
    expect(tab(false).badge).toBe(8);
    expect(tab(false).tooltip).toBeUndefined();
  });
});

describe('FindingsStatusNotice', () => {
  const running = () =>
    derive({
      specialists: [st('low_end', 'cached'), st('dynamics', 'idle'), st('loudness', 'idle')],
      running: ['dynamics', 'loudness'],
      verdicts: [verdict('low_end')],
    });
  const complete = () =>
    derive({
      specialists: [st('low_end', 'cached'), st('dynamics', 'cached'), st('loudness', 'cached')],
      verdicts: [verdict('low_end')],
    });
  const partial = () =>
    derive({
      specialists: [st('low_end', 'cached'), st('dynamics', 'failed'), st('loudness', 'cached')],
      verdicts: [verdict('low_end')],
    });

  beforeEach(() => vi.useFakeTimers());

  it('while specialists run: a polite status with the count and who is still working', () => {
    render(<FindingsStatusNotice jobId="j" completeness={running()} onRetry={vi.fn()} />);
    const n = screen.getByTestId('findings-status-notice');
    expect(n.getAttribute('role')).toBe('status');
    expect(n.getAttribute('aria-live')).toBe('polite');
    expect(n.textContent).toContain('Still analyzing — 1 of 3 specialists have reported');
    expect(screen.getByTestId('findings-status-pending').textContent).toBe('Still working: Dynamics, Loudness');
    // Not dismissible while more is coming.
    expect(screen.queryByLabelText('Dismiss')).toBeNull();
  });

  it('confirms "all findings are in" when the last one reports, then leaves', () => {
    const { rerender } = render(<FindingsStatusNotice jobId="j" completeness={running()} onRetry={vi.fn()} />);
    rerender(<FindingsStatusNotice jobId="j" completeness={complete()} onRetry={vi.fn()} />);
    expect(screen.getByTestId('findings-status-notice').textContent).toContain(
      'All 3 specialists have reported — all findings are in.',
    );
    act(() => {
      vi.advanceTimersByTime(COMPLETE_NOTICE_MS + 100);
    });
    expect(screen.queryByTestId('findings-status-notice')).toBeNull();
  });

  it('renders nothing on a finished report nobody watched finish, or with no specialists', () => {
    const { rerender } = render(<FindingsStatusNotice jobId="j" completeness={complete()} onRetry={vi.fn()} />);
    expect(screen.queryByTestId('findings-status-notice')).toBeNull();
    rerender(
      <FindingsStatusNotice jobId="j" completeness={derive({ routingPlan: undefined })} onRetry={vi.fn()} />,
    );
    expect(screen.queryByTestId('findings-status-notice')).toBeNull();
  });

  it('a failed specialist: persistent line with Retry, dismissible, remembered per failure set', () => {
    const onRetry = vi.fn();
    const { unmount } = render(<FindingsStatusNotice jobId="j" completeness={partial()} onRetry={onRetry} />);
    expect(screen.getByTestId('findings-status-notice').textContent).toContain('1 didn’t finish (Dynamics)');
    act(() => {
      vi.advanceTimersByTime(60_000);
    });
    expect(screen.getByTestId('findings-status-notice')).toBeTruthy(); // stays
    fireEvent.click(screen.getByText('Retry Dynamics'));
    expect(onRetry).toHaveBeenCalledWith('dynamics');
    fireEvent.click(screen.getByLabelText('Dismiss'));
    expect(screen.queryByTestId('findings-status-notice')).toBeNull();
    unmount();
    render(<FindingsStatusNotice jobId="j" completeness={partial()} onRetry={onRetry} />);
    expect(screen.queryByTestId('findings-status-notice')).toBeNull();
  });
});

describe('FixBoard while findings are incomplete', () => {
  const board = (verdicts: VerdictDto[], pendingText?: string) =>
    render(
      <FixBoard
        mode="findings"
        verdicts={verdicts}
        moves={[]}
        committedIds={new Set<string>()}
        onToggleCommit={vi.fn()}
        checkedNoteIds={new Set<string>()}
        onToggleNote={vi.fn()}
        focusId={null}
        onConsumeFocus={vi.fn()}
        onShowFix={vi.fn()}
        onShowFinding={vi.fn()}
        pendingText={pendingText}
      />,
    );
  const PENDING = '2 more specialists still working: Dynamics and Loudness';

  it('never claims "No issues found" while specialists are still running', () => {
    board([], PENDING);
    expect(screen.queryByText('No issues found')).toBeNull();
    expect(screen.getByTestId('fb-empty-pending').textContent).toContain('No findings yet — still analyzing');
    expect(screen.getByTestId('fb-empty-pending').textContent).toContain('Dynamics and Loudness');
  });

  it('ends the list with a "still working" row and marks the count "so far"', () => {
    const v = { ...verdict('low_end', 'Sub too hot'), id: 'v1', kind: 'fault', userState: {} } as unknown as VerdictDto;
    board([v], PENDING);
    expect(screen.getByTestId('fb-pending-row').textContent).toContain(PENDING);
    expect(screen.getByTestId('fb-sofar').textContent).toBe('1 so far');
  });

  it('no pending text → exactly the old board (final empty state, no row)', () => {
    board([]);
    expect(screen.getByText('No issues found')).toBeTruthy();
    expect(screen.queryByTestId('fb-pending-row')).toBeNull();
  });
});
