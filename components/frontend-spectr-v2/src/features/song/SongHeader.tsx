import { useState } from 'react';
import type { SongDto, SongVisual } from '../../api/types';
import { CoverArt } from '../../ui/CoverArt';
import { displayScore } from './song-helpers';
import styles from './SongConsole.module.css';

interface SongHeaderProps {
  song: SongDto;
  visual?: SongVisual | null;
  hue?: number;
  onEdit: () => void;
  onAddVersion: () => void;
  onArchive: () => void;
  /** Arrange PRP B8 — open the current version in Arrange. Only passed when
   *  the arrange_enabled flag is on for this user; absent → no button. */
  onArrange?: (() => void) | undefined;
}

function fmtSaved(iso: string): string {
  try {
    return new Date(iso).toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
  } catch {
    return iso;
  }
}

export function SongHeader({ song, visual, hue, onEdit, onAddVersion, onArchive, onArrange }: SongHeaderProps) {
  const [menuOpen, setMenuOpen] = useState(false);

  const versions = song.versions ?? [];
  const cur = versions.find(v => v.isCurrent) ?? versions[0] ?? null;
  const hasScore = cur?.latestResult?.score != null;
  const scoreStr = hasScore ? String(displayScore(cur!.latestResult!.score)) : '';
  const versionCountStr = `${versions.length} version${versions.length === 1 ? '' : 's'}`;
  const savedStr = fmtSaved(song.updatedAt);

  const handleMenuToggle = () => setMenuOpen(o => !o);
  const handleArchive = () => { onArchive(); setMenuOpen(false); };

  return (
    <div className={`card ${styles.headerWrap}`}>
      {/* Cover art */}
      <div className={styles.coverWrap}>
        <CoverArt hue={hue ?? 168} visual={visual ?? null} size="fluid" ratio={1} />
      </div>

      {/* Info column */}
      <div className={styles.headerInfo}>
        <div className={styles.headerTop}>
          <div className={styles.headerTitleWrap}>
            <h1 className={styles.headerTitle}>{song.name}</h1>
          </div>
          <div className={styles.headerActions}>
            <button className="btn ghost sm" onClick={onEdit}>Edit</button>
            {onArrange && (
              <button className="btn ghost sm" onClick={onArrange}>Arrange</button>
            )}
            <button className="btn primary sm" onClick={onAddVersion}>+ Add version</button>
            <div className={styles.headerMenuWrap}>
              <button className="btn ghost sm" onClick={handleMenuToggle} style={{ padding: '5px 8px' }}>⋯</button>
              {menuOpen && (
                <div className={styles.headerMenuDropdown}>
                  <button className={styles.menuItem} onClick={handleArchive}>⊘ Archive song</button>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Pills row */}
        <div className={styles.headerPills}>
          {song.genreHint && <span className="pill cyan">{song.genreHint}</span>}
          <span className="pill" style={{ color: 'var(--text-2)' }}>{versionCountStr}</span>
          {hasScore && (
            <span className="pill">
              <span className="mono" style={{ color: 'var(--text)' }}>{scoreStr}</span>
              <span style={{ color: 'var(--muted)' }}>/100</span>
            </span>
          )}
          {song.updatedAt && (
            <span className="pill" style={{ color: 'var(--muted)' }}>◷ {savedStr} saved</span>
          )}
        </div>

        {/* Tags row */}
        {song.tags && song.tags.length > 0 && (
          <div className={styles.headerTags}>
            {song.tags.map(tag => (
              <span key={tag.id} className="pill" style={{ color: 'var(--text-2)' }}>
                #{tag.name}
              </span>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
