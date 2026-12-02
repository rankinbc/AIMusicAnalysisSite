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


# ── render v2: plain splice by default, band-split ring-out, source-peak limiter, seeded dither ──────────

MIXED = [("A", "groove", 0, 8, 0.6, 1.0, -12.0), ("B", "drop", 8, 8, 0.9, 1.0, -10.0),
         ("C", "breakdown", 16, 8, 0.3, 0.0, -18.0)]


def _band_db(x: np.ndarray, sr: int, lo: float, hi: float) -> float:
    mono = x.mean(axis=0).astype(np.float64)
    spec = np.abs(np.fft.rfft(mono * np.hanning(len(mono)))) ** 2
    f = np.fft.rfftfreq(len(mono), 1.0 / sr)
    return 10.0 * np.log10(max(float(spec[(f >= lo) & (f < hi)].sum()), 1e-30))


@pytest.fixture(scope="module")
def mixed():
    """A: kick+hats | B: kick+hats+saw | C: pad only — all with a bass note per bar. A then C is a real
    join: what follows A in the source (B's first beat) carries a kick."""
    from tests.arrange.synth import make_track

    m = build_map(MIXED)
    src = make_track([(8, {"kick", "hats"}), (8, {"kick", "hats", "saw"}), (8, {"pad"})], sr=SR, bass=True)
    return m, src, Grid.from_song(m["song"])


def _beat_after_join(out, grid):
    at, beat = int(round(8 * grid.bar_s * SR)), int(round(grid.beat_s * SR))
    return out[:, at + 300: at + beat]


def _incoming_beat(src, grid):
    at, beat = int(round(grid.bar_time(16) * SR)), int(round(grid.beat_s * SR))
    return src[:, at + 300: at + beat]


def test_default_join_is_a_plain_splice_with_no_low_doubling(mixed):
    m, src, grid = mixed
    cl = build_cut_list(m, [{"section": "A"}, {"section": "C"}])
    assert cl["joins"][0]["tail_beats"] == 0
    out, meta = render_audio(src, SR, grid, cl)
    rise = _band_db(_beat_after_join(out, grid), SR, 0, 150) - _band_db(_incoming_beat(src, grid), SR, 0, 150)
    assert abs(rise) <= 1.0
    assert meta["limited_ms"] == 0


def test_ring_out_keeps_the_highs_and_drops_the_lows(mixed):
    m, src, grid = mixed
    cl = build_cut_list(m, [{"section": "A"}, {"section": "C"}], {0: {"tail_beats": 1, "tail_gain_db": 0}})
    out, _ = render_audio(src, SR, grid, cl)
    after, incoming = _beat_after_join(out, grid), _incoming_beat(src, grid)
    assert _band_db(after, SR, 0, 150) - _band_db(incoming, SR, 0, 150) <= 1.5   # the next bar's kick is not doubled
    assert _band_db(after, SR, 2000, 11000) - _band_db(incoming, SR, 2000, 11000) > 6.0  # its hats/saw ring out


def test_limiter_holds_the_source_peak_and_leaves_the_rest_untouched():
    m = build_map(SMALL)
    grid = Grid.from_song(m["song"])
    n = int((m["song"]["seconds"] + 8) * SR)
    t = np.arange(n) / SR
    half = int(round(grid.bar_time(12) * SR))
    mono = np.where(np.arange(n) < half, np.sin(2 * np.pi * 1000 * t), np.sin(2 * np.pi * 1300 * t)) * 0.95
    src = np.stack([mono, mono]).astype(np.float32)
    # C then A: what rings out under A is the source after C (1300 Hz) — the sum would reach ~1.9
    cl = build_cut_list(m, [{"section": "C"}, {"section": "A"}], {0: {"tail_beats": 4, "tail_gain_db": 0}})
    out, meta = render_audio(src, SR, grid, cl)
    peak = float(np.max(np.abs(src)))
    assert float(np.max(np.abs(out))) <= peak + 1e-6
    assert meta["limited_ms"] > 0
    join, beat, w = int(round(8 * grid.bar_s * SR)), int(round(grid.beat_s * SR)), int(0.02 * SR)
    c0, a0 = int(round(grid.bar_time(16) * SR)), int(round(grid.bar_time(0) * SR))
    lo, hi = 1000, join - beat - 3 * w                       # C's body, before the ring-out is prepared
    assert np.array_equal(out[:, lo:hi], src[:, c0 + lo: c0 + hi])
    lo, hi = join + 4 * beat + 3 * w, join + 6 * beat        # A, once the ring-out has ended
    assert np.array_equal(out[:, lo:hi], src[:, a0 + (lo - join): a0 + (hi - join)])


def test_flac_is_dithered_16_bit_and_reproducible(tmp_path, three_wav, three_map):
    from audio_analysis.arrange.audio_io import SR as SR44, as_stereo, load_44k

    cl = build_cut_list(three_map, [{"section": "B", "bars": 8}, {"section": "A", "bars": 8}])
    a, b = tmp_path / "a.flac", tmp_path / "b.flac"
    render_cut_list(three_wav, three_map, cl, str(a))
    render_cut_list(three_wav, three_map, cl, str(b))
    pa, _ = sf.read(str(a), dtype="int16")
    pb, _ = sf.read(str(b), dtype="int16")
    assert sf.info(str(a)).subtype == "PCM_16" and np.array_equal(pa, pb)
    ref, _ = render_audio(as_stereo(load_44k(three_wav)), SR44, Grid.from_song(three_map["song"]), cl)
    assert float(np.max(np.abs(pa.T / 32767.0 - ref))) <= 2.0 / 32767.0
