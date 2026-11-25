import { describe, expect, it } from 'vitest';

import { apiUrl, exportFileName, planToText, slugify, splitDigits } from '../dawPlanExport';

describe('splitDigits', () => {
  it('wraps bar numbers, ranges and times as mono runs', () => {
    expect(splitDigits('Cut bars 97–112 from the breakdown: 64 → 48 at 7:25.')).toEqual([
      { text: 'Cut bars ', mono: false },
      { text: '97–112', mono: true },
      { text: ' from the breakdown: ', mono: false },
      { text: '64', mono: true },
      { text: ' → ', mono: false },
      { text: '48', mono: true },
      { text: ' at ', mono: false },
      { text: '7:25', mono: true },
      { text: '.', mono: false },
    ]);
  });

  it('leaves text without digits alone', () => {
    expect(splitDigits('Delete the intro')).toEqual([{ text: 'Delete the intro', mono: false }]);
    expect(splitDigits('')).toEqual([]);
  });
});

describe('planToText', () => {
  it('numbers the steps with their ticks', () => {
    const text = planToText([{ n: 1, text: 'Do A' }, { n: 2, text: 'Do B' }], new Set([2]), 'Song · proposal 2');
    expect(text).toBe('Song · proposal 2\n\n[ ] 1. Do A\n[x] 2. Do B\n');
  });
});

describe('file names + urls', () => {
  it('slugifies song titles safely', () => {
    expect(slugify('Midnight Drive (v4 master)!')).toBe('midnight-drive-v4-master');
    expect(slugify('***')).toBe('song');
    expect(exportFileName('Midnight Drive', 2, 'sections', 'txt')).toBe('midnight-drive-proposal-2-sections.txt');
  });

  it('prefixes fetcher-relative paths with /api once', () => {
    expect(apiUrl('/arrange/proposals/p/sections.txt')).toBe('/api/arrange/proposals/p/sections.txt');
    expect(apiUrl('/api/arrange/proposals/p/audio')).toBe('/api/arrange/proposals/p/audio');
  });
});
