// Read-only proportional strip of a song's sections (Structure card,
// narrow-screen note). The interactive stage rows build on the same
// SectionStrip.module.css classes via kindClass().
import type { SongMap } from './types';
import { kindClass, sectionHover } from './sectionKinds';

import styles from './SectionStrip.module.css';

interface Props {
  map: SongMap;
  compact?: boolean;
  /** Section ids to highlight as "worth a look" (yellow ring). */
  flagged?: ReadonlySet<string>;
}

export function SectionStrip({ map, compact = false, flagged }: Props) {
  return (
    <div className={styles.strip} role="list" aria-label="Sections">
      {map.sections.map((s) => {
        const cls = [styles.block, compact ? styles.compact : '', kindClass(s.kind_guess),
          flagged?.has(s.id) ? styles.flag : ''].filter(Boolean).join(' ');
        return (
          <div key={s.id} role="listitem" className={cls} style={{ flex: `${s.bars} 1 0` }}
            title={sectionHover(map, s)}>
            <span className={styles.name}>{s.label}</span>
            <span className={`mono ${styles.bars}`}>{s.bars}</span>
          </div>
        );
      })}
    </div>
  );
}

export function SectionStripSkeleton({ compact = true }: { compact?: boolean }) {
  return (
    <div className={styles.strip} aria-hidden="true">
      {[2, 4, 3, 5].map((f, i) => (
        <div key={i} className={`${styles.block} ${compact ? styles.compact : ''} ${styles.skeleton} ${styles.shimmer}`}
          style={{ flex: `${f} 1 0` }} />
      ))}
    </div>
  );
}
