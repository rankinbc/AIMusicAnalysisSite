// The Arranger's message space (brief §4.4): near-black thread, speaker name
// in a left column, bordered boxes. Proposal cards are rendered by the
// parent (it owns Keep / Try another / Undo) via `renderProposal`.
import type { ReactNode, Ref } from 'react';

import { answerFor, type ThreadItem } from './arranger-chat-helpers';
import { QuestionReplies } from './QuestionReplies';
import type { ArrangeMessageDto, ProposalDto } from './types';

import s from './ArrangerChat.module.css';

interface ArrangerThreadProps {
  items: ThreadItem[];
  messages: readonly ArrangeMessageDto[];
  greeting: ReactNode;
  /** The assistant message whose question may still be answered. */
  openQuestionId: string | null;
  busy: boolean;
  cancelPending: boolean;
  onAnswer: (questionMessageId: string, answer: string) => void;
  onCancel: (messageId: string) => void;
  renderProposal: (p: ProposalDto) => ReactNode;
  threadRef: Ref<HTMLDivElement>;
  /** The failed turn that offers Try again (the latest one), if any. */
  retryableId?: string | null;
  retryDisabled?: boolean;
  onRetry?: (failedMessageId: string) => void;
}

export function ArrangerThread({
  items, messages, greeting, openQuestionId, busy, cancelPending, onAnswer, onCancel, renderProposal, threadRef,
  retryableId = null, retryDisabled = false, onRetry,
}: ArrangerThreadProps) {
  return (
    <div className={s.thread} ref={threadRef} aria-label="Arranger conversation">
      {items.length === 0 && (
        <BotRow name="Arranger">
          <div className={s.box}>{greeting}</div>
        </BotRow>
      )}
      {items.map((it) => {
        if (it.kind === 'proposal') {
          return (
            <BotRow key={`p-${it.proposal.id}`} name={it.proposal.source === 'user_edit' ? 'Edit' : 'Arranger'}>
              {renderProposal(it.proposal)}
            </BotRow>
          );
        }
        const m = it.message;
        if (m.role === 'user') {
          return (
            <div key={m.id} className={s.userMsg}>
              <span className={s.srOnly}>You:</span>
              {m.content}
            </div>
          );
        }
        if (m.status === 'pending') {
          return (
            <BotRow key={m.id} name="Arranger">
              <div className={`${s.box} ${s.working}`} role="status">
                <span className={s.workingBar} aria-hidden="true" />
                <span>Arranging…</span>
                <button type="button" className={`btn ghost sm ${s.cancelBtn}`} disabled={cancelPending}
                  onClick={() => onCancel(m.id)}>
                  Cancel
                </button>
              </div>
            </BotRow>
          );
        }
        if (m.status === 'cancelled') {
          return <p key={m.id} className={`mono ${s.quietLine}`}>cancelled</p>;
        }
        if (m.status === 'failed') {
          return (
            <BotRow key={m.id} name="Arranger">
              <div className={`${s.box} ${s.boxQuiet} ${s.retryCard}`}>
                <span>{m.content || 'Arranging is unavailable right now.'}</span>
                {onRetry && retryableId === m.id && (
                  <>
                    <span className={s.retryNote}>Your request is still here.</span>
                    <button type="button" className="btn sm" disabled={retryDisabled} onClick={() => onRetry(m.id)}>
                      Try again
                    </button>
                  </>
                )}
              </div>
            </BotRow>
          );
        }
        return (
          <div key={m.id} className={s.group}>
            {(m.content || m.question) && (
              <BotRow name="Arranger">
                <div className={s.box}>
                  {m.content && <p className={s.text}>{m.content}</p>}
                  {m.question && (
                    <>
                      {m.question.text && m.question.text !== m.content && (
                        <p className={s.text}>{m.question.text}</p>
                      )}
                      <QuestionReplies question={m.question} answered={answerFor(messages, m.id)}
                        canAnswer={openQuestionId === m.id && !busy}
                        onAnswer={(a) => onAnswer(m.id, a)} />
                    </>
                  )}
                </div>
              </BotRow>
            )}
            {it.proposal && <BotRow name="">{renderProposal(it.proposal)}</BotRow>}
          </div>
        );
      })}
    </div>
  );
}

function BotRow({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div className={s.botRow}>
      <span className={s.speaker} aria-hidden={name ? undefined : true}>{name}</span>
      {children}
    </div>
  );
}
