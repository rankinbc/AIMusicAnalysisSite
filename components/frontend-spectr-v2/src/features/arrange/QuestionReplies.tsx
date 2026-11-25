// The Arranger's one question, answered with a tap (brief §4.4). Once
// answered, the chosen reply is marked and the row goes quiet.
import type { ArrangeQuestion } from './types';

import s from './ArrangerChat.module.css';

interface QuestionRepliesProps {
  question: ArrangeQuestion;
  /** The reply already sent for this question, if any. */
  answered: string | null;
  /** False when this isn't the open question or a turn is in flight. */
  canAnswer: boolean;
  onAnswer: (answer: string) => void;
}

export function QuestionReplies({ question, answered, canAnswer, onAnswer }: QuestionRepliesProps) {
  if (question.answers.length === 0) return null;
  return (
    <div className={s.replies} role="group" aria-label={question.text}>
      {question.answers.map((a) => {
        const chosen = answered === a;
        return (
          <button key={a} type="button" className={s.reply} data-chosen={chosen || undefined}
            disabled={!canAnswer || answered != null} aria-pressed={chosen}
            onClick={() => onAnswer(a)}>
            {a}
            {chosen ? ' ✓' : ''}
          </button>
        );
      })}
    </div>
  );
}
