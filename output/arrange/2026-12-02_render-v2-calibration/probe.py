"""Render v1 vs v2 calibration probe (PRPs/arrange-trust-and-hear-the-change.md, task E1).

Run twice with the worker venv python, from the repo root:
  PYTHONPATH=<82809b2 checkout>/components/analysis/src  python probe.py --tag v1 --work <scratch dir>
  PYTHONPATH=components/analysis/src                      python probe.py --tag v2 --work <scratch dir>

Reads the stored song maps in ./maps (exported from arrange_preps), builds three canned orders per track,
renders each, and writes a short "joins reel" FLAC per render (the bars around every changed join) plus
scores_<tag>.json. The v2 pass also re-scores the v1 renders with the v2 scorer and scores the identity
order, which is what NORM_CHROMA_DIST is tuned against.
"""
from __future__ import annotations

import argparse
import json
import pathlib

import numpy as np
import soundfile as sf

from audio_analysis.arrange import build_cut_list, original_order, render_cut_list

HERE = pathlib.Path(__file__).parent
REPO = HERE.parents[2]
SR = 44100
PRE_BARS = POST_BARS = 4


def orders(song_map: dict) -> dict[str, list[dict]]:
    base = original_order(song_map)
    secs = song_map["sections"]
    n = len(base)
    out = {"identity": base}
    drum = next((i for i, s in enumerate(secs) if i > 0 and float(s.get("drums", 0)) >= 0.6), 1)
    out["a_drums_first"] = [base[drum]] + base[:drum] + base[drum + 1:]
    i, j = n // 3, (2 * n) // 3
    sw = list(base)
    sw[i], sw[j] = sw[j], sw[i]
    out["b_swap"] = sw
    out["c_remove"] = base[: n // 2] + base[n // 2 + 1:]
    return out


def changed_joins(cut: dict) -> list[int]:
    p = cut["pieces"]
    return [p[k + 1]["dst_bar"] for k in range(len(p) - 1) if p[k + 1]["src_bar"] != p[k]["src_bar"] + p[k]["bars"]]


def reel(audio: np.ndarray, bar_s: float, bars: list[int]) -> np.ndarray:
    gap = np.zeros((int(0.5 * SR), audio.shape[1]), dtype=audio.dtype)
    parts = []
    for b in bars:
        a = max(0, int(round((b - PRE_BARS) * bar_s * SR)))
        z = min(len(audio), int(round((b + POST_BARS) * bar_s * SR)))
        parts += [audio[a:z], gap]
    return np.concatenate(parts) if parts else gap


def mmss(s: float) -> str:
    return f"{int(s // 60)}:{int(s % 60):02d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True, choices=["v1", "v2"])
    ap.add_argument("--work", required=True)
    a = ap.parse_args()
    work = pathlib.Path(a.work)
    work.mkdir(parents=True, exist_ok=True)
    result: dict = {}
    for mp in sorted((HERE / "maps").glob("*.json")):
        doc = json.loads(mp.read_text(encoding="utf-8"))
        song_map, name = doc["song_map"], mp.stem
        audio_path = str(REPO / "data" / doc["path"])
        bar_s = float(song_map["song"]["bar_s"])
        result[name] = {}
        for oname, order in orders(song_map).items():
            cut = build_cut_list(song_map, order)
            full = work / f"{name}_{oname}_{a.tag}.flac"
            r = render_cut_list(audio_path, song_map, cut, str(full))
            bars = changed_joins(cut)
            entry = {"changed_join_bars": bars, "tail_beats": cut["joins"][0]["tail_beats"] if cut["joins"] else None,
                     "join_scores": r["join_scores"]}
            if a.tag == "v2":
                from audio_analysis.arrange.audio_io import as_stereo, load_44k
                from audio_analysis.arrange.models import Grid
                from audio_analysis.arrange.join_score import score_joins
                from audio_analysis.arrange.render import render_audio

                src = as_stereo(load_44k(audio_path))
                _, meta = render_audio(src, SR, Grid.from_song(song_map["song"]), cut)
                entry["limited_ms"] = meta.get("limited_ms")
                v1_full = work / f"{name}_{oname}_v1.flac"
                if v1_full.exists():
                    v1_audio, _ = sf.read(str(v1_full), dtype="float32", always_2d=True)
                    v1_cut = json.loads((work / f"{name}_{oname}_v1.cut.json").read_text())
                    entry["v1_rescored_with_v2"] = score_joins(src, v1_audio.T, SR, song_map, v1_cut)
            else:
                (work / f"{name}_{oname}_v1.cut.json").write_text(json.dumps(cut))
            if oname != "identity" and bars:
                audio, _ = sf.read(str(full), dtype="float32", always_2d=True)
                sf.write(str(HERE / f"{name}_{oname}_{a.tag}_joins.flac"), reel(audio, bar_s, bars), SR,
                         format="FLAC", subtype="PCM_16")
                entry["reel"] = [{"bar": b + 1, "at_in_full_render": mmss(b * bar_s),
                                  "at_in_reel": mmss(k * ((PRE_BARS + POST_BARS) * bar_s + 0.5) + PRE_BARS * bar_s)}
                                 for k, b in enumerate(bars)]
            result[name][oname] = entry
            print(name, oname, a.tag, "joins", len(cut["joins"]), "changed", len(bars), flush=True)
    (HERE / f"scores_{a.tag}.json").write_text(json.dumps(result, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
