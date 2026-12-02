"""Docker wrapper for the ``allin1`` music structure analyzer.

Runs allin1 inside a Python 3.11 Linux container (image ``allin1:latest``) so
the worker host — which may be Windows / Python 3.13 — never has to build
madmom/natten natively. The worker calls :meth:`DockerAllin1.analyze`; only the
analyzer runs in the container.

Adapted from ``AbletonAIAnalysis/shared/allin1/docker_allin1.py``: trimmed to
the analyze path the pipeline needs, and switched from ``print`` to ``logging``
so it doesn't pollute worker stdout. Build the image with::

    docker build -t allin1:latest docker/allin1

allin1's JSON shape (start/end in **seconds**)::

    {"bpm": 128.0, "beats": [...], "downbeats": [...],
     "segments": [{"label": "intro", "start": 0.0, "end": 7.5}, ...]}
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import List

logger = logging.getLogger(__name__)

DEFAULT_IMAGE = "allin1:latest"
# allin1 runs demucs source-separation first, which is slow on CPU: ~10-20 min
# for a full-length (5-8 min) track. The old 300 s default silently timed out on
# real songs → arrangement came back "not assessed". Default generous (30 min)
# so CPU runs complete; prod on GPU (~10-15 s) can lower it via ALLIN1_TIMEOUT.
DEFAULT_TIMEOUT_S = 1800

# G4 — the container, not the host VM, must be the thing that dies. allin1's
# demucs separation step is memory-hungry and previously ran with NO cap: on
# this dev box a single 9-minute track took the whole Docker/WSL VM down
# three times. --memory == --memory-swap (not a higher swap ceiling) so the
# container can't page itself to death and drag the VM with it; Docker just
# OOM-kills the container (exit 137) instead. Env-tunable via
# ALLIN1_MEMORY_LIMIT; "" or "0" disables the flags entirely (e.g. a
# GPU/managed host where memory is already fenced another way).
# G4 fix1 #3 — this is a DEVELOPER-LAPTOP default (was 6g; lowered so an
# unset env var on a laptop with modest free RAM still can't repeat the
# 15.6 GiB-VM crash this cap exists to prevent). Production sets its OWN
# value explicitly on the worker service that can launch this container
# (infra/compose.prod.yml, sized to the deployed VM's RAM) — see
# docs/runbook.md "Sizing the structure-detection memory cap".
DEFAULT_MEMORY_LIMIT = "4g"

# Model weights (demucs via torch-hub, allin1 via HF-hub) land in the
# container's /root/.cache. With `docker run --rm` and no mount they were
# re-downloaded (~80 MB+) on EVERY run. A named volume keeps them; Docker
# creates it on first use. ALLIN1_CACHE_VOLUME="" disables the mount. The batch
# pool runs one container at a time, so there are no concurrent cache writers.
DEFAULT_CACHE_VOLUME = "spectr-allin1-cache"
_CACHE_VOLUME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$")


def _env_truthy(name: str) -> bool:
    return os.getenv(name, "").strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def default_cpus() -> int:
    """Half the host's CPUs (min 1). Uncapped, demucs took 300-560 % CPU and
    starved the LLM subprocesses running next to it — every specialist and
    coach reply that overlapped a structure run timed out (2026-12-02)."""
    return max(1, (os.cpu_count() or 2) // 2)


def _resolve_cpus(name: str = "ALLIN1_CPUS") -> str:
    """``--cpus`` value from the env: a positive number, ``""``/``"0"`` = no
    cap, unset or malformed = :func:`default_cpus` (a typo must never reach
    ``docker run`` — same rule as the memory cap)."""
    raw = os.getenv(name)
    if raw is None:
        return str(default_cpus())
    raw = raw.strip()
    if raw in ("", "0"):
        return ""
    try:
        value = float(raw)
    except ValueError:
        value = -1.0
    if 0 < value < float("inf"):
        return raw
    logger.error(
        "%s=%r is not a positive number of CPUs — falling back to the default %s",
        name, raw, default_cpus(),
    )
    return str(default_cpus())


def _resolve_cache_volume(name: str = "ALLIN1_CACHE_VOLUME") -> str:
    raw = os.getenv(name)
    if raw is None:
        return DEFAULT_CACHE_VOLUME
    raw = raw.strip()
    if raw == "" or _CACHE_VOLUME_RE.match(raw):
        return raw
    logger.error(
        "%s=%r is not a valid docker volume name — falling back to %s",
        name, raw, DEFAULT_CACHE_VOLUME,
    )
    return DEFAULT_CACHE_VOLUME


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip()


# G4 fix1 #2 — docker's own `--memory` size grammar: an integer or decimal
# byte count with an optional b/k/m/g suffix (case-insensitive).
_MEMORY_LIMIT_RE = re.compile(r"^(\d+(?:\.\d+)?)([bkmgBKMG]?)$")

# FW5 — minimum memory limit: 64 MiB in bytes (67,108,864 bytes).
# Values below this cause docker to refuse or silently degrade.
_MIN_MEMORY_BYTES = 64 * 1024 * 1024


def _memory_to_bytes(value_str: str) -> int:
    """Convert a memory string (e.g., '4m', '1g', '512m') to bytes.

    Returns -1 if the string doesn't match the expected format.
    """
    match = _MEMORY_LIMIT_RE.match(value_str)
    if not match:
        return -1
    num = float(match.group(1))
    unit = match.group(2).lower() if match.group(2) else 'b'

    multipliers = {
        'b': 1,
        'k': 1024,
        'm': 1024 * 1024,
        'g': 1024 * 1024 * 1024,
    }
    return int(num * multipliers[unit])


def _validate_memory_limit(name: str, raw: str) -> str:
    """Validate/normalize an ``ALLIN1_MEMORY_LIMIT``-shaped value.

    A malformed value (``"6 g"``, ``"six"``, ``"-1"``) used to reach
    ``docker run`` verbatim, which failed with docker's own generic usage
    error — indistinguishable from any other container failure, so it
    silently disabled arrangement scoring on EVERY analysis with nothing but
    a buried log line (G4 fix1 #2). Now an invalid value logs one loud
    ``ERROR`` naming the variable and the bad value, and falls back to
    :data:`DEFAULT_MEMORY_LIMIT` — never to "no cap", and never lets a bad
    value reach docker.

    Values below 64 MiB (FW5) are treated as malformed, as they cause docker
    to refuse or silently degrade. They log an ``ERROR`` and fall back to
    :data:`DEFAULT_MEMORY_LIMIT`.

    ``""``/``"0"`` remain the explicit, intentional "run uncapped" escape
    hatch (e.g. a GPU/managed host that fences memory another way) — but log
    a ``WARNING`` on every launch, since an uncapped container is exactly
    the failure mode G4 exists to prevent.
    """
    if raw in ("", "0"):
        logger.warning(
            "structure detection is running WITHOUT a memory cap "
            "(%s=%r) — a long track can take the host down", name, raw,
        )
        return ""
    match = _MEMORY_LIMIT_RE.match(raw)
    if match and float(match.group(1)) > 0:
        bytes_value = _memory_to_bytes(raw)
        if bytes_value >= _MIN_MEMORY_BYTES:
            return raw
        # Below minimum: treat as invalid
        logger.error(
            "%s=%r is below the minimum allowed memory (64 MiB) and would "
            "cause docker to fail silently — falling back to the default cap %s",
            name, raw, DEFAULT_MEMORY_LIMIT,
        )
        return DEFAULT_MEMORY_LIMIT
    logger.error(
        "%s=%r is not a valid docker memory size (expected an integer or "
        "decimal byte count with an optional b/k/m/g suffix, e.g. '3g', "
        "'512m') — falling back to the default cap %s",
        name, raw, DEFAULT_MEMORY_LIMIT,
    )
    return DEFAULT_MEMORY_LIMIT

# Python run inside the container. Bypasses the image entrypoint so a CRLF /
# shell quirk in entrypoint.sh can't break us. allin1 (and its demucs
# separation step) prints progress to stdout; redirect that to stderr while it
# runs so ONLY our JSON lands on stdout.
_CONTAINER_SCRIPT = (
    "import sys, json, contextlib, allin1\n"
    "with contextlib.redirect_stdout(sys.stderr):\n"
    "    r = allin1.analyze(sys.argv[1])\n"
    "print(json.dumps({\n"
    "    'bpm': float(r.bpm),\n"
    "    'beats': [float(b) for b in r.beats],\n"
    "    'downbeats': [float(d) for d in r.downbeats],\n"
    "    'segments': [\n"
    "        {'label': s.label, 'start': float(s.start), 'end': float(s.end)}\n"
    "        for s in r.segments\n"
    "    ],\n"
    "}))\n"
)


def _parse_result_json(stdout: str) -> dict:
    """Parse the analyzer's JSON from container stdout.

    The in-container script redirects allin1's chatter to stderr, but parse the
    last JSON-looking line defensively in case any stray line slips through.
    """
    stripped = stdout.strip()
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        for line in reversed(stripped.splitlines()):
            line = line.strip()
            if line.startswith("{") and line.endswith("}"):
                return json.loads(line)
        raise


@dataclass
class Allin1Segment:
    """A detected song segment. ``start``/``end`` are in seconds."""
    label: str
    start: float
    end: float


@dataclass
class Allin1Result:
    """Structure-analysis result. ``beats``/``downbeats`` are seconds."""
    bpm: float
    beats: List[float]
    downbeats: List[float]
    segments: List[Allin1Segment]


def structure_dict_from_result(result: "Allin1Result") -> dict:
    """Shape an :class:`Allin1Result` into the Phase-1 ``structure`` sub-dict
    that ``phase1_adapter.adapt`` consumes. Shared by Phase 1 and the background
    ``detect_structure_and_rescore`` helper so the success shape stays in one place.
    """
    return {
        "available": True,
        "detection_method": "allin1-docker",
        "bpm": result.bpm,
        "beats": result.beats,
        "downbeats": result.downbeats,
        "segments": [
            {"label": s.label, "start": s.start, "end": s.end} for s in result.segments
        ],
    }


class Allin1Unavailable(RuntimeError):
    """Raised when Docker or the ``allin1:latest`` image isn't available.

    Distinct from an analysis *failure* so callers can report "structure
    detection isn't set up here" rather than "this track failed".
    """


class Allin1OutOfMemory(RuntimeError):
    """Raised when the memory-capped allin1 container was OOM-killed (G4).

    A ``RuntimeError`` subclass on purpose: ``detect_structure_job``'s
    existing failure handler already degrades arrangement detection to
    "not assessed" for any ``RuntimeError`` and keeps the rest of the
    analysis intact, so an OOM here needs no new caller-side handling — it
    just needs to be distinguishable from a generic container failure in
    logs/metrics.
    """


class Allin1Timeout(RuntimeError):
    """Raised when the container outlived its timeout. A ``RuntimeError``
    subclass (like :class:`Allin1OutOfMemory`) so existing callers that catch
    ``RuntimeError`` are unaffected; the type lets the deferred path record
    ``error_code="timeout"`` instead of a generic failure."""


class DockerAllin1:
    """Run allin1 via ``docker run`` against the ``allin1:latest`` image."""

    def __init__(
        self,
        image_name: str | None = None,
        *,
        use_gpu: bool | None = None,
        timeout: int | None = None,
    ):
        # Prod flips GPU on (CUDA image + nvidia-docker → ~10-15s vs ~60-90s CPU)
        # without a code change: ALLIN1_USE_GPU=1, ALLIN1_IMAGE=allin1:gpu.
        self.image_name = image_name or os.getenv("ALLIN1_IMAGE") or DEFAULT_IMAGE
        self.use_gpu = _env_truthy("ALLIN1_USE_GPU") if use_gpu is None else use_gpu
        # Per-track analysis timeout (seconds). Env-tunable; see DEFAULT_TIMEOUT_S.
        self.timeout = timeout if timeout is not None else _env_int("ALLIN1_TIMEOUT", DEFAULT_TIMEOUT_S)
        # G4 — container memory cap (see DEFAULT_MEMORY_LIMIT above). "" / "0"
        # disables --memory/--memory-swap entirely. G4 fix1 #2 — validated
        # against docker's size grammar so a typo falls back to the default
        # cap instead of silently disabling structure detection.
        self.memory_limit = _validate_memory_limit(
            "ALLIN1_MEMORY_LIMIT", _env_str("ALLIN1_MEMORY_LIMIT", DEFAULT_MEMORY_LIMIT)
        )
        # CPU cap ("" = uncapped) and model-cache volume ("" = no mount).
        self.cpus = _resolve_cpus()
        self.cache_volume = _resolve_cache_volume()

    # -- availability probes ------------------------------------------------
    @staticmethod
    def _run(cmd: List[str], *, timeout: int) -> subprocess.CompletedProcess:
        return subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout,
        )

    def is_docker_available(self) -> bool:
        try:
            return self._run(["docker", "--version"], timeout=10).returncode == 0
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return False

    def is_image_available(self) -> bool:
        try:
            out = self._run(["docker", "images", "-q", self.image_name], timeout=10)
            return bool(out.stdout.strip())
        except (subprocess.TimeoutExpired, FileNotFoundError, OSError):
            return False

    def ensure_available(self) -> None:
        """Raise :class:`Allin1Unavailable` with an actionable message if the
        Docker image isn't ready to run."""
        if not self.is_docker_available():
            raise Allin1Unavailable(
                "Docker is not available (CLI missing or daemon down). "
                "Structure detection needs Docker Desktop running."
            )
        if not self.is_image_available():
            raise Allin1Unavailable(
                f"Docker image '{self.image_name}' not found. Build it with: "
                "docker build -t allin1:latest docker/allin1"
            )

    # -- analysis -----------------------------------------------------------
    def analyze(self, audio_path: Path | str, *, timeout: int | None = None) -> Allin1Result:
        """Analyze *audio_path* and return an :class:`Allin1Result`.

        ``timeout`` (seconds) defaults to the instance's configured timeout
        (``ALLIN1_TIMEOUT`` env → :data:`DEFAULT_TIMEOUT_S`).

        Raises :class:`Allin1Unavailable` if Docker/the image isn't ready,
        :class:`Allin1OutOfMemory` / :class:`Allin1Timeout` for those two
        failures, and a plain ``RuntimeError`` for any other container failure.
        """
        timeout = timeout if timeout is not None else self.timeout
        audio_path = Path(audio_path).resolve()
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file not found: {audio_path}")

        self.ensure_available()

        cmd = ["docker", "run", "--rm"]
        if self.memory_limit:
            # memory_limit is already validated/normalized to "" (no cap) or
            # a docker-grammar size string by _validate_memory_limit — never
            # a bare "0" here (G4 fix1 #2).
            # --memory-swap == --memory (not omitted, not higher): the
            # container gets no swap headroom, so it OOM-kills instead of
            # paging the host VM to death (G4 — verified crashing this
            # machine's Docker VM three times before this cap existed).
            cmd += ["--memory", self.memory_limit, "--memory-swap", self.memory_limit]
        if self.cpus:
            cmd += ["--cpus", self.cpus]
        if self.use_gpu:
            cmd += ["--gpus", "all"]
        if self.cache_volume:
            cmd += ["-v", f"{self.cache_volume}:/root/.cache"]
        cmd += [
            "-v", f"{audio_path.parent}:/input:ro",
            "--entrypoint", "python",
            self.image_name,
            "-c", _CONTAINER_SCRIPT,
            f"/input/{audio_path.name}",
        ]

        try:
            proc = self._run(cmd, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            raise Allin1Timeout(f"allin1 timed out after {timeout}s") from exc
        except (FileNotFoundError, OSError) as exc:  # docker vanished mid-call
            raise Allin1Unavailable(f"Could not invoke docker: {exc}") from exc

        if proc.returncode != 0:
            stderr = proc.stderr or ""
            # exit 137 == 128 + SIGKILL, which is how Docker reports an
            # OOM-killed container; some daemons/orchestrators also surface
            # "OOMKilled"/"Killed" in stderr instead of (or alongside) 137.
            if proc.returncode == 137 or "OOM" in stderr or "Killed" in stderr:
                raise Allin1OutOfMemory(
                    f"structure detection ran out of memory (limit "
                    f"{self.memory_limit or 'none'})"
                )
            raise RuntimeError(
                f"allin1 container failed (exit {proc.returncode}): "
                f"{stderr.strip()[:500]}"
            )

        try:
            data = _parse_result_json(proc.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"Could not parse allin1 output: {exc}; "
                f"raw: {proc.stdout.strip()[:300]}"
            ) from exc

        return Allin1Result(
            bpm=float(data["bpm"]),
            beats=[float(b) for b in data.get("beats", [])],
            downbeats=[float(d) for d in data.get("downbeats", [])],
            segments=[
                Allin1Segment(label=s["label"], start=float(s["start"]), end=float(s["end"]))
                for s in data.get("segments", [])
            ],
        )
