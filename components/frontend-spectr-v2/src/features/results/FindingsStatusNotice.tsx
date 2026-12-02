// "Not all findings are in yet" — the report's page-level status line.
//
// Owner principle (2026-12-02): the report can be opened while AI specialists
// are still running, so the report itself must say so. This sits ABOVE the
// tabs, so it is visible on every tab, for as long as more findings may still
// arrive — after an early open from the analysis page, after a reload, and
// after a manual "run more specialists" or a Retry. When the last specialist
// reports it confirms "all findings are in" for a few seconds and leaves;
// when one did not finish it stays, with Retry, until retried or dismissed.
// Nothing renders when no specialists are (or were) involved — never imply
// more is coming when it isn't.
//
// Styles are `.rdx .fstat-*` globals in redesign-v3.css (the `.rdx *` reset
// zeroes the margins/padding of a CSS-module class in this subtree).
import { useEffect, useRef, useState } from 'react';

import {
  completenessMessage,
  type FindingsCompleteness,
} from './helpers/findings-completeness';

/** How long the "all findings are in" confirmation stays up. */
export const COMPLETE_NOTICE_MS = 8000;

interface Props {
  jobId: string;
  completeness: FindingsCompleteness;
  /** Re-run one failed specialist. */
  onRetry: (slug: string) => void;
}

const dismissedKey = (jobId: string) => `findingsNoticeDismissed:${jobId}`;

function readDismissed(jobId: string): string {
  try {
    return sessionStorage.getItem(dismissedKey(jobId)) ?? '';
  } catch {
    return '';
  }
}

export function FindingsStatusNotice({ jobId, completeness: c, onRetry }: Props) {
  // "All in" is only worth announcing to someone who watched it being
  // incomplete — not on every later visit to a finished report.
  const sawIncomplete = useRef(false);
  const [confirming, setConfirming] = useState(false);
  // Dismissal is remembered per failure set, so a NEW failure shows again.
  const failedKey = c.failed.map((f) => f.slug).sort().join(',');
  const [dismissed, setDismissed] = useState<string>(() => readDismissed(jobId));

  useEffect(() => {
    if (c.incomplete) {
      sawIncomplete.current = true;
      return undefined;
    }
    if (c.state !== 'complete' || !sawIncomplete.current) return undefined;
    sawIncomplete.current = false;
    setConfirming(true);
    const t = window.setTimeout(() => setConfirming(false), COMPLETE_NOTICE_MS);
    return () => window.clearTimeout(t);
  }, [c.incomplete, c.state]);

  const dismiss = () => {
    const value = c.state === 'partial' ? failedKey : '';
    try {
      if (value) sessionStorage.setItem(dismissedKey(jobId), value);
    } catch {
      /* ignore */
    }
    setDismissed(value);
    setConfirming(false);
  };

  const showComplete = c.state === 'complete' && confirming;
  const showPartial = c.state === 'partial' && dismissed !== failedKey;
  if (!c.incomplete && !showComplete && !showPartial) return null;

  const tone = c.incomplete ? 'live' : c.state === 'partial' ? 'warn' : 'done';
  return (
    <div
      className={`fstat fstat-${tone}`}
      role="status"
      aria-live="polite"
      data-testid="findings-status-notice"
      data-state={c.state}
    >
      <span className="fstat-ic" aria-hidden>
        {c.incomplete ? (
          <span className="fstat-bars">
            <span />
            <span />
            <span />
          </span>
        ) : c.state === 'partial' ? (
          '!'
        ) : (
          '✓'
        )}
      </span>
      <div className="fstat-body">
        <p className="fstat-msg">{completenessMessage(c)}</p>
        {c.state === 'running' && !c.manualOnly && c.pending.length > 0 && (
          <p className="fstat-sub" data-testid="findings-status-pending">
            Still working: {c.pending.map((p) => p.label).join(', ')}
          </p>
        )}
      </div>
      {c.state === 'partial' && (
        <div className="fstat-actions">
          {c.failed.map((f) => (
            <button
              key={f.slug}
              type="button"
              className="fstat-btn primary"
              onClick={() => onRetry(f.slug)}
              data-testid="findings-status-retry"
            >
              Retry {f.label}
            </button>
          ))}
        </div>
      )}
      {!c.incomplete && (
        <button type="button" className="fstat-x" onClick={dismiss} aria-label="Dismiss">
          ×
        </button>
      )}
    </div>
  );
}
