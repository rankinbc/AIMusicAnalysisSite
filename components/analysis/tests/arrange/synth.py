"""Synthetic trance-ish audio for the arrange tests: a 138 BPM four-on-the-floor kick (decaying 55 Hz sine
bursts) with the downbeat at 0.250 s, sections on 8-bar lines that differ in timbre/level, and a bass note
per bar cycling every 8 bars (so the downbeat and the 8-bar cycle are both detectable)."""
from __future__ import annotations

import numpy as np
from scipy.signal import butter, sawtooth, sosfilt

BPM = 138.0
DOWNBEAT_S = 0.250
BASS_HZ = (65.41, 73.42, 82.41, 87.31, 98.00, 61.74, 69.30, 77.78)  # 8 pitch classes, none of them A
PAD_HZ = (220.0, 261.63, 329.63)
SAW_HZ = (440.0, 523.25, 659.25)


def bar_s(bpm: float = BPM) -> float:
    return 240.0 / bpm


def make_track(layout: list[tuple[int, set[str]]], sr: int = 44100, bpm: float = BPM,
               downbeat_s: float = DOWNBEAT_S, bass: bool = True, tail_s: float = 1.0,
               stereo: bool = True, seed: int = 0) -> np.ndarray:
    """layout: [(bars, {"kick","hats","pad","saw"}), …]. Returns (channels, samples) float32."""
    rng = np.random.default_rng(seed)
    beat = 60.0 / bpm
    bar = 4 * beat
    n_bars = sum(b for b, _ in layout)
    n = int(round((downbeat_s + n_bars * bar + tail_s) * sr))
    y = np.zeros(n, np.float64)
    kick_len = int(0.25 * sr)
    tk = np.arange(kick_len) / sr
    kick = 0.8 * np.sin(2 * np.pi * 55.0 * tk) * np.exp(-tk / 0.08)
    hat_len = int(0.03 * sr)
    sos = butter(4, min(7000.0, sr / 2 * 0.8) / (sr / 2), btype="high", output="sos")
    hat = sosfilt(sos, rng.standard_normal(hat_len)) * np.exp(-np.arange(hat_len) / (0.008 * sr)) * 0.3

    def add(sig: np.ndarray, at: int) -> None:
        if at >= n:
            return
        m = min(len(sig), n - at)
        y[at: at + m] += sig[:m]

    bar0 = 0
    for bars, layers in layout:
        a = int(round((downbeat_s + bar0 * bar) * sr))
        b = int(round((downbeat_s + (bar0 + bars) * bar) * sr))
        t = np.arange(b - a) / sr + (a / sr)
        if "pad" in layers:
            y[a:b] += sum(0.12 * np.sin(2 * np.pi * f * t) for f in PAD_HZ)
        if "saw" in layers:
            y[a:b] += sum(0.07 * sawtooth(2 * np.pi * f * t) for f in SAW_HZ)
        for k in range(bars * 4):
            at = int(round((downbeat_s + (bar0 * 4 + k) * beat) * sr))
            if "kick" in layers:
                add(kick, at)
            if "hats" in layers:
                add(hat, at + int(round(beat / 2 * sr)))
        bar0 += bars
    if bass:
        fade = int(0.01 * sr)
        env_edge = np.ones(int(round(bar * sr)))
        env_edge[:fade] = np.linspace(0, 1, fade)
        env_edge[-fade:] = np.linspace(1, 0, fade)
        for k in range(n_bars):
            a = int(round((downbeat_s + k * bar) * sr))
            m = min(len(env_edge), n - a)
            t = np.arange(m) / sr
            y[a: a + m] += 0.25 * np.sin(2 * np.pi * BASS_HZ[k % 8] * t) * env_edge[:m]
    y = np.clip(y * 0.8, -1.0, 1.0).astype(np.float32)
    return np.stack([y, y]) if stereo else y[None, :]


def write_wav(path, audio: np.ndarray, sr: int = 44100) -> str:
    import soundfile as sf

    sf.write(str(path), audio.T, sr, subtype="PCM_16")
    return str(path)


THREE_SECTIONS = [(32, {"kick", "hats"}), (32, {"pad"}), (32, {"kick", "saw"})]
