import { describe, expect, it } from 'vitest';

import { check, mapDto, section, songMap } from '../../arrange/__tests__/arrangeFixtures';
import {
  checkTone,
  energyPoints,
  flaggedSectionIds,
  genreLabel,
  structureCardState,
  structureSummary,
  visibleChecks,
  yellowChecks,
} from '../structure-card-helpers';

describe('structureCardState', () => {
  it('is ready for a prepared map with sections', () => {
    expect(structureCardState(mapDto())).toBe('ready');
  });

  it('is detecting while the worker prepares', () => {
    expect(structureCardState(mapDto({ status: 'pending', songMap: null }))).toBe('detecting');
    expect(structureCardState(mapDto({ status: 'processing', songMap: null }))).toBe('detecting');
  });

  it('collapses to empty on failure or fewer than two sections', () => {
    expect(structureCardState(mapDto({ status: 'failed', songMap: null }))).toBe('empty');
    expect(structureCardState(mapDto({ songMap: songMap({ sections: [section({ id: 'A', bars: 128 })] }) }))).toBe('empty');
    expect(structureCardState(mapDto({ songMap: null }))).toBe('empty');
  });

  it('is hidden with no prep at all', () => {
    expect(structureCardState(null)).toBe('hidden');
    expect(structureCardState(undefined)).toBe('hidden');
  });
});

describe('checks', () => {
  it('shows every check for trance', () => {
    expect(visibleChecks(songMap()).map((c) => c.id)).toEqual([
      'phrases', 'first_drop', 'dj_intro', 'dj_outro', 'contrast', 'length',
    ]);
  });

  it('hides length + contrast outside trance', () => {
    const m = songMap({ song: { is_trance: false, genre: 'House' } });
    expect(visibleChecks(m).map((c) => c.id)).toEqual(['phrases', 'first_drop', 'dj_intro', 'dj_outro']);
    expect(genreLabel(m)).toBe('house');
    expect(genreLabel(songMap({ song: { genre: null } }))).toBe('this genre');
  });

  it('never renders a tone other than green/yellow', () => {
    const odd = { ...check({ id: 'length' }), tone: 'red' as unknown as 'green' };
    expect(checkTone(odd)).toBe('green');
    expect(yellowChecks(songMap()).map((c) => c.id)).toEqual(['phrases', 'dj_intro']);
  });

  it('flags the sections a yellow check is about', () => {
    // phrases → sections not on 16-bar lines (C=52, D=28); dj_intro → first section.
    expect([...flaggedSectionIds(songMap())].sort()).toEqual(['A', 'C', 'D']);
    const allGreen = songMap({ checks: [check({ id: 'phrases' })] });
    expect(flaggedSectionIds(allGreen).size).toBe(0);
  });
});

describe('energyPoints + summary', () => {
  it('maps 0–1 energy onto the viewBox, clamping bad values', () => {
    const pts = energyPoints([0, 1, 2, Number.NaN], 300, 40).split(' ');
    expect(pts).toEqual(['0,38', '100,2', '200,2', '300,38']);
  });

  it('handles one or zero bars', () => {
    expect(energyPoints([])).toBe('');
    expect(energyPoints([0.5], 100, 40)).toBe('0,20 100,20');
  });

  it('summarises time, bars and sections from the map', () => {
    expect(structureSummary(songMap())).toEqual({ time: '7:46', bars: 128, sections: 4 });
  });
});
