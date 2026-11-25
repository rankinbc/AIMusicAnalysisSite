// Capability badge copy (brief §5). The badge states the TRUE asset case; in
// this PRP every case edits whole sections only, so anything richer than the
// mix carries the "part changes come next" suffix (PRP "What").
import type { Capability, SongMapSong } from './types';

export const PARTS_SUFFIX = 'part changes come next · whole sections for now';

export const MIX_ONLY_LINE =
  'This song is the mix only, so Arrange works with whole sections. Add stems or your Ableton set to change individual parts.';

export interface BadgeCopy {
  capability: Capability;
  title: string;
  suffix: string | null;
  explain: string;
  links: Array<'stems' | 'als'>;
}

type SongCaps = Pick<SongMapSong, 'capability' | 'stem_count' | 'track_count'>;

export function badgeCopy(song: SongCaps): BadgeCopy {
  switch (song.capability) {
    case 'stems':
      return {
        capability: 'stems',
        title: `Stems · ${song.stem_count} · hear every change`,
        suffix: PARTS_SUFFIX,
        explain: 'This version has its stems. Switching parts on and off comes next; for now Arrange moves whole sections.',
        links: ['als'],
      };
    case 'als':
      return {
        capability: 'als',
        title: `Ableton set · ${song.track_count} tracks · add stems to hear parts`,
        suffix: PARTS_SUFFIX,
        explain: 'This version has its Ableton set. Part changes come next; for now Arrange moves whole sections, cut from the mix.',
        links: ['stems'],
      };
    case 'als_stems':
      return {
        capability: 'als_stems',
        title: 'Ableton set + stems · hear every change',
        suffix: PARTS_SUFFIX,
        explain: 'The best case: your Ableton set and its stems. Part changes come next; for now Arrange moves whole sections.',
        links: [],
      };
    case 'mix_only':
    default:
      return {
        capability: 'mix_only',
        title: 'Mix only · whole sections',
        suffix: null,
        explain: 'This version is the mix only, so Arrange reorders, shortens, extends and repeats whole sections, spliced on bar lines.',
        links: ['stems', 'als'],
      };
  }
}

export const WHOLE_SECTIONS_EXPLAIN =
  'The beat grid on this mix is weak, so proposals use whole sections only, never part of one. Nudging the grid can fix it.';
