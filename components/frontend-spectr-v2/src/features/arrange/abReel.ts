// Pure pieces of the A/B player's Seam Reel and crossfade (useAbPlayer.ts).
export interface ReelClipS { startS: number; endS: number }
export interface Reel {
  clips: ReelClipS[];
  index: number;
  end: number;
  waiting: boolean;
  timer: ReturnType<typeof setTimeout> | null;
}

/** Sine/cosine gain curves for an equal-power crossfade (in² + out² = 1). */
export function equalPowerCurves(n = 64): { fadeIn: Float32Array; fadeOut: Float32Array } {
  const fadeIn = new Float32Array(n);
  const fadeOut = new Float32Array(n);
  for (let i = 0; i < n; i++) {
    const x = (i / (n - 1)) * (Math.PI / 2);
    fadeIn[i] = Math.sin(x);
    fadeOut[i] = Math.cos(x);
  }
  return { fadeIn, fadeOut };
}

/** What the reel does at audible time `t`: keep playing, step to the next
 *  clip, or finish. Pure, so the timing rule is testable. */
export function reelStep(
  reel: { index: number; count: number; end: number; waiting: boolean }, t: number, flipping: boolean,
): 'continue' | 'next' | 'end' {
  if (reel.waiting || flipping || t < reel.end - 0.01) return 'continue';
  return reel.index + 1 < reel.count ? 'next' : 'end';
}
