// Shared bar ruler (brief §3): 1-indexed bar numbers on the stage's one bar
// scale, so Original, Proposal and the energy strip all read off it.
import s from './ArrangeStage.module.css';

function rulerStep(scaleBars: number): number {
  if (scaleBars <= 96) return 8;
  if (scaleBars <= 192) return 16;
  if (scaleBars <= 400) return 32;
  return 64;
}

export function BarRuler({ scaleBars }: { scaleBars: number }) {
  const step = rulerStep(scaleBars);
  const ticks: number[] = [];
  for (let b = 0; b < scaleBars; b += step) ticks.push(b);
  return (
    <div className={s.row} aria-hidden="true">
      <div className={`${s.rowLabel} label`}>bars</div>
      <div className={s.ruler}>
        {ticks.map((b) => {
          const left = (b / scaleBars) * 100;
          return (
            <span key={b} className={`mono ${s.rulerTick} ${left > 94 ? s.rulerTickEnd : ''}`}
              style={{ left: `${left}%` }}>
              {b + 1}
            </span>
          );
        })}
      </div>
    </div>
  );
}
