"""How abrupt each join sounds, measured — not judged by the AI.

Per join, one beat before vs one beat after the bar line in the RENDER: level (rms dB), spectral centroid
(octaves), low band (< 150 Hz, dB) and key clash (`chroma_dist`: 1 − cosine of the two 12-bin pitch-class
profiles, 80–2000 Hz; 0 when either side is quiet). Each is normalised (6 dB, 0.5 oct, 6 dB, 0.5) and
`raw` is the largest. A big jump is not abrupt if the original already had it: the `baseline` is the same measure at the
original's own boundaries — out of the outgoing section and into the incoming one — and only the `excess`
over it counts. A join the original already had (A then B) therefore scores ~0 excess.

Window geometry: both windows start `guard` (half the crossfade) after a beat onset and end `guard` before
the next, so a kick's attack sits at the same place in each (otherwise steady material reads as a change).
The after-window starts once the outgoing ring-out tail has cleared — measured inside the tail, a cut into
silence would read as a gentle fade. When a join HAS a ring-out, the overlap beat itself is measured too
(skip 0) and the worse of the two counts: that is where a doubled kick or bass would sit. The baseline uses
the same geometry (and the same worse-of-two) on the original."""
from __future__ import annotations

from typing import Optional

import numpy as np

from . import join_defaults as jd
from .cutlist import join_settings

DB_FLOOR = -90.0
QUIET_DB = -70.0  # under this the centroid is meaningless: no centroid delta


def _db(power: float) -> float:
    return max(DB_FLOOR, 10.0 * np.log10(max(power, 1e-30)))


def _stats(x: np.ndarray, sr: int) -> tuple[float, float, float]:
    """(level dB, centroid Hz, low dB) of a mono window."""
    if len(x) < 16:
        return DB_FLOOR, 0.0, DB_FLOOR
    power = float(np.mean(x.astype(np.float64) ** 2))
    spec = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    total = float(spec.sum())
    centroid = float((spec * freqs).sum() / total) if total > 0 else 0.0
    low = float(spec[freqs < jd.LOW_SCORE_HZ].sum()) / max(total, 1e-30) * power
    return _db(power), centroid, _db(low)


def _chroma(x: np.ndarray, sr: int) -> Optional[np.ndarray]:
    """Unit-length 12-bin pitch-class profile of a mono window inside CHROMA_BAND_HZ; None without
    energy there."""
    if len(x) < 64:
        return None
    spec = np.abs(np.fft.rfft(x.astype(np.float64) * np.hanning(len(x)))) ** 2
    freqs = np.fft.rfftfreq(len(x), 1.0 / sr)
    lo, hi = jd.CHROMA_BAND_HZ
    band = (freqs >= lo) & (freqs <= hi)
    if not band.any() or float(spec[band].sum()) <= 1e-20:
        return None
    pc = (np.round(12.0 * np.log2(freqs[band] / 440.0)).astype(int) + 9) % 12  # C = 0, A = 9
    v = np.bincount(pc, weights=spec[band], minlength=12)
    norm = float(np.linalg.norm(v))
    return v / norm if norm > 0 else None


def measure(audio: np.ndarray, sr: int, at: int, beat_n: int, guard: int, skip: int = 0) -> dict:
    """Deltas (after − before) around sample `at`: the beat before the line vs the beat starting `skip`
    samples after it, each trimmed by `guard` at both ends."""
    mono = audio.mean(axis=0) if audio.ndim == 2 else audio
    n = len(mono)
    b0, b1 = max(0, at - beat_n + guard), max(0, at - guard)
    a0, a1 = min(n, at + skip + guard), min(n, at + skip + beat_n - guard)
    lb, cb, wb = _stats(mono[b0:b1], sr)
    la, ca, wa = _stats(mono[a0:a1], sr)
    oct_ = float(np.log2(ca / cb)) if lb > QUIET_DB and la > QUIET_DB and ca > 0 and cb > 0 else 0.0
    chroma = 0.0
    if lb > QUIET_DB and la > QUIET_DB:
        pb, pa = _chroma(mono[b0:b1], sr), _chroma(mono[a0:a1], sr)
        if pb is not None and pa is not None:
            chroma = float(min(1.0, max(0.0, 1.0 - float(np.dot(pb, pa)))))
    d = {"level_db": la - lb, "centroid_oct": oct_, "low_db": wa - wb, "chroma_dist": chroma}
    d["raw"] = max(abs(d["level_db"]) / jd.NORM_LEVEL_DB, abs(d["centroid_oct"]) / jd.NORM_CENTROID_OCT,
                   abs(d["low_db"]) / jd.NORM_LOW_DB, chroma / jd.NORM_CHROMA_DIST)
    return d


