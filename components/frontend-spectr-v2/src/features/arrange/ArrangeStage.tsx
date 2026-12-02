// The arrangement stage (brief §3, §4.1–4.3, §4.6): header stats, bar ruler,
// energy strip, Original row (+ section edits), moved-block connectors, the
// Proposal row (+ manual edits) or its placeholder, the status line for rule
// notes / abrupt joins, the mix-only "no lanes" line, and the transport.
import * as Tooltip from '@radix-ui/react-tooltip';
import { useEffect, useMemo, useState } from 'react';
import { toast } from 'sonner';

import { ArrangeTransport } from './ArrangeTransport';
import { useEditProposal, usePrepEdits } from './api';
import { MIX_ONLY_LINE } from './capability';
import { GridNudgeDialog } from './GridNudgeDialog';
import { originalTimeOfBar, pieceAt, proposalTimeOfBar } from './positionMap';
import { diffProposal, proposalPieces } from './proposalDiff';
import { ProposalRow } from './ProposalRow';
import { SectionEditMenu } from './SectionEditMenu';
import { OriginalRow, RowPlayhead, StageRow } from './SectionRow';
import { fmtTime } from './sectionKinds';
import { toggleLocked } from './sectionEdits';
import { BarRuler } from './BarRuler';
import { EnergyStrip } from './EnergyStrip';
import type { CutList, OrderItem, PrepEditsBody, PrepUserEdits, ProposalDto, SongMap } from './types';
import type { ReelControls } from './ArrangeTransport';
import type { AbPlayer } from './useAbPlayer';

import s from './ArrangeStage.module.css';

interface Props {
  versionId: string;
  map: SongMap;
  userEdits: PrepUserEdits;
  proposal: ProposalDto | null;
  kept: boolean;
  /** A chat request is being arranged (no proposal row data yet, or a new one coming). */
  arranging: boolean;
  /** The selected proposal's cut list when its render is playable, else null. */
  playableCut: CutList | null;
  ab: AbPlayer;
  onSelectProposal: (id: string) => void;
  onAddStems: () => void;
  onAddAls: () => void;
  /** Ears First: the proposal hasn't been heard yet (warnings dimmed). */
  earsFirst?: boolean;
  /** Seam Reel of the playable proposal, or null. */
  reel?: ReelControls | null;
  flipOnBeat?: boolean;
  onFlipOnBeat?: ((on: boolean) => void) | undefined;
}

const errMsg = (e: unknown) => (e instanceof Error && e.message ? e.message : 'Something went wrong.');

