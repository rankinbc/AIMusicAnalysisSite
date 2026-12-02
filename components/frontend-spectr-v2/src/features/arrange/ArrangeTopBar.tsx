// Arrange top bar (brief §3, §4.7): ← back to the song, title + version chip,
// capability badge, tempo / key / unit in .mono, history (Undo / Redo + the
// "N proposals · none kept" chip) and the primary "Take to DAW".
import { Link } from '@tanstack/react-router';

import { Icon } from '../results/Icon';
import { ArrangeIcon } from './arrangeIcons';
import { CapabilityBadge } from './CapabilityBadge';
import { keyText } from './sectionKinds';
import type { SongMap } from './types';

import s from './ArrangePage.module.css';

interface Props {
  songId: string | null;
  songTitle: string;
  versionLabel: string;
  map: SongMap | null;
  proposalCount: number;
  keptOrdinal: number | null;
  canUndo: boolean;
  canRedo: boolean;
  onUndo: () => void;
  onRedo: () => void;
  onTakeToDaw: () => void;
  takeEnabled: boolean;
  onAddStems: () => void;
  onAddAls: () => void;
}

function tempoText(t: number): string {
  return Math.abs(t - Math.round(t)) < 0.005 ? String(Math.round(t)) : t.toFixed(2);
}

export function ArrangeTopBar(p: Props) {
  const song = p.map?.song ?? null;
  return (
    <header className={s.topbar}>
      {p.songId ? (
        <Link to="/songs/$songId" params={{ songId: p.songId }} className={s.back} aria-label={`Back to ${p.songTitle}`}>
          <Icon name="back" size={14} />
        </Link>
      ) : (
        <Link to="/library" className={s.back} aria-label="Back to the library"><Icon name="back" size={14} /></Link>
      )}
      <div className={s.titleBlock}>
        <span className={`mono ${s.eyebrow}`}><span className="dot" aria-hidden="true" />ARRANGE · TRANCE FIRST</span>
        <div className={s.titleLine}>
          <h1 className={s.title}>{p.songTitle}</h1>
          <span className={`pill ${s.versionChip}`}>{p.versionLabel}</span>
        </div>
      </div>
      {song && (
        <>
          <CapabilityBadge song={song} onAddStems={p.onAddStems} onAddAls={p.onAddAls} />
          <span className={`mono ${s.facts}`}>
            {tempoText(song.tempo)} BPM{song.key ? ` · ${keyText(song.key)}` : ''} · {song.unit_bars}-bar {song.cycle_source === 'fallback' ? 'phrase' : 'cycle'}
          </span>
        </>
      )}
      <span className={s.spacer} />
      {p.proposalCount > 0 && (
        <span className={`pill ${s.historyChip}`}>
          {p.proposalCount} {p.proposalCount === 1 ? 'proposal' : 'proposals'} · {p.keptOrdinal != null ? `#${p.keptOrdinal} kept` : 'none kept'}
        </span>
      )}
      <div className={s.history} role="group" aria-label="History">
        <button type="button" className="btn sm ghost" aria-label="Undo (previous proposal)" disabled={!p.canUndo} onClick={p.onUndo}>
          <ArrangeIcon name="undo" size={14} />
        </button>
        <button type="button" className="btn sm ghost" aria-label="Redo (next proposal)" disabled={!p.canRedo} onClick={p.onRedo}>
          <ArrangeIcon name="redo" size={14} />
        </button>
      </div>
      <button type="button" className="btn primary" disabled={!p.takeEnabled} onClick={p.onTakeToDaw}>
        <Icon name="download" size={14} /> Take to DAW
      </button>
    </header>
  );
}
