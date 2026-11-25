import { createFileRoute, redirect } from '@tanstack/react-router';

import { ArrangePickerPage } from '../../features/arrange/ArrangePicker';

/**
 * Top-level Arrange entry (brief §2): pick a song, then one of its versions.
 * Thin route shell — the page lives in features/arrange so autoCodeSplitting
 * can lazy-load it (an EXPORTED component in a route file stays in the entry
 * chunk and drags api/hooks.ts in with it — bundle budget, lint:bundle).
 */
export const Route = createFileRoute('/_app/arrange/')({
  // Guests have no library (owner ruling 2026-10-01) and Arrange is closed
  // to them (GuestGuard default-deny) — same redirect as /reports.
  beforeLoad: ({ context }) => {
    if (context.auth.user?.isGuest) throw redirect({ to: '/' });
  },
  component: ArrangePickerPage,
});
