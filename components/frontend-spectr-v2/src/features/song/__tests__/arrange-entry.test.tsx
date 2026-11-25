// Arrange PRP B8 — the song page's Arrange entry points render only when the
// caller passes a handler (SongConsole passes one only when arrange_enabled).
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

import type { SongDto } from '../../../api/types';
import { SongHeader } from '../SongHeader';
import { VersionRowMenu } from '../VersionRowMenu';

vi.mock('sonner', () => ({ toast: { error: vi.fn(), success: vi.fn(), info: vi.fn() } }));

const menuProps = {
  onMakeCurrent: vi.fn(),
  onEditLabel: vi.fn(),
  onReanalyze: vi.fn(),
  onReanalyzeRef: vi.fn(),
  onOpenListen: vi.fn(),
  onViewGamePlan: vi.fn(),
  onDelete: vi.fn(),
};

const song: SongDto = {
  id: 's1',
  name: 'Midnight Drive',
  genreHint: null,
  createdAt: '2026-11-01',
  updatedAt: '2026-11-20',
  archivedAt: null,
  versions: [],
  latestResult: null,
  tags: [],
};

describe('Arrange entry points', () => {
  it('VersionRowMenu shows "Arrange this version" only with a handler', () => {
    expect(renderToStaticMarkup(<VersionRowMenu {...menuProps} />)).not.toContain('Arrange this version');
    expect(renderToStaticMarkup(<VersionRowMenu {...menuProps} onArrange={vi.fn()} />)).toContain(
      'Arrange this version',
    );
  });

  it('SongHeader shows "Arrange" only with a handler', () => {
    const base = { song, onEdit: vi.fn(), onAddVersion: vi.fn(), onArchive: vi.fn() };
    expect(renderToStaticMarkup(<SongHeader {...base} />)).not.toContain('>Arrange<');
    expect(renderToStaticMarkup(<SongHeader {...base} onArrange={vi.fn()} />)).toContain('>Arrange<');
  });
});
