// @vitest-environment jsdom
import { act, renderHook } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { useProposalCursor } from '../useArrangePageData';
import { makeProposal } from './fixtures';

const p1 = makeProposal({ id: 'p1', ordinal: 1, status: 'ready' });
const p2 = makeProposal({ id: 'p2', ordinal: 2, status: 'ready' });

describe('useProposalCursor — history incl. the Original step', () => {
  it('defaults to the latest ready proposal', () => {
    const { result } = renderHook(() => useProposalCursor([p1, p2], null, null));
    expect(result.current.current?.id).toBe('p2');
    expect(result.current.canRedo).toBe(false);
  });

  it('Undo from proposal 1 lands on the Original (no proposal), Redo returns', () => {
    const { result } = renderHook(() => useProposalCursor([p1, p2], null, 'p1'));
    expect(result.current.current?.id).toBe('p1');
    expect(result.current.canUndo).toBe(true);
    act(() => result.current.undo());
    expect(result.current.current).toBeNull();
    expect(result.current.canUndo).toBe(false);
    expect(result.current.canRedo).toBe(true);
    act(() => result.current.redo());
    expect(result.current.current?.id).toBe('p1');
  });

  it('select(null) shows the Original instead of falling back to the kept proposal', () => {
    const { result } = renderHook(() => useProposalCursor([p1, p2], 'p2', null));
    expect(result.current.current?.id).toBe('p2');
    act(() => result.current.select(null));
    expect(result.current.current).toBeNull();
  });

  it('with no proposals there is nothing to undo or redo', () => {
    const { result } = renderHook(() => useProposalCursor([], null, null));
    expect(result.current.current).toBeNull();
    expect(result.current.canUndo).toBe(false);
    expect(result.current.canRedo).toBe(false);
  });
});
