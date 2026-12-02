// @vitest-environment jsdom
// Trust pass (PRPs/arrange-trust-and-hear-the-change.md): the pure pieces of
// the beat-quantized flip, the Seam Reel, the key map, Ears First and retry.
import { beforeEach, describe, expect, it } from 'vitest';

import { retryRequestFor, retryableMessageId } from '../arranger-chat-helpers';
import { HEARD_S, loadHeard, markHeard } from '../earsFirst';
import { nextBeatDelay } from '../positionMap';
import { clipIndexForBar, reelClips } from '../seamReel';
import { keyText } from '../sectionKinds';
import { keyAction } from '../transportKeys';
import { equalPowerCurves, reelStep } from '../abReel';
import { message, session } from './arrangeFixtures';
import { cutOf, makeMap, piecesOf } from './fixtures';

const map = makeMap();
const song = map.song;
const beat = song.bar_s / 4;

describe('nextBeatDelay', () => {
  it('lands on the next beat of the side it is leaving', () => {
    const t = song.downbeat_s + 2 * beat + 0.1 * beat;
    expect(nextBeatDelay(song, 'original', t, 0.02)).toBeCloseTo(0.9 * beat, 6);
    expect(nextBeatDelay(song, 'proposal', 2.1 * beat, 0.02)).toBeCloseTo(0.9 * beat, 6);
  });

  it('skips a beat that is closer than the measured switch latency', () => {
    const t = song.downbeat_s + 3 * beat - 0.01;
    expect(nextBeatDelay(song, 'original', t, 0.05)).toBeCloseTo(beat + 0.01, 6);
  });

  it('exactly on a beat with no lead needs no wait; a bad grid falls back to the lead', () => {
    expect(nextBeatDelay(song, 'proposal', 4 * beat, 0)).toBeCloseTo(0, 6);
    expect(nextBeatDelay({ downbeat_s: 0, bar_s: 0 }, 'original', 1, 0.03)).toBe(0.03);
  });
});

describe('equalPowerCurves', () => {
  it('keeps the summed power at 1 through the fade', () => {
    const { fadeIn, fadeOut } = equalPowerCurves(33);
    expect(fadeIn[0]).toBeCloseTo(0, 6);
    expect(fadeOut[0]).toBeCloseTo(1, 6);
    expect(fadeIn[32]).toBeCloseTo(1, 6);
    for (let i = 0; i < 33; i++) expect(fadeIn[i]! ** 2 + fadeOut[i]! ** 2).toBeCloseTo(1, 5);
  });
});

describe('reelClips', () => {
  // Intro doubled, breakdown C cut: two real joins (bar 16 and bar 64).
  const cut = cutOf(piecesOf(map, [['A', 0, 16], ['A', 0, 16], ['B', 0, 32], ['D', 0, 16], ['E', 0, 32], ['F', 0, 16]]));

  it('one clip per changed join, four bars either side; joins the original already has are skipped', () => {
    const clips = reelClips(song, cut, [
      { at_dst_bar: 64, abrupt: true } as never,
    ]);
    expect(clips.map((c) => [c.kind, c.atBar, c.startBar, c.endBar, c.abrupt])).toEqual([
      ['join', 16, 12, 20, false],
      ['join', 64, 60, 68, true],
    ]);
    expect(clipIndexForBar(clips, 64)).toBe(1);
    expect(clipIndexForBar(clips, 32)).toBe(-1);
  });

  it('an unchanged order has nothing to hear', () => {
    const same = cutOf(piecesOf(map, map.sections.map((s) => [s.id, 0, s.bars] as [string, number, number])));
    expect(reelClips(song, same)).toEqual([]);
  });

  it('a new opening and a new ending get their own clips, and close changes merge', () => {
    const c = cutOf(piecesOf(map, [['B', 0, 8], ['D', 0, 4], ['E', 0, 32]]));
    const clips = reelClips(song, c);
    // opening [0,8) + join@8 [4,12) + join@12 [8,16) merge into one clip.
    expect(clips[0]).toMatchObject({ kind: 'opening', startBar: 0, endBar: 16, bars: [0, 8, 12] });
    expect(clips[clips.length - 1]).toMatchObject({ kind: 'ending', atBar: 44, startBar: 36, endBar: 45 });
  });
});

