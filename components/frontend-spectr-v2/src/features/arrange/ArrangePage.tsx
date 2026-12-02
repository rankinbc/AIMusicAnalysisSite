// SPECTR Arrange page (PRP Phase B + C; brief §3, §9, §10). A full-width
// workspace like the Listen rack that never scrolls: top bar / stage (~70 %)
// with the transport docked under it / the Arranger chat (~30 %).
// The page fetches its own data; the route only passes the version id and
// the optional `?ask=` prefill (never auto-sent).
import { useQueryClient } from '@tanstack/react-query';
import { Link } from '@tanstack/react-router';
import { useEffect, useMemo, useState } from 'react';

import { useSong, useVersion } from '../../api/hooks';
import { AlsUploadDialog } from '../../components/AlsUploadDialog';
import { StemsUploadDialog } from '../../components/StemsUploadDialog';
import { arrangeKeys, arrangePaths, useArrangeMap, useArrangeSession } from './api';
import { ArrangerChat } from './ArrangerChat';
import { ArrangeStage } from './ArrangeStage';
import { ArrangeTopBar } from './ArrangeTopBar';
import type { ReelControls } from './ArrangeTransport';
import { loadHeard, markHeard } from './earsFirst';
import { proposalTimeOfBar } from './positionMap';
import { clipIndexForBar, reelClips } from './seamReel';
import { SectionStrip, SectionStripSkeleton } from './SectionStrip';
import { TakeToDawDialog } from './TakeToDawDialog';
import { useAbPlayer } from './useAbPlayer';
import {
  deriveView, useArrangeGate, useIsNarrow, usePrepareOnOpen, useProposalCursor, type ArrangeView,
} from './useArrangePageData';

import s from './ArrangePage.module.css';

interface Props {
  versionId: string;
  /** `?ask=` — prefills the composer; never auto-sent (PRP D8). */
  ask?: string | undefined;
  /** Optional history-cursor start (e.g. a `?p=` the route keeps). */
  initialProposalId?: string | undefined;
  /** Fires when the selected proposal changes (lets the route mirror `?p=`). */
  onSelectedProposalChange?: ((id: string | null) => void) | undefined;
}

const STARTERS = ['Club mix', 'Radio edit', 'DJ intro/outro', 'Tighten', 'Bigger last drop', 'Classic 90s structure'];

const FLIP_ON_BEAT_KEY = 'spectr.arrange.flipOnBeat';

/** A UI preference (not auth data): flips land on the next beat unless turned off. */
function readFlipOnBeat(): boolean {
  try { return localStorage.getItem(FLIP_ON_BEAT_KEY) !== '0'; } catch { return true; }
}

function writeFlipOnBeat(on: boolean) {
  try { localStorage.setItem(FLIP_ON_BEAT_KEY, on ? '1' : '0'); } catch { /* not remembered */ }
}

