// The Arranger chat (brief §4.4, PRP C5/C6/C9). Copies the report Coach's
// window — grey panel, near-black thread, speaker column, bordered boxes,
// Concise/Normal/Teach, composer, mono footer — under its own name and
// colour (#2f6bff). No token streaming (D6): the session query polls while
// a message is pending, and every mutation invalidates it.
//
// Behaviour contract (FE-B mounts this):
// - starter chips SEND immediately; `initialAsk` (from ?ask=) only PREFILLS
//   the composer and is never auto-sent (D8 — no surprise charge);
// - Undo on a card → onSelectProposal(parentId ?? previous ordinal ?? null).
import { useEffect, useMemo, useRef, useState } from 'react';
import { toast } from 'sonner';

import { ApiError } from '../../api/fetcher';
import { extractApiError } from '../../api/error-utils';
import { Arranger } from '../../ui/Arranger';
import { useCancelArrangeMessage, useKeepProposal, useSendArrangeMessage } from './api';
import {
  MODE_LABELS,
  MODE_WIRE,
  activeProposalId,
  arrangerUnavailable,
  buildThread,
  openQuestionId,
  pendingAssistant,
  retryRequestFor,
  retryableMessageId,
  tryAnotherText,
  undoTarget,
  type ArrangerModeLabel,
} from './arranger-chat-helpers';
import { ArrangerThread } from './ArrangerThread';
import { ProposalCard } from './ProposalCard';
import { StarterChips } from './StarterChips';
import type { ArrangeMode, ArrangeSessionDto, ProposalDto } from './types';

import s from './ArrangerChat.module.css';

export interface ArrangerChatProps {
  versionId: string;
  session: ArrangeSessionDto;
  selectedProposalId: string | null;
  onSelectProposal: (id: string | null) => void;
  initialAsk?: string;
  /** Seam Reel for the active proposal: how many changes, and the start. */
  changeCount?: number;
  onHearChanges?: (() => void) | undefined;
}

const MAX_LEN = 1000;

function sendErrorCopy(err: unknown): string {
  if (err instanceof ApiError) {
    if (err.status === 402) return 'Not enough credits for this message.';
    const code = extractApiError(err.body).code;
    if (code === 'arrange_busy') return 'The Arranger is still working on your last request.';
    if (code === 'arrange_not_ready') return 'Your song is still getting ready — try again in a moment.';
  }
  return 'Couldn’t send that to the Arranger. Try again.';
}