def _worst(audio: np.ndarray, sr: int, at: int, beat_n: int, guard: int, skip: int, tailed: bool) -> dict:
    """The measure after the ring-out; with a ring-out, also the overlap beat — whichever is worse."""
    after = measure(audio, sr, at, beat_n, guard, skip)
    if not tailed:
        return after
    overlap = measure(audio, sr, at, beat_n, guard, 0)
    return overlap if overlap["raw"] > after["raw"] else after


def _original_raw(src: np.ndarray, sr: int, song: dict, bar: int, beat_n: int, guard: int,
                  skip: int, tailed: bool = False) -> Optional[float]:
    if bar <= 0 or bar >= int(song["bars"]):
        return None  # the song's own start/end: nothing came before / after
    at = int(round((float(song["downbeat_s"]) + bar * float(song["bar_s"])) * sr))
    return _worst(src, sr, at, beat_n, guard, skip, tailed)["raw"]


def score_joins(src: np.ndarray, rendered: np.ndarray, sr: int, song_map: dict, cut_list: dict) -> list[dict]:
    song = song_map["song"]
    secs = {s["id"]: s for s in song_map["sections"]}
    bar_s = float(song["bar_s"])
    beat_n = int(round(bar_s / 4 * sr))
    pieces = cut_list["pieces"]
    out = []
    for i, j in enumerate(cut_list.get("joins") or []):
        if i + 1 >= len(pieces):
            break
        js = join_settings(j)
        guard = int(round(js.crossfade_ms / 2000.0 * sr))
        contiguous = int(pieces[i + 1]["src_bar"]) == int(pieces[i]["src_bar"]) + int(pieces[i]["bars"])
        # whole beats, so the after-window keeps the same beat phase as the before-window
        skip = 0 if contiguous else int(np.ceil(js.tail_beats - 1e-9)) * beat_n
        at_bar = int(j.get("at_dst_bar", pieces[i + 1]["dst_bar"]))
        tailed = not contiguous and js.tail_beats > 0
        d = _worst(rendered, sr, int(round(at_bar * bar_s * sr)), beat_n, guard, skip, tailed)
        x, y = secs.get(pieces[i]["section"]), secs.get(pieces[i + 1]["section"])
        refs = []
        if x is not None:
            refs.append(_original_raw(src, sr, song, int(x["start_bar"]) + int(x["bars"]), beat_n, guard, skip,
                                      tailed))
        if y is not None:
            refs.append(_original_raw(src, sr, song, int(y["start_bar"]), beat_n, guard, skip, tailed))
        baseline = max([r for r in refs if r is not None], default=0.0)
        excess = max(0.0, d["raw"] - baseline)
        out.append({"index": i, "at_dst_bar": at_bar, "raw": round(d["raw"], 3), "baseline": round(baseline, 3),
                    "excess": round(excess, 3), "abrupt": bool(excess >= jd.ABRUPT_EXCESS),
                    "level_db": round(d["level_db"], 2), "centroid_oct": round(d["centroid_oct"], 3),
                    "low_db": round(d["low_db"], 2),
                    "chroma_dist": round(d["chroma_dist"], 3)})
    return out
