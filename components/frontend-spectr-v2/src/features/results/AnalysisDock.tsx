// The analysis page's pinned dock: staged status (static analysis → AI
// specialists → the background arrangement, while it is still mapping) plus
// the action. It lives outside the scrolling body so the next action is
// always visible. While the job runs the primary CTA is a greyed-out "Open
// full report" (no secondary "leave" action — the site header and the back
// button are the way out; the job keeps running server-side).
//
// The CTA turns primary once the report is READY TO OPEN (owner ruling
// 2026-12-02, helpers/report-ready.ts): static analysis complete AND the
// first specialist has reported, or 75 s have passed. It no longer waits for
// every specialist — the rows here keep showing what is still working, and
// the report itself says which findings are still to come. The arrangement
// never blocks it. Same moment the coach's closing line links to the report.

import type { ReactNode } from 'react';

import { fmtSeconds, type LiveStep, type RunStatus } from './helpers/liveRun';
import type { SpecialistStage } from './helpers/specialist-stage';
import s from './AnalysisCompleteModal.module.css';

const cx = (...c: Array<string | false | undefined>) => c.filter(Boolean).join(' ');

const ArrowRight = ({ n = 14 }: { n?: number }) => (
  <svg width={n} height={n} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
    <path d="M5 12h14" />
    <path d="m12 5 7 7-7 7" />
  </svg>
);

interface DockProps {
  status: RunStatus;
  steps: readonly LiveStep[];
  stage: SpecialistStage;
  sequential: boolean;
  /** "Open full report" is unlocked (isReportReady). */
  reportReady: boolean;
  /** Extra live-state content (e.g. the guest's demo-report link). */
  extra?: ReactNode;
  onViewReport: () => void;
}

export function AnalysisDock({ status, steps, stage, sequential, reportReady, extra, onViewReport }: DockProps) {
  const complete = status === 'complete';
  const runnable = steps.filter((p) => p.state !== 'skipped');
  const ran = steps.filter((p) => p.state !== 'skipped' && p.state !== 'waiting' && p.state !== 'running');
  const failedCount = steps.filter((p) => p.state === 'failed').length;
  const running = steps.find((p) => p.state === 'running');
  const totalSec = ran.reduce((sum, p) => sum + (p.seconds ?? 0), 0);
  // Every routed specialist settled (the row's ✓) — NOT what unlocks the CTA.
  const allDone = complete && stage.complete;
  const ctaReady = reportReady;
  const failedSpecialists = stage.rows.filter((r) => r.state === 'failed').length;
  // The arrangement, while it is still mapping in the background.
  const bgStep = complete ? steps.find((p) => p.state === 'background') : undefined;

  return (
    <div className={s.dock} data-testid="acm-status-dock">
      <div className={s.stages}>
        <div className={cx(s.stageRow, complete ? s.done : s.next)}>
          <span className={s.stageIc} aria-hidden>
            {complete ? '✓' : <span className={s.spin} />}
          </span>
          <span className={s.stageTitle}>{complete ? 'Static analysis complete' : 'Static analysis'}</span>
          <span className={s.stageMeta}>
            {complete ? (
              <>
                {ran.length} of {steps.length} steps ran
                {failedCount > 0 && <span className={s.failedNote}> · {failedCount} failed</span>}
                {totalSec > 0 && ` · ${fmtSeconds(totalSec)}`}
              </>
            ) : status === 'queued' ? (
              'waiting for a worker…'
            ) : (
              `step ${Math.min(ran.length + 1, runnable.length)} of ${runnable.length}${running ? ` · ${running.short.toLowerCase()}` : ''}`
            )}
          </span>
        </div>
        <div
          className={cx(s.stageRow, allDone ? s.done : s.next, !complete && s.later)}
          data-testid="acm-ai-block"
        >
          <span className={s.stageIc} aria-hidden>
            {allDone ? '✓' : complete ? <span className={s.spin} /> : <span className={s.queuedDot} />}
          </span>
          <span className={s.stageTitle}>
            {!stage.planReady
              ? 'AI specialists'
              : stage.total === 0
                ? 'AI specialists · none needed'
                : allDone
                  ? 'AI specialists complete'
                  : `AI specialists ${stage.settled}/${stage.total}`}
          </span>
          <span className={s.stageMeta} data-testid="acm-ai-meta">
            {!complete
              ? 'next, once the analysis is done'
              : !stage.planReady
                ? ctaReady
                  ? 'still picking who to consult — they’ll report in your full report'
                  : 'picking who to consult…'
                : allDone
                  ? failedSpecialists > 0
                    ? `${failedSpecialists} didn’t finish`
                    : ''
                  : ctaReady
                    ? 'still working — they’ll appear in your report as they finish'
                    : sequential
                      ? 'running one at a time'
                      : 'running in parallel'}
          </span>
        </div>
        {bgStep && (
          <div className={cx(s.stageRow, s.next)} data-testid="acm-bg-row">
            <span className={s.stageIc} aria-hidden>
              <span className={s.bgDot} />
            </span>
            <span className={s.stageTitle}>{bgStep.short}</span>
            <span className={s.stageMeta}>running in the background — won’t hold up your report</span>
          </div>
        )}
        {extra}
      </div>
      <div className={s.actions}>
        <button
          type="button"
          className={cx(s.btn, s.primary)}
          onClick={onViewReport}
          disabled={!ctaReady}
          data-ready={ctaReady}
          title={ctaReady ? undefined : 'Ready once the analysis is done and the first specialist reports'}
          data-testid="acm-cta"
        >
          Open full report <ArrowRight n={16} />
        </button>
      </div>
    </div>
  );
}
