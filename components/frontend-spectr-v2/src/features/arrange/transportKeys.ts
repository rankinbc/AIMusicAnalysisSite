// Keyboard map of the Arrange transport. Pure, so every branch is testable.
// Tab and modified keys are never captured; nothing fires while typing.
export type KeyAction =
  | { t: 'toggle' }
  | { t: 'flip' }
  | { t: 'reel' }
  | { t: 'step'; dir: -1 | 1 }
  | { t: 'section'; n: number };

export interface KeyInput {
  key: string;
  code?: string | undefined;
  meta?: boolean | undefined;
  ctrl?: boolean | undefined;
  alt?: boolean | undefined;
  /** Focus is in an input / textarea / select / contenteditable. */
  typing: boolean;
  /** Focus is on a button (Space activates it natively). */
  onButton: boolean;
}

export function keyAction(k: KeyInput, ctx: { canFlip: boolean }): KeyAction | null {
  if (k.meta || k.ctrl || k.alt || k.typing || k.key === 'Tab') return null;
  if (k.code === 'Space' || k.key === ' ') return k.onButton ? null : { t: 'toggle' };
  if (k.key === 'a' || k.key === 'A') return ctx.canFlip ? { t: 'flip' } : null;
  if (k.key === 'r' || k.key === 'R') return ctx.canFlip ? { t: 'reel' } : null;
  if (k.key === '[') return { t: 'step', dir: -1 };
  if (k.key === ']') return { t: 'step', dir: 1 };
  if (k.key.length === 1 && k.key >= '1' && k.key <= '9') return { t: 'section', n: Number(k.key) };
  return null;
}
