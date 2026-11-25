// @vitest-environment jsdom
// ArrangePage §9 states: loading / preparing / ready-no-proposal / ready with
// a proposal / not analyzed (version + prepare 409) / error with Retry /
// narrow note / flag off.
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../../../api/fetcher', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../../api/fetcher')>();
  return { ...actual, fetcher: vi.fn() };
});
vi.mock('../../../auth/AuthContext', () => ({
  useAuth: () => ({ user: { id: 'u1', isGuest: false }, isLoading: false, accessToken: 'tok' }),
}));
vi.mock('@tanstack/react-router', () => ({
  Link: ({ children, to, className }: { children: ReactNode; to: string; className?: string }) =>
    <a href={to} className={className}>{children}</a>,
  useNavigate: () => vi.fn(),
  useParams: () => ({}),
}));
vi.mock('../ArrangerChat', () => ({ ArrangerChat: () => <div data-testid="arranger-chat" /> }));
vi.mock('../TakeToDawDialog', () => ({ TakeToDawDialog: () => null }));
vi.mock('../../../components/StemsUploadDialog', () => ({ StemsUploadDialog: () => null }));
vi.mock('../../../components/AlsUploadDialog', () => ({ AlsUploadDialog: () => null }));

import { ApiError, fetcher } from '../../../api/fetcher';
import { ArrangePage } from '../ArrangePage';
import type { ArrangeMapDto, ArrangeSessionDto, ProposalDto } from '../types';
import { cutOf, makeMap, makeProposal, piecesOf } from './fixtures';

type Route = (method: string) => unknown;
let routes: Record<string, Route>;

function setRoutes(over: Record<string, Route> = {}) {
  const map = makeMap();
  routes = {
    '/versions/v1': () => ({ id: 'v1', songId: 's1', versionNumber: 2, label: 'final', isCurrent: true, filePath: 'x',
      createdAt: '', alsFilePath: null, referencePath: null, latestJobId: 'j1' }),
    '/songs/s1': () => ({ id: 's1', name: 'Midnight Drive', versions: [{ versionNumber: 2 }], latestResult: null, tags: [] }),
    '/arrange/enabled': () => ({ enabled: true }),
    '/versions/v1/arrange/map': () => mapDto(map),
    '/versions/v1/arrange': () => session(map, []),
    ...over,
  };
}

function mapDto(map: ReturnType<typeof makeMap> | null, status: ArrangeMapDto['status'] = 'ready'): ArrangeMapDto {
  return { versionId: 'v1', status, error: null, songMap: map, userEdits: {}, updatedAt: '' };
}

function session(map: ReturnType<typeof makeMap>, proposals: ProposalDto[]): ArrangeSessionDto {
  return {
    arrangement: { id: 'a1', versionId: 'v1', keptProposalId: null },
    prep: mapDto(map), proposals, messages: [], price: 3, creditsEnabled: false,
  };
}

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={qc}><ArrangePage versionId="v1" /></QueryClientProvider>,
  );
}

function setNarrow(narrow: boolean) {
  vi.stubGlobal('matchMedia', (q: string) => ({
    matches: narrow, media: q, addEventListener: () => undefined, removeEventListener: () => undefined,
  }));
}

