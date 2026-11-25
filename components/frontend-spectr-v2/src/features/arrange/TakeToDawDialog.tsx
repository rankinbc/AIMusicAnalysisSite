// Take to DAW (brief §7, PRP C11): the DAW plan (numbered moves with ticks
// that persist), Copy / Markdown / text export, the files this version
// supports in this PRP (section list for locators + the spliced render) and
// a disabled "save as a new version" row (a later PRP).
import * as Dialog from '@radix-ui/react-dialog';
import { useParams } from '@tanstack/react-router';
import { useEffect, useRef, useState } from 'react';
import { toast } from 'sonner';

import f from '../../styles/forms.module.css';
import { arrangePaths, useSaveTicks } from './api';
import { proposalSeconds } from './arranger-chat-helpers';
import { downloadArrangeFile, exportFileName, planToText, splitDigits } from './dawPlanExport';
import { fmtTime } from './sectionKinds';
import type { ProposalDto, SongMap } from './types';

import s from './TakeToDawDialog.module.css';

export interface TakeToDawDialogProps {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  proposal: ProposalDto;
  songMap: SongMap;
  songTitle: string;
  kept: boolean;
  nextVersionLabel: string;
}

export const TICK_DEBOUNCE_MS = 400;

export function TakeToDawDialog({
  open, onOpenChange, proposal: p, songMap, songTitle, kept, nextVersionLabel,
}: TakeToDawDialogProps) {
  // The ticks mutation only uses versionId to invalidate the session; the
  // dialog is mounted on /arrange/$versionId, so read it from the route.
  const params = useParams({ strict: false }) as { versionId?: string };
  const saveTicks = useSaveTicks(params.versionId ?? '');

  const [ticked, setTicked] = useState<Set<number>>(() => new Set(p.dawTicks));
  const [prevId, setPrevId] = useState(p.id);
  if (p.id !== prevId) {
    setPrevId(p.id);
    setTicked(new Set(p.dawTicks));
  }

  // Debounced persist (400 ms); a pending save is flushed on close/unmount.
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const pendingSave = useRef<{ proposalId: string; ticks: number[] } | null>(null);
  const mutateRef = useRef(saveTicks.mutate);
  useEffect(() => {
    mutateRef.current = saveTicks.mutate;
  });
  const flush = () => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = null;
    const job = pendingSave.current;
    pendingSave.current = null;
    if (job) mutateRef.current(job, { onError: () => toast.error('Couldn’t save your ticks.') });
  };
  useEffect(() => () => flush(), []);

  const toggle = (n: number) => {
    const next = new Set(ticked);
    if (next.has(n)) next.delete(n);
    else next.add(n);
    setTicked(next);
    pendingSave.current = { proposalId: p.id, ticks: [...next].sort((a, b) => a - b) };
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(flush, TICK_DEBOUNCE_MS);
  };

  const steps = p.dawPlan ?? [];
  const seconds = proposalSeconds(p, songMap);
  const bars = p.stats?.new_bars ?? p.cutList?.total_bars ?? songMap.song.bars;
  const header = `${songTitle} · proposal ${p.ordinal}${kept ? ' · kept' : ''}${seconds != null ? ` · ${fmtTime(seconds)}` : ''} · ${bars} bars`;
  const doneCount = steps.filter((st) => ticked.has(st.n)).length;
  const renderReady = p.render?.status === 'ready';
  const sectionCount = p.cutList?.pieces.length ?? songMap.sections.length;

  const download = (path: string, name: string) => {
    void downloadArrangeFile(path, name).catch(() => toast.error('Download failed. Try again.'));
  };
  const copy = () => {
    const text = planToText(steps, ticked, header);
    if (!navigator.clipboard) {
      toast.error('Copy isn’t available in this browser.');
      return;
    }
    navigator.clipboard.writeText(text).then(
      () => toast.success('DAW plan copied'),
      () => toast.error('Couldn’t copy the plan.'),
    );
  };

  return (
    <Dialog.Root open={open} onOpenChange={(o) => {
      if (!o) flush();
      onOpenChange(o);
    }}>
      <Dialog.Portal>
        <Dialog.Overlay className={f.dialogOverlay} />
        <Dialog.Content className={`${f.dialogContent} ${s.content}`}>
          <div className={s.hd}>
            <div className={s.hdText}>
              <Dialog.Title className={f.dialogTitle}>Take it to your DAW</Dialog.Title>
              <Dialog.Description className={`mono ${s.meta}`}>
                {songTitle} · proposal {p.ordinal} · {kept ? <b className={s.kept}>kept</b> : 'not kept yet'}
                {seconds != null && <> · {fmtTime(seconds)}</>} · {bars} bars
              </Dialog.Description>
            </div>
            <Dialog.Close className={s.close} aria-label="Close">✕</Dialog.Close>
          </div>

          <section className={s.section} aria-label="DAW plan">
            <div className={s.sectionHd}>
              <span className="label">
                DAW plan · <span className="mono">{doneCount}</span> of <span className="mono">{steps.length}</span> done
              </span>
              <span className={`mono ${s.hint}`}>bar numbers are your current project&rsquo;s</span>
            </div>
            {p.dawPlan == null ? (
              <p className={s.muted}>The plan appears once this proposal has rendered.</p>
            ) : steps.length === 0 ? (
              <p className={s.muted}>No moves: this proposal matches your current arrangement.</p>
            ) : (
              <ol className={s.plan}>
                {steps.map((st) => {
                  const on = ticked.has(st.n);
                  return (
                    <li key={st.n}>
                      <label className={s.move} data-done={on || undefined}>
                        <input type="checkbox" className={s.box} checked={on} onChange={() => toggle(st.n)}
                          aria-label={`Step ${st.n} done`} />
                        <span className={`mono ${s.n}`}>{st.n}</span>
                        <span className={s.stepText}>
                          {splitDigits(st.text).map((part, i) =>
                            part.mono ? <b key={i} className={`mono ${s.num}`}>{part.text}</b> : <span key={i}>{part.text}</span>,
                          )}
                        </span>
                      </label>
                    </li>
                  );
                })}
              </ol>
            )}
            <div className={s.exportRow}>
              <button type="button" className="btn sm" onClick={copy} disabled={steps.length === 0}>Copy</button>
              <button type="button" className="btn sm" disabled={p.dawPlan == null}
                onClick={() => download(arrangePaths.dawPlan(p.id, 'md'), exportFileName(songTitle, p.ordinal, 'plan', 'md'))}>
                Export as Markdown
              </button>
              <button type="button" className="btn sm" disabled={p.dawPlan == null}
                onClick={() => download(arrangePaths.dawPlan(p.id, 'txt'), exportFileName(songTitle, p.ordinal, 'plan', 'txt'))}>
                Export as text
              </button>
            </div>
          </section>

          <section className={`${s.section} ${s.bordered}`} aria-label="Files">
            <span className="label">Files</span>
            <div className={s.files}>
              <div className={s.file}>
                <span className={`mono ${s.ftype} ${s.ftypeTxt}`}>TXT</span>
                <div className={s.fileText}>
                  <span className={s.fileName}>Section list for locators</span>
                  <span className={`mono ${s.fileSub}`}>{sectionCount} sections · bar and time</span>
                </div>
                <button type="button" className={s.dl} aria-label="Download section list"
                  onClick={() => download(arrangePaths.sectionList(p.id), exportFileName(songTitle, p.ordinal, 'sections', 'txt'))}>
                  ↓
                </button>
              </div>
              <div className={s.file}>
                <span className={`mono ${s.ftype} ${s.ftypeAudio}`}>FLAC</span>
                <div className={s.fileText}>
                  <span className={s.fileName}>Spliced audio of the new arrangement</span>
                  <span className={`mono ${s.fileSub}`}>
                    {renderReady
                      ? `${seconds != null ? `${fmtTime(seconds)} · ` : ''}16-bit · 44.1 kHz`
                      : 'rendering…'}
                  </span>
                </div>
                <button type="button" className={s.dl} aria-label="Download spliced audio" disabled={!renderReady}
                  onClick={() => download(arrangePaths.proposalAudio(p.id), exportFileName(songTitle, p.ordinal, 'audio', 'flac'))}>
                  ↓
                </button>
              </div>
            </div>
          </section>

          <div className={s.saveRow} aria-disabled="true">
            <div className={s.saveText}>
              <span className={s.saveTitle}>Add this arrangement to the song as {nextVersionLabel}</span>
              <span className={s.muted}>coming next · then it&rsquo;s analyzed like any new version</span>
            </div>
            <button type="button" className={`btn sm violet ${s.saveBtn}`} disabled>Save as {nextVersionLabel}</button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
