// Energy strip (brief §4.2): the Original's per-bar energy as a muted line and
// the Proposal's in --cyan, both on the stage's one bar scale
// (= max(original, proposal) bars) so a dip lines up with its block.
import type { CutPiece } from './types';

import s from './ArrangeStage.module.css';

const H = 64;

function points(values: number[]): string {
  return values
    .map((v, i) => `${(i + 0.5).toFixed(2)},${(H - 4 - Math.max(0, Math.min(1, v)) * (H - 10)).toFixed(2)}`)
    .join(' ');
}

/** Per-bar energy of a proposal, read from the original bars each piece plays. */
function proposalEnergy(energyBars: number[], pieces: CutPiece[]): number[] {
  const out: number[] = [];
  for (const p of pieces) {
    for (let k = 0; k < p.bars; k++) out.push(energyBars[p.src_bar + k] ?? 0);
  }
  return out;
}

interface Props {
  energyBars: number[];
  scaleBars: number;
  pieces: CutPiece[] | null;
}

export function EnergyStrip({ energyBars, scaleBars, pieces }: Props) {
  const prop = pieces && pieces.length > 0 ? proposalEnergy(energyBars, pieces) : null;
  const w = Math.max(1, scaleBars);
  return (
    <div className={s.row}>
      <div className={`${s.rowLabel} label`}>energy</div>
      <svg className={s.energy} viewBox={`0 0 ${w} ${H}`} preserveAspectRatio="none" role="img"
        aria-label={prop ? 'Energy of the original and the proposal' : 'Energy of the original'}>
        <line x1="0" y1={H - 1} x2={w} y2={H - 1} className={s.energyBase} vectorEffect="non-scaling-stroke" />
        {energyBars.length > 0 && (
          <polyline points={points(energyBars)} className={s.energyOrig} vectorEffect="non-scaling-stroke" />
        )}
        {prop && <polyline points={points(prop)} className={s.energyProp} vectorEffect="non-scaling-stroke" />}
      </svg>
    </div>
  );
}
