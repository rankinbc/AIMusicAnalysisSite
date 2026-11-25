"""Tempo and bar grid of a mixdown — ported from TranceGen splice/grid.py (behaviour unchanged).

A coarse tempo comes from a comb over the long-lag autocorrelation of the onset strength (so a non-integer
BPM is found); the kick then verifies and sharpens it: every beat with a kick contributes its onset time to a
straight-line fit, which is what makes a cut land on the bar line minutes in. The downbeat is the beat phase
where the bass changes most. On the reference test song this gave 137.99 BPM with kicks within 4.2 ms and no
drift where a generic beat tracker said 92 BPM — keep this method.

Port notes: the per-millisecond max envelopes use sliding windows instead of 40 rolled copies (same values
inside the beats that are scored), and the bass-chroma STFT size scales with the sample rate so the time
constants match the 44.1 kHz original when features run on a 22.05 kHz copy.
"""
from __future__ import annotations

import warnings
from typing import Optional

import numpy as np
from scipy.signal import butter, sosfiltfilt

from .models import Grid

HOP = 512
BPM_LO, BPM_HI, BPM_STEP = 100.0, 160.0, 0.02
COMB_BEATS = 64            # how many beats the comb reaches: the long lag
LOW_HZ = (30.0, 400.0)     # the kick band: body and the top of its pitch sweep
BASS_LP_HZ = 250.0         # what the downbeat and the cycle listen to
WIN_S, PRE_S = 0.025, 0.030  # a kick is looked for this close to a predicted beat, against the level just before
ONSET_SHARE = 0.2          # the onset is where the raw signal first climbs this share of the rise
KICK_KEEP = 0.3            # a rise under this share of the median rise is not a kick
BAR_SLACK = 0.02           # a last bar this short of complete still counts
DEFAULT_BPM = 132.0
AHEAD_MS, BEHIND_MS = 10, 30


def _lowband(y: np.ndarray, sr: int) -> np.ndarray:
    sos = butter(4, [LOW_HZ[0] / (sr / 2), min(LOW_HZ[1], sr / 2 - 1) / (sr / 2)], btype="band", output="sos")
    return sosfiltfilt(sos, y).astype(np.float32)


def bass_only(y: np.ndarray, sr: int) -> np.ndarray:
    sos = butter(4, min(BASS_LP_HZ, sr / 2 - 1) / (sr / 2), btype="low", output="sos")
    return sosfiltfilt(sos, y).astype(np.float32)


def coarse_tempo(onset: np.ndarray, sr: int) -> float:
    """The BPM whose beat comb best matches the onset autocorrelation out to COMB_BEATS beats."""
    env = onset - float(onset.mean())
    n = len(env)
    if n < 8:
        return DEFAULT_BPM
    spec = np.fft.rfft(env, 2 * n)
    ac = np.fft.irfft(spec * np.conj(spec))[:n]
    if ac[0] <= 0:
        return DEFAULT_BPM
    ac = ac / ac[0]
    frames_per_s = sr / HOP
    best_bpm, best = DEFAULT_BPM, -np.inf
    for bpm in np.arange(BPM_LO, BPM_HI + 1e-9, BPM_STEP):
        p = 60.0 / bpm * frames_per_s
        lags = p * np.arange(1, COMB_BEATS + 1)
        lags = lags[lags < n - 1]
        if len(lags) < 4:
            continue
        i = np.floor(lags).astype(int)
        fr = lags - i
        score = float(np.mean(ac[i] * (1 - fr) + ac[i + 1] * fr))
        if score > best:
            best, best_bpm = score, float(bpm)
    return best_bpm


