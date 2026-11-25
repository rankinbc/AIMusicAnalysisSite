// SPECTR Arrange — TanStack Query hooks over the BFF arrange endpoints.
// Contract: ./types.ts + PRPs/archive/2026-11-25_arrange-m1-m3.md "Wire contract". Every
// mutation invalidates the session/map it changes (never-stale rule: a
// client write must always land in the cache the page reads).
import { useEffect, useRef } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { ApiError, fetcher } from '../../api/fetcher';
import { useAuth } from '../../auth/AuthContext';
import type {
  ArrangeMapDto,
  ArrangeSessionDto,
  JoinOverrideBody,
  OrderItem,
  PrepEditsBody,
  SendArrangeMessageBody,
} from './types';

export const arrangeKeys = {
  enabled: ['arrange', 'enabled'] as const,
  map: (versionId: string) => ['arrange', 'map', versionId] as const,
  session: (versionId: string) => ['arrange', 'session', versionId] as const,
};

/** Poll cadence while the worker has something in flight. */
export const ARRANGE_POLL_MS = 1500;
export const PREP_POLL_MS = 2000;

/** GET /api/arrange/enabled — the arrange_enabled flag resolved for this user
 *  (guests → false). Gates every entry point and the page itself. */
export function useArrangeEnabled(): boolean {
  const { user } = useAuth();
  const q = useQuery<{ enabled: boolean }>({
    queryKey: arrangeKeys.enabled,
    queryFn: () => fetcher<{ enabled: boolean }>({ url: '/arrange/enabled', method: 'GET' }),
    enabled: Boolean(user) && !user?.isGuest,
    staleTime: 60_000,
    retry: false,
  });
  return q.data?.enabled === true;
}

function prepInFlight(dto: ArrangeMapDto | null | undefined): boolean {
  return dto?.status === 'pending' || dto?.status === 'processing';
}

/** GET /api/versions/{id}/arrange/map, with a one-shot POST /prepare when the
 *  prep row doesn't exist yet (404). Polls while the worker prepares.
 *  `autoPrepare` is false for guests (GuestGuard would 403 the POST).
 *  Resolves to `null` when there is no prep and none can be started. */
export function useArrangeMap(versionId: string | null | undefined, opts: { autoPrepare: boolean }) {
  const qc = useQueryClient();
  const prepareFired = useRef<string | null>(null);
  const q = useQuery<ArrangeMapDto | null>({
    queryKey: arrangeKeys.map(versionId ?? ''),
    queryFn: async () => {
      try {
        return await fetcher<ArrangeMapDto>({ url: `/versions/${versionId}/arrange/map`, method: 'GET' });
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return null;
        throw e;
      }
    },
    enabled: Boolean(versionId),
    staleTime: 10_000,
    refetchInterval: (query) => (prepInFlight(query.state.data) ? PREP_POLL_MS : false),
    retry: false,
  });

  const missing = q.isSuccess && q.data === null;
  useEffect(() => {
    if (!versionId || !opts.autoPrepare || !missing || prepareFired.current === versionId) return;
    prepareFired.current = versionId;
    fetcher<ArrangeMapDto>({ url: `/versions/${versionId}/arrange/prepare`, method: 'POST' })
      .then((dto) => qc.setQueryData(arrangeKeys.map(versionId), dto ?? null))
      .catch(() => {
        /* 409 arrange_needs_analysis / 403 guest: the card stays hidden */
      });
  }, [versionId, opts.autoPrepare, missing, qc]);

  return q;
}

function sessionInFlight(s: ArrangeSessionDto | undefined): boolean {
  if (!s) return false;
  if (prepInFlight(s.prep)) return true;
  if (s.messages.some((m) => m.status === 'pending')) return true;
  return s.proposals.some((p) => p.status === 'pending' || p.status === 'rendering');
}

/** GET /api/versions/{id}/arrange — the whole Arrange session (prep,
 *  proposals, chat). Polls every 1.5 s while anything is in flight. */
