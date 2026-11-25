// Beat-grid nudge (PRP Task B5): tempo ±0.01 BPM, downbeat ±5 ms. Applying it
// re-prepares the song on the new grid ("Getting your song ready…").
import * as Dialog from '@radix-ui/react-dialog';
import { useState } from 'react';

import f from '../../styles/forms.module.css';
import { clampDownbeat, clampTempo, DOWNBEAT_STEP_S, TEMPO_STEP } from './sectionEdits';
import type { SongMap } from './types';

import s from './ArrangeStage.module.css';

interface Props {
  open: boolean;
  onOpenChange: (o: boolean) => void;
  map: SongMap;
  onApply: (grid: { tempo: number; downbeatS: number }) => void;
}

export function GridNudgeDialog({ open, onOpenChange, map, onApply }: Props) {
  const [tempo, setTempo] = useState(map.song.tempo);
  const [downbeat, setDownbeat] = useState(map.song.downbeat_s);
  const changed = Math.abs(tempo - map.song.tempo) > 1e-6 || Math.abs(downbeat - map.song.downbeat_s) > 1e-6;
  return (
    <Dialog.Root open={open} onOpenChange={(o) => {
      if (o) { setTempo(map.song.tempo); setDownbeat(map.song.downbeat_s); }
      onOpenChange(o);
    }}>
      <Dialog.Portal>
        <Dialog.Overlay className={f.dialogOverlay} />
        <Dialog.Content className={f.dialogContent}>
          <Dialog.Title className={f.dialogTitle}>Nudge the beat grid</Dialog.Title>
          <Dialog.Description className={f.dialogDescription}>
            If the bar lines sit a little off the kick, nudge them here. Arrange re-reads the song on the new grid.
          </Dialog.Description>
          <div className={s.nudgeRows}>
            <div className={s.nudgeRow}>
              <span className={s.menuKey}>Tempo</span>
              <button type="button" className="btn sm" aria-label="Tempo down"
                onClick={() => setTempo((t) => clampTempo(t - TEMPO_STEP))}><span className="mono">{'−'}0.01</span></button>
              <span className={`mono ${s.nudgeValue}`}>{tempo.toFixed(2)} BPM</span>
              <button type="button" className="btn sm" aria-label="Tempo up"
                onClick={() => setTempo((t) => clampTempo(t + TEMPO_STEP))}><span className="mono">+0.01</span></button>
            </div>
            <div className={s.nudgeRow}>
              <span className={s.menuKey}>First downbeat</span>
              <button type="button" className="btn sm" aria-label="Downbeat earlier"
                onClick={() => setDownbeat((d) => clampDownbeat(d - DOWNBEAT_STEP_S, map.song.bar_s))}><span className="mono">{'−'}5 ms</span></button>
              <span className={`mono ${s.nudgeValue}`}>{(downbeat * 1000).toFixed(0)} ms</span>
              <button type="button" className="btn sm" aria-label="Downbeat later"
                onClick={() => setDownbeat((d) => clampDownbeat(d + DOWNBEAT_STEP_S, map.song.bar_s))}><span className="mono">+5 ms</span></button>
            </div>
          </div>
          <div className={f.dialogActions}>
            <Dialog.Close asChild>
              <button type="button" className={f.button}>Cancel</button>
            </Dialog.Close>
            <button type="button" className={`${f.button} ${f.buttonPrimary}`} disabled={!changed}
              onClick={() => { onApply({ tempo, downbeatS: downbeat }); onOpenChange(false); }}>
              Apply and re-read
            </button>
          </div>
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
