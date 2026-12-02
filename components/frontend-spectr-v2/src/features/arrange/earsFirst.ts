// Ears First: abrupt ticks and soft notes stay dimmed until the proposal has
// actually been heard. "Heard" is remembered per proposal for the browser
// session only (sessionStorage — a listening state, not a preference).
export const HEARD_S = 3;
const KEY = 'spectr.arrange.heard';
const CAP = 200;

export function loadHeard(): Set<string> {
  try {
    const raw = sessionStorage.getItem(KEY);
    const ids: unknown = raw ? JSON.parse(raw) : [];
    return new Set(Array.isArray(ids) ? ids.filter((x): x is string => typeof x === 'string') : []);
  } catch {
    return new Set();
  }
}

export function markHeard(id: string): Set<string> {
  const ids = loadHeard();
  ids.delete(id);
  ids.add(id); // most recent last
  const kept = [...ids].slice(-CAP);
  try {
    sessionStorage.setItem(KEY, JSON.stringify(kept));
  } catch {
    // storage full or blocked: the state just won't survive a reload
  }
  return new Set(kept);
}
