import { createFileRoute } from '@tanstack/react-router';
import { useCallback } from 'react';

import { ArrangePage } from '../../features/arrange/ArrangePage';

/**
 * SPECTR Arrange — one song version's arrangement workspace
 * (PRPs/archive/2026-11-25_arrange-m1-m3.md B1). The page owns every state (loading, preparing,
 * not analyzed, error, flag off, narrow screen); the route is a thin shell.
 *
 * `?ask=` comes from the report's Structure card "Fix in Arrange" link and
 * only PREFILLS the chat composer — it is never auto-sent (D8: no surprise
 * charge). `?p=` mirrors the history cursor (C9) so a reload or a shared
 * tab comes back to the same proposal.
 */
function ArrangeVersionRoute() {
  const { versionId } = Route.useParams();
  const { ask, p } = Route.useSearch();
  const navigate = Route.useNavigate();
  const onSelectedProposalChange = useCallback(
    (id: string | null) => {
      void navigate({
        search: (prev) => {
          const next: ArrangeSearch = { ...(prev.ask ? { ask: prev.ask } : {}) };
          if (id) next.p = id;
          return next;
        },
        replace: true,
      });
    },
    [navigate],
  );
  // `key` — an in-place $versionId change must remount the page (its player,
  // history cursor and composer draft all belong to one version).
  return (
    <ArrangePage key={versionId} versionId={versionId} onSelectedProposalChange={onSelectedProposalChange}
      {...(ask ? { ask } : {})} {...(p ? { initialProposalId: p } : {})} />
  );
}

export interface ArrangeSearch {
  ask?: string;
  p?: string;
}

/** Max prefill length — the BFF caps a message at 1000 chars. */
const ASK_MAX = 1000;
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const Route = createFileRoute('/_app/arrange/$versionId')({
  validateSearch: (search: Record<string, unknown>): ArrangeSearch => {
    const out: ArrangeSearch = {};
    const ask = search['ask'];
    if (typeof ask === 'string' && ask.trim()) out.ask = ask.trim().slice(0, ASK_MAX);
    const p = search['p'];
    if (typeof p === 'string' && UUID_RE.test(p)) out.p = p;
    return out;
  },
  component: ArrangeVersionRoute,
});
