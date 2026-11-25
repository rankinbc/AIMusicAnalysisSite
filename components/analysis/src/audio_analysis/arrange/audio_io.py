"""Decode a mix once at 44.1 kHz (the grid needs milliseconds: MP3 decode drifts ±70 ms, so non-WAV input goes
through converters.to_wav) and derive the 22.05 kHz mono copy the features use."""
from __future__ import annotations

from pathlib import Path

import numpy as np

SR = 44100
FEATURE_SR = 22050


def load_44k(path: str) -> np.ndarray:
    """(channels, samples) float32 at 44.1 kHz. Raises ValueError when the file cannot be decoded."""
    import soundfile as sf

    p = Path(path)
    if not p.is_file():
        raise ValueError(f"audio file not found: {path}")
    direct = p.suffix.lower() == ".wav"
    if direct:
        try:
            audio, sr = sf.read(str(p), always_2d=True, dtype="float32")
            if sr == SR:
                return np.ascontiguousarray(audio.T)
        except Exception:  # unreadable or odd WAV: the converter below gets a second try
            pass
    from ..converters import to_wav

    try:
        tmp = to_wav(p, target_sr=SR)
    except Exception as exc:  # any decoder failure is "undecodable" to the caller
        raise ValueError(f"could not decode audio: {exc}") from exc
    try:
        audio, _ = sf.read(str(tmp), always_2d=True, dtype="float32")
        return np.ascontiguousarray(audio.T)
    finally:
        tmp.unlink(missing_ok=True)


def mono_22k(audio: np.ndarray) -> np.ndarray:
    """Exact 2:1 polyphase downsample of the channel mean (44.1 → 22.05 kHz)."""
    from scipy.signal import resample_poly

    mono = audio.mean(axis=0) if audio.ndim == 2 else audio
    return resample_poly(mono.astype(np.float32), 1, 2).astype(np.float32)


def as_stereo(audio: np.ndarray) -> np.ndarray:
    audio = np.asarray(audio, dtype=np.float32)
    if audio.ndim == 1:
        audio = audio[None, :]
    if audio.shape[0] == 1:
        return np.vstack([audio, audio])
    return audio[:2]
