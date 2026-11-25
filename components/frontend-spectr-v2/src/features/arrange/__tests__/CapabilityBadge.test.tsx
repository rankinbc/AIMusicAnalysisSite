// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { badgeCopy, PARTS_SUFFIX } from '../capability';
import { CapabilityBadge } from '../CapabilityBadge';
import type { Capability } from '../types';

afterEach(cleanup);
beforeEach(() => {
  vi.stubGlobal('ResizeObserver', class { observe() {} unobserve() {} disconnect() {} });
});

const song = (capability: Capability, cut_mode: 'full' | 'whole_sections' = 'full') =>
  ({ capability, stem_count: 12, track_count: 18, cut_mode });

describe('badgeCopy — the four asset cases', () => {
  it.each([
    ['mix_only', 'Mix only · whole sections', null],
    ['stems', 'Stems · 12 · hear every change', PARTS_SUFFIX],
    ['als', 'Ableton set · 18 tracks · add stems to hear parts', PARTS_SUFFIX],
    ['als_stems', 'Ableton set + stems · hear every change', PARTS_SUFFIX],
  ] as const)('%s', (cap, title, suffix) => {
    const c = badgeCopy(song(cap));
    expect(c.title).toBe(title);
    expect(c.suffix).toBe(suffix);
  });
});

describe('CapabilityBadge', () => {
  it('mix only: no suffix, popover offers both upload links', () => {
    const onAddStems = vi.fn();
    const onAddAls = vi.fn();
    render(<CapabilityBadge song={song('mix_only')} onAddStems={onAddStems} onAddAls={onAddAls} />);
    const badge = screen.getByRole('button', { name: /what arrange can change/i });
    expect(badge.textContent).toBe('Mix only · whole sections');
    fireEvent.click(badge);
    expect(screen.getByText(/mix only, so Arrange reorders/i)).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: '+ Add stems' }));
    expect(onAddStems).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole('button', { name: /what arrange can change/i }));
    fireEvent.click(screen.getByRole('button', { name: '+ Add Ableton set' }));
    expect(onAddAls).toHaveBeenCalledTimes(1);
  });

  it('stems: says what it has plus "part changes come next · whole sections for now"', () => {
    render(<CapabilityBadge song={song('stems')} onAddStems={vi.fn()} onAddAls={vi.fn()} />);
    const badge = screen.getByRole('button', { name: /what arrange can change/i });
    expect(badge.textContent).toContain('Stems · 12 · hear every change');
    expect(badge.textContent).toContain(PARTS_SUFFIX);
    fireEvent.click(badge);
    expect(screen.queryByRole('button', { name: '+ Add stems' })).toBeNull();
    expect(screen.getByRole('button', { name: '+ Add Ableton set' })).toBeTruthy();
  });

  it('Ableton set without stems links to the stems upload only', () => {
    render(<CapabilityBadge song={song('als')} onAddStems={vi.fn()} onAddAls={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: /what arrange can change/i }));
    expect(screen.getByRole('button', { name: '+ Add stems' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: '+ Add Ableton set' })).toBeNull();
  });

  it('set + stems is the best case: no upload links', () => {
    render(<CapabilityBadge song={song('als_stems')} onAddStems={vi.fn()} onAddAls={vi.fn()} />);
    const badge = screen.getByRole('button', { name: /what arrange can change/i });
    expect(badge.getAttribute('data-capability')).toBe('als_stems');
    fireEvent.click(badge);
    expect(screen.queryByRole('button', { name: /\+ Add/ })).toBeNull();
  });

  it('shows "whole sections only" only when the grid forced whole-section cuts', () => {
    const { rerender } = render(<CapabilityBadge song={song('mix_only')} onAddStems={vi.fn()} onAddAls={vi.fn()} />);
    expect(screen.queryByRole('button', { name: 'whole sections only' })).toBeNull();
    rerender(<CapabilityBadge song={song('mix_only', 'whole_sections')} onAddStems={vi.fn()} onAddAls={vi.fn()} />);
    fireEvent.click(screen.getByRole('button', { name: 'whole sections only' }));
    expect(screen.getByText(/beat grid on this mix is weak/i)).toBeTruthy();
  });
});
