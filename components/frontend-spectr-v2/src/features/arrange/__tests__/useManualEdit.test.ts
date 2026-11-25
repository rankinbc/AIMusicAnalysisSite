import { describe, expect, it } from 'vitest';

import { diffProposal } from '../proposalDiff';
import { moveBoundary, splitAt, splitCandidates, toggleLocked } from '../sectionEdits';
import {
  blocksToOrder, dropIndexAt, duplicateBlock, editBlocksOf, moveBlock, removeBlock, resizeBlock, resizeLimits, snapBars,
  type EditBlock,
} from '../useManualEdit';
import { makeMap, piecesOf } from './fixtures';

const map = makeMap(); // unit_bars = 8
const A = (offset: number, bars: number) => ({ section: 'A', offset, bars });
const E = (offset: number, bars: number) => ({ section: 'E', offset, bars });

describe('snapBars', () => {
  it('rounds to the unit and clamps', () => {
    expect(snapBars(13, 8, 8, 32)).toBe(16);
    expect(snapBars(11.9, 8, 8, 32)).toBe(8);
    expect(snapBars(2, 8, 8, 32)).toBe(8);
    expect(snapBars(99, 8, 8, 32)).toBe(32);
  });
});

describe('resize (cycle snap, never past the source section)', () => {
  it('a single full section cannot grow past its own length', () => {
    expect(resizeLimits(map, [A(0, 16)])).toEqual({ min: 8, max: 16 });
    expect(resizeBlock(map, [[A(0, 16)]], 0, 40)).toEqual([[A(0, 16)]]);
  });

  it('an offset piece is limited by what is left of the section', () => {
    expect(resizeLimits(map, [E(16, 8)])).toEqual({ min: 8, max: 16 });
    expect(resizeBlock(map, [[E(16, 8)]], 0, 16)).toEqual([[E(16, 16)]]);
  });

  it('a repeated block shrinks from the end, piece by piece', () => {
    const blocks: EditBlock[] = [[A(0, 16), A(0, 16)]];
    expect(resizeLimits(map, blocks[0]!).max).toBe(32);
    expect(resizeBlock(map, blocks, 0, 24)).toEqual([[A(0, 16), A(0, 8)]]);
    expect(resizeBlock(map, blocks, 0, 9)).toEqual([[A(0, 8)]]);
  });

  it('whole units only: an off-grid target snaps', () => {
    expect(resizeBlock(map, [[E(0, 32)]], 0, 21)).toEqual([[E(0, 24)]]);
  });
});

describe('reorder / duplicate / remove', () => {
  const blocks: EditBlock[] = [[A(0, 16)], [E(0, 32)], [{ section: 'F', offset: 0, bars: 16 }]];

  it('moves a block to an insertion index', () => {
    expect(moveBlock(blocks, 0, 3).map((b) => b[0]!.section)).toEqual(['E', 'F', 'A']);
    expect(moveBlock(blocks, 2, 0).map((b) => b[0]!.section)).toEqual(['F', 'A', 'E']);
  });

  it('dropping a block onto its own place is a no-op', () => {
    expect(moveBlock(blocks, 1, 1)).toBe(blocks);
    expect(moveBlock(blocks, 1, 2)).toBe(blocks);
  });

  it('duplicates after itself and never removes the last block', () => {
    expect(duplicateBlock(blocks, 0).map((b) => b[0]!.section)).toEqual(['A', 'A', 'E', 'F']);
    expect(removeBlock(blocks, 1).map((b) => b[0]!.section)).toEqual(['A', 'F']);
    expect(removeBlock([[A(0, 16)]], 0)).toEqual([[A(0, 16)]]);
  });

  it('dropIndexAt picks the gap left of the first block whose middle is right of the pointer', () => {
    const spans = [{ dstBar: 0, bars: 16 }, { dstBar: 16, bars: 32 }, { dstBar: 48, bars: 16 }];
    expect(dropIndexAt(spans, 3)).toBe(0);
    expect(dropIndexAt(spans, 20)).toBe(1);
    expect(dropIndexAt(spans, 40)).toBe(2);
    expect(dropIndexAt(spans, 99)).toBe(3);
  });
});

describe('editBlocksOf / blocksToOrder', () => {
  it('round-trips the stage blocks back into the order the server wants', () => {
    const pieces = piecesOf(map, [['A', 0, 16], ['A', 0, 16], ['E', 8, 16]]);
    const diff = diffProposal(map, pieces);
    const eb = editBlocksOf(map, diff.blocks, pieces);
    expect(eb).toEqual([[A(0, 16), A(0, 16)], [E(8, 16)]]);
    expect(blocksToOrder(eb)).toEqual([A(0, 16), A(0, 16), E(8, 16)]);
  });
});

describe('section edits (Original row)', () => {
  it('moves a boundary by one unit but never squeezes a section below a unit', () => {
    expect(moveBoundary(map, 1, 'start', 8)).toEqual([0, 24, 48, 80, 96, 128]);
    expect(moveBoundary(map, 0, 'start', 8)).toBeNull(); // bar 0 is fixed
    expect(moveBoundary(map, 0, 'end', 8)).toEqual([0, 24, 48, 80, 96, 128]);
    expect(moveBoundary(map, 3, 'end', -16)).toBeNull(); // D would be 0 bars
    expect(moveBoundary(map, 5, 'end', 8)).toBeNull(); // last section has no end boundary
  });

  it('splits at inner unit lines only', () => {
    const c = map.sections[2]!; // C 48–80
    expect(splitCandidates(map, c)).toEqual([56, 64, 72]);
    expect(splitAt(map, 64)).toEqual([0, 16, 48, 64, 80, 96, 128]);
    expect(splitAt(map, 48)).toBeNull();
  });

  it('toggles a lock', () => {
    expect(toggleLocked(['A'], 'B')).toEqual(['A', 'B']);
    expect(toggleLocked(['A', 'B'], 'A')).toEqual(['B']);
    expect(toggleLocked(undefined, 'A')).toEqual(['A']);
  });
});
