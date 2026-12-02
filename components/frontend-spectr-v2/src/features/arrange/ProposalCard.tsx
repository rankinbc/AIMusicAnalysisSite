// A proposal as a card in the Arranger thread (brief §4.4 / §4.7, PRP C6).
// The active card shows the summary, the measured length + change chips,
// a Why? disclosure and Keep / Try another / Undo. Older cards collapse to a
// dimmed one-line row the user can click to return to that step.
import { useId, useState } from 'react';

import { hardFindings, lengthChip, proposalSeconds, softFindings } from './arranger-chat-helpers';
import { fmtTime } from './sectionKinds';
import type { ProposalDto, SongMap } from './types';

import s from './ProposalCard.module.css';

export interface ProposalCardProps {
  proposal: ProposalDto;
  songMap: SongMap | null;
  kept: boolean;
  /** The step the stage is showing — full card. Others render compact. */
  active: boolean;
  /** A message is in flight: Try another is disabled. */
  busy: boolean;
  /** Undo has somewhere to go (a parent, an earlier proposal or the Original). */
  canUndo: boolean;
  keepPending?: boolean;
  onKeep: () => void;
  onTryAnother: () => void;
  onUndo: () => void;
  onSelect: () => void;
  /** Seam Reel: places this proposal differs from the original's flow. */
  changeCount?: number;
  onHearChanges?: (() => void) | undefined;
}

export function ProposalCard(props: ProposalCardProps) {
  return props.active ? <FullCard {...props} /> : <CompactRow {...props} />;
}

function CompactRow({ proposal: p, songMap, kept, onSelect }: ProposalCardProps) {
  const len = proposalSeconds(p, songMap);
  const title = p.changes[0]?.label ?? p.summary;
  return (
    <button type="button" className={s.compact} onClick={onSelect} data-testid={`proposal-compact-${p.ordinal}`}
      aria-label={`Show proposal ${p.ordinal}`}>
      <span className={s.compactTitle}>
        Proposal <span className="mono">{p.ordinal}</span>
        {title ? ` · ${title}` : ''}
      </span>
      {kept && <span className={`pill green ${s.keptPill}`}>kept</span>}
      <span className={`mono ${s.compactMeta}`}>
        {len != null ? fmtTime(len) : '—'}
        {p.stats ? ` · ${p.stats.sections_changed} changed` : ''}
      </span>
    </button>
  );
}

function FullCard({
  proposal: p, songMap, kept, busy, canUndo, keepPending = false, onKeep, onTryAnother, onUndo,
  changeCount = 0, onHearChanges,
}: ProposalCardProps) {
  const [whyOpen, setWhyOpen] = useState(false);
  const whyId = useId();
  const len = lengthChip(p, songMap);
  const hard = hardFindings(p);
  const soft = softFindings(p);
  const inFlight = p.status === 'pending' || p.status === 'rendering';
  const hasWhy = p.changes.length > 0 || p.findings.length > 0;

  return (
    <div className={s.card} data-status={p.status} data-testid={`proposal-card-${p.ordinal}`}
      aria-busy={inFlight || undefined}>
      <div className={s.hd}>
        <span className={`mono ${s.kicker}`}>
          PROPOSAL <span>{p.ordinal}</span>
        </span>
        {p.source === 'user_edit' && <span className={`pill ${s.editTag}`}>edited by you</span>}
        <span className={`mono ${s.keptState}`} data-kept={kept || undefined}>
          {kept ? '● kept' : 'not kept yet'}
        </span>
      </div>

      {p.status === 'pending' && (
        <div className={s.working} role="status">
          <span className={s.workingBar} aria-hidden="true" />
          Arranging…
        </div>
      )}
      {p.status === 'rendering' && (
        <div className={s.working} role="status">
          <span className={s.workingBar} aria-hidden="true" />
          Rendering your audio…
        </div>
      )}
      {p.status === 'failed' && (
        <p className={s.failed} role="status">
          {p.error ? `Couldn’t build this one: ${p.error}` : 'Couldn’t build this one.'} Try another, or undo.
        </p>
      )}

      {p.summary && <p className={s.summary}>{p.summary}</p>}

      {(len || p.stats || p.changes.length > 0) && (
        <div className={s.chips}>
          {len && <span className={`mono ${s.chip}`}>{len}</span>}
          {p.stats && (
            <span className={`mono ${s.chip}`}>
              {p.stats.sections_changed} section{p.stats.sections_changed === 1 ? '' : 's'} changed
            </span>
          )}
          {p.changes.map((c, i) => (
            <span key={`${c.label}-${i}`} className={`mono ${s.chip}`}>{c.label}</span>
          ))}
        </div>
      )}

      {hard.length > 0 && (
        <p className={`mono ${s.ruleNote}`}>{hard.map((f) => f.message).join(' · ')}</p>
      )}

      {hasWhy && (
        <div className={s.why}>
          <button type="button" className={`mono ${s.whyBtn}`} aria-expanded={whyOpen} aria-controls={whyId}
            onClick={() => setWhyOpen((o) => !o)}>
            WHY? {whyOpen ? '▾' : '▸'}
          </button>
          {whyOpen && (
            <div id={whyId} className={s.whyBody}>
              {p.changes.map((c, i) => (
                <span key={`${c.label}-${i}`}>
                  <b className="mono">{c.label}</b> — {c.reason}
                </span>
              ))}
              {hard.length === 0 && p.status !== 'failed' && (
                <span className={`mono ${s.ruleOk}`}>
                  ✓ lean section before each drop · final drop fullest · best part kept
                </span>
              )}
              {hard.map((f, i) => (
                <span key={`h-${i}`} className={`mono ${s.ruleSoft}`}>rule {f.rule}: {f.message}</span>
              ))}
              {soft.map((f, i) => (
                <span key={`s-${i}`} className={`mono ${s.ruleSoft}`}>note: {f.message}</span>
              ))}
            </div>
          )}
        </div>
      )}

      <div className={s.actions}>
        {onHearChanges && changeCount > 0 && p.status === 'ready' && (
          <button type="button" className="btn sm" onClick={onHearChanges}
            title="Plays the bars around every change, back to back (R)">
            Hear the changes · <span className="mono">{changeCount}</span>
          </button>
        )}
        <button type="button" className={`btn primary sm ${s.keepBtn}`} onClick={onKeep}
          disabled={kept || keepPending || p.status !== 'ready'}>
          {kept ? 'Kept' : 'Keep'}
        </button>
        <button type="button" className="btn sm" onClick={onTryAnother} disabled={busy}>Try another</button>
        <button type="button" className="btn sm" onClick={onUndo} disabled={!canUndo}>Undo</button>
      </div>
    </div>
  );
}
