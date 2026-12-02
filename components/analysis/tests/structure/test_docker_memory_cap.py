import logging
import subprocess
import pytest
from audio_analysis.structure import docker_allin1 as mod

# The suite's autouse `_no_real_allin1_docker` fixture (tests/conftest.py) stubs
# DockerAllin1.analyze to "unavailable" so nothing shells out to the real
# container. These tests drive the wrapper with a fully faked subprocess, so
# they opt out the same way components/analysis/tests/structure/test_docker_allin1.py
# does — never a real `docker run`.
pytestmark = pytest.mark.uses_docker_wrapper

def _runner(monkeypatch, tmp_path, returncode=0, stdout='{"bpm": 120, "segments": []}', stderr=""):
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"RIFF")
    seen = {}
    d = mod.DockerAllin1()
    monkeypatch.setattr(d, "ensure_available", lambda: None)
    def fake_run(cmd, *, timeout):
        seen["cmd"] = cmd
        return subprocess.CompletedProcess(cmd, returncode, stdout, stderr)
    monkeypatch.setattr(d, "_run", staticmethod(fake_run))
    return d, audio, seen

def test_the_container_is_memory_capped_with_no_swap(monkeypatch, tmp_path):
    monkeypatch.delenv("ALLIN1_MEMORY_LIMIT", raising=False)
    d, audio, seen = _runner(monkeypatch, tmp_path)
    try:
        d.analyze(audio)
    except Exception:
        pass  # result parsing is not under test
    cmd = seen["cmd"]
    # G4 fix1 #3 — the code default is a DEVELOPER-LAPTOP value (4g, lowered
    # from 6g); production sets ALLIN1_MEMORY_LIMIT explicitly (see
    # infra/compose.prod.yml + docs/runbook.md), so this pins the laptop
    # default only, not a production number.
    assert cmd[cmd.index("--memory") + 1] == mod.DEFAULT_MEMORY_LIMIT == "4g"
    assert cmd[cmd.index("--memory-swap") + 1] == "4g"        # equal → the container cannot swap the VM to death
    assert cmd.index("--memory") < cmd.index(d.image_name)    # flags precede the image

def test_the_cap_is_env_tunable(monkeypatch, tmp_path):
    monkeypatch.setenv("ALLIN1_MEMORY_LIMIT", "3g")
    d, audio, seen = _runner(monkeypatch, tmp_path)
    try:
        d.analyze(audio)
    except Exception:
        pass
    assert seen["cmd"][seen["cmd"].index("--memory") + 1] == "3g"

def test_an_oom_kill_is_reported_as_such(monkeypatch, tmp_path):
    d, audio, _ = _runner(monkeypatch, tmp_path, returncode=137, stdout="", stderr="Killed")
    with pytest.raises(mod.Allin1OutOfMemory):
        d.analyze(audio)


# ── G4 fix1 #2 — a malformed ALLIN1_MEMORY_LIMIT must fall back to the
# default cap (never disable structure detection, never crash), and the
# explicit "" / "0" no-cap escape hatch must be loud about it every launch. ──

@pytest.mark.parametrize("bad_value", ["6 g", "six", "-1"])
def test_a_malformed_limit_falls_back_to_the_default_and_logs_an_error(monkeypatch, tmp_path, caplog, bad_value):
    monkeypatch.setenv("ALLIN1_MEMORY_LIMIT", bad_value)
    with caplog.at_level(logging.ERROR, logger=mod.logger.name):
        d, audio, seen = _runner(monkeypatch, tmp_path)
        try:
            d.analyze(audio)
        except Exception:
            pass
    cmd = seen["cmd"]
    assert cmd[cmd.index("--memory") + 1] == mod.DEFAULT_MEMORY_LIMIT
    assert cmd[cmd.index("--memory-swap") + 1] == mod.DEFAULT_MEMORY_LIMIT
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert errors, "a malformed ALLIN1_MEMORY_LIMIT must log a loud ERROR"
    assert any("ALLIN1_MEMORY_LIMIT" in r.message and bad_value in r.message for r in errors)


@pytest.mark.parametrize("no_cap_value", ["0", ""])
def test_the_no_cap_escape_hatch_omits_memory_flags_and_warns_every_launch(monkeypatch, tmp_path, caplog, no_cap_value):
    monkeypatch.setenv("ALLIN1_MEMORY_LIMIT", no_cap_value)
    with caplog.at_level(logging.WARNING, logger=mod.logger.name):
        d, audio, seen = _runner(monkeypatch, tmp_path)
        try:
            d.analyze(audio)
        except Exception:
            pass
    cmd = seen["cmd"]
    assert "--memory" not in cmd
    assert "--memory-swap" not in cmd
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings, "the no-cap escape hatch must warn on every launch"
    assert any("WITHOUT a memory cap" in r.message for r in warnings)


@pytest.mark.parametrize("valid_value", ["3g", "512m"])
def test_a_valid_limit_passes_through_verbatim(monkeypatch, tmp_path, valid_value):
    monkeypatch.setenv("ALLIN1_MEMORY_LIMIT", valid_value)
    d, audio, seen = _runner(monkeypatch, tmp_path)
    try:
        d.analyze(audio)
    except Exception:
        pass
    cmd = seen["cmd"]
    assert cmd[cmd.index("--memory") + 1] == valid_value
    assert cmd[cmd.index("--memory-swap") + 1] == valid_value


# ── FW5 — a memory cap too small to run docker falls back to the default ──

