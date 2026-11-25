// @vitest-environment jsdom
// Arrange PRP C11 — Take to DAW: ticks persist (debounced), exports fetch the
// BFF's formatted files, the save-as-version row is shown disabled.
import { act, cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { proposal, songMap } from './arrangeFixtures';

const mockSaveTicks = vi.fn();
const mockDownload = vi.fn(() => Promise.resolve());

vi.mock('../api', async (importOriginal) => {
  const real = await importOriginal<typeof import('../api')>();
  return { ...real, useSaveTicks: () => ({ mutate: mockSaveTicks }) };
});
vi.mock('../dawPlanExport', async (importOriginal) => {
  const real = await importOriginal<typeof import('../dawPlanExport')>();
  return { ...real, downloadArrangeFile: (...a: unknown[]) => mockDownload(...(a as [])) };
});
vi.mock('@tanstack/react-router', () => ({ useParams: () => ({ versionId: 'ver-1' }) }));
vi.mock('sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

import { TICK_DEBOUNCE_MS, TakeToDawDialog } from '../TakeToDawDialog';

const plan = [
  { n: 1, text: 'Duplicate the intro (bars 1–16) so it runs 32 bars.' },
  { n: 2, text: 'Delete B (bars 17–48).' },
];

function renderDialog(over: Partial<Parameters<typeof TakeToDawDialog>[0]> = {}) {
  render(
    <TakeToDawDialog open onOpenChange={vi.fn()} proposal={proposal({ id: 'p2', ordinal: 2, dawPlan: plan, dawTicks: [2] })}
      songMap={songMap()} songTitle="Midnight Drive" kept nextVersionLabel="v5" {...over} />,
  );
}

beforeEach(() => {
  vi.useFakeTimers();
  mockSaveTicks.mockReset();
  mockDownload.mockClear();
});
afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

describe('TakeToDawDialog', () => {
  it('lists the numbered plan with persisted ticks struck through and numbers in mono', () => {
    renderDialog();
    expect(screen.getByText('Take it to your DAW')).toBeTruthy();
    const step2 = screen.getByLabelText('Step 2 done') as HTMLInputElement;
    expect(step2.checked).toBe(true);
    expect(step2.closest('label')?.hasAttribute('data-done')).toBe(true);
    const range = screen.getByText('1–16');
    expect(range.tagName).toBe('B');
    expect(range.className).toContain('mono');
    expect(screen.getByText('done', { exact: false }).textContent).toMatch(/1\s*of\s*2\s*done/);
  });

  it('a tick is saved once after the 400 ms debounce', () => {
    renderDialog();
    fireEvent.click(screen.getByLabelText('Step 1 done'));
    expect(mockSaveTicks).not.toHaveBeenCalled();
    act(() => {
      vi.advanceTimersByTime(TICK_DEBOUNCE_MS);
    });
    expect(mockSaveTicks).toHaveBeenCalledTimes(1);
    expect(mockSaveTicks.mock.calls[0]?.[0]).toEqual({ proposalId: 'p2', ticks: [1, 2] });
  });

  it('exports fetch the plan (md / txt) and the section list', () => {
    renderDialog();
    fireEvent.click(screen.getByRole('button', { name: 'Export as Markdown' }));
    fireEvent.click(screen.getByRole('button', { name: 'Export as text' }));
    fireEvent.click(screen.getByRole('button', { name: 'Download section list' }));
    fireEvent.click(screen.getByRole('button', { name: 'Download spliced audio' }));
    expect(mockDownload.mock.calls).toEqual([
      ['/arrange/proposals/p2/daw-plan?format=md', 'midnight-drive-proposal-2-daw-plan.md'],
      ['/arrange/proposals/p2/daw-plan?format=txt', 'midnight-drive-proposal-2-daw-plan.txt'],
      ['/arrange/proposals/p2/sections.txt', 'midnight-drive-proposal-2-sections.txt'],
      ['/api/arrange/proposals/p2/audio', 'midnight-drive-proposal-2-arrangement.flac'],
    ]);
  });

  it('save-as-version is shown but disabled ("coming next")', () => {
    renderDialog();
    expect(screen.getByText('Add this arrangement to the song as v5')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Save as v5' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/coming next/)).toBeTruthy();
  });

  it('without a rendered plan, exports are disabled and it says why', () => {
    renderDialog({ proposal: proposal({ id: 'p3', ordinal: 3, dawPlan: null, render: null, status: 'rendering' }) });
    expect(screen.getByText('The plan appears once this proposal has rendered.')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Export as Markdown' }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole('button', { name: 'Download spliced audio' }) as HTMLButtonElement).disabled).toBe(true);
  });
});
