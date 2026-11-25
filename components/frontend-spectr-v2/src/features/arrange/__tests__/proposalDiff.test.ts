import { describe, expect, it } from 'vitest';

import { diffProposal, lisIndices, piecesFromOrder, proposalPieces } from '../proposalDiff';
import { cutOf, identityOrder, makeMap, makeProposal, piecesOf } from './fixtures';

const map = makeMap();
const ids = (xs: Iterable<string>) => [...xs].sort();

describe('lisIndices', () => {
  it('returns one longest increasing subsequence', () => {
    const v = [0, 16, 96, 48, 80, 128];
    expect([...lisIndices(v)].sort((a, b) => a - b)).toEqual([0, 1, 3, 4, 5]);
    expect(lisIndices([]).size).toBe(0);
  });
});

describe('diffProposal — change markers', () => {
  it('identity order: no markers, nothing cut', () => {
    const d = diffProposal(map, piecesFromOrder(map, identityOrder(map)));
    expect(d.blocks.every((b) => !b.changed && b.note === null)).toBe(true);
    expect(d.cut.size).toBe(0);
    expect(d.sectionsChanged).toBe(0);
    expect(d.totalBars).toBe(144);
  });

  it('lengthened: a repeated intro reads as one block "+16"', () => {
    const d = diffProposal(map, piecesOf(map, [['A', 0, 16], ['A', 0, 16], ['B', 0, 32]]));
    expect(d.blocks[0]).toMatchObject({ bars: 32, delta: 16, note: '+16', changed: true, pieceIndices: [0, 1] });
  });

  it('shortened: a partial from the start reads "−16"', () => {
    const d = diffProposal(map, piecesOf(map, [['A', 0, 16], ['E', 0, 16]]));
    expect(d.blocks[1]).toMatchObject({ delta: -16, note: '−16', reused: false });
  });

  it('reused: a second appearance says where it plays from', () => {
    const d = diffProposal(map, piecesOf(map, [['D', 0, 16], ['E', 0, 32], ['D', 0, 16], ['E', 0, 32]]));
    const again = d.blocks[2]!;
    expect(again.reused).toBe(true);
    expect(again.note).toBe('from 81–96');
    expect(again.hover).toContain('plays as at bars 81–96');
  });

  it('reused: an offset bar range is "from bars a–b"', () => {
    const d = diffProposal(map, piecesOf(map, [['A', 0, 16], ['E', 16, 16]]));
    expect(d.blocks[1]).toMatchObject({ reused: true, note: 'from 113–128' });
  });

  it('moved: only the section that jumped is marked (LIS)', () => {
    const d = diffProposal(map, piecesOf(map, [['A', 0, 16], ['B', 0, 32], ['E', 0, 32], ['C', 0, 32], ['D', 0, 16], ['F', 0, 16]]));
    expect(d.blocks.filter((b) => b.moved).map((b) => b.section.id)).toEqual(['E']);
  });

  it('cut: unused sections go on the Original row as cut', () => {
    const d = diffProposal(map, piecesOf(map, [['A', 0, 16], ['B', 0, 32], ['D', 0, 16], ['E', 0, 32]]));
    expect(ids(d.cut)).toEqual(['C', 'F']);
    expect(d.sectionsChanged).toBe(2);
  });

  it('abrupt joins become ticks at their destination bar', () => {
    const pieces = piecesOf(map, [['A', 0, 16], ['E', 0, 32]]);
    const d = diffProposal(map, pieces, [
      { index: 0, at_dst_bar: 16, raw: 1, baseline: 0.2, excess: 0.8, abrupt: true, level_db: 9, centroid_oct: 0.4, low_db: 8 },
      { index: 1, at_dst_bar: 40, raw: 0.1, baseline: 0.1, excess: 0, abrupt: false, level_db: 0, centroid_oct: 0, low_db: 0 },
    ]);
    expect(d.abruptBars).toEqual([16]);
  });
});

describe('piecesFromOrder / proposalPieces', () => {
  it('lays an order end to end, clamping bars to the section and dropping unknown ids', () => {
    const p = piecesFromOrder(map, [
      { section: 'A', offset: 0, bars: 99 },
      { section: 'ZZ', offset: 0, bars: 8 },
      { section: 'E', offset: 8, bars: 8 },
    ]);
    expect(p).toEqual([
      { section: 'A', src_bar: 0, bars: 16, dst_bar: 0 },
      { section: 'E', src_bar: 104, bars: 8, dst_bar: 16 },
    ]);
  });

  it('prefers the cut list when it exists, else the order', () => {
    const cut = cutOf(piecesOf(map, [['B', 0, 32]]));
    expect(proposalPieces(map, makeProposal({ cutList: cut, order: identityOrder(map) }))).toBe(cut.pieces);
    expect(proposalPieces(map, makeProposal({ cutList: null, order: [{ section: 'F', offset: 0, bars: 16 }] })))
      .toEqual([{ section: 'F', src_bar: 128, bars: 16, dst_bar: 0 }]);
  });
});
