// Data + state plumbing for ArrangePage: the flag gate (with a real loading
// state), prepare-on-open (with the 409 "needs analysis" outcome surfaced),
// the narrow-screen query, the history cursor, and the pure §9 state
// derivation.
import { useQuery, useQueryClient, type UseQueryResult } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState } from 'react';

import { ApiError, fetcher } from '../../api/fetcher';
import { parseErrorBody } from '../../api/error-utils';
import { useAuth } from '../../auth/AuthContext';
import { arrangeKeys, useArrangeEnabled } from './api';
import type { ArrangeMapDto, ProposalDto } from './types';

/** The arrange_enabled flag with a loading state (useArrangeEnabled alone is
 *  `false` while it loads, which would flash the "not switched on" note).
 *  Same key + fetcher as api.ts, so it shares the one cached request. */
export function useArrangeGate(): { enabled: boolean; loading: boolean } {
  const { user, isLoading } = useAuth();
  const enabled = useArrangeEnabled();
  const eligible = Boolean(user) && !user?.isGuest;
  const q = useQuery<{ enabled: boolean }>({
    queryKey: arrangeKeys.enabled,
    queryFn: () => fetcher<{ enabled: boolean }>({ url: '/arrange/enabled', method: 'GET' }),
    enabled: eligible,
    staleTime: 60_000,
    retry: false,
  });
  if (isLoading) return { enabled: false, loading: true };
  if (!eligible) return { enabled: false, loading: false };
  return { enabled, loading: q.isPending };
}

export type PrepareError = 'needs_analysis' | 'failed' | null;

export function errorCode(e: unknown): string | undefined {
  return e instanceof ApiError ? parseErrorBody(e.body).code : undefined;
}

/** One-shot POST /prepare when the version has no prep row yet (map 404 →
 *  null), plus an explicit retry for a failed prep. Unlike api.ts's
 *  autoPrepare (which swallows errors for the Structure card), the page must
 *  tell "needs its analysis first" (409) apart from a real failure. */
export function usePrepareOnOpen(
  versionId: string,
  mapQ: UseQueryResult<ArrangeMapDto | null>,
  allowed: boolean,
) {
  const qc = useQueryClient();
  const [error, setError] = useState<PrepareError>(null);
  const [inFlight, setInFlight] = useState(false);
  const fired = useRef<string | null>(null);

  const run = () => {
    setError(null);
    setInFlight(true);
    fetcher<ArrangeMapDto | undefined>({ url: `/versions/${versionId}/arrange/prepare`, method: 'POST' })
      .then((dto) => {
        if (dto) qc.setQueryData(arrangeKeys.map(versionId), dto);
        else void qc.invalidateQueries({ queryKey: arrangeKeys.map(versionId) });
        void qc.invalidateQueries({ queryKey: arrangeKeys.session(versionId) });
      })
      .catch((e: unknown) => {
        const needs = e instanceof ApiError && e.status === 409 && errorCode(e) !== 'arrange_busy';
        setError(needs ? 'needs_analysis' : 'failed');
      })
      .finally(() => setInFlight(false));
  };

  const missing = mapQ.isSuccess && mapQ.data === null;
  useEffect(() => {
    if (!allowed || !missing || fired.current === versionId) return;
    fired.current = versionId;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one shot per version
  }, [allowed, missing, versionId]);

  return { error, inFlight, retry: run };
}

const NARROW_QUERY = '(max-width: 1099.98px)';

/** Below 1100 px the page shows the read-only note (brief §9 "Narrow"). */
export function useIsNarrow(): boolean {
  const get = () => typeof window !== 'undefined' && typeof window.matchMedia === 'function'
    && window.matchMedia(NARROW_QUERY).matches;
  const [narrow, setNarrow] = useState(get);
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return undefined;
    const mq = window.matchMedia(NARROW_QUERY);
    const on = () => setNarrow(mq.matches);
    on();
    mq.addEventListener?.('change', on);
    return () => mq.removeEventListener?.('change', on);
  }, []);
  return narrow;
}

/** History cursor (PRP Task C9): Undo / Redo walk proposals by ordinal. The
 *  default is the kept proposal, else the latest ready one, else the latest;
 *  a NEW proposal (chat or manual edit) is selected as soon as it appears. */
/** Cursor sentinel for the "Original only, no proposal" history step. */
export const ORIGINAL_STEP = '__original__';

