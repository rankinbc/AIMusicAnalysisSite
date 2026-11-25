// Top-bar capability badge (PRP Task B4, brief §5): states what the version
// has (mix only / stems / Ableton set / set + stems) and, in a Radix Popover,
// what Arrange can change, with links to the existing upload dialogs. A
// separate "whole sections only" pill appears when the grid is too weak for
// partial cuts (cut_mode = whole_sections).
import * as Popover from '@radix-ui/react-popover';

import { badgeCopy, WHOLE_SECTIONS_EXPLAIN } from './capability';
import type { SongMapSong } from './types';

import s from './ArrangePage.module.css';

interface Props {
  song: Pick<SongMapSong, 'capability' | 'stem_count' | 'track_count' | 'cut_mode'>;
  onAddStems: () => void;
  onAddAls: () => void;
}

export function CapabilityBadge({ song, onAddStems, onAddAls }: Props) {
  const copy = badgeCopy(song);
  const best = copy.capability === 'als_stems' || copy.capability === 'stems';
  return (
    <span className={s.badges}>
      <Popover.Root>
        <Popover.Trigger asChild>
          <button type="button" className={`pill ${best ? 'cyan' : ''} ${s.badge}`}
            data-capability={copy.capability} aria-label={`What Arrange can change: ${copy.title}`}>
            <span>{copy.title}</span>
            {copy.suffix && <span className={s.badgeSuffix}>· {copy.suffix}</span>}
          </button>
        </Popover.Trigger>
        <Popover.Portal>
          <Popover.Content className={s.popover} side="bottom" align="start" sideOffset={6}>
            <p className={s.popoverText}>{copy.explain}</p>
            {copy.suffix && <p className={`mono ${s.popoverNote}`}>{copy.suffix}</p>}
            {copy.links.length > 0 && (
              <div className={s.popoverLinks}>
                {copy.links.includes('stems') && (
                  <Popover.Close asChild>
                    <button type="button" className="btn sm" onClick={onAddStems}>+ Add stems</button>
                  </Popover.Close>
                )}
                {copy.links.includes('als') && (
                  <Popover.Close asChild>
                    <button type="button" className="btn sm" onClick={onAddAls}>+ Add Ableton set</button>
                  </Popover.Close>
                )}
              </div>
            )}
          </Popover.Content>
        </Popover.Portal>
      </Popover.Root>
      {song.cut_mode === 'whole_sections' && (
        <Popover.Root>
          <Popover.Trigger asChild>
            <button type="button" className={`pill yellow ${s.badge}`}>whole sections only</button>
          </Popover.Trigger>
          <Popover.Portal>
            <Popover.Content className={s.popover} side="bottom" align="start" sideOffset={6}>
              <p className={s.popoverText}>{WHOLE_SECTIONS_EXPLAIN}</p>
            </Popover.Content>
          </Popover.Portal>
        </Popover.Root>
      )}
    </span>
  );
}
