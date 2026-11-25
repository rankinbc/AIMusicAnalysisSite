// Section edits on an Original block (PRP Task B5): rename (inline, opens
// focused), move the start / end by one unit, split at a unit line, mark the
// best part, lock, and the beat-grid nudge. Renames / best / lock are instant
// overlays; boundary and grid edits re-prepare the song.
import * as Popover from '@radix-ui/react-popover';
import { useState, type FormEvent } from 'react';

import { ArrangeIcon } from './arrangeIcons';
import { moveBoundary, splitAt, splitCandidates } from './sectionEdits';
import type { SongMap, SongMapSection } from './types';

import blockStyles from './SectionBlock.module.css';
import s from './ArrangeStage.module.css';

interface Props {
  map: SongMap;
  section: SongMapSection;
  index: number;
  label: string;
  onRename: (id: string, label: string) => void;
  onBoundaries: (boundaries: number[]) => void;
  onBest: (id: string | null) => void;
  onLocked: (id: string) => void;
  onNudgeGrid: () => void;
}

export function SectionEditMenu({ map, section, index, label, onRename, onBoundaries, onBest, onLocked, onNudgeGrid }: Props) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState(label);
  const unit = map.song.unit_bars;
  const last = index === map.sections.length - 1;
  const startMoves = index > 0
    ? ([-unit, unit] as const).map((d) => ({ d, b: moveBoundary(map, index, 'start', d) }))
    : [];
  const endMoves = !last
    ? ([-unit, unit] as const).map((d) => ({ d, b: moveBoundary(map, index, 'end', d) }))
    : [];
  const splits = splitCandidates(map, section);

  const submit = (e: FormEvent) => {
    e.preventDefault();
    const v = draft.trim().slice(0, 40);
    if (v && v !== label) onRename(section.id, v);
    setOpen(false);
  };
  const act = (fn: () => void) => () => { fn(); setOpen(false); };

  return (
    <Popover.Root open={open} onOpenChange={(o) => { setOpen(o); if (o) setDraft(label); }}>
      <div className={blockStyles.controls}>
        <Popover.Trigger asChild>
          <button type="button" className={blockStyles.ctl} aria-label={`Edit ${label}`} title={`Edit ${label}`}>
            <ArrangeIcon name="pencil" size={11} />
          </button>
        </Popover.Trigger>
      </div>
      <Popover.Portal>
        <Popover.Content className={s.menu} side="bottom" align="start" sideOffset={6}
          onPointerDown={(e) => e.stopPropagation()}>
          <form onSubmit={submit} className={s.menuRename}>
            <label className="label" htmlFor={`rename-${section.id}`}>Name</label>
            <input id={`rename-${section.id}`} className={s.menuInput} value={draft} maxLength={40}
              autoFocus onFocus={(e) => e.currentTarget.select()} onChange={(e) => setDraft(e.target.value)} />
            <button type="submit" className="btn sm">Rename</button>
          </form>

          {(startMoves.length > 0 || endMoves.length > 0) && (
            <div className={s.menuGroup}>
              {startMoves.length > 0 && (
                <div className={s.menuLine}>
                  <span className={s.menuKey}>Start <span className="mono">bar {section.start_bar + 1}</span></span>
                  {startMoves.map(({ d, b }) => (
                    <button key={d} type="button" className="btn sm ghost" disabled={!b}
                      onClick={act(() => b && onBoundaries(b))}>
                      <span className="mono">{d < 0 ? `−${-d}` : `+${d}`}</span>
                    </button>
                  ))}
                </div>
              )}
              {endMoves.length > 0 && (
                <div className={s.menuLine}>
                  <span className={s.menuKey}>End <span className="mono">bar {section.start_bar + section.bars}</span></span>
                  {endMoves.map(({ d, b }) => (
                    <button key={d} type="button" className="btn sm ghost" disabled={!b}
                      onClick={act(() => b && onBoundaries(b))}>
                      <span className="mono">{d < 0 ? `−${-d}` : `+${d}`}</span>
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}

          {splits.length > 0 && (
            <div className={s.menuGroup}>
              <span className={s.menuKey}>Split at bar</span>
              <div className={s.menuSplits}>
                {splits.map((bar) => (
                  <button key={bar} type="button" className="btn sm ghost"
                    onClick={act(() => { const b = splitAt(map, bar); if (b) onBoundaries(b); })}>
                    <span className="mono">{bar + 1}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className={s.menuGroup}>
            <button type="button" className="btn sm ghost" aria-pressed={section.best}
              onClick={act(() => onBest(section.best ? null : section.id))}>
              <ArrangeIcon name={section.best ? 'starFill' : 'star'} size={12} />
              {section.best ? 'Best part ✓' : 'Mark as the best part'}
            </button>
            <button type="button" className="btn sm ghost" aria-pressed={section.locked}
              onClick={act(() => onLocked(section.id))}>
              <ArrangeIcon name="lock" size={12} />
              {section.locked ? 'Locked · keep as is' : 'Lock (keep as is)'}
            </button>
            <button type="button" className="btn sm ghost" onClick={act(onNudgeGrid)}>
              Nudge the beat grid…
            </button>
          </div>
          <p className={s.menuNote}>
            Moving or splitting re-reads the song; names, best and lock apply at once.
          </p>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}
