"""Per-bar features of a mixdown, computed once per prep from a 22.05 kHz mono copy.

One STFT feeds everything: level (rms), the hats band, the low band, MFCC (timbre), chroma (harmony) and an
HPSS harmonic share. The kick share comes from the grid's own kick detector. Arrays are one row per bar of
the grid; frames before the downbeat or past the last whole bar are ignored."""
from __future__ import annotations

import warnings
from dataclasses import dataclass
from typing import Optional

import numpy as np

from . import grid as grid_mod
from .models import Grid

N_FFT, HOP = 2048, 1024
N_MELS, N_MFCC = 64, 13
HAT_HZ = 6000.0
LOW_HZ = 120.0           # the version diff's "low end" band
HARMONIC_FMIN = 200.0    # harmonic share ignores the bass band: a sustained kick tail / bass sine is not melody
HPSS_KERNEL = (17, 9)    # (time frames, mel bins): ~0.8 s sustain vs ~a seventh of the mel axis
W_RMS, W_KICK, W_HATS = 0.5, 0.25, 0.25  # trancegen splice/sections.py energy mix
PHRASE_BARS = 8
DB_FLOOR = -120.0


@dataclass
class BarFeatures:
    rms: np.ndarray        # mean frame rms per bar (linear)
    rms_db: np.ndarray
    kick: np.ndarray       # share of the bar's 4 beats with a kick (0–1)
    hats: np.ndarray       # mean >6 kHz power per bar (linear)
    hats_db: np.ndarray
    mfcc: np.ndarray       # (bars, 13)
    chroma: np.ndarray     # (bars, 12)
    harmonic: np.ndarray   # HPSS harmonic share above HARMONIC_FMIN (0–1)
    energy: np.ndarray     # 0–1, relative to the loudest 8-bar phrase
    score: np.ndarray      # the same curve unclipped/unscaled (what trancegen's cut_sections groups)
    low_db: float         # whole-song < 120 Hz level (dB, arbitrary reference) for version diffs

    @property
    def bars(self) -> int:
        return len(self.rms)


def _db(x: np.ndarray, ref: float = 1.0) -> np.ndarray:
    return np.maximum(DB_FLOOR, 10.0 * np.log10(np.maximum(x, 1e-30) / ref))


def _per_bar(values: np.ndarray, bar_of: np.ndarray, n_bars: int) -> np.ndarray:
    """Mean of frame values per bar; values (frames,) or (frames, k)."""
    ok = (bar_of >= 0) & (bar_of < n_bars)
    idx = bar_of[ok]
    counts = np.bincount(idx, minlength=n_bars).astype(float)
    if values.ndim == 1:
        sums = np.bincount(idx, weights=values[ok], minlength=n_bars)
        return np.where(counts > 0, sums / np.maximum(counts, 1), 0.0)
    out = np.zeros((n_bars, values.shape[1]))
    np.add.at(out, idx, values[ok])
    return np.where(counts[:, None] > 0, out / np.maximum(counts, 1)[:, None], 0.0)


def raw_score(rms: np.ndarray, kick: np.ndarray, hats: np.ndarray) -> np.ndarray:
    """trancegen's loudness+kick+hats mix; rms and hats each scaled to their own maximum."""
    def scale(v: np.ndarray) -> np.ndarray:
        return v / v.max() if len(v) and v.max() > 0 else v

    return W_RMS * scale(rms) + W_KICK * kick + W_HATS * scale(hats)


def energy_curve(score: np.ndarray) -> np.ndarray:
    """The score scaled so the loudest 8-bar phrase is 1, clipped to 0–1."""
    if not len(score):
        return score
    phrases = [float(np.mean(score[i:i + PHRASE_BARS])) for i in range(0, len(score), PHRASE_BARS)]
    top = max(phrases)
    return np.clip(score / top, 0.0, 1.0) if top > 0 else np.zeros_like(score)


def bar_features(y: np.ndarray, sr: int, grid: Grid, low: Optional[np.ndarray] = None) -> BarFeatures:
    import librosa

    y = np.asarray(y, dtype=np.float32)
    n_bars = grid.bars
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        power = (np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP)) ** 2).astype(np.float32)
        mel = librosa.feature.melspectrogram(S=power, sr=sr, n_mels=N_MELS)
        mfcc = librosa.feature.mfcc(S=librosa.power_to_db(mel), n_mfcc=N_MFCC)
        chroma = librosa.feature.chroma_stft(S=power, sr=sr, n_fft=N_FFT, hop_length=HOP, tuning=0.0)
        harm, perc = librosa.decompose.hpss(mel, kernel_size=HPSS_KERNEL)
    freqs = librosa.fft_frequencies(sr=sr, n_fft=N_FFT)
    mel_f = librosa.mel_frequencies(n_mels=N_MELS, fmax=sr / 2)
    times = librosa.frames_to_time(np.arange(power.shape[1]), sr=sr, hop_length=HOP)
    bar_of = np.floor((times - grid.downbeat_s) / grid.bar_s).astype(int)

    frame_rms = np.sqrt(power.sum(axis=0) / N_FFT)
    frame_hats = power[freqs >= HAT_HZ].sum(axis=0)
    frame_low = power[(freqs > 20.0) & (freqs < LOW_HZ)].sum(axis=0)
    hi = mel_f >= HARMONIC_FMIN
    frame_h, frame_p = harm[hi].sum(axis=0), perc[hi].sum(axis=0)

    rms = _per_bar(frame_rms, bar_of, n_bars)
    hats = _per_bar(frame_hats, bar_of, n_bars)
    h, p = _per_bar(frame_h, bar_of, n_bars), _per_bar(frame_p, bar_of, n_bars)
    harmonic = np.where(h + p > 0, h / np.maximum(h + p, 1e-30), 0.0)
    kicks = grid_mod.kick_beats(y, sr, grid, low=low).reshape(n_bars, 4).mean(axis=1)
    score = raw_score(rms, kicks, hats)
    in_song = (bar_of >= 0) & (bar_of < n_bars)
    low_db = float(_db(np.array([frame_low[in_song].mean() if in_song.any() else 0.0]))[0])
    return BarFeatures(
        rms=rms, rms_db=_db(rms ** 2), kick=kicks, hats=hats, hats_db=_db(hats),
        mfcc=_per_bar(mfcc.T, bar_of, n_bars), chroma=_per_bar(chroma.T, bar_of, n_bars),
        harmonic=harmonic, energy=energy_curve(score), score=score, low_db=low_db,
    )
