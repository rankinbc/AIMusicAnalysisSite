// @vitest-environment jsdom
// Arrange PRP B1/B8 — the /arrange picker: flag-gated, songs → versions,
// unanalysed versions can't be opened.
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { SongDto, VersionDto } from '../../api/types';

const mockState = { enabled: false, songs: [] as SongDto[], useSongsArgs: [] as unknown[] };

vi.mock('@tanstack/react-router', () => ({
  createFileRoute: () => (opts: object) => opts,
  redirect: vi.fn(),
  Link: ({ children, className, params }: { children: ReactNode; className?: string; params?: Record<string, string> }) => (
    <a className={className} data-params={JSON.stringify(params ?? {})} href="#">{children}</a>
  ),
}));
vi.mock('@tanstack/react-query', () => ({ useIsFetching: () => 0 }));
vi.mock('../../api/hooks', () => ({
  useSongs: (enabled: boolean) => {
    mockState.useSongsArgs.push(enabled);
    return {
      data: enabled ? mockState.songs : undefined,
      isLoading: false,
      isError: false,
      isSuccess: enabled,
      refetch: vi.fn(),
    };
  },
}));
vi.mock('../../features/arrange/api', () => ({
  arrangeKeys: { enabled: ['arrange', 'enabled'] },
  useArrangeEnabled: () => mockState.enabled,
}));

import { ArrangePickerPage } from '../../features/arrange/ArrangePicker';

function version(n: number, over: Partial<VersionDto> = {}): VersionDto {
  return {
    id: `v${n}`, songId: 's1', versionNumber: n, label: null, isCurrent: false, filePath: '',
    createdAt: '2026-11-01T12:00:00Z', alsFilePath: null, referencePath: null, ...over,
  };
}

const metrics = { score: 72, lufs: -8, dynamicRangeLu: 6, bass: null, air: null, stereoWidth: null };

beforeEach(() => {
  mockState.enabled = false;
  mockState.useSongsArgs = [];
  mockState.songs = [{
    id: 's1', name: 'Midnight Drive', genreHint: 'trance', createdAt: '', updatedAt: '', archivedAt: null,
    latestResult: null, tags: [],
    versions: [version(1, { latestResult: metrics }), version(2, { isCurrent: true, latestResult: null })],
  }];
});
afterEach(cleanup);

describe('/arrange picker', () => {
  it('is closed when arrange is disabled (and never loads the library)', () => {
    render(<ArrangePickerPage />);
    expect(screen.getByText(/isn.t switched on for your account/)).toBeTruthy();
    expect(screen.queryByText('Midnight Drive')).toBeNull();
    expect(mockState.useSongsArgs.every((a) => a === false)).toBe(true);
  });

  it('lists songs → versions; only analysed versions open in Arrange', () => {
    mockState.enabled = true;
    render(<ArrangePickerPage />);
    fireEvent.click(screen.getByText('Midnight Drive'));
    const open = screen.getByText('Arrange ↗');
    expect(JSON.parse(open.getAttribute('data-params') ?? '{}')).toEqual({ versionId: 'v1' });
    expect(screen.getAllByText('Arrange ↗')).toHaveLength(1);
    expect(screen.getByText(/Arrange needs this version.s analysis first/)).toBeTruthy();
  });
});