export function useArrangeSession(versionId: string, enabled: boolean) {
  return useQuery<ArrangeSessionDto>({
    queryKey: arrangeKeys.session(versionId),
    queryFn: () => fetcher<ArrangeSessionDto>({ url: `/versions/${versionId}/arrange`, method: 'GET' }),
    enabled: enabled && Boolean(versionId),
    staleTime: 5_000,
    refetchInterval: (query) => (sessionInFlight(query.state.data) ? ARRANGE_POLL_MS : false),
  });
}

function useInvalidateArrange(versionId: string) {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: arrangeKeys.session(versionId) });
    void qc.invalidateQueries({ queryKey: arrangeKeys.map(versionId) });
  };
}

export function useSendArrangeMessage(versionId: string) {
  const invalidate = useInvalidateArrange(versionId);
  return useMutation({
    mutationFn: (body: SendArrangeMessageBody) =>
      fetcher<{ messageId: string }>({ url: `/versions/${versionId}/arrange/messages`, method: 'POST', data: body }),
    onSettled: invalidate,
  });
}

export function useCancelArrangeMessage(versionId: string) {
  const invalidate = useInvalidateArrange(versionId);
  return useMutation({
    mutationFn: (messageId: string) =>
      fetcher<void>({ url: `/arrange/messages/${messageId}/cancel`, method: 'POST' }),
    onSettled: invalidate,
  });
}

export function useKeepProposal(versionId: string) {
  const invalidate = useInvalidateArrange(versionId);
  return useMutation({
    mutationFn: (proposalId: string) =>
      fetcher<void>({ url: `/arrange/proposals/${proposalId}/keep`, method: 'POST' }),
    onSettled: invalidate,
  });
}

export function useEditProposal(versionId: string) {
  const invalidate = useInvalidateArrange(versionId);
  return useMutation({
    mutationFn: (args: { proposalId: string; order: OrderItem[] }) =>
      fetcher<{ proposalId: string }>({
        url: `/arrange/proposals/${args.proposalId}/edits`, method: 'POST', data: { order: args.order },
      }),
    onSettled: invalidate,
  });
}

export function useJoinOverride(versionId: string) {
  const invalidate = useInvalidateArrange(versionId);
  return useMutation({
    mutationFn: (args: { proposalId: string; body: JoinOverrideBody }) =>
      fetcher<void>({ url: `/arrange/proposals/${args.proposalId}/joins`, method: 'POST', data: args.body }),
    onSettled: invalidate,
  });
}

export function usePrepEdits(versionId: string) {
  const invalidate = useInvalidateArrange(versionId);
  return useMutation({
    mutationFn: (body: PrepEditsBody) =>
      fetcher<ArrangeMapDto>({ url: `/versions/${versionId}/arrange/prep-edits`, method: 'POST', data: body }),
    onSettled: invalidate,
  });
}

export function useSaveTicks(versionId: string) {
  const invalidate = useInvalidateArrange(versionId);
  return useMutation({
    mutationFn: (args: { proposalId: string; ticks: number[] }) =>
      fetcher<void>({ url: `/arrange/proposals/${args.proposalId}/ticks`, method: 'PATCH', data: { ticks: args.ticks } }),
    onSettled: invalidate,
  });
}

/** Paths for <audio src> / downloads (the caller appends `?t=<token>` for
 *  audio — the BFF accepts query tokens only on paths ending in /audio). */
export const arrangePaths = {
  originalAudio: (versionId: string) => `/api/versions/${versionId}/audio`,
  proposalAudio: (proposalId: string) => `/api/arrange/proposals/${proposalId}/audio`,
  dawPlan: (proposalId: string, format: 'md' | 'txt') => `/arrange/proposals/${proposalId}/daw-plan?format=${format}`,
  sectionList: (proposalId: string) => `/arrange/proposals/${proposalId}/sections.txt`,
};
