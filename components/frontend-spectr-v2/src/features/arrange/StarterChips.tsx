// Starter chips above the Arranger composer (brief §4.4). A chip SENDS its
// request right away — unlike `?ask=`, which only prefills (PRP D8).
import { STARTER_CHIPS, type StarterChip } from './arranger-chat-helpers';

import s from './ArrangerChat.module.css';

interface StarterChipsProps {
  disabled: boolean;
  onPick: (chip: StarterChip) => void;
}

export function StarterChips({ disabled, onPick }: StarterChipsProps) {
  return (
    <div className={s.chips} role="group" aria-label="Starter requests">
      {STARTER_CHIPS.map((c) => (
        <button key={c.label} type="button" className={s.chip} disabled={disabled} title={c.request}
          onClick={() => onPick(c)}>
          {c.label}
        </button>
      ))}
    </div>
  );
}
