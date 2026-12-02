// @vitest-environment jsdom
// Arrange PRP C5/C9 — the Arranger chat window.
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type { ArrangeSessionDto } from '../types';
import { mapDto, message, proposal, session } from './arrangeFixtures';

const mockSend = vi.fn();
const mockCancel = vi.fn();
const mockKeep = vi.fn();

vi.mock('../api', () => ({
  useSendArrangeMessage: () => ({ mutate: mockSend, isPending: false }),
  useCancelArrangeMessage: () => ({ mutate: mockCancel, isPending: false }),
  useKeepProposal: () => ({ mutate: mockKeep, isPending: false, variables: undefined }),
}));
vi.mock('sonner', () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

import { ArrangerChat } from '../ArrangerChat';

beforeEach(() => {
  mockSend.mockReset();
  mockCancel.mockReset();
  mockKeep.mockReset();
});
afterEach(cleanup);

function renderChat(s: ArrangeSessionDto, over: { initialAsk?: string; selected?: string | null } = {}) {
  const onSelect = vi.fn();
  render(
    <ArrangerChat versionId="ver-1" session={s} selectedProposalId={over.selected ?? null}
      onSelectProposal={onSelect} {...(over.initialAsk ? { initialAsk: over.initialAsk } : {})} />,
  );
  return { onSelect };
}

const sentBodies = () => mockSend.mock.calls.map((c) => c[0]);

describe('ArrangerChat', () => {
  it('a starter chip sends right away, in the current mode', () => {
    renderChat(session());
    fireEvent.click(screen.getByRole('button', { name: 'Teach' }));
    fireEvent.click(screen.getByRole('button', { name: 'DJ intro/outro' }));
    expect(sentBodies()).toEqual([
      { content: 'Give it a DJ intro and outro: 32 bars of drums at each end.', mode: 'teach' },
    ]);
  });

  it('?ask= prefills the composer and is never auto-sent', () => {
    renderChat(session(), { initialAsk: 'make the intro 32 bars of drums' });
    const input = screen.getByLabelText('Ask the arranger about this song') as HTMLInputElement;
    expect(input.value).toBe('make the intro 32 bars of drums');
    expect(mockSend).not.toHaveBeenCalled();
    fireEvent.keyDown(input, { key: 'Enter' });
    expect(sentBodies()).toEqual([{ content: 'make the intro 32 bars of drums', mode: 'qa' }]);
  });

  it('a question reply sends the answer text with answerTo', () => {
    renderChat(session({
      messages: [
        message({ id: 'u1', role: 'user', content: 'make it DJ friendly' }),
        message({ id: 'a1', role: 'assistant', content: 'Got it. Keep the vocal breakdown?',
          question: { text: 'Keep the vocal breakdown?', answers: ['Keep it', 'Shorten it', 'Cut it'] },
          createdAt: '2026-11-24T10:00:01Z' }),
      ],
    }));
    fireEvent.click(screen.getByRole('button', { name: 'Shorten it' }));
    expect(sentBodies()).toEqual([{ content: 'Shorten it', mode: 'qa', answerTo: 'a1' }]);
  });

  it('a failed turn shows the quiet unavailable banner', () => {
    renderChat(session({
      messages: [
        message({ id: 'u1', role: 'user', content: 'club mix' }),
        message({ id: 'a1', role: 'assistant', status: 'failed', content: 'Arranging is unavailable right now.',
          createdAt: '2026-11-24T10:00:01Z' }),
      ],
    }));
    expect(screen.getByRole('status').textContent).toContain('Arranging is unavailable right now');
  });

  it('a failed turn offers Try again, which re-sends the request in its own mode', () => {
    renderChat(session({
      messages: [
        message({ id: 'u1', role: 'user', content: 'club mix', mode: 'teach' }),
        message({ id: 'a1', role: 'assistant', status: 'failed', content: 'Arranging is unavailable right now.',
          createdAt: '2026-11-24T10:00:01Z' }),
      ],
    }));
    expect(screen.getByText('Your request is still here.')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(sentBodies()).toEqual([{ content: 'club mix', mode: 'teach' }]);
  });

  it('the cost chip shows only when credits are on', () => {
    renderChat(session({ creditsEnabled: false, price: 3 }));
    expect(screen.queryByLabelText('3 credits per message')).toBeNull();
    cleanup();
    renderChat(session({ creditsEnabled: true, price: 3 }));
    expect(screen.getByLabelText('3 credits per message')).toBeTruthy();
  });

  it('a pending turn shows Arranging… with Cancel and locks the chips', () => {
    renderChat(session({
      messages: [
        message({ id: 'u1', role: 'user', content: 'tighten' }),
        message({ id: 'a1', role: 'assistant', status: 'pending', createdAt: '2026-11-24T10:00:01Z' }),
      ],
    }));
    expect(screen.getByText('Arranging…')).toBeTruthy();
    expect((screen.getByRole('button', { name: 'Club mix' }) as HTMLButtonElement).disabled).toBe(true);
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(mockCancel.mock.calls[0]?.[0]).toBe('a1');
  });

  it('chips stay greyed until the song is ready', () => {
    renderChat(session({ prep: mapDto({ status: 'processing', songMap: null }) }));
    expect((screen.getByRole('button', { name: 'Radio edit' }) as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText(/Getting your song ready/)).toBeTruthy();
  });

  it('cards: Keep, Try another, Undo → parent; footer counts proposals and kept', () => {
    const p1 = proposal({ id: 'p1', ordinal: 1, createdAt: '2026-11-24T10:00:02Z' });
    const p2 = proposal({ id: 'p2', ordinal: 2, parentId: 'p1', source: 'user_edit', createdAt: '2026-11-24T10:00:05Z' });
    const { onSelect } = renderChat(session({
      arrangement: { id: 'arr-1', versionId: 'ver-1', keptProposalId: 'p1' },
      proposals: [p1, p2],
      messages: [
        message({ id: 'u1', role: 'user', content: 'club mix' }),
        message({ id: 'a1', role: 'assistant', content: 'Got it: club mix.', proposalId: 'p1',
          createdAt: '2026-11-24T10:00:01Z' }),
      ],
    }), { selected: 'p2' });

    expect(screen.getByText('edited by you')).toBeTruthy();
    fireEvent.click(screen.getByRole('button', { name: 'Keep' }));
    expect(mockKeep.mock.calls[0]?.[0]).toBe('p2');
    fireEvent.click(screen.getByRole('button', { name: 'Try another' }));
    expect(sentBodies()).toEqual([
      { content: 'Try another arrangement, meaningfully different from proposal 2.', mode: 'qa' },
    ]);
    fireEvent.click(screen.getByRole('button', { name: 'Undo' }));
    expect(onSelect).toHaveBeenCalledWith('p1');
    // Older card is a compact row; clicking returns to it.
    fireEvent.click(screen.getByRole('button', { name: 'Show proposal 1' }));
    expect(onSelect).toHaveBeenLastCalledWith('p1');
    const footer = screen.getByText(/grounded · reads sections, not audio/);
    expect(footer.textContent).toContain('2 proposals · 1 kept');
  });
});
