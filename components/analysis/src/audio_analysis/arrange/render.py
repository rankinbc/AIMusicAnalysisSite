"""Render a cut list from the user's own mix — ported from TranceGen splice/render.py and extended.

Each piece is the source between its bar lines, joined to the next with an equal-power crossfade (10–30 ms,
per join) centred on the bar line, so the cut is on the downbeat and nothing clicks. Extensions over the
port: per-join settings, stereo, an outgoing-tail ring-out (the outgoing source keeps playing past its end
for `tail_beats`, cos-faded, at `tail_gain_db`, under the incoming piece — so a reverb/delay tail is not
chopped), a 1-bar ring-out after the last piece, and FLAC PCM_16 output. The render starts on bar 0 of the
arrangement at t = 0 (the original's pickup before its downbeat is not carried)."""
from __future__ import annotations

from typing import Optional

import numpy as np
from scipy.signal import fftconvolve

from . import join_defaults as jd
from .audio_io import SR, as_stereo, load_44k
from .cutlist import join_settings
from .models import Grid

TAIL_LEVEL = 0.7          # reverse swell level (rms) as a share of the incoming piece's opening beat
TAIL_DECAY_SHARE = 1 / 3  # the synthetic reverb's decay, as a share of a bar


def _segment(src: np.ndarray, a: int, b: int) -> np.ndarray:
    """src[:, a:b] with zeros where the source has no samples."""
    ch, n = src.shape
    out = np.zeros((ch, max(0, b - a)), np.float32)
    lo, hi = max(a, 0), min(b, n)
    if hi > lo:
        out[:, lo - a: hi - a] = src[:, lo:hi]
    return out


def _quarter(n: int) -> np.ndarray:
    return np.linspace(0.0, np.pi / 2, n, endpoint=False) if n > 0 else np.zeros(0)


def _envelope(body: int, h_in: int, h_out: int, tail: int, gain: float) -> np.ndarray:
    """Gain over [−h_in, body + h_out + tail) of one piece. Fade-in: sin over 2·h_in. Fade-out over 2·h_out:
    from 1 down to `gain` when a tail follows (no dip, no bump), else down to 0. Tail: gain·cos to 0."""
    n = h_in + body + h_out + tail
    e = np.ones(n, np.float32)
    if h_in:
        e[: 2 * h_in] = np.sin(_quarter(2 * h_in))
    if h_out:
        c = np.cos(_quarter(2 * h_out))
        start = h_in + body - h_out
        e[start: start + 2 * h_out] = gain + (1.0 - gain) * c if tail else c
    if tail:
        e[n - tail:] = gain * np.cos(_quarter(tail))
    return e


def _reverse_swell(head: np.ndarray, sr: int, bar_n: int) -> np.ndarray:
    """The first beat of the incoming piece through a decaying noise reverb, reversed, over one bar."""
    rng = np.random.default_rng(13)
    t = np.arange(bar_n) / sr
    ir = rng.standard_normal(bar_n) * np.exp(-t / (bar_n / sr * TAIL_DECAY_SHARE))
    tail = np.array([fftconvolve(chan, ir)[:bar_n][::-1] for chan in head], np.float32)
    level = float(np.sqrt(np.mean(tail ** 2))) or 1.0
    want = TAIL_LEVEL * float(np.sqrt(np.mean(head ** 2))) if np.any(head) else 0.0
    tail *= want / level
    peak = float(np.max(np.abs(tail))) if tail.size else 0.0
    if peak > 1.0:
        tail /= peak
    return tail * np.linspace(0.0, 1.0, bar_n, dtype=np.float32)


def _runs(pieces: list[dict]) -> list[tuple[int, int]]:
    """(first, last) piece index of each run whose source is continuous (B right after A, or A's bars 1–16
    then 17–32). A run is rendered as ONE segment: crossfading or tailing a signal into its own
    continuation would double it (+3 dB bump, comb filtering), so such a join is no join at all and its
    settings are ignored."""
    runs: list[tuple[int, int]] = []
    for i, p in enumerate(pieces):
        if runs:
            q = pieces[runs[-1][1]]
            if int(p["src_bar"]) == int(q["src_bar"]) + int(q["bars"]):
                runs[-1] = (runs[-1][0], i)
                continue
        runs.append((i, i))
    return runs


