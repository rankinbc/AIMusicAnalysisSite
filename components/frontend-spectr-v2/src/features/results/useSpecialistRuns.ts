import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { toast } from 'sonner';

import { useRetrySpecialist, useRunSpecialist, useVerdicts } from '../../api/hooks';
import { isGuestRestrictedError } from '../../api/mutation-error-toast';
import { useBuyCredits } from '../billing/BuyCreditsProvider';
import { isOutOfCredits } from '../billing/credits';
import type { SpecialistStatus, VerdictsListResponse } from '../../api/types';
import { SPECIALIST_CATALOG } from './helpers/specialists';
import { hasSpecialistVerdict } from './helpers/specialist-stage';
import {
  RUN_EXPIRY_MS,
  activeRunningSlugs,
  maskRetrying,
  settledSlugs,
  type DispatchedRuns,
} from './helpers/specialist-runs';

interface Options {
  jobId: string;
  analysisId: string;
  /** Whether the analysis has stems — stem-only specialists are never auto-run without them. */
  hasStems: boolean;
}

export interface SpecialistRuns {
  /** The verdicts response. `specialists` is the EFFECTIVE status list: a
   *  specialist being retried reads `idle` (running), not its old `failed`. */
  data: VerdictsListResponse | undefined;
  /** Running right now: dispatched from this page (not yet cached/failed, not
   *  expired) OR reported in flight by the server (a run this page did not
   *  start — after a reload, the report must still say it is running). */
  running: ReadonlySet<string>;
  /** Specialists with a cached or failed status. */
  ranSlugs: ReadonlySet<string>;
  /** User-initiated run (toasts on dispatch failure). */
  runSpecialist: (slug: string) => Promise<void>;
  /** Re-run a specialist whose last run failed. */
  retrySpecialist: (slug: string) => Promise<void>;
}

/** Single owner of the results page's specialist run state: the verdicts
 *  query (polling while anything runs), the Triage auto-run, user-clicked
 *  runs and retries. Lifted out of CoachTab so the header's "N specialists
 *  running…" indicator, the "still analyzing" notice and the Specialist Team
 *  roster read the SAME running set. */