export function ArrangeStage(p: Props) {
  const { map, proposal, ab } = p;
  const prepEdits = usePrepEdits(p.versionId);
  const editMut = useEditProposal(p.versionId);
  const [pendingRenames, setPendingRenames] = useState<Record<string, string>>({});
  const [nudgeOpen, setNudgeOpen] = useState(false);

  // Optimistic renames clear once the server overlay shows them.
  useEffect(() => {
    setPendingRenames((cur) => {
      const next = { ...cur };
      let changed = false;
      for (const sec of map.sections) {
        if (next[sec.id] != null && next[sec.id] === sec.label) { delete next[sec.id]; changed = true; }
      }
      return changed ? next : cur;
    });
  }, [map]);

  const labels = (id: string, fallback: string) => pendingRenames[id] ?? fallback;
  const pieces = useMemo(() => (proposal ? proposalPieces(map, proposal) : []), [map, proposal]);
  const diff = useMemo(
    () => (proposal && pieces.length ? diffProposal(map, pieces, proposal.render?.joinScores ?? []) : null),
    [map, pieces, proposal],
  );
  const scaleBars = Math.max(map.song.bars, diff?.totalBars ?? 0, 1);
  const pendingWork = proposal?.status === 'pending' || proposal?.status === 'rendering';
  const shimmer = p.arranging || pendingWork;
  const editable = Boolean(proposal && proposal.status === 'ready' && !editMut.isPending && !p.arranging);

  const sendPrep = (body: PrepEditsBody, onError?: () => void) =>
    prepEdits.mutate(body, { onError: (e) => { onError?.(); toast.error(errMsg(e)); } });

  const rename = (id: string, label: string) => {
    setPendingRenames((r) => ({ ...r, [id]: label }));
    sendPrep({ renames: { ...(p.userEdits.renames ?? {}), [id]: label } }, () =>
      setPendingRenames((r) => { const n = { ...r }; delete n[id]; return n; }));
  };
  const lockedNow = p.userEdits.locked ?? map.sections.filter((x) => x.locked).map((x) => x.id);

  const commitOrder = (order: OrderItem[]) => {
    if (!proposal) return;
    editMut.mutate({ proposalId: proposal.id, order }, {
      onSuccess: (r) => { if (r?.proposalId) p.onSelectProposal(r.proposalId); },
      onError: (e) => toast.error(errMsg(e)),
    });
  };

  const playOriginalBar = (bar: number) => void ab.playFrom('original', originalTimeOfBar(map.song, bar));
  const playProposalBar = (dstBar: number) => {
    if (p.playableCut) { void ab.playFrom('proposal', proposalTimeOfBar(map.song, dstBar)); return; }
    const hit = pieceAt({ pieces, total_bars: diff?.totalBars ?? 0 }, dstBar);
    if (hit) playOriginalBar(hit.piece.src_bar + (dstBar - hit.piece.dst_bar));
  };

  const side = ab.side;
  const stats = proposal?.stats ?? (diff ? {
    old_bars: map.song.bars, new_bars: diff.totalBars, old_seconds: map.song.seconds,
    new_seconds: diff.totalBars * map.song.bar_s, sections_changed: diff.sectionsChanged,
  } : null);
  const hard = proposal?.findings.filter((f) => f.kind === 'hard') ?? [];
  const soft = proposal?.findings.filter((f) => f.kind === 'soft') ?? [];
  const firstAbrupt = diff?.abruptBars[0];
  const earsFirst = Boolean(p.earsFirst && proposal);
  const byEar = (diff?.abruptBars.length ?? 0) + soft.length;
  const reel = p.reel ?? null;

  return (
    <section className={`card ${s.stage}`} aria-label="Arrangement stage">
      <div className={`card-hd ${s.hd}`}>
        <div className={s.hdLeft}>
          <span className="dot" aria-hidden="true" />
          <span className={`mono ${s.hdTitle}`}>ARRANGEMENT</span>
          {proposal && (
            <span className={`mono ${s.hdSub}`}>
              proposal {proposal.ordinal} · {p.kept ? 'kept' : 'not kept yet'}
              {proposal.source === 'user_edit' ? ' · edited by you' : ''}
            </span>
          )}
        </div>
        {stats && (
          <span className={`mono ${s.hdStats}`}>
            {fmtTime(stats.old_seconds)} → <b>{fmtTime(stats.new_seconds)}</b> · {stats.old_bars} → {stats.new_bars} bars
            · {stats.sections_changed} {stats.sections_changed === 1 ? 'section' : 'sections'} changed
          </span>
        )}
      </div>

      <Tooltip.Provider delayDuration={200}>
        <div className={s.body}>
          <BarRuler scaleBars={scaleBars} />
          <EnergyStrip energyBars={map.energy_bars} scaleBars={scaleBars} pieces={diff ? pieces : null} />
          <OriginalRow map={map} scaleBars={scaleBars} live={side === 'original'}
            dimmed={side !== 'original' && p.playableCut != null} cut={diff?.cut ?? new Set()}
            labels={(sec) => labels(sec.id, sec.label)} onPlayFrom={playOriginalBar}
            menu={(sec, i) => (
              <SectionEditMenu map={map} section={sec} index={i} label={labels(sec.id, sec.label)}
                onRename={rename}
                onBoundaries={(b) => sendPrep({ boundaries: b })}
                onBest={(id) => sendPrep({ best: id })}
                onLocked={(id) => sendPrep({ locked: toggleLocked(lockedNow, id) })}
                onNudgeGrid={() => setNudgeOpen(true)} />
            )}
            playhead={<RowPlayhead ab={ab} side={side} row="original" map={map} cut={p.playableCut} scaleBars={scaleBars} />} />

          {diff && proposal ? (
            <>
              <div className={s.row} aria-hidden="true">
                <div className={s.rowLabel} />
                <svg className={s.connectors} viewBox={`0 0 ${scaleBars} 12`} preserveAspectRatio="none">
                  {diff.blocks.filter((b) => b.moved).map((b) => (
                    <line key={b.key} x1={b.section.start_bar + b.section.bars / 2} y1={0}
                      x2={b.dstBar + b.bars / 2} y2={12} className={s.connector} vectorEffect="non-scaling-stroke" />
                  ))}
                </svg>
              </div>
              <ProposalRow map={map} scaleBars={scaleBars} diff={diff} pieces={pieces}
                live={side === 'proposal'} dimmed={side !== 'proposal'} shimmer={shimmer} editable={editable}
                labels={labels} onPlayFrom={playProposalBar} onCommitOrder={commitOrder}
                earsFirst={earsFirst} onTickClick={reel ? (bar) => reel.startAtBar(bar) : undefined}
                tag={proposal.source === 'user_edit' ? <span className={`pill ${s.editedTag}`}>edited by you</span> : null}
                playhead={p.playableCut
                  ? <RowPlayhead ab={ab} side={side} row="proposal" map={map} cut={p.playableCut} scaleBars={scaleBars} />
                  : null} />
            </>
          ) : (
            <StageRow label="PROPOSAL" accent live={false} dimmed={false}>
              <div className={`${s.placeholder} ${shimmer ? s.placeholderBusy : ''}`}>
                {shimmer ? 'Arranging…' : 'The proposal appears here. Ask the Arranger, or pick a starter on the right.'}
              </div>
            </StageRow>
          )}

          <div className={s.status} role="status" aria-live="polite">
            {editMut.isPending && <span>Saving your edit…</span>}
            {proposal?.status === 'rendering' && <span>Rendering the proposal from your mix…</span>}
            {proposal?.status === 'failed' && (
              <span className={s.statusFail}>{proposal.error ?? 'This proposal couldn’t be rendered.'}</span>
            )}
            {hard.map((f, i) => <span key={`h${i}`} className={s.statusWarn}>{f.message}</span>)}
            {earsFirst && byEar > 0 && (
              <span className={s.statusMuted}>
                {byEar} {byEar === 1 ? 'thing' : 'things'} to check by ear · they show once you&rsquo;ve listened
              </span>
            )}
            {!earsFirst && soft.map((f, i) => <span key={`s${i}`}>{f.message}</span>)}
            {!earsFirst && firstAbrupt != null && (
              <span>
                <b className={s.statusWarn}>!</b> <span className="mono">bar {firstAbrupt + 1}</span> · this jump may sound abrupt
                <span className={s.statusMuted}> · cuts are joined with a short crossfade on the downbeat</span>
              </span>
            )}
          </div>

          {map.song.capability === 'mix_only' ? (
            <div className={s.lanes}>
              <span>{MIX_ONLY_LINE}</span>
              <div className={s.lanesActions}>
                <button type="button" className="btn sm" onClick={p.onAddStems}>+ Add stems</button>
                <button type="button" className="btn sm" onClick={p.onAddAls}>+ Add Ableton set</button>
              </div>
            </div>
          ) : (
            <div className={s.lanes}>
              <span>Part lanes come next. For now Arrange moves whole sections, and every change plays from your mix.</span>
            </div>
          )}
        </div>
      </Tooltip.Provider>

      <ArrangeTransport ab={ab} map={map} cut={p.playableCut} labels={labels}
        proposalOrdinal={p.playableCut && proposal ? proposal.ordinal : null}
        reel={reel} flipOnBeat={p.flipOnBeat ?? true} onFlipOnBeat={p.onFlipOnBeat} />

      {nudgeOpen && (
        <GridNudgeDialog open onOpenChange={setNudgeOpen} map={map}
          onApply={(grid) => sendPrep({ grid })} />
      )}
    </section>
  );
}