beforeEach(() => {
  vi.mocked(fetcher).mockReset();
  vi.mocked(fetcher).mockImplementation(async (cfg: { url: string; method?: string }) => {
    const r = routes[cfg.url];
    if (!r) throw new ApiError(404, { error: { code: 'not_found', message: 'nope' } });
    return r(cfg.method ?? 'GET');
  });
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
  vi.spyOn(window.HTMLMediaElement.prototype, 'load').mockImplementation(() => undefined);
  vi.spyOn(window.HTMLMediaElement.prototype, 'pause').mockImplementation(() => undefined);
  setNarrow(false);
  setRoutes();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const calls = (url: string) => vi.mocked(fetcher).mock.calls.filter(([c]) => (c as { url: string }).url === url);

describe('ArrangePage states (brief §9)', () => {
  it('loading: skeletons while the version loads', () => {
    setRoutes({ '/versions/v1': () => new Promise(() => undefined) });
    renderPage();
    expect(screen.getByTestId('arrange-loading')).toBeTruthy();
  });

  it('preparing: a missing prep is prepared once and shows "Getting your song ready…"', async () => {
    setRoutes({
      '/versions/v1/arrange/map': () => { throw new ApiError(404, {}); },
      '/versions/v1/arrange/prepare': () => mapDto(null, 'pending'),
    });
    renderPage();
    expect(await screen.findByText('Getting your song ready…')).toBeTruthy();
    expect(screen.getByTestId('arrange-preparing')).toBeTruthy();
    await waitFor(() => expect(calls('/versions/v1/arrange/prepare')).toHaveLength(1));
  });

  it('ready, no proposal: Original row + the muted Proposal placeholder + the chat', async () => {
    renderPage();
    expect(await screen.findByText(/The proposal appears here/)).toBeTruthy();
    expect(screen.getByRole('button', { name: /Play the original from A, bars 1–16/ })).toBeTruthy();
    expect(screen.getAllByText('ORIGINAL').length).toBe(2); // row label + transport switch
    expect(await screen.findByTestId('arranger-chat')).toBeTruthy();
    expect(screen.getByText(/This song is the mix only/)).toBeTruthy();
    // No proposal yet → the transport can't flip.
    expect((screen.getByRole('button', { name: /^PROPOSAL/ }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('ready with a proposal: Proposal row markers, abrupt tick, flip enabled', async () => {
    const map = makeMap();
    const cut = cutOf(piecesOf(map, [['A', 0, 16], ['A', 0, 16], ['B', 0, 32], ['E', 0, 32]]));
    const proposal = makeProposal({
      cutList: cut,
      render: { id: 'r1', status: 'ready', seconds: cut.seconds, renderVersion: 1, joinScores: [
        { index: 1, at_dst_bar: 32, raw: 1, baseline: 0.1, excess: 0.9, abrupt: true, level_db: 8, centroid_oct: 0.3, low_db: 7 },
      ] },
    });
    setRoutes({ '/versions/v1/arrange': () => session(map, [proposal]) });
    renderPage();
    expect(await screen.findByRole('button', { name: /Play the proposal from A, bars 1–32/ })).toBeTruthy();
    expect(screen.getByText('+16')).toBeTruthy();
    expect(screen.getByText('C · cut')).toBeTruthy();
    expect(screen.getByLabelText('Bar 33: this jump may sound abrupt')).toBeTruthy();
    expect((screen.getByRole('button', { name: /^PROPOSAL 1/ }) as HTMLButtonElement).disabled).toBe(false);
    expect(screen.getByText(/1 proposal · none kept/)).toBeTruthy();
  });

  it('not analyzed (version has no completed analysis): one line + link to the song', async () => {
    setRoutes({
      '/versions/v1': () => ({ id: 'v1', songId: 's1', versionNumber: 2, label: null, latestJobId: null }),
    });
    renderPage();
    expect(await screen.findByText(/Arrange needs this version.s analysis first/)).toBeTruthy();
    expect(screen.getByRole('link', { name: 'Open the song to start it' })).toBeTruthy();
    expect(calls('/versions/v1/arrange/prepare')).toHaveLength(0);
  });

  it('not analyzed (prepare answers 409): same note', async () => {
    setRoutes({
      '/versions/v1/arrange/map': () => { throw new ApiError(404, {}); },
      '/versions/v1/arrange/prepare': () => {
        throw new ApiError(409, { error: { code: 'arrange_needs_analysis', message: 'needs analysis' } });
      },
    });
    renderPage();
    expect(await screen.findByTestId('arrange-not-analyzed')).toBeTruthy();
  });

  it('error loading: calm message with Retry that re-fetches', async () => {
    let fail = true;
    setRoutes({
      '/versions/v1': () => {
        if (fail) throw new ApiError(500, {});
        return { id: 'v1', songId: 's1', versionNumber: 2, label: null, latestJobId: 'j1' };
      },
    });
    renderPage();
    expect(await screen.findByText('Couldn’t open this song in Arrange.')).toBeTruthy();
    fail = false;
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }));
    expect(await screen.findByText(/The proposal appears here/)).toBeTruthy();
  });

  it('narrow screen: friendly note with the read-only strip', async () => {
    setNarrow(true);
    renderPage();
    expect(await screen.findByText('Open Arrange on a larger screen.')).toBeTruthy();
    expect(await screen.findByRole('list', { name: 'Sections' })).toBeTruthy();
    expect(screen.queryByTestId('arranger-chat')).toBeNull();
  });

  it('flag off: calm "not switched on" note, no prep requested', async () => {
    setRoutes({ '/arrange/enabled': () => ({ enabled: false }) });
    renderPage();
    expect(await screen.findByText(/Arrange isn.t switched on for your account yet/)).toBeTruthy();
    expect(calls('/versions/v1/arrange/map')).toHaveLength(0);
  });
});
