// Task G6 (item 5) — arrangement_status === 'unavailable' is a real,
// expected terminal state for most production tracks (no .als / too short
// for structure detection), not a missing-data default. Before this fix the
// phase-7 row fell through to the default branch and showed "Grade —" (an
// N/A grade pill) instead of an honest "not assessed" message.
import { describe, expect, it } from 'vitest';

import type { FinalJson } from '../../../../api/types';
import { derivePhaseRows } from '../analysisModalData';

function finalJsonWithPhase7(data: Record<string, unknown>): FinalJson {
  return {
    phases: [{ phase: 7, status: 'ok', data }],
  } as unknown as FinalJson;
}

describe('derivePhaseRows — phase 7 (arrangement)', () => {
  it('pending: says it runs in the background and does not hold up the report', () => {
    const phase7 = derivePhaseRows(finalJsonWithPhase7({ arrangement_status: 'pending' })).find(
      (r) => r.phase === 7,
    );
    expect(phase7?.pending).toBe(true);
    expect(phase7?.detail).toBe('Mapping song structure — can take a few minutes');
    expect(phase7?.note).toContain('doesn’t hold up your report');
  });

  it('unavailable: terminal, no grade, and never blames the track', () => {
    const rows = derivePhaseRows(finalJsonWithPhase7({ arrangement_status: 'unavailable' }));
    const phase7 = rows.find((r) => r.phase === 7);
    expect(phase7?.detail).toBe('Structure mapping not available');
    expect(phase7?.note).toContain('isn’t available on this server');
    expect(`${phase7?.detail} ${phase7?.note}`).not.toMatch(/couldn’t detect|clear structure/i);
    expect(phase7?.unavailable).toBe(true);
    expect(phase7?.pending).toBeUndefined();
    expect(phase7?.kv).toEqual([]);
    expect(phase7?.detail).not.toMatch(/grade/i);
    expect(phase7?.detail).not.toContain('N/A');
    expect(phase7?.detail).not.toContain('—');
  });

  it('failed: terminal (no spinner), copy by typed code', () => {
    const p7 = (code?: string) =>
      derivePhaseRows(
        finalJsonWithPhase7({
          arrangement_status: 'failed',
          ...(code ? { arrangement_error_code: code } : {}),
        }),
      ).find((r) => r.phase === 7);
    expect(p7()?.detail).toBe('Couldn’t map structure');
    expect(p7()?.unavailable).toBe(true);
    expect(p7()?.pending).toBeUndefined();
    expect(p7('too_long')?.detail).toBe('Track too long for structure mapping here');
    expect(p7('out_of_memory')?.detail).toBe('Structure mapping ran out of memory');
    expect(p7('timeout')?.detail).toBe('Structure mapping took too long');
    expect(p7('error')?.detail).toBe('Couldn’t map structure');
    expect(p7('something_new')?.detail).toBe('Couldn’t map structure');
  });

  it('failed: the server reason string is NEVER rendered (old rows hold paths / exception text)', () => {
    const leak = 'RuntimeError: C:/data/audio/u1/track.wav docker exit 137';
    const phase7 = derivePhaseRows(
      finalJsonWithPhase7({ arrangement_status: 'failed', arrangement_error: leak }),
    ).find((r) => r.phase === 7);
    const text = JSON.stringify(phase7);
    expect(text).not.toContain('RuntimeError');
    expect(text).not.toContain('track.wav');
    expect(text).not.toContain('137');
  });

  it('still shows a grade when the arrangement was actually scored', () => {
    const rows = derivePhaseRows(
      finalJsonWithPhase7({ arrangement_status: 'scored', grade: 'B+', section_count: 6 }),
    );
    const phase7 = rows.find((r) => r.phase === 7);
    expect(phase7?.detail).toBe('Grade B+ · 6 sections');
  });
});
