import { Link } from '@tanstack/react-router';
import { useIsFetching } from '@tanstack/react-query';
import { useState } from 'react';

import { useSongs } from '../../api/hooks';
import type { SongDto, VersionDto } from '../../api/types';
import { arrangeKeys, useArrangeEnabled } from './api';
import { fmtShortDate, sortVersionsDesc, versionStatus } from '../song/song-helpers';
import { Arranger } from '../../ui/Arranger';
import s from './ArrangePicker.module.css';

/**
 * Top-level Arrange entry (brief §2): pick a song, then one of its versions.
 * Arrange always works on ONE analysed version, so unanalysed versions are
 * listed but not openable. Behind the arrange_enabled flag. Mounted by
 * routes/_app/arrange.index.tsx (kept out of the route file so it code-splits).
 */

function currentVersion(song: SongDto): VersionDto | null {
  return song.versions.find((v) => v.isCurrent) ?? sortVersionsDesc(song.versions)[0] ?? null;
}

function isAnalyzed(v: VersionDto): boolean {
  // The songs list carries no per-version metrics, only `latestJobId` — the
  // same signal the Arrange page itself gates on.
  return v.latestJobId != null || versionStatus(v) === 'analyzed';
}

export function ArrangePickerPage() {
  const enabled = useArrangeEnabled();
  const checkingFlag = useIsFetching({ queryKey: arrangeKeys.enabled }) > 0;
  const songsQ = useSongs(enabled);
  const [openSongId, setOpenSongId] = useState<string | null>(null);

  if (!enabled) {
    return (
      <div className={s.page}>
        <Header />
        <p className={s.muted}>
          {checkingFlag ? 'Loading…' : 'Arrange isn’t switched on for your account yet.'}
        </p>
        {!checkingFlag && <Link to="/library" className="btn sm">Back to Library</Link>}
      </div>
    );
  }

  const songs = (songsQ.data ?? []).filter((song) => song.archivedAt == null && song.versions.length > 0);

  return (
    <div className={s.page}>
      <Header />
      {songsQ.isLoading && <p className={`mono ${s.muted}`}>Loading library…</p>}
      {songsQ.isError && (
        <div className={s.errorRow}>
          <p className={s.muted}>Couldn’t load your library.</p>
          <button type="button" className="btn sm" onClick={() => void songsQ.refetch()}>Retry</button>
        </div>
      )}
      {songsQ.isSuccess && songs.length === 0 && (
        <p className={s.muted}>
          No songs yet. <Link to="/library" className={s.inlineLink}>Upload a mix in your Library</Link> to arrange it.
        </p>
      )}
      {songs.length > 0 && (
        <ul className={`card ${s.list}`} aria-label="Songs">
          {songs.map((song) => (
            <SongItem key={song.id} song={song} open={openSongId === song.id}
              onToggle={() => setOpenSongId((cur) => (cur === song.id ? null : song.id))} />
          ))}
        </ul>
      )}
      <p className={`mono ${s.loopNote}`}>Start from a loop · coming later</p>
    </div>
  );
}

function Header() {
  return (
    <div className={s.header}>
      <Arranger size={40} glow={false} />
      <div>
        <h1 className={s.title}>Arrange</h1>
        <p className={s.sub}>
          Pick a song and a version. The Arranger moves your own sections around — trance first — and nothing
          changes until you keep it.
        </p>
      </div>
    </div>
  );
}

function SongItem({ song, open, onToggle }: { song: SongDto; open: boolean; onToggle: () => void }) {
  const cur = currentVersion(song);
  const versions = sortVersionsDesc(song.versions);
  return (
    <li className={s.song}>
      <button type="button" className={s.songBtn} aria-expanded={open} onClick={onToggle}>
        <span className={s.songName}>{song.name}</span>
        <span className={`mono ${s.songMeta}`}>
          {versions.length} version{versions.length === 1 ? '' : 's'}
          {cur ? ` · current v${cur.versionNumber}` : ''}
        </span>
        <span className={s.chev} aria-hidden="true">{open ? '▾' : '▸'}</span>
      </button>
      {open && (
        <ul className={s.versions} aria-label={`Versions of ${song.name}`}>
          {versions.map((v) => (
            <VersionItem key={v.id} song={song} version={v} />
          ))}
        </ul>
      )}
    </li>
  );
}

function VersionItem({ song, version }: { song: SongDto; version: VersionDto }) {
  const analyzed = isAnalyzed(version);
  return (
    <li className={s.version} data-analyzed={analyzed || undefined}>
      <span className={`mono ${s.vNum}`}>v{version.versionNumber}</span>
      <span className={s.vLabel}>
        {version.label ?? `Version ${version.versionNumber}`}
        {version.isCurrent && <span className={`pill cyan ${s.curPill}`}>current</span>}
      </span>
      <span className={`mono ${s.vDate}`}>{fmtShortDate(version.createdAt)}</span>
      {analyzed ? (
        <Link to="/arrange/$versionId" params={{ versionId: version.id }} search={{}} className="btn primary sm">
          Arrange ↗
        </Link>
      ) : (
        <span className={s.needs}>
          Arrange needs this version&rsquo;s analysis first ·{' '}
          <Link to="/songs/$songId" params={{ songId: song.id }} className={s.inlineLink}>open the song</Link>
        </span>
      )}
    </li>
  );
}
