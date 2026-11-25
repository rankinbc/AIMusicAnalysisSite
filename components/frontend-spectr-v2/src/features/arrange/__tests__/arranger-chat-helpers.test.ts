import { describe, expect, it } from 'vitest';

import {
  MODE_WIRE,
  activeProposalId,
  answerFor,
  arrangerUnavailable,
  buildThread,
  lengthChip,
  openQuestionId,
  pendingAssistant,
  tryAnotherText,
  undoTarget,
} from '../arranger-chat-helpers';
import { message, proposal, session, songMap } from './arrangeFixtures';

describe('modes + copy', () => {
  it('maps the switch to the wire modes', () => {
    expect(MODE_WIRE).toEqual({ Concise: 'concise', Normal: 'qa', Teach: 'teach' });
  });
  it('words Try another exactly', () => {
    expect(tryAnotherText(3)).toBe('Try another arrangement, meaningfully different from proposal 3.');
  });
});

describe('history', () => {
  const p1 = proposal({ id: 'p1', ordinal: 1 });
  const p2 = proposal({ id: 'p2', ordinal: 2 });
  const p3 = proposal({ id: 'p3', ordinal: 3, parentId: 'p1' });

  it('Undo goes to the parent, else the previous ordinal, else the Original', () => {
    expect(undoTarget([p1, p2, p3], p3)).toBe('p1');
    expect(undoTarget([p1, p2, p3], p2)).toBe('p1');
    expect(undoTarget([p1, p2, p3], p1)).toBeNull();
    expect(undoTarget([p2], proposal({ id: 'x', ordinal: 5, parentId: 'gone' }))).toBe('p2');
  });

  it('the active card is the selection, else the newest proposal', () => {
    expect(activeProposalId([p3, p1, p2], 'p2')).toBe('p2');
    expect(activeProposalId([p3, p1, p2], null)).toBe('p3');
    expect(activeProposalId([p1], 'missing')).toBe('p1');
    expect(activeProposalId([], null)).toBeNull();
  });
});

describe('thread', () => {
  it('attaches proposals to their message and slots manual edits in by time', () => {
    const s = session({
      messages: [
        message({ id: 'u1', role: 'user', createdAt: '2026-11-24T10:00:00Z' }),
        message({ id: 'a1', role: 'assistant', proposalId: 'p1', createdAt: '2026-11-24T10:00:01Z' }),
        message({ id: 'u2', role: 'user', createdAt: '2026-11-24T10:10:00Z' }),
      ],
      proposals: [
        proposal({ id: 'p1', ordinal: 1, createdAt: '2026-11-24T10:00:02Z' }),
        proposal({ id: 'p2', ordinal: 2, source: 'user_edit', createdAt: '2026-11-24T10:05:00Z' }),
      ],
    });
    const items = buildThread(s);
    expect(items.map((i) => (i.kind === 'message' ? i.message.id : `edit:${i.proposal.id}`))).toEqual([
      'u1', 'a1', 'edit:p2', 'u2',
    ]);
    const a1 = items[1];
    expect(a1?.kind === 'message' && a1.proposal?.id).toBe('p1');
  });

  it('knows the pending turn, the failed turn and the open question', () => {
    const q = { text: 'Keep it?', answers: ['Keep it', 'Cut it'] };
    const s = session({
      messages: [
        message({ id: 'a1', role: 'assistant', question: q }),
      ],
    });
    expect(openQuestionId(s.messages)).toBe('a1');
    const answered = [...s.messages, message({ id: 'u2', role: 'user', content: 'Cut it', answerTo: 'a1' })];
    expect(answerFor(answered, 'a1')).toBe('Cut it');
    expect(openQuestionId(answered)).toBeNull();

    expect(pendingAssistant(session({ messages: [message({ id: 'x', role: 'assistant', status: 'pending' })] }))?.id).toBe('x');
    expect(arrangerUnavailable(session({ messages: [message({ id: 'x', role: 'assistant', status: 'failed' })] }))).toBe(true);
    expect(arrangerUnavailable(session({
      messages: [
        message({ id: 'x', role: 'assistant', status: 'failed' }),
        message({ id: 'y', role: 'assistant', status: 'complete' }),
      ],
    }))).toBe(false);
  });
});

describe('lengthChip', () => {
  it('uses measured seconds, never model text', () => {
    expect(lengthChip(proposal({ id: 'p', ordinal: 1 }), songMap())).toBe('7:46 → 8:14');
    expect(lengthChip(proposal({ id: 'p', ordinal: 1, stats: null, render: null }), songMap())).toBeNull();
  });
});
