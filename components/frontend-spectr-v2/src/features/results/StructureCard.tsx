// The report's Structure card (brief §8, PRPs/archive/2026-11-25_arrange-m1-m3.md Task A10).
// Measured from the mix — no AI, no score, green/yellow only. Shown on every
// versioned report (not flag-gated); only its Arrange links are behind
// useArrangeEnabled(). Mounted at the end of TrackInfoTab's card stack.
import { Link } from '@tanstack/react-router';

import { useArrangeEnabled, useArrangeMap } from '../arrange/api';
import { SectionStrip, SectionStripSkeleton } from '../arrange/SectionStrip';
import type { SongMap, StructureCheck } from '../arrange/types';
import {
  STRUCTURE_ANCHOR_ID,
  checkTone,
  energyPoints,
  flaggedSectionIds,
  genreLabel,
  isTrance,
  structureCardState,
  structureSummary,
  visibleChecks,
} from './structure-card-helpers';

import s from './StructureCard.module.css';

interface StructureCardProps {
  /** The analysed version. Anon reports have none → no card. */
  versionId: string | null | undefined;
  /** Owner and not a guest: may start the prep (POST /prepare). */
  canPrepare: boolean;
}

export function StructureCard({ versionId, canPrepare }: StructureCardProps) {
  // Anon reports carry no version: render nothing and start no queries.
  if (!versionId) return null;
  return <VersionedStructureCard versionId={versionId} canPrepare={canPrepare} />;
}

function VersionedStructureCard({ versionId, canPrepare }: { versionId: string; canPrepare: boolean }) {
  const mapQ = useArrangeMap(versionId, { autoPrepare: canPrepare });
  const arrangeEnabled = useArrangeEnabled();

  const dto = mapQ.data;
  const state = structureCardState(dto);
  if (state === 'hidden') return null;

  if (state === 'detecting') {
    return (
      <section id={STRUCTURE_ANCHOR_ID} className={`card ${s.card}`} aria-busy="true" data-state="detecting">
        <div className="card-hd">
          <span className="t"><span className="led" />Structure</span>
          <span className="meta">Detecting sections…</span>
        </div>
        <div className={s.body}>
          <SectionStripSkeleton compact />
          <div className={s.skelLine} />
          <div className={`${s.skelLine} ${s.skelShort}`} />
        </div>
      </section>
    );
  }

  if (state === 'empty' || !dto?.songMap) {
    return (
      <section id={STRUCTURE_ANCHOR_ID} className={`card ${s.card} ${s.emptyCard}`} data-state="empty">
        <span className={`${s.dot} ${s.dotMuted}`} aria-hidden="true" />
        <span className={s.emptyTitle}>Structure</span>
        <span className={s.emptyNote}>No clear sections found in this mix.</span>
      </section>
    );
  }

  return (
    <ReadyCard map={dto.songMap} versionId={versionId} arrangeEnabled={arrangeEnabled} />
  );
}

function ReadyCard({ map, versionId, arrangeEnabled }: { map: SongMap; versionId: string; arrangeEnabled: boolean }) {
  const trance = isTrance(map);
  const checks = visibleChecks(map);
  const flagged = flaggedSectionIds(map);
  const sum = structureSummary(map);
  const points = energyPoints(map.energy_bars ?? []);

  return (
    <section id={STRUCTURE_ANCHOR_ID} className={`card ${s.card}`} data-state="ready" aria-label="Structure">
      <div className="card-hd">
        <span className="t"><span className="led" />Structure</span>
        <span className="meta">
          {trance ? (
            <>
              <span className="mono">{sum.time}</span> · <span className="mono">{sum.bars}</span> bars ·{' '}
              <span className="mono">{sum.sections}</span> sections
            </>
          ) : (
            <>
              {genreLabel(map)} · <span className="mono">{checks.length}</span> checks
            </>
          )}
        </span>
      </div>

      <div className={s.body}>
        {/* Phone: the strip keeps a readable width and scrolls sideways. */}
        <div className={s.stripScroll}>
          <div className={s.stripInner}>
            <SectionStrip map={map} compact flagged={flagged} />
            {points && (
              <svg className={s.energy} viewBox="0 0 1000 40" preserveAspectRatio="none" role="img"
                aria-label="Energy across the track">
                <polyline points={points} fill="none" stroke="var(--cyan)" strokeWidth="1.8"
                  vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
              </svg>
            )}
          </div>
        </div>
      </div>

      {checks.length > 0 && (
        <ul className={s.rows} aria-label="Arrangement checks">
          {checks.map((c) => (
            <CheckRow key={c.id} check={c} versionId={versionId} arrangeEnabled={arrangeEnabled} />
          ))}
        </ul>
      )}

      {!trance && (
        <p className={s.genreNote}>
          Length and contrast ranges are tuned for trance, so they&rsquo;re hidden for this genre.
        </p>
      )}

      <div className={s.foot}>
        <span className={`mono ${s.footNote}`}>measured from the mix · no AI · no score</span>
        {arrangeEnabled && (
          <Link to="/arrange/$versionId" params={{ versionId }} search={{}} className={`btn primary sm ${s.openBtn}`}>
            Open in Arrange ↗
          </Link>
        )}
      </div>
    </section>
  );
}

function CheckRow({ check, versionId, arrangeEnabled }: { check: StructureCheck; versionId: string; arrangeEnabled: boolean }) {
  const tone = checkTone(check);
  const fix = tone === 'yellow' && arrangeEnabled && check.fix_request ? check.fix_request : null;
  return (
    <li className={s.row} data-tone={tone}>
      <span className={`${s.dot} ${tone === 'yellow' ? s.dotYellow : s.dotGreen}`}
        aria-label={tone === 'yellow' ? 'worth a look' : 'fine'} role="img" />
      <span className={s.name}>{check.name}</span>
      <span className={`mono ${s.value}`}>
        {check.approx ? '≈ ' : ''}
        {check.value}
      </span>
      <span className={s.note}>{check.note}</span>
      <span className={s.fixCell}>
        {fix && (
          <Link to="/arrange/$versionId" params={{ versionId }} search={{ ask: fix }} className={`mono ${s.fixLink}`}>
            Fix in Arrange ↗
          </Link>
        )}
      </span>
    </li>
  );
}