@pytest.mark.parametrize("tiny_value", ["1", "4m", "63m", "65535k"])
def test_a_limit_below_64_mib_falls_back_to_the_default_and_logs_an_error(monkeypatch, tmp_path, caplog, tiny_value):
    monkeypatch.setenv("ALLIN1_MEMORY_LIMIT", tiny_value)
    with caplog.at_level(logging.ERROR, logger=mod.logger.name):
        d, audio, seen = _runner(monkeypatch, tmp_path)
        try:
            d.analyze(audio)
        except Exception:
            pass
    cmd = seen["cmd"]
    assert cmd[cmd.index("--memory") + 1] == mod.DEFAULT_MEMORY_LIMIT
    assert cmd[cmd.index("--memory-swap") + 1] == mod.DEFAULT_MEMORY_LIMIT
    errors = [r for r in caplog.records if r.levelno == logging.ERROR]
    assert errors, "a limit below 64 MiB must log a loud ERROR"
    assert any("ALLIN1_MEMORY_LIMIT" in r.message and tiny_value in r.message for r in errors)


@pytest.mark.parametrize("valid_high_value", ["64m", "65536k", "512m", "3g"])
def test_a_limit_at_or_above_64_mib_passes_through_verbatim(monkeypatch, tmp_path, valid_high_value):
    monkeypatch.setenv("ALLIN1_MEMORY_LIMIT", valid_high_value)
    d, audio, seen = _runner(monkeypatch, tmp_path)
    try:
        d.analyze(audio)
    except Exception:
        pass
    cmd = seen["cmd"]
    assert cmd[cmd.index("--memory") + 1] == valid_high_value
    assert cmd[cmd.index("--memory-swap") + 1] == valid_high_value


# ── CPU cap + model-cache volume (PRPs/structure-detection-background-ux) ──

def _cmd(monkeypatch, tmp_path):
    d, audio, seen = _runner(monkeypatch, tmp_path)
    try:
        d.analyze(audio)
    except Exception:
        pass
    return d, seen["cmd"]


def test_the_container_is_cpu_capped_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("ALLIN1_CPUS", raising=False)
    d, cmd = _cmd(monkeypatch, tmp_path)
    assert cmd[cmd.index("--cpus") + 1] == str(mod.default_cpus())
    assert mod.default_cpus() >= 1
    assert cmd.index("--cpus") < cmd.index(d.image_name)


def test_the_cpu_cap_is_env_tunable(monkeypatch, tmp_path):
    monkeypatch.setenv("ALLIN1_CPUS", "2.5")
    _, cmd = _cmd(monkeypatch, tmp_path)
    assert cmd[cmd.index("--cpus") + 1] == "2.5"


@pytest.mark.parametrize("off", ["", "0"])
def test_the_cpu_cap_can_be_switched_off(monkeypatch, tmp_path, off):
    monkeypatch.setenv("ALLIN1_CPUS", off)
    _, cmd = _cmd(monkeypatch, tmp_path)
    assert "--cpus" not in cmd


@pytest.mark.parametrize("bad", ["lots", "-2", "nan", "inf"])
def test_a_malformed_cpu_value_falls_back_to_the_default(monkeypatch, tmp_path, caplog, bad):
    monkeypatch.setenv("ALLIN1_CPUS", bad)
    with caplog.at_level(logging.ERROR, logger=mod.logger.name):
        _, cmd = _cmd(monkeypatch, tmp_path)
    assert cmd[cmd.index("--cpus") + 1] == str(mod.default_cpus())
    assert any("ALLIN1_CPUS" in r.message for r in caplog.records)


def test_model_weights_are_cached_in_a_named_volume(monkeypatch, tmp_path):
    monkeypatch.delenv("ALLIN1_CACHE_VOLUME", raising=False)
    d, cmd = _cmd(monkeypatch, tmp_path)
    mount = f"{mod.DEFAULT_CACHE_VOLUME}:/root/.cache"
    assert mount in cmd
    assert cmd[cmd.index(mount) - 1] == "-v"
    assert cmd.index(mount) < cmd.index("--entrypoint")


def test_the_cache_volume_is_env_tunable_and_can_be_disabled(monkeypatch, tmp_path):
    monkeypatch.setenv("ALLIN1_CACHE_VOLUME", "my-cache")
    _, cmd = _cmd(monkeypatch, tmp_path)
    assert "my-cache:/root/.cache" in cmd
    monkeypatch.setenv("ALLIN1_CACHE_VOLUME", "")
    _, cmd = _cmd(monkeypatch, tmp_path)
    assert not any(str(c).endswith(":/root/.cache") for c in cmd)


def test_a_bad_cache_volume_name_never_reaches_docker(monkeypatch, tmp_path):
    monkeypatch.setenv("ALLIN1_CACHE_VOLUME", "C:/some path;rm")
    _, cmd = _cmd(monkeypatch, tmp_path)
    assert f"{mod.DEFAULT_CACHE_VOLUME}:/root/.cache" in cmd


def test_a_timeout_raises_the_typed_error(monkeypatch, tmp_path):
    d, audio, _ = _runner(monkeypatch, tmp_path)

    def slow(cmd, *, timeout):
        raise subprocess.TimeoutExpired(cmd, timeout)

    monkeypatch.setattr(d, "_run", staticmethod(slow))
    with pytest.raises(mod.Allin1Timeout):
        d.analyze(audio)
    assert issubclass(mod.Allin1Timeout, RuntimeError)