export function useSpecialistRuns({ jobId, analysisId, hasStems }: Options): SpecialistRuns {
  const [dispatched, setDispatched] = useState<DispatchedRuns>(() => new Map());
  // Slugs whose retry was requested and whose stale `failed` status the
  // server has not replaced yet.
  const [retrying, setRetrying] = useState<ReadonlySet<string>>(() => new Set());
  // Runs the server reported in flight on the last poll.
  const [serverRunning, setServerRunning] = useState<ReadonlySet<string>>(() => new Set());
  // Expiry clock — bumped by the timer below (never read Date.now() in render).
  const [clock, setClock] = useState(() => Date.now());

  // Poll while anything is running — dispatched here (settled entries are
  // pruned below) or in flight per the server. optimisticRefetchMs bounds a
  // run that never reports back.
  const pollSet = useMemo<ReadonlySet<string>>(
    () => new Set([...dispatched.keys(), ...serverRunning]),
    [dispatched, serverRunning],
  );
  const { data: raw } = useVerdicts(jobId, { optimisticRunning: pollSet, enabled: true });
  const run = useRunSpecialist(jobId);
  const retry = useRetrySpecialist(jobId);
  const buyCredits = useBuyCredits();

  const inFlightKey = (raw?.inFlight ?? []).slice().sort().join(',');
  useEffect(() => {
    setServerRunning((prev) => {
      const prevKey = [...prev].sort().join(',');
      return prevKey === inFlightKey ? prev : new Set(inFlightKey ? inFlightKey.split(',') : []);
    });
  }, [inFlightKey]);

  const specialists = useMemo<SpecialistStatus[] | undefined>(
    () => maskRetrying(raw?.specialists, retrying),
    [raw, retrying],
  );
  const data = useMemo<VerdictsListResponse | undefined>(
    () => (raw && specialists && specialists !== raw.specialists ? { ...raw, specialists } : raw),
    [raw, specialists],
  );

  const running = useMemo(() => {
    const out = activeRunningSlugs(dispatched, specialists, clock);
    const settled = settledSlugs(specialists);
    for (const slug of serverRunning) if (!settled.has(slug)) out.add(slug);
    return out;
  }, [dispatched, specialists, clock, serverRunning]);
  const ranSlugs = useMemo(() => settledSlugs(specialists), [specialists]);

  // The server has replaced a retried specialist's `failed` status → stop
  // masking it (a second failure must show as failed again).
  useEffect(() => {
    if (retrying.size === 0 || !raw) return;
    const stillFailed = new Set(
      raw.specialists.filter((sp) => sp.status === 'failed').map((sp) => sp.slug),
    );
    setRetrying((prev) => {
      const next = new Set([...prev].filter((slug) => stillFailed.has(slug)));
      return next.size === prev.size ? prev : next;
    });
  }, [raw, retrying.size]);

  // Drop settled entries so a later re-run of the same slug starts fresh.
  useEffect(() => {
    const settled = settledSlugs(specialists);
    setDispatched((prev) => {
      let changed = false;
      const next = new Map<string, number>();
      for (const [slug, at] of prev) {
        if (settled.has(slug)) changed = true;
        else next.set(slug, at);
      }
      return changed ? next : prev;
    });
  }, [specialists]);

  // Expire runs that never reported back, so the indicator can't spin forever.
  useEffect(() => {
    if (dispatched.size === 0) return undefined;
    const earliest = Math.min(...dispatched.values());
    const wait = Math.max(0, earliest + RUN_EXPIRY_MS - Date.now()) + 50;
    const t = setTimeout(() => {
      const now = Date.now();
      setClock(now);
      setDispatched((prev) => {
        const next = new Map<string, number>();
        for (const [slug, at] of prev) if (now - at < RUN_EXPIRY_MS) next.set(slug, at);
        return next.size === prev.size ? prev : next;
      });
    }, wait);
    return () => clearTimeout(t);
  }, [dispatched]);

  const markDispatched = useCallback((slug: string) => {
    setDispatched((prev) => new Map(prev).set(slug, Date.now()));
  }, []);
  const unmark = useCallback((slug: string) => {
    setDispatched((prev) => {
      if (!prev.has(slug)) return prev;
      const next = new Map(prev);
      next.delete(slug);
      return next;
    });
  }, []);

  const dispatch = useCallback(
    async (slug: string, isRetry: boolean): Promise<void> => {
      if (isRetry) setRetrying((prev) => new Set(prev).add(slug));
      markDispatched(slug);
      try {
        await (isRetry ? retry : run).mutateAsync(slug);
      } catch (err) {
        unmark(slug);
        if (isRetry) {
          setRetrying((prev) => {
            const next = new Set(prev);
            next.delete(slug);
            return next;
          });
        }
        // A guest's run cap (403 guest_restricted, reason specialist_limit)
        // already opened the guest upgrade dialog via the mutation cache —
        // don't stack a raw error toast on top of it.
        if (isGuestRestrictedError(err)) return;
        if (isOutOfCredits(err)) {
          buyCredits.open({
            title: 'Not enough credits',
            onBought: () => void dispatch(slug, isRetry),
          });
          return;
        }
        toast.error(
          err instanceof Error
            ? err.message
            : isRetry
              ? 'Could not retry the specialist'
              : 'Could not start specialist',
        );
      }
    },
    [run, retry, markDispatched, unmark, buyCredits],
  );
  const runSpecialist = useCallback((slug: string) => dispatch(slug, false), [dispatch]);
  const retrySpecialist = useCallback((slug: string) => dispatch(slug, true), [dispatch]);

  // Auto-run the Triage-suggested specialists on the initial view so the
  // rack-backed suggested fixes actually appear. Fires once per analysis, only
  // when no AI verdict has landed yet, and skips stem-only specialists.
  // (Runs already in flight on a reload are not re-dispatched — the server
  // reports them via `inFlight` and they show as running.)
  const autoRanRef = useRef<string | null>(null);
  useEffect(() => {
    const plan = raw?.routingPlan;
    if (!plan || autoRanRef.current === analysisId) return;
    autoRanRef.current = analysisId;
    // Already have AI fixes. Specialist verdicts carry `specialist = <slug>`
    // (their `source` is the 'rule_engine' column default — never key on it).
    if (hasSpecialistVerdict(raw.verdicts)) return;
    const already = settledSlugs(raw.specialists);
    const inFlight = new Set(raw.inFlight ?? []);
    for (const entry of plan.specialistsToRun) {
      const meta = SPECIALIST_CATALOG.find((s) => s.slug === entry.name);
      if (already.has(entry.name) || inFlight.has(entry.name)) continue;
      if (meta?.needsStems && !hasStems) continue;
      markDispatched(entry.name);
      void run.mutateAsync(entry.name).catch(() => unmark(entry.name));
    }
  }, [raw, analysisId, hasStems, run, markDispatched, unmark]);

  return { data, running, ranSlugs, runSpecialist, retrySpecialist };
}