export function ArrangePage({ versionId, ask, initialProposalId, onSelectedProposalChange }: Props) {
  const versionQ = useVersion(versionId);
  const version = versionQ.data;
  const songId = version?.songId ?? null;
  const { data: song } = useSong(songId ?? '');
  const gate = useArrangeGate();
  const narrow = useIsNarrow();

  const versionUnanalyzed = version != null && version.latestJobId === null;
  const allowed = gate.enabled && !versionUnanalyzed;
  const mapQ = useArrangeMap(allowed ? versionId : null, { autoPrepare: false });
  const prepare = usePrepareOnOpen(versionId, mapQ, allowed);
  const sessionQ = useArrangeSession(versionId, allowed && prepare.error == null);
  const session = sessionQ.data;

  // A session read while the song was still preparing may have failed or be
  // stale — re-read it once the prep lands.
  const qc = useQueryClient();
  const mapReady = mapQ.data?.status === 'ready';
  useEffect(() => {
    if (mapReady) void qc.invalidateQueries({ queryKey: arrangeKeys.session(versionId) });
  }, [mapReady, qc, versionId]);

  const view: ArrangeView = deriveView({
    versionPending: versionQ.isPending,
    versionError: versionQ.isError,
    versionUnanalyzed,
    gateLoading: gate.loading,
    gateEnabled: gate.enabled,
    mapPending: allowed && mapQ.isPending,
    mapError: mapQ.isError,
    map: mapQ.data,
    prepareError: prepare.error,
    sessionError: sessionQ.error,
  });

  // The session's prep carries the same overlay; prefer the freshest copy.
  const prepDto = session?.prep.status === 'ready' && session.prep.songMap ? session.prep : mapQ.data ?? null;
  const map = prepDto?.status === 'ready' ? prepDto.songMap : null;

  const cursor = useProposalCursor(session?.proposals, session?.arrangement.keptProposalId ?? null, initialProposalId);
  const current = cursor.current;
  const keptId = session?.arrangement.keptProposalId ?? null;
  const kept = cursor.sorted.find((p) => p.id === keptId) ?? null;
  useEffect(() => { onSelectedProposalChange?.(current?.id ?? null); }, [current?.id, onSelectedProposalChange]);

  const playable = Boolean(current && current.status === 'ready' && current.render?.status === 'ready' && current.cutList);
  const live = view.kind === 'ready' && !narrow;
  // Ears First: which proposals have actually been heard this browser session.
  const [heard, setHeard] = useState<Set<string>>(loadHeard);
  const currentId = current?.id ?? null;
  const [flipOnBeat, setFlipOnBeat] = useState(readFlipOnBeat);
  const ab = useAbPlayer({
    map,
    cut: playable ? current!.cutList : null,
    originalUrl: live ? arrangePaths.originalAudio(versionId) : null,
    proposalUrl: live && playable ? `${arrangePaths.proposalAudio(current!.id)}?r=${current!.render!.id}` : null,
    flipOnBeat,
    onProposalHeard: () => { if (currentId) setHeard(markHeard(currentId)); },
  });
  const earsFirst = current != null && !heard.has(current.id);

  // Seam Reel of the playable proposal: the bars around each change.
  const playableCut = playable ? current!.cutList : null;
  const joinScores = current?.render?.joinScores;
  const reel = useMemo<ReelControls | null>(() => {
    if (!map || !playableCut) return null;
    const clips = reelClips(map.song, playableCut, joinScores ?? []);
    if (!clips.length) return null;
    const seconds = clips.map((c) => ({
      startS: proposalTimeOfBar(map.song, c.startBar), endS: proposalTimeOfBar(map.song, c.endBar),
    }));
    const start = (from = 0) => ab.startReel(seconds, from);
    return {
      bars: clips.map((c) => c.atBar),
      start,
      startAtBar: (bar) => { const i = clipIndexForBar(clips, bar); if (i >= 0) start(i); },
    };
  }, [map, playableCut, joinScores, ab]);

  // DEV-only live-verification seam (dead-code-eliminated in prod builds):
  // `__spectrArrangeAb.lastFlipMs()` reads the measured flip latency.
  useEffect(() => {
    if (!import.meta.env.DEV) return;
    (window as unknown as { __spectrArrangeAb?: typeof ab }).__spectrArrangeAb = ab;
  }, [ab]);

  const [stemsOpen, setStemsOpen] = useState(false);
  const [alsOpen, setAlsOpen] = useState(false);
  const [dawOpen, setDawOpen] = useState(false);
  const arranging = Boolean(session?.messages.some((m) => m.status === 'pending'));
  const dawProposal = kept ?? current;

  const songTitle = song?.name ?? '';
  const versionLabel = version ? `v${version.versionNumber}${version.label ? ` · ${version.label}` : ''}` : '';
  const nextVersionLabel = useMemo(() => {
    const nums = (song?.versions ?? []).map((v) => v.versionNumber);
    return `v${Math.max(version?.versionNumber ?? 0, ...nums) + 1}`;
  }, [song, version]);

  const retry = () => {
    if (view.kind !== 'error') return;
    if (view.retry === 'version') void versionQ.refetch();
    else if (view.retry === 'map') void mapQ.refetch();
    else if (view.retry === 'session') void sessionQ.refetch();
    else prepare.retry();
  };

  const audio = (
    <>
      <audio ref={ab.origRef} preload="auto" crossOrigin="anonymous" hidden />
      <audio ref={ab.propRef} preload="auto" crossOrigin="anonymous" hidden />
    </>
  );
  const backLink = songId
    ? <Link to="/songs/$songId" params={{ songId }} className={s.backText}>← {songTitle || 'Song'}</Link>
    : <Link to="/library" className={s.backText}>← Library</Link>;

  // ── Whole-page states ──
  if (view.kind === 'loading') return <>{audio}<LoadingShell /></>;
  if (view.kind === 'error') {
    return (
      <>{audio}
        <div className={s.notice} data-testid="arrange-error">
          {backLink}
          <h1 className={s.noticeTitle}>{view.message}</h1>
          <button type="button" className="btn primary sm" onClick={retry} disabled={prepare.inFlight}>Retry</button>
        </div>
      </>
    );
  }
  if (view.kind === 'disabled') {
    return (
      <>{audio}
        <div className={s.notice} data-testid="arrange-disabled">
          {backLink}
          <h1 className={s.noticeTitle}>Arrange isn&rsquo;t switched on for your account yet.</h1>
          <p className={s.noticeText}>It&rsquo;s rolling out slowly while we tune it on real trance tracks.</p>
        </div>
      </>
    );
  }
  if (view.kind === 'not_analyzed') {
    return (
      <>{audio}
        <div className={s.notice} data-testid="arrange-not-analyzed">
          {backLink}
          <h1 className={s.noticeTitle}>Arrange needs this version&rsquo;s analysis first</h1>
          {songId && (
            <Link to="/songs/$songId" params={{ songId }} className="btn primary sm">Open the song to start it</Link>
          )}
        </div>
      </>
    );
  }
  if (narrow) {
    return (
      <>{audio}
        <div className={s.notice} data-testid="arrange-narrow">
          {backLink}
          <h1 className={s.noticeTitle}>{songTitle} <span className={`mono ${s.noticeMeta}`}>{versionLabel}</span></h1>
          <div className={s.narrowStrip}>
            {map ? <SectionStrip map={map} compact /> : <SectionStripSkeleton />}
          </div>
          <p className={s.noticeText}>Open Arrange on a larger screen.</p>
        </div>
      </>
    );
  }

  const topBar = (
    <ArrangeTopBar songId={songId} songTitle={songTitle} versionLabel={versionLabel} map={map}
      proposalCount={cursor.sorted.length} keptOrdinal={kept?.ordinal ?? null}
      canUndo={cursor.canUndo} canRedo={cursor.canRedo} onUndo={cursor.undo} onRedo={cursor.redo}
      takeEnabled={dawProposal?.status === 'ready'} onTakeToDaw={() => setDawOpen(true)}
      onAddStems={() => setStemsOpen(true)} onAddAls={() => setAlsOpen(true)} />
  );

  return (
    <div className={s.page} data-testid={`arrange-${view.kind}`}>
      {audio}
      {topBar}
      <div className={s.main}>
        <div className={s.stageCol}>
          {view.kind === 'ready' && map ? (
            <ArrangeStage versionId={versionId} map={map} userEdits={prepDto?.userEdits ?? {}}
              proposal={current} kept={current != null && current.id === keptId} arranging={arranging}
              playableCut={playableCut} ab={ab} earsFirst={earsFirst} reel={reel}
              flipOnBeat={flipOnBeat} onFlipOnBeat={(on) => { setFlipOnBeat(on); writeFlipOnBeat(on); }}
              onSelectProposal={(id) => cursor.select(id)}
              onAddStems={() => setStemsOpen(true)} onAddAls={() => setAlsOpen(true)} />
          ) : view.kind === 'preparing' ? (
            <section className={`card ${s.stateCard}`} aria-busy="true">
              <h2 className={s.stateTitle}>Getting your song ready…</h2>
              <div className={s.progress} role="progressbar" aria-label="Reading the song"><span /></div>
              <p className={`mono ${s.stateMeta}`}>reading bars · sections · energy</p>
              <p className={s.stateText}>You can type your first request while it reads.</p>
            </section>
          ) : (
            <section className={`card ${s.stateCard}`}>
              <h2 className={s.stateTitle}>No clear sections found in this mix.</h2>
              <p className={s.stateText}>
                Arrange needs at least two parts of the song it can tell apart. Starting from this song as a loop
                instead is coming later.
              </p>
            </section>
          )}
        </div>
        <aside className={s.chatCol} aria-label="Arranger chat">
          {session ? (
            <ArrangerChat versionId={versionId} session={session} selectedProposalId={current?.id ?? null}
              onSelectProposal={(id) => cursor.select(id)} {...(ask ? { initialAsk: ask } : {})}
              changeCount={reel?.bars.length ?? 0} onHearChanges={reel ? () => reel.start(0) : undefined} />
          ) : (
            <ChatSkeleton />
          )}
        </aside>
      </div>

      {songId && stemsOpen && (
        <StemsUploadDialog open={stemsOpen} onOpenChange={setStemsOpen} versionId={versionId} songId={songId} />
      )}
      {songId && alsOpen && (
        <AlsUploadDialog open={alsOpen} onOpenChange={setAlsOpen} versionId={versionId} songId={songId} />
      )}
      {dawProposal && map && (
        <TakeToDawDialog open={dawOpen} onOpenChange={setDawOpen} proposal={dawProposal} songMap={map}
          songTitle={songTitle} kept={dawProposal.id === keptId} nextVersionLabel={nextVersionLabel} />
      )}
    </div>
  );
}

function LoadingShell() {
  return (
    <div className={s.page} data-testid="arrange-loading" aria-busy="true">
      <div className={`${s.topbar} ${s.skelBar}`}>
        <span className={`${s.skel} ${s.skelTitle}`} />
        <span className={`${s.skel} ${s.skelPill}`} />
      </div>
      <div className={s.main}>
        <section className={`card ${s.stateCard}`}>
          <span className={`${s.skel} ${s.skelEnergy}`} />
          <SectionStripSkeleton compact={false} />
          <SectionStripSkeleton compact={false} />
        </section>
        <ChatSkeleton />
      </div>
    </div>
  );
}

function ChatSkeleton() {
  return (
    <div className={s.chatSkeleton} aria-busy="true">
      <span className={`mono ${s.chatSkelLabel}`}><span className={s.chatDot} />ASK THE ARRANGER</span>
      <div className={s.chatSkelThread} />
      <div className={s.chatSkelChips}>
        {STARTERS.map((c) => <button key={c} type="button" className={s.chatSkelChip} disabled>{c}</button>)}
      </div>
    </div>
  );
}