def _ms_envelopes(low: np.ndarray, sr: int) -> tuple[np.ndarray, np.ndarray, int]:
    """Per-block (≈1 ms) peak of the kick band, then the loudest of the next AHEAD_MS blocks and of the
    BEHIND_MS blocks before. Equivalent to trancegen's np.roll stack away from the file edges."""
    from numpy.lib.stride_tricks import sliding_window_view

    ms = max(1, sr // 1000)
    n_ms = len(low) // ms
    env = np.abs(low[: n_ms * ms]).reshape(n_ms, ms).max(axis=1)
    ahead = np.zeros(n_ms, np.float32)
    behind = np.zeros(n_ms, np.float32)
    if n_ms > AHEAD_MS + BEHIND_MS:
        ahead[: n_ms - AHEAD_MS + 1] = sliding_window_view(env, AHEAD_MS).max(axis=1)
        behind[BEHIND_MS:] = sliding_window_view(env, BEHIND_MS).max(axis=1)[: n_ms - BEHIND_MS]
    return ahead, behind, ms


def _beat_phase(low: np.ndarray, sr: int, beat_s: float) -> float:
    """Coarse: the offset within a beat (1 ms steps) where the kick band jumps most over the level just before
    it, summed over every beat. A jump is the loudest millisecond in the next ten against the loudest in the
    thirty before: a kick's attack scores, its ring and a bass note's sustain do not."""
    ahead, behind, ms = _ms_envelopes(low, sr)
    n_ms = len(ahead)
    jump = ahead - behind
    beat_blocks = beat_s * sr / ms  # a block is ms samples, not quite a millisecond: count beats in blocks
    n_beats = int(n_ms / beat_blocks)
    if n_beats < 2:
        return 0.0
    ks = np.arange(n_beats)
    best_phi, best = 0, -np.inf
    for phi in range(int(beat_blocks)):
        idx = (phi + ks * beat_blocks).astype(int)
        idx = idx[(idx < n_ms - AHEAD_MS) & (idx >= BEHIND_MS)]
        s = float(jump[idx].sum())
        if s > best:
            best, best_phi = s, phi
    return best_phi * ms / sr


def kick_onsets(y: np.ndarray, low: np.ndarray, sr: int, beat_s: float, phase: float) -> list[tuple[int, float]]:
    """(beat index, onset time) for every predicted beat where the kick band rises like a kick."""
    env_low, env_raw = np.abs(low), np.abs(y)
    w, pre = int(WIN_S * sr), int(PRE_S * sr)
    n_beats = int((len(y) / sr - phase) / beat_s)
    rows = []
    for k in range(n_beats):
        c = int(round((phase + k * beat_s) * sr))
        if c - w - pre < 0 or c + w > len(y):
            continue
        win, before = env_low[c - w: c + w], env_low[c - w - pre: c - w]
        strength = float(win.max() - before.max())
        raw_win, raw_before = env_raw[c - w: c + w], env_raw[c - w - pre: c - w]
        thr = float(raw_before.max()) + ONSET_SHARE * float(raw_win.max() - raw_before.max())
        idx = int(np.argmax(raw_win >= thr))
        rows.append((k, (c - w + idx) / sr, strength))
    if not rows:
        return []
    med = float(np.median([s for _, _, s in rows]))
    return [(k, t) for k, t, s in rows if s > KICK_KEEP * med and s > 1e-3]


def kick_beats(y: np.ndarray, sr: int, grid: Grid, low: Optional[np.ndarray] = None) -> np.ndarray:
    """One bool per beat of the grid: a kick confirmed it."""
    if low is None:
        low = _lowband(y, sr)
    beats = np.zeros(grid.bars * 4, bool)
    for k, _ in kick_onsets(y, low, sr, grid.beat_s, grid.downbeat_s):
        if k < len(beats):
            beats[k] = True
    return beats


def _chroma_fft(sr: int) -> tuple[int, int]:
    """trancegen used n_fft 8192 / hop 2048 at 44.1 kHz; keep the same seconds at other rates."""
    n_fft = int(2 ** round(np.log2(8192 * sr / 44100.0)))
    return n_fft, n_fft // 4


def beat_chroma(y: np.ndarray, sr: int, beat_s: float, phase: float, n_beats: int) -> np.ndarray:
    """Mean chroma of the bass band per beat: (n_beats, 12)."""
    import librosa

    n_fft, hop = _chroma_fft(sr)
    bass = bass_only(y, sr)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        power = np.abs(librosa.stft(bass, n_fft=n_fft, hop_length=hop)) ** 2
        chroma = librosa.feature.chroma_stft(S=power, sr=sr, n_fft=n_fft, hop_length=hop)
    times = librosa.frames_to_time(np.arange(chroma.shape[1]), sr=sr, hop_length=hop)
    beat_of = np.floor((times - phase) / beat_s).astype(int)
    out = np.zeros((max(0, n_beats), 12))
    ok = (beat_of >= 0) & (beat_of < n_beats)
    if ok.any():
        sums = np.zeros((max(0, n_beats), 12))
        np.add.at(sums, beat_of[ok], chroma[:, ok].T)
        counts = np.bincount(beat_of[ok], minlength=n_beats)[:, None]
        out = np.where(counts > 0, sums / np.maximum(counts, 1), 0.0)
    return out


def _downbeat_phase(y: np.ndarray, sr: int, beat_s: float, phase: float, n_beats: int) -> int:
    """Which of the four beat phases the bass changes on most: that is beat one."""
    if n_beats < 8:
        return 0
    c = beat_chroma(y, sr, beat_s, phase, n_beats)
    norms = np.linalg.norm(c, axis=1) + 1e-9
    unit = c / norms[:, None]
    change = 1.0 - np.sum(unit[1:] * unit[:-1], axis=1)  # cosine distance beat to beat
    change[(norms[1:] < 1e-6) | (norms[:-1] < 1e-6)] = 0.0
    scores = [float(change[q::4].sum()) for q in range(4)]  # change[k] is the step into beat k + 1
    q = int(np.argmax(scores))
    return (q + 1) % 4


def find_grid(y: np.ndarray, sr: int, tempo: Optional[float] = None,
              downbeat_s: Optional[float] = None) -> Grid:
    """Grid of a mono signal. `tempo` / `downbeat_s` are the user's manual nudge and win over detection."""
    import librosa

    y = np.asarray(y, dtype=np.float32)
    duration = len(y) / sr
    if not np.any(y):
        bpm = float(tempo or DEFAULT_BPM)
        return Grid(tempo=bpm, downbeat_s=float(downbeat_s or 0.0), bars=max(1, int(duration * bpm / 240)),
                    kick_agreement=0.0)
    if tempo:
        bpm = float(tempo)
    else:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            onset = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP)
        bpm = coarse_tempo(onset, sr)
    beat_s = 60.0 / bpm
    low = _lowband(y, sr)
    phase = _beat_phase(low, sr, beat_s)
    agreement = 0.0
    for _ in range(2):  # the kicks sharpen the line, and the sharper line finds the kicks more surely
        found = kick_onsets(y, low, sr, beat_s, phase)
        n_beats = max(1, int((duration - phase) / beat_s))
        agreement = len(found) / n_beats
        if len(found) < 8:
            break
        ks = np.array([k for k, _ in found], float)
        ts = np.array([t for _, t in found])
        if tempo:
            phase = float(np.mean(ts - ks * beat_s))
        else:
            slope, intercept = np.polyfit(ks, ts, 1)
            beat_s, phase = float(slope), float(intercept)
        while phase < 0:
            phase += beat_s
        phase %= beat_s
    bpm = 60.0 / beat_s
    bar_s = 4 * beat_s
    if downbeat_s is None:
        n_beats = int((duration - phase) / beat_s)
        q = _downbeat_phase(y, sr, beat_s, phase, n_beats)
        db = phase + q * beat_s
        db -= bar_s * np.floor(db / bar_s)
    else:
        db = float(downbeat_s)
    bars = max(1, int((duration - db) / bar_s + BAR_SLACK))
    return Grid(tempo=round(bpm, 4), downbeat_s=round(float(db), 5), bars=bars,
                kick_agreement=round(min(1.0, agreement), 3))