def render_audio(src: np.ndarray, sr: int, grid: Grid, cut_list: dict) -> tuple[np.ndarray, dict]:
    """(stereo float32 audio, meta). Pure: arrays in, arrays out."""
    src = as_stereo(src)
    pieces = cut_list["pieces"]
    if not pieces:
        raise ValueError("the cut list has no pieces")
    joins = [join_settings(j) for j in (cut_list.get("joins") or [])]
    joins += [join_settings() for _ in range(len(pieces) - 1 - len(joins))]
    bar_n = int(round(grid.bar_s * sr))
    total_bars = sum(int(p["bars"]) for p in pieces)
    body_n = int(round(total_bars * grid.bar_s * sr))
    ring_n = int(round(jd.FINAL_RINGOUT_BARS * grid.bar_s * sr))
    n_out = body_n + ring_n
    halves = [int(round(j.crossfade_ms / 2000.0 * sr)) for j in joins]
    out = np.zeros((src.shape[0], n_out + 4 * bar_n), np.float32)
    rows = []
    for first, i in _runs(pieces):
        p = {**pieces[first], "bars": sum(int(q["bars"]) for q in pieces[first: i + 1])}
        last = i == len(pieces) - 1
        h_in = halves[first - 1] if first > 0 else 0
        h_out = 0 if last else halves[i]
        if last:
            tail, gain = ring_n, 1.0
        else:
            tail = int(round(joins[i].tail_beats * grid.beat_s * sr))
            gain = float(10 ** (joins[i].tail_gain_db / 20.0))
        s0 = int(round(grid.bar_time(int(p["src_bar"])) * sr))
        s1 = int(round(grid.bar_time(int(p["src_bar"]) + int(p["bars"])) * sr))
        d0 = int(round(int(p["dst_bar"]) * grid.bar_s * sr))
        seg = _segment(src, s0 - h_in, s1 + h_out + tail)
        seg *= _envelope(s1 - s0, h_in, h_out, tail, gain)[None, :]
        o = d0 - h_in
        lo = max(o, 0)
        out[:, lo: o + seg.shape[1]] += seg[:, lo - o:]
        swell = first > 0 and joins[first - 1].reverse_swell
        if swell:
            head = _segment(src, s0, s0 + int(round(grid.beat_s * sr)))
            sw = _reverse_swell(head, sr, bar_n)
            start = max(0, d0 - bar_n)
            out[:, start:d0] += sw[:, bar_n - (d0 - start):]
        rows.append({"section": p["section"], "src_bar": int(p["src_bar"]), "bars": int(p["bars"]),
                     "dst_bar": int(p["dst_bar"]), "src_s": round(s0 / sr, 5), "dst_s": round(d0 / sr, 5),
                     "reverse_swell": bool(swell)})
    out = out[:, :n_out]
    edge = min(int(jd.EDGE_S * sr), n_out // 2)
    if edge:
        out[:, :edge] *= np.linspace(0.0, 1.0, edge, dtype=np.float32)
        out[:, n_out - edge:] *= np.linspace(1.0, 0.0, edge, dtype=np.float32)
    np.clip(out, -1.0, 1.0, out=out)
    meta = {"render_version": jd.RENDER_VERSION, "tempo": grid.tempo, "bar_s": round(grid.bar_s, 6),
            "seconds": round(n_out / sr, 4), "body_seconds": round(body_n / sr, 4), "segments": rows}
    return out, meta


def render_cut_list(audio_path: str, song_map: dict, cut_list: dict, out_path: str,
                    src: Optional[np.ndarray] = None) -> dict:
    """Writes FLAC PCM_16 44.1 kHz stereo to out_path; returns {"seconds", "join_scores"}."""
    import soundfile as sf

    from .join_score import score_joins

    audio = as_stereo(load_44k(audio_path) if src is None else src)
    grid = Grid.from_song(song_map["song"])
    rendered, meta = render_audio(audio, SR, grid, cut_list)
    scores = score_joins(audio, rendered, SR, song_map, cut_list)
    sf.write(out_path, rendered.T, SR, format="FLAC", subtype="PCM_16")
    return {"seconds": meta["seconds"], "join_scores": scores}
