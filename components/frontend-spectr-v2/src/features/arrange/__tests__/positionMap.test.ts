import { describe, expect, it } from 'vitest';

import {
  originalTimeOfBar, originalToProposal, pieceAt, proposalBodySeconds, proposalTimeOfBar, proposalToOriginal, sectionAt,
} from '../positionMap';
import { cutOf, makeMap, piecesOf } from './fixtures';

const map = makeMap();
const song = map.song;
// DJ edit: intro doubled, breakdown C cut, then B D E F.
const cut = cutOf(piecesOf(map, [['A', 0, 16], ['A', 0, 16], ['B', 0, 32], ['D', 0, 16], ['E', 0, 32], ['F', 0, 16]]));

const close = (a: number, b: number) => expect(a).toBeCloseTo(b, 6);

describe('positionMap — same musical spot', () => {
  it('drop 1 ↔ drop 1: bar 5 of the drop maps both ways, not the same second', () => {
    const tOrig = originalTimeOfBar(song, 96 + 4.5);
    const tProp = originalToProposal(song, cut, tOrig);
    close(tProp, proposalTimeOfBar(song, 80 + 4.5));
    expect(Math.abs(tProp - tOrig)).toBeGreaterThan(1); // genuinely a different second
    close(proposalToOriginal(song, cut, tProp), tOrig);
  });

  it('a repeated source bar maps to its FIRST appearance', () => {
    close(originalToProposal(song, cut, originalTimeOfBar(song, 5)), proposalTimeOfBar(song, 5));
  });

  it('both appearances of a repeat map back to the same original bar', () => {
    close(proposalToOriginal(song, cut, proposalTimeOfBar(song, 4)), originalTimeOfBar(song, 4));
    close(proposalToOriginal(song, cut, proposalTimeOfBar(song, 20)), originalTimeOfBar(song, 4));
  });

  it('a cut region jumps to the start of the next surviving material', () => {
    // bar 60 is inside C (cut) → next surviving source is D (src 80) at dst 64
    close(originalToProposal(song, cut, originalTimeOfBar(song, 60)), proposalTimeOfBar(song, 64));
  });

  it('after every surviving piece → the proposal end', () => {
    const noOutro = cutOf(piecesOf(map, [['A', 0, 16], ['B', 0, 32], ['E', 0, 32]]));
    close(originalToProposal(song, noOutro, originalTimeOfBar(song, 135)), proposalBodySeconds(song, noOutro));
  });

  it('clamps the pickup and the ring-out tail', () => {
    expect(originalToProposal(song, cut, 0.1)).toBe(0); // before the downbeat
    close(proposalToOriginal(song, cut, -1), originalTimeOfBar(song, 0));
    const past = proposalToOriginal(song, cut, proposalBodySeconds(song, cut) + 2 * song.bar_s);
    expect(past).toBeLessThanOrEqual(song.seconds);
    expect(past).toBeGreaterThan(originalTimeOfBar(song, 144));
  });

  it('empty cut lists never throw', () => {
    const empty = { pieces: [], total_bars: 0 };
    expect(originalToProposal(song, empty, 10)).toBe(0);
    expect(proposalToOriginal(song, empty, 10)).toBe(10);
  });

  it('pieceAt / sectionAt find the covering piece and section', () => {
    expect(pieceAt(cut, 17)?.index).toBe(1);
    expect(pieceAt(cut, 128)).toBeNull();
    expect(sectionAt(map.sections, 97)?.id).toBe('E');
    expect(sectionAt(map.sections, -1)).toBeNull();
  });
});
