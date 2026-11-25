import numpy as np
import pytest
import soundfile as sf

from audio_analysis.arrange import build_cut_list, render_cut_list
from audio_analysis.arrange.models import Grid
from audio_analysis.arrange.render import render_audio
from tests.arrange.conftest import build_map, sine_source

SR = 22050
SMALL = [("A", "intro", 0, 8, 0.4, 1.0, -14.0), ("B", "groove", 8, 8, 0.6, 1.0, -12.0),
         ("C", "drop", 16, 8, 0.9, 1.0, -10.0)]


@pytest.fixture(scope="module")
def small():
    m = build_map(SMALL)
    src = sine_source(m["song"]["seconds"] + 2, SR)
    return m, src, Grid.from_song(m["song"])


def test_output_length_is_bars_plus_ringout(small):
    m, src, grid = small
    cl = build_cut_list(m, [{"section": "C"}, {"section": "A"}, {"section": "B"}])
    out, meta = render_audio(src, SR, grid, cl)
    bar_n = int(round(grid.bar_s * SR))
    assert out.shape == (2, int(round(cl["total_bars"] * grid.bar_s * SR)) + bar_n)
    assert meta["body_seconds"] == pytest.approx(cl["seconds"], abs=1e-3)


def test_no_sample_discontinuity_at_joins_for_a_continuous_sine(small):
    m, src, grid = small
    order = [{"section": "C"}, {"section": "A", "bars": 8}, {"section": "C"}, {"section": "B"}]
    cl = build_cut_list(m, order, {0: {"crossfade_ms": 10}, 1: {"tail_beats": 0}, 2: {"reverse_swell": True}})
    out, _ = render_audio(src, SR, grid, cl)
    assert float(np.max(np.abs(np.diff(out, axis=1)))) < 0.2


def test_identity_order_reproduces_the_source(small):
    m, src, grid = small
    cl = build_cut_list(m, [{"section": s[0]} for s in SMALL])
    out, _ = render_audio(src, SR, grid, cl)
    d = int(round(grid.downbeat_s * SR))
    n = int(round(cl["total_bars"] * grid.bar_s * SR))  # the body; the ring-out after it fades away
    a, b = out[0, 200:n], src[0, d + 200: d + n]
    assert float(np.corrcoef(a, b)[0, 1]) > 0.99
    assert float(np.max(np.abs(a - b))) < 0.02


def test_render_cut_list_writes_flac_pcm16_stereo(tmp_path, three_wav, three_map):
    cl = build_cut_list(three_map, [{"section": "B", "bars": 8}, {"section": "A", "bars": 8}])
    out = tmp_path / "r1.flac"
    res = render_cut_list(three_wav, three_map, cl, str(out))
    info = sf.info(str(out))
    assert (info.format, info.subtype, info.samplerate, info.channels) == ("FLAC", "PCM_16", 44100, 2)
    assert res["seconds"] == pytest.approx(17 * three_map["song"]["bar_s"], abs=0.01)
    assert len(res["join_scores"]) == 1 and res["join_scores"][0]["index"] == 0


def test_empty_cut_list_and_missing_file_fail(small, three_map, tmp_path):
    m, src, grid = small
    with pytest.raises(ValueError):
        render_audio(src, SR, grid, {"pieces": [], "joins": []})
    cl = build_cut_list(three_map, [{"section": "A"}])
    with pytest.raises(ValueError, match="not found"):
        render_cut_list(str(tmp_path / "nope.wav"), three_map, cl, str(tmp_path / "x.flac"))
