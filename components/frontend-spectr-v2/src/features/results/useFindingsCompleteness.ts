import { useMemo } from 'react';

import { isTriagePending } from '../../api/verdict-polling';
import type { VerdictsListResponse } from '../../api/types';
import {
  deriveFindingsCompleteness,
  type FindingsCompleteness,
} from './helpers/findings-completeness';
import { deriveSpecialistStage } from './helpers/specialist-stage';

interface Options {
  data: VerdictsListResponse | undefined;
  running: ReadonlySet<string>;
  hasStems: boolean;
  /** Triage gave up (10-minute budget) — nothing more is coming from it. */
  triageTimedOut: boolean;
}

/** The report's "are all the findings in yet?" answer, derived from the same
 *  specialist stage the live analysis page shows. */
export function useFindingsCompleteness({
  data,
  running,
  hasStems,
  triageTimedOut,
}: Options): FindingsCompleteness & { failedSlugs: ReadonlySet<string> } {
  return useMemo(() => {
    const stage = deriveSpecialistStage({
      routingPlan: data?.routingPlan,
      specialists: data?.specialists,
      verdicts: data?.verdicts,
      running,
      hasStems,
    });
    const c = deriveFindingsCompleteness({
      stage,
      running,
      specialists: data?.specialists,
      triagePending: isTriagePending(data) && !triageTimedOut,
    });
    return { ...c, failedSlugs: new Set(c.failed.map((f) => f.slug)) };
  }, [data, running, hasStems, triageTimedOut]);
}