describe('reelStep', () => {
  const r = { index: 0, count: 2, end: 10, waiting: false };
  it('plays to the clip end, then steps, then finishes', () => {
    expect(reelStep(r, 9.5, false)).toBe('continue');
    expect(reelStep(r, 10, false)).toBe('next');
    expect(reelStep({ ...r, index: 1 }, 10.2, false)).toBe('end');
  });
  it('holds still during the gap and during a flip', () => {
    expect(reelStep({ ...r, waiting: true }, 11, false)).toBe('continue');
    expect(reelStep(r, 11, true)).toBe('continue');
  });
});

describe('keyAction', () => {
  const k = (key: string, over: object = {}) =>
    keyAction({ key, typing: false, onButton: false, ...over }, { canFlip: true });

  it('maps the transport keys', () => {
    expect(k(' ')).toEqual({ t: 'toggle' });
    expect(k('a')).toEqual({ t: 'flip' });
    expect(k('R')).toEqual({ t: 'reel' });
    expect(k('[')).toEqual({ t: 'step', dir: -1 });
    expect(k(']')).toEqual({ t: 'step', dir: 1 });
    expect(k('3')).toEqual({ t: 'section', n: 3 });
  });

  it('never fires while typing, with a modifier, or on Tab', () => {
    expect(k('a', { typing: true })).toBeNull();
    expect(k('1', { typing: true })).toBeNull();
    expect(k('r', { ctrl: true })).toBeNull();
    expect(k('Tab')).toBeNull();
    expect(k('0')).toBeNull();
  });

  it('Space leaves a focused button alone; flip keys need a proposal', () => {
    expect(k(' ', { onButton: true })).toBeNull();
    expect(keyAction({ key: 'a', typing: false, onButton: false }, { canFlip: false })).toBeNull();
    expect(keyAction({ key: 'r', typing: false, onButton: false }, { canFlip: false })).toBeNull();
  });
});

describe('Ears First storage', () => {
  beforeEach(() => sessionStorage.clear());

  it('remembers heard proposals for the session and survives bad data', () => {
    expect(HEARD_S).toBeGreaterThan(0);
    expect(loadHeard().size).toBe(0);
    markHeard('p1');
    expect(markHeard('p2').has('p1')).toBe(true);
    expect([...loadHeard()]).toEqual(['p1', 'p2']);
    sessionStorage.setItem('spectr.arrange.heard', '{not json');
    expect(loadHeard().size).toBe(0);
  });
});

describe('retry', () => {
  const failed = session({
    messages: [
      message({ id: 'u1', role: 'user', content: 'club mix', mode: 'teach', createdAt: '2026-11-24T10:00:00Z' }),
      message({ id: 'a1', role: 'assistant', status: 'failed', createdAt: '2026-11-24T10:00:01Z' }),
    ],
  });

  it('re-sends the request before the failed turn, in its own mode', () => {
    expect(retryableMessageId(failed)).toBe('a1');
    expect(retryRequestFor(failed, 'a1')).toEqual({ content: 'club mix', mode: 'teach' });
  });

  it('only the latest failure can be retried', () => {
    const later = session({
      messages: [
        ...failed.messages,
        message({ id: 'u2', role: 'user', content: 'shorter', createdAt: '2026-11-24T10:01:00Z' }),
        message({ id: 'a2', role: 'assistant', status: 'complete', content: 'ok', createdAt: '2026-11-24T10:01:01Z' }),
      ],
    });
    expect(retryableMessageId(later)).toBeNull();
    expect(retryRequestFor(later, 'a1')).toBeNull();
  });

  it('a failure with no request before it has nothing to retry', () => {
    const orphan = session({ messages: [message({ id: 'a1', role: 'assistant', status: 'failed' })] });
    expect(retryRequestFor(orphan, 'a1')).toBeNull();
  });
});

describe('keyText', () => {
  it('spells the mode out', () => {
    expect(keyText('D min')).toBe('D minor');
    expect(keyText('F# maj')).toBe('F# major');
    expect(keyText('A minor')).toBe('A minor');
  });
});