export function ArrangerChat({
  versionId, session, selectedProposalId, onSelectProposal, initialAsk, changeCount = 0, onHearChanges,
}: ArrangerChatProps) {
  const [mode, setMode] = useState<ArrangerModeLabel>('Normal');
  const [input, setInput] = useState(initialAsk ?? '');
  const inputRef = useRef<HTMLInputElement>(null);
  const threadRef = useRef<HTMLDivElement>(null);

  const send = useSendArrangeMessage(versionId);
  const cancel = useCancelArrangeMessage(versionId);
  const keep = useKeepProposal(versionId);

  // A later ?ask= (e.g. another "Fix in Arrange" click while mounted)
  // replaces the draft — still never sent on its own.
  const [prevAsk, setPrevAsk] = useState(initialAsk);
  if (initialAsk !== prevAsk) {
    setPrevAsk(initialAsk);
    if (initialAsk) setInput(initialAsk);
  }
  useEffect(() => {
    if (initialAsk) inputRef.current?.focus();
  }, [initialAsk]);

  const pending = pendingAssistant(session);
  const busy = pending != null || send.isPending;
  const prepReady = session.prep.status === 'ready';
  const unavailable = arrangerUnavailable(session);
  const items = useMemo(() => buildThread(session), [session]);
  const questionId = openQuestionId(session.messages);
  const activeId = activeProposalId(session.proposals, selectedProposalId);
  const keptId = session.arrangement.keptProposalId;
  const keptCount = keptId && session.proposals.some((p) => p.id === keptId) ? 1 : 0;

  // Keep the newest turn in view.
  const lastKey = `${session.messages.length}:${session.proposals.length}:${pending?.id ?? ''}`;
  useEffect(() => {
    const el = threadRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [lastKey]);

  /** `wireMode` overrides the selected mode (a retry re-sends in the failed turn's own mode). */
  const sendText = (content: string, answerTo?: string, wireMode?: ArrangeMode) => {
    const text = content.trim().slice(0, MAX_LEN);
    if (!text || busy || !prepReady) return;
    send.mutate(
      { content: text, mode: wireMode ?? MODE_WIRE[mode], ...(answerTo ? { answerTo } : {}) },
      { onError: (err) => toast.error(sendErrorCopy(err)) },
    );
  };

  const submitComposer = () => {
    if (!input.trim() || busy || !prepReady) return;
    sendText(input);
    setInput('');
  };

  const renderProposal = (p: ProposalDto) => {
    const target = undoTarget(session.proposals, p);
    const isActive = p.id === activeId;
    return (
      <ProposalCard
        proposal={p}
        songMap={session.prep.songMap}
        kept={p.id === keptId}
        active={isActive}
        busy={busy || !prepReady}
        canUndo={isActive && (target !== null || selectedProposalId !== null)}
        keepPending={keep.isPending && keep.variables === p.id}
        onKeep={() =>
          keep.mutate(p.id, { onError: () => toast.error('Couldn’t keep that proposal. Try again.') })
        }
        onTryAnother={() => sendText(tryAnotherText(p.ordinal))}
        onUndo={() => onSelectProposal(target)}
        onSelect={() => onSelectProposal(p.id)}
        {...(isActive && onHearChanges ? { changeCount, onHearChanges } : {})}
      />
    );
  };

  // Ready-no-proposal greeting names what it can change (brief §5/§9). Every
  // version edits as whole sections in this PRP; the badge states the asset case.
  const mixOnly = (session.prep.songMap?.song.capability ?? 'mix_only') === 'mix_only';
  const greeting = (
    <p className={s.text}>
      {!prepReady
        ? 'Getting your song ready… you can type your first request meanwhile.'
        : `${mixOnly ? 'This song is the mix only, so I' : 'For now I'} work with whole sections: reorder, shorten, extend or repeat them, all from your own audio. Trance first. Pick a starter or tell me what you’re after.`}
    </p>
  );

  return (
    <section className={s.chat} aria-label="Ask the Arranger">
      <div className={s.hd}>
        <Arranger size={30} glow={false} thinking={pending != null} />
        <div className={s.hdB}>
          <div className={s.hdK}>
            <span className={`mono ${s.lab}`}>
              <span className={s.led} aria-hidden="true" />
              ASK THE ARRANGER
            </span>
            <span className={s.modes} role="group" aria-label="How much it explains">
              {MODE_LABELS.map((m) => (
                <button key={m} type="button" className={s.mode} data-on={mode === m || undefined}
                  aria-pressed={mode === m} onClick={() => setMode(m)}>
                  {m}
                </button>
              ))}
            </span>
          </div>
          <span className={s.hdSub}>I know this song&rsquo;s sections.</span>
        </div>
        <div className={s.hdChips}>
          {session.creditsEnabled && (
            <span className="pill" aria-label={`${session.price} credits per message`}>
              <span className="mono">{session.price}</span> ◆ per message
            </span>
          )}
          <span className="pill cyan">
            Proposals · <span className="mono">{session.proposals.length}</span>
          </span>
        </div>
      </div>

      <ArrangerThread
        items={items}
        messages={session.messages}
        greeting={greeting}
        openQuestionId={questionId}
        busy={busy}
        cancelPending={cancel.isPending}
        onAnswer={(qid, answer) => sendText(answer, qid)}
        onCancel={(id) => cancel.mutate(id, { onError: () => toast.error('Couldn’t cancel. Try again.') })}
        renderProposal={renderProposal}
        threadRef={threadRef}
        retryableId={retryableMessageId(session)}
        retryDisabled={busy || !prepReady}
        onRetry={(id) => {
          const r = retryRequestFor(session, id);
          if (r) sendText(r.content, undefined, r.mode);
        }}
      />

      {unavailable && (
        <div className={s.banner} role="status">
          Arranging is unavailable right now. Listening, editing and Take to DAW still work.
        </div>
      )}

      <div className={s.foot}>
        <StarterChips disabled={busy || !prepReady} onPick={(c) => sendText(c.request)} />
        <div className={s.composer}>
          <label htmlFor={`arr-ask-${versionId}`} className={s.srOnly}>Ask the arranger about this song</label>
          <input
            id={`arr-ask-${versionId}`}
            ref={inputRef}
            className={s.input}
            placeholder="Ask the arranger about this song…"
            value={input}
            maxLength={MAX_LEN}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                submitComposer();
              }
            }}
          />
          <button type="button" className={s.send} onClick={submitComposer}
            disabled={!input.trim() || busy || !prepReady} aria-label="Send to the Arranger"
            title={!prepReady ? 'Getting your song ready…' : undefined}>
            <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"
              strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M22 2 11 13" />
              <path d="M22 2 15 22 11 13 2 9 22 2z" />
            </svg>
          </button>
        </div>
        <span className={`mono ${s.cap}`}>
          grounded · reads sections, not audio · <b>{session.proposals.length}</b> proposal
          {session.proposals.length === 1 ? '' : 's'} · <b>{keptCount}</b> kept
        </span>
      </div>

      <span className={s.srOnly} aria-live="polite">{pending ? 'The Arranger is working.' : ''}</span>
    </section>
  );
}
