// @vitest-environment jsdom
// Arrange PRP A10 — the report's Structure card + default-view teaser.
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { ArrangeMapDto } from '../../arrange/types';
import { check, mapDto, songMap } from '../../arrange/__tests__/arrangeFixtures';

const mockState: { dto: ArrangeMapDto | null | undefined; enabled: boolean; mapCalls: unknown[][] } = {
  dto: undefined,
  enabled: false,
  mapCalls: [],
};

vi.mock('../../arrange/api', () => ({
  useArrangeMap: (...args: unknown[]) => {
    mockState.mapCalls.push(args);
    return { data: mockState.dto };
  },
  useArrangeEnabled: () => mockState.enabled,
}));

vi.mock('@tanstack/react-router', () => ({
  Link: ({ children, className, params, search }: {
    children: ReactNode; className?: string; params?: { versionId?: string }; search?: { ask?: string };
  }) => (
    <a className={className} data-version={params?.versionId} data-ask={search?.ask ?? ''} href="#">
      {children}
    </a>
  ),
}));

import { StructureCard } from '../StructureCard';
import { StructureTeaser } from '../StructureTeaser';

beforeEach(() => {
  mockState.dto = undefined;
  mockState.enabled = false;
  mockState.mapCalls = [];
});
afterEach(cleanup);

describe('StructureCard', () => {
  it('renders nothing (and queries nothing) without a versionId', () => {
    mockState.dto = mapDto();
    const { container } = render(<StructureCard versionId={null} canPrepare />);
    expect(container.innerHTML).toBe('');
    expect(mockState.mapCalls).toHaveLength(0);
  });

  it('starts the prep only for owners who may (autoPrepare follows canPrepare)', () => {
    mockState.dto = mapDto();
    render(<StructureCard versionId="ver-1" canPrepare={false} />);
    expect(mockState.mapCalls[0]).toEqual(['ver-1', { autoPrepare: false }]);
  });

  it('shows the detecting state while the worker prepares', () => {
    mockState.dto = mapDto({ status: 'processing', songMap: null });
    const { container } = render(<StructureCard versionId="ver-1" canPrepare />);
    expect(screen.getByText('Detecting sections…')).toBeTruthy();
    expect(container.querySelector('#structure')?.getAttribute('data-state')).toBe('detecting');
  });

  it('collapses to one muted line when no sections were found', () => {
    mockState.dto = mapDto({ status: 'failed', songMap: null });
    render(<StructureCard versionId="ver-1" canPrepare />);
    expect(screen.getByText('No clear sections found in this mix.')).toBeTruthy();
    expect(screen.queryByText('Open in Arrange ↗')).toBeNull();
  });

  it('renders sections, checks and the measured footer — no score anywhere', () => {
    mockState.dto = mapDto();
    const { container } = render(<StructureCard versionId="ver-1" canPrepare />);
    expect(container.querySelector('#structure')).not.toBeNull();
    expect(screen.getByText('measured from the mix · no AI · no score')).toBeTruthy();
    expect(screen.getAllByRole('listitem').length).toBeGreaterThan(4);
    expect(screen.getByText('Length')).toBeTruthy();
    expect(screen.getByText('+7.2 dB').className).toContain('mono');
    expect(container.textContent).not.toMatch(/\/100|grade/i);
  });

  it('hides Fix + Open in Arrange when arrange is disabled', () => {
    mockState.dto = mapDto();
    render(<StructureCard versionId="ver-1" canPrepare />);
    expect(screen.queryByText('Fix in Arrange ↗')).toBeNull();
    expect(screen.queryByText('Open in Arrange ↗')).toBeNull();
  });

  it('puts "Fix in Arrange" on yellow rows only, carrying the fix request', () => {
    mockState.enabled = true;
    mockState.dto = mapDto();
    render(<StructureCard versionId="ver-1" canPrepare />);
    const fixes = screen.getAllByText('Fix in Arrange ↗');
    expect(fixes).toHaveLength(2);
    expect(fixes.map((a) => a.getAttribute('data-ask'))).toEqual([
      'make the outro 32 bars',
      'make the intro 32 bars of drums',
    ]);
    for (const a of fixes) expect(a.closest('li')?.getAttribute('data-tone')).toBe('yellow');
    expect(screen.getByText('Open in Arrange ↗').getAttribute('data-version')).toBe('ver-1');
  });

  it('outside trance shows the genre-neutral checks with the trance note', () => {
    mockState.dto = mapDto({ songMap: songMap({ song: { is_trance: false, genre: 'house' } }) });
    render(<StructureCard versionId="ver-1" canPrepare />);
    expect(screen.queryByText('Length')).toBeNull();
    expect(screen.queryByText('Breakdown → drop contrast')).toBeNull();
    expect(screen.getByText('DJ outro')).toBeTruthy();
    expect(screen.getByText(/tuned for trance, so they.re hidden for this genre/)).toBeTruthy();
    expect(screen.getByText(/house ·/)).toBeTruthy();
  });
});

describe('StructureTeaser', () => {
  it('shows the yellow count and opens the Structure card', () => {
    mockState.dto = mapDto();
    const onOpen = vi.fn();
    render(<StructureTeaser versionId="ver-1" canPrepare onOpen={onOpen} />);
    const link = screen.getByText('Structure →').closest('a')!;
    expect(link.textContent).toContain('2 arrangement checks worth a look');
    fireEvent.click(link);
    expect(onOpen).toHaveBeenCalledTimes(1);
  });

  it('stays hidden when every check is green, while detecting, or without a version', () => {
    mockState.dto = mapDto({ songMap: songMap({ checks: [check({ id: 'phrases' })] }) });
    const a = render(<StructureTeaser versionId="ver-1" canPrepare onOpen={vi.fn()} />);
    expect(a.container.innerHTML).toBe('');
    a.unmount();
    mockState.dto = mapDto({ status: 'pending', songMap: null });
    const b = render(<StructureTeaser versionId="ver-1" canPrepare onOpen={vi.fn()} />);
    expect(b.container.innerHTML).toBe('');
    b.unmount();
    mockState.dto = mapDto();
    const c = render(<StructureTeaser versionId={undefined} canPrepare onOpen={vi.fn()} />);
    expect(c.container.innerHTML).toBe('');
  });
});
