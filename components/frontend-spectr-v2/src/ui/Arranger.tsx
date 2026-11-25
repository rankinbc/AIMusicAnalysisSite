import { useId } from 'react';

import { useReducedMotion } from '../hooks/useReducedMotion';

/**
 * The Arranger — the Arrange page's mascot, a sibling of `<Coach />` in a
 * neon dark blue (#2f6bff) with a violet side. Ported from the mockup
 * `PRPs/arrange/SPECTR Arrange — UI mockups-project/Arranger.dc.html`.
 * The visor dots pulse (SMIL) unless the user prefers reduced motion; with
 * `thinking` they pulse faster.
 */
interface ArrangerProps {
  /** Rendered width/height in px (square). */
  size?: number;
  /** Outer neon drop-shadow. */
  glow?: boolean;
  /** Faster visor pulse while the Arranger is working. */
  thinking?: boolean;
}

const BLUE = '#2f6bff';
const VIOLET = '#a78bfa';
const VISOR_DOTS: { cx: number; fill: string }[] = [
  { cx: 25, fill: BLUE },
  { cx: 31, fill: BLUE },
  { cx: 37, fill: BLUE },
  { cx: 43, fill: VIOLET },
  { cx: 49, fill: BLUE },
  { cx: 55, fill: BLUE },
];

export function Arranger({ size = 64, glow = true, thinking = false }: ArrangerProps) {
  const reduceMotion = useReducedMotion();
  const uid = useId().replace(/:/g, '');
  const helmet = `arr-helmet-${uid}`;
  const visor = `arr-visor-${uid}`;
  const cheek = `arr-cheek-${uid}`;
  const dur = thinking ? 0.6 : 1.2;

  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 80 80"
      role="img"
      aria-label="The Arranger"
      style={{
        display: 'block',
        filter: glow ? 'drop-shadow(0 0 18px rgba(47,107,255,0.4))' : 'none',
      }}
    >
      <defs>
        <linearGradient id={helmet} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#151f3d" />
          <stop offset="0.5" stopColor="#0d1427" />
          <stop offset="1" stopColor="#070a12" />
        </linearGradient>
        <linearGradient id={visor} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor={VIOLET} />
          <stop offset="0.5" stopColor={BLUE} />
          <stop offset="1" stopColor={BLUE} stopOpacity="0.5" />
        </linearGradient>
        <radialGradient id={cheek} cx="0.5" cy="0.5" r="0.5">
          <stop offset="0" stopColor={BLUE} stopOpacity="0.5" />
          <stop offset="1" stopColor={BLUE} stopOpacity="0" />
        </radialGradient>
      </defs>
      <path d="M9 34 C9 7 71 7 71 34" fill="none" stroke="rgba(47,107,255,0.6)" strokeWidth="1.8" strokeLinecap="round" />
      <rect x="36" y="6" width="8" height="3.5" rx="1" fill="#11192a" stroke="rgba(47,107,255,0.6)" strokeWidth="0.8" />
      <circle cx="40" cy="7.75" r="1" fill={BLUE}>
        {!reduceMotion && <animate attributeName="opacity" values="0.4;1;0.4" dur="1.4s" repeatCount="indefinite" />}
      </circle>
      <path
        d="M16 22 Q16 15 23 15 L57 15 Q64 15 64 22 L66 46 Q66 59 55 65 L40 70 L25 65 Q14 59 14 46 Z"
        fill={`url(#${helmet})`}
        stroke="rgba(47,107,255,0.5)"
        strokeWidth="1.4"
        strokeLinejoin="round"
      />
      <circle cx="25" cy="20.5" r="1.2" fill="rgba(47,107,255,0.7)" />
      <circle cx="55" cy="20.5" r="1.2" fill="rgba(47,107,255,0.7)" />
      <rect x="3" y="30" width="11" height="21" rx="2.5" fill="#11192a" stroke="rgba(47,107,255,0.55)" strokeWidth="1.1" />
      <circle cx="8.5" cy="40.5" r="3.6" fill="none" stroke="rgba(47,107,255,0.45)" strokeWidth="0.8" />
      <circle cx="8.5" cy="40.5" r="1.6" fill={BLUE} />
      <rect x="66" y="30" width="11" height="21" rx="2.5" fill="#11192a" stroke="rgba(167,139,250,0.55)" strokeWidth="1.1" />
      <circle cx="71.5" cy="40.5" r="3.6" fill="none" stroke="rgba(167,139,250,0.45)" strokeWidth="0.8" />
      <circle cx="71.5" cy="40.5" r="1.6" fill={VIOLET} />
      <rect x="17" y="28" width="46" height="17" rx="5" fill="#050a1a" stroke={`url(#${visor})`} strokeWidth="1.4" />
      {VISOR_DOTS.map((d, i) => (
        <circle key={d.cx} cx={d.cx} cy="36.5" r="2" fill={d.fill} opacity={reduceMotion ? 0.8 : undefined}>
          {!reduceMotion && (
            <animate
              attributeName="opacity"
              values="0.3;1;0.3"
              dur={`${dur}s`}
              begin={`${(i * dur) / 6}s`}
              repeatCount="indefinite"
            />
          )}
        </circle>
      ))}
      <ellipse cx="21" cy="52" rx="3" ry="3.4" fill={`url(#${cheek})`} />
      <ellipse cx="59" cy="52" rx="3" ry="3.4" fill={`url(#${cheek})`} />
      <rect x="30" y="53" width="20" height="8" rx="4" fill="#050a1a" stroke="rgba(47,107,255,0.4)" strokeWidth="0.9" />
      {[34, 38, 42, 46].map((cx) => (
        <circle key={cx} cx={cx} cy="57" r="0.9" fill="rgba(47,107,255,0.7)" />
      ))}
      <circle cx="40" cy="66.5" r="1.3" fill="rgba(47,107,255,0.8)" />
    </svg>
  );
}
