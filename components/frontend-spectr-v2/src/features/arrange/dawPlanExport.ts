// Take-to-DAW helpers (PRP C11): mono-wrapping of the plan's numbers, the
// plain-text copy, and authenticated downloads of the BFF's formatted files
// (plan .md/.txt, section list, spliced render). Mirrors FilesTab's
// triggerDownload: bearer header, no credentials (the hop may 302 to R2).
import { getFreshAccessToken } from '../../api/fetcher';
import type { DawStep } from './types';

export interface TextPart {
  text: string;
  mono: boolean;
}

// Bar numbers, ranges ("97–112"), lengths ("64 → 48" splits into two runs)
// and times ("7:25"): every digit run goes in .mono (brief §10.5).
const DIGIT_RUN = /\d+(?:[–\-:.]\d+)*/g;

export function splitDigits(text: string): TextPart[] {
  const parts: TextPart[] = [];
  let last = 0;
  for (const m of text.matchAll(DIGIT_RUN)) {
    const at = m.index ?? 0;
    if (at > last) parts.push({ text: text.slice(last, at), mono: false });
    parts.push({ text: m[0], mono: true });
    last = at + m[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last), mono: false });
  return parts;
}

/** Plain-text plan for the clipboard: a header line + numbered steps with
 *  a [x] / [ ] tick each. */
export function planToText(steps: readonly DawStep[], ticked: ReadonlySet<number>, header: string): string {
  const lines = [header, ''];
  for (const st of steps) lines.push(`${ticked.has(st.n) ? '[x]' : '[ ]'} ${st.n}. ${st.text}`);
  return `${lines.join('\n')}\n`;
}

/** "Midnight Drive" → "midnight-drive" (safe download names). */
export function slugify(name: string): string {
  const s = name
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[^\w\s-]/g, '')
    .trim()
    .replace(/[\s_]+/g, '-')
    .replace(/-+/g, '-');
  return s || 'song';
}

export function exportFileName(songTitle: string, ordinal: number, kind: 'plan' | 'sections' | 'audio', ext: string): string {
  const base = `${slugify(songTitle)}-proposal-${ordinal}`;
  const tail = kind === 'plan' ? 'daw-plan' : kind === 'sections' ? 'sections' : 'arrangement';
  return `${base}-${tail}.${ext}`;
}

/** Normalise an arrangePaths value to a same-origin URL: fetcher-relative
 *  paths ("/arrange/…") get the "/api" prefix; "/api/…" paths pass through. */
export function apiUrl(path: string): string {
  return path.startsWith('/api/') ? path : `/api${path.startsWith('/') ? '' : '/'}${path}`;
}

export async function downloadArrangeFile(path: string, filename: string): Promise<void> {
  const token = await getFreshAccessToken(60);
  const headers: Record<string, string> = {};
  if (token) headers['Authorization'] = `Bearer ${token}`;
  const res = await fetch(apiUrl(path), { headers });
  if (!res.ok) throw new Error(`Download failed (${res.status})`);
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}