export function useProposalCursor(
  proposals: ProposalDto[] | undefined,
  keptId: string | null,
  initialId: string | null | undefined,
) {
  const sorted = useMemo(() => [...(proposals ?? [])].sort((a, b) => a.ordinal - b.ordinal), [proposals]);
  const [explicit, setExplicit] = useState<string | null>(initialId ?? null);
  const seenMax = useRef<number | null>(null);
  const loaded = proposals !== undefined;
  const newest = sorted.length ? sorted[sorted.length - 1]! : null;

  useEffect(() => {
    if (!loaded) return;
    const max = newest?.ordinal ?? 0;
    if (seenMax.current === null) { seenMax.current = max; return; }
    if (newest && max > seenMax.current) {
      seenMax.current = max;
      setExplicit(newest.id);
    }
  }, [loaded, newest]);

  const latestReady = [...sorted].reverse().find((p) => p.status === 'ready') ?? null;
  const fallbackId = keptId ?? latestReady?.id ?? newest?.id ?? null;
  // ORIGINAL is an explicit history step ("before any proposal"): Undo from
  // proposal 1 lands there and shows the Original row alone, instead of
  // falling back to the kept/latest proposal (brief §4.7: every step can be
  // returned to).
  const atOriginal = explicit === ORIGINAL_STEP;
  const current = atOriginal ? null
    : sorted.find((p) => p.id === explicit) ?? sorted.find((p) => p.id === fallbackId) ?? null;
  const idx = current ? sorted.indexOf(current) : -1;
  return {
    sorted,
    current,
    select: (id: string | null) => setExplicit(id ?? ORIGINAL_STEP),
    canUndo: idx >= 0,
    canRedo: sorted.length > 0 && (atOriginal || (idx >= 0 && idx < sorted.length - 1)),
    undo: () => {
      if (idx > 0) setExplicit(sorted[idx - 1]!.id);
      else if (idx === 0) setExplicit(ORIGINAL_STEP);
    },
    redo: () => {
      if (atOriginal && sorted.length) setExplicit(sorted[0]!.id);
      else if (idx >= 0 && idx < sorted.length - 1) setExplicit(sorted[idx + 1]!.id);
    },
  };
}

// ── §9 state derivation (pure) ────────────────────────────────────────────

export type ArrangeView =
  | { kind: 'loading' }
  | { kind: 'disabled' }
  | { kind: 'not_analyzed' }
  | { kind: 'error'; retry: 'version' | 'map' | 'session' | 'prepare'; message: string }
  | { kind: 'preparing' }
  | { kind: 'no_sections' }
  | { kind: 'ready' };

export interface ViewInputs {
  versionPending: boolean;
  versionError: boolean;
  /** GET /versions/{id} said the version has no completed analysis. */
  versionUnanalyzed: boolean;
  gateLoading: boolean;
  gateEnabled: boolean;
  mapPending: boolean;
  mapError: boolean;
  map: ArrangeMapDto | null | undefined;
  prepareError: PrepareError;
  sessionError: unknown;
}

const OPEN_FAIL = 'Couldn’t open this song in Arrange.';

export function deriveView(i: ViewInputs): ArrangeView {
  if (i.versionPending || i.gateLoading) return { kind: 'loading' };
  if (i.versionError) return { kind: 'error', retry: 'version', message: OPEN_FAIL };
  if (!i.gateEnabled) return { kind: 'disabled' };
  if (i.sessionError instanceof ApiError && i.sessionError.status === 403) return { kind: 'disabled' };
  if (i.versionUnanalyzed || i.prepareError === 'needs_analysis') return { kind: 'not_analyzed' };
  if (i.sessionError instanceof ApiError && i.sessionError.status === 409
    && errorCode(i.sessionError) === 'arrange_needs_analysis') return { kind: 'not_analyzed' };
  if (i.prepareError === 'failed') return { kind: 'error', retry: 'prepare', message: OPEN_FAIL };
  if (i.mapError) return { kind: 'error', retry: 'map', message: OPEN_FAIL };
  if (i.mapPending) return { kind: 'loading' };
  const m = i.map;
  if (!m || m.status === 'pending' || m.status === 'processing') return { kind: 'preparing' };
  if (m.status === 'failed') return { kind: 'error', retry: 'prepare', message: 'Couldn’t read this song’s sections.' };
  if (!m.songMap || m.songMap.sections.length < 2) return { kind: 'no_sections' };
  if (i.sessionError) return { kind: 'error', retry: 'session', message: OPEN_FAIL };
  return { kind: 'ready' };
}
