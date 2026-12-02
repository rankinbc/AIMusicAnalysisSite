/* When "Open full report" unlocks on the live analysis page.
 *
 * Owner ruling 2026-12-02 (supersedes "wait for every routed specialist"):
 * the report opens once static analysis is complete AND the first specialist
 * has reported — or after EARLY_OPEN_MS, whichever comes first — instead of
 * holding the user until the slowest specialist finishes. The rest keep
 * running; the report itself says so (FindingsStatusNotice), which is what
 * makes opening early honest. Never before static analysis is complete. */
import type { SpecialistStage } from './specialist-stage';

/** Static analysis done this long ago → the report opens even if Triage or
 *  the first specialist is still working. */
export const EARLY_OPEN_MS = 75_000;

export interface ReportReadyInput {
  /** Static analysis (the job) is complete. */
  complete: boolean;
  stage: Pick<SpecialistStage, 'planReady' | 'settled' | 'total' | 'complete'>;
  /** Milliseconds since this page first saw the job complete. */
  sinceCompleteMs: number;
}

export function isReportReady({ complete, stage, sinceCompleteMs }: ReportReadyInput): boolean {
  if (!complete) return false;
  if (stage.planReady && stage.complete) return true; // all settled, or none needed
  if (stage.settled >= 1) return true;
  return sinceCompleteMs >= EARLY_OPEN_MS;
}
