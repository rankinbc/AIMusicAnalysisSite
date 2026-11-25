// @vitest-environment jsdom
// Arrange PRP C6 — the proposal card in the Arranger thread.
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ProposalCard, type ProposalCardProps } from '../ProposalCard';
import type { ProposalDto } from '../types';
import { proposal, songMap } from './arrangeFixtures';

afterEach(cleanup);

function renderCard(p: ProposalDto, over: Partial<ProposalCardProps> = {}) {
  const props: ProposalCardProps = {
    proposal: p,
    songMap: songMap(),
    kept: false,
    active: true,
    busy: false,
    canUndo: true,
    onKeep: vi.fn(),
    onTryAnother: vi.fn(),
    onUndo: vi.fn(),
    onSelect: vi.fn(),
    ...over,
  };
  render(<ProposalCard {...props} />);
  return props;
}

describe('ProposalCard', () => {
  it('pending: calm "Arranging…" and Keep disabled', () => {
    renderCard(proposal({ id: 'p1', ordinal: 1, status: 'pending', render: null }));
    expect(screen.getByText('Arranging…')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Keep' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('rendering: says so, Keep still disabled', () => {
    renderCard(proposal({ id: 'p1', ordinal: 1, status: 'rendering', render: null }));
    expect(screen.getByText('Rendering your audio…')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Keep' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('ready: measured length + change chips in mono, actions wired', () => {
    const props = renderCard(proposal({ id: 'p2', ordinal: 2 }));
    expect(screen.getByText('PROPOSAL')).toBeTruthy();
    const len = screen.getByText('7:46 → 8:14');
    expect(len.className).toContain('mono');
    expect(screen.getByText('intro +16').className).toContain('mono');
    expect(screen.getByText('1 section changed')).toBeTruthy();
    expect(screen.getByText('not kept yet')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Keep' }));
    fireEvent.click(screen.getByRole('button', { name: 'Try another' }));
    fireEvent.click(screen.getByRole('button', { name: 'Undo' }));
    expect(props.onKeep).toHaveBeenCalledTimes(1);
    expect(props.onTryAnother).toHaveBeenCalledTimes(1);
    expect(props.onUndo).toHaveBeenCalledTimes(1);
  });

  it('kept: marks it and disables Keep', () => {
    renderCard(proposal({ id: 'p2', ordinal: 2 }), { kept: true });
    expect(screen.getByText('● kept')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Kept' }) as HTMLButtonElement).disabled).toBe(true);
  });

  it('Why? opens to each change and its reason, plus the rule line', () => {
    renderCard(proposal({
      id: 'p2', ordinal: 2,
      findings: [{ rule: 'repetition', kind: 'soft', section: 'B', message: 'B repeats 4 times', numbers: {} }],
    }));
    const why = screen.getByRole('button', { name: /WHY\?/ });
    expect(why.getAttribute('aria-expanded')).toBe('false');
    expect(screen.queryByText(/DJs need 32 bars/)).toBeNull();
    fireEvent.click(why);
    expect(why.getAttribute('aria-expanded')).toBe('true');
    expect(screen.getByText(/DJs need 32 bars of drums to mix in/)).toBeTruthy();
    expect(screen.getByText(/✓ lean section before each drop/)).toBeTruthy();
    expect(screen.getByText('note: B repeats 4 times')).toBeTruthy();
  });

  it('edited by you: tag + rule-break note shown calmly, never blocking', () => {
    renderCard(proposal({
      id: 'p3', ordinal: 3, source: 'user_edit',
      findings: [{ rule: 'lean_before_drop', kind: 'hard', section: 'C', message: 'no lean section before drop 2', numbers: {} }],
    }));
    expect(screen.getByText('edited by you')).toBeTruthy();
    expect(screen.getByText('no lean section before drop 2')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Keep' }) as HTMLButtonElement).disabled).toBe(false);
  });

  it('inactive: a dimmed one-line row that selects its step', () => {
    const props = renderCard(proposal({ id: 'p1', ordinal: 1 }), { active: false, kept: true });
    const row = screen.getByRole('button', { name: 'Show proposal 1' });
    expect(row.textContent).toContain('kept');
    expect(row.textContent).toContain('8:14 · 1 changed');
    fireEvent.click(row);
    expect(props.onSelect).toHaveBeenCalledTimes(1);
  });
});
