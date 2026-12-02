"""The LLM gateway — the single Anthropic touchpoint in the new stack (D1).

This is the ONLY module permitted to ``import anthropic`` (AR39, enforced by
``components/worker/tests/test_enforcement_lints.py``). Everything LLM flows
through :func:`complete` / :func:`complete_sync`:

* concurrency-limited (AR6: global semaphore + coach sub-pool),
* metered (AC3: exactly one ``llm_calls`` row per call, every outcome),
* priced (versioned table → ``cost_usd`` Decimal),
* retried under an explicit policy with model fallback (AC5/AC6),
* fakeable (AR41: ``LLM_FAKE=1`` → canned replay, zero spend),
* budgeted with per-tier monthly ceilings + a global circuit breaker that
  trip ``LlmBudgetExceeded`` PRE-call, un-metered (story 1.4 / AR8),
* prompt-cached (2026-10-01): ``cached_context`` is sent as the FIRST system
  block with a cache breakpoint, so every call about the same analysis
  (triage, each specialist, identifiers) re-reads it at 0.1x instead of
  paying full price for the same JSON again. ``cache_system`` adds a
  breakpoint on the instructions block (coach turns reuse one prompt).
"""
from __future__ import annotations

import asyncio
import logging
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import anthropic
from anthropic.types import TextBlockParam

from aimusic_shared.verdicts.ulid_helpers import new_llm_call_id

from .errors import (
    DEGRADATION_REASON_CIRCUIT_BREAKER,
    DEGRADATION_REASON_GLOBAL_BUDGET,
    DEGRADATION_REASON_TIER_BUDGET,
    LlmBudgetExceeded,
    LlmError,
    LlmInvocationError,
    LlmRateLimitError,
    LlmServerError,
    LlmTimeoutError,
)
from .fake import fake_response_text
from .pricing import PRICE_TABLE_VERSION, compute_cost_usd
from .settings import MAX_TIMEOUT_ATTEMPTS, get_llm_settings

# Re-exported for backward compatibility with code that imports from
# ``app.llm.gateway``: actors and tests already use these names from here.
__all__ = [
    "DEGRADATION_REASON_CIRCUIT_BREAKER",
    "DEGRADATION_REASON_GLOBAL_BUDGET",
    "DEGRADATION_REASON_TIER_BUDGET",
    "GatewayResult",
    "GatewayResultLike",
    "GatewayStreamEvent",
    "LlmBudgetExceeded",
    "LlmError",
    "LlmInvocationError",
    "LlmRateLimitError",
    "LlmServerError",
    "LlmTimeoutError",
    "complete",
    "complete_sync",
    "record_llm_call",
    "system_param",
    "stream_complete_sync",
]

logger = logging.getLogger(__name__)

# Tunable backoff base (seconds). Tests monkeypatch to 0 for speed.
_RETRY_BASE_S = 0.5

_FAKE_MODEL = "fake"
# DEV-ONLY: model label stamped on rows when USE_CLAUDE_CLI=1 (see settings).
_CLI_MODEL = "claude-cli"
# The `claude` CLI is not concurrency-safe (v1 lesson) and the gateway may fan
# specialists out concurrently — serialize all CLI calls process-wide.
_cli_lock = threading.Lock()


# Exception hierarchy + degradation constants live in errors.py so
# ``budget.py`` can import them without creating a cycle with gateway.
# All public names are re-exported above for callers that still import
# them from ``app.llm.gateway``.

_RETRYABLE = (LlmTimeoutError, LlmRateLimitError, LlmServerError)


# ── result ──────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class GatewayResult:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    outcome: str  # "ok" | "error"
    latency_ms: int
    # Story 1.5: ULID of the matching ``llm_calls`` row so callers can link
    # downstream artifacts (e.g. ``coach_messages.llm_call_id``). Always set
    # for success/fake; un-set (``None``) is reserved for budget-exhausted
    # raises (no row written) where ``GatewayResult`` is never returned.
    llm_call_id: str | None = None
    # Prompt-cache usage. ``input_tokens`` above is the UNCACHED input only.
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0


# ── prompt caching: request shape ───────────────────────────────────────────

def system_param(
    system: str, cached_context: str | None = None, cache_system: bool = False,
) -> str | list[TextBlockParam]:
    """Build the ``system=`` argument.

    Render order is system -> messages and the cache key is an exact-bytes
    prefix, so the content shared ACROSS calls (the analysis context) must
    come first and the per-call instructions after it. With neither option
    the plain string is returned unchanged (byte-identical legacy request).
    """
    if not cached_context and not cache_system:
        return system
    # "ephemeral" = the 5-min TTL, priced in pricing.py.
    blocks: list[TextBlockParam] = []
    if cached_context:
        blocks.append({
            "type": "text", "text": cached_context, "cache_control": {"type": "ephemeral"},
        })
    instructions: TextBlockParam = {"type": "text", "text": system}
    if cache_system:
        instructions["cache_control"] = {"type": "ephemeral"}
    blocks.append(instructions)
    return blocks


def flat_system(system: str, cached_context: str | None) -> str:
    """Single-string system for transports without content blocks (the dev
    CLI path). Same order as :func:`system_param`."""
    return f"{cached_context}\n\n{system}" if cached_context else system


def _usage_int(usage: Any, field: str) -> int:
    """Token count off an SDK ``usage`` object; anything non-int -> 0 so a
    missing/odd field can never skip the metering row."""
    v = getattr(usage, field, 0) if usage is not None else 0
    return v if isinstance(v, int) and not isinstance(v, bool) else 0


def usage_counts(usage: Any) -> tuple[int, int, int, int]:
    """``(input, output, cache_creation, cache_read)`` from an SDK usage."""
    return (
        _usage_int(usage, "input_tokens"),
        _usage_int(usage, "output_tokens"),
        _usage_int(usage, "cache_creation_input_tokens"),
        _usage_int(usage, "cache_read_input_tokens"),
    )


# ── anthropic client (lazy, cached) ─────────────────────────────────────────

def _get_client() -> anthropic.AsyncAnthropic:
    """Build a FRESH async SDK client. ``max_retries=0`` — the gateway owns the
    retry policy (AC6), not the SDK.

    NOT cached: ``complete_sync`` runs each call under its own ``asyncio.run``
    loop, and an ``AsyncAnthropic``'s underlying httpx client binds to the loop
    it was constructed on — reusing it under a later loop raises "Event loop is
    closed". ``complete`` closes the client in a ``finally``.
    """
    settings = get_llm_settings()
    return anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key, max_retries=0)


def reset_client_cache() -> None:
    """Retained for test compatibility — the client is no longer cached."""


# ── per-event-loop semaphores (AR6) ─────────────────────────────────────────

# THREAD-LOCAL, not a module global: the interactive worker pool runs
# `--threads N` (STARTUP.md #3b), so several threads each drive their own
# ``asyncio.run`` loop at once. A shared slot would let thread B swap in its
# loop's semaphores between thread A's check and return — A would then wait
# on a semaphore bound to B's loop ("bound to a different event loop").
# Each loop only ever lives on one thread, so a per-thread cache is exact.
# The cache holds the loop OBJECT, not ``id(loop)``: back-to-back
# ``asyncio.run`` loops can reuse a freed id, which would hand a new loop the
# old loop's (possibly loop-bound) semaphores. Holding one dead loop per
# thread until the next call is negligible. Cross-thread concurrency is
# bounded by the thread count.
_sem_local = threading.local()


def _semaphores() -> tuple[asyncio.Semaphore, asyncio.Semaphore]:
    """Return ``(global_sem, coach_sem)`` bound to the running loop.

    ``complete_sync`` runs each call in a fresh ``asyncio.run`` loop, so a
    module-global semaphore would bind to a dead loop. Key the cache on the
    running loop and rebuild when it changes; within one loop (the async
    batch/coach paths and the concurrency tests) the semaphores are shared.
    """
    loop = asyncio.get_running_loop()
    settings = get_llm_settings()
    state: tuple[asyncio.AbstractEventLoop, asyncio.Semaphore, asyncio.Semaphore] | None = (
        getattr(_sem_local, "state", None)
    )
    if state is None or state[0] is not loop:
        state = (
            loop,
            asyncio.Semaphore(settings.llm_max_concurrency),
            asyncio.Semaphore(settings.llm_coach_concurrency),
        )
        _sem_local.state = state
    return state[1], state[2]


def reset_semaphore_cache() -> None:
    """Test helper — force semaphore rebuild (every thread)."""
    global _sem_local
    _sem_local = threading.local()


# ── metering (AC3) — lazy DB import, fail-open ──────────────────────────────

def record_llm_call(
    *,
    user_id: Any | None,
    tier: str | None,
    purpose: str,
    prompt_slug: str | None,
    prompt_version: str | None,
    model: str,
    input_tokens: int,
    output_tokens: int,
    cost_usd: Decimal,
    latency_ms: int,
    outcome: str,
    correlation_id: str | None,
    row_id: str | None = None,
    cache_creation_input_tokens: int = 0,
    cache_read_input_tokens: int = 0,
) -> str:
    """Write one ``llm_calls`` row. Best-effort: a metering failure is logged
    and swallowed — the call already happened, so it must still be observable
    in logs but must never mask the result or fail a job.

    DB import is lazy (``app.db_sync`` raises without ``DATABASE_URL``) so unit
    tests stay DB-free by stubbing this function.

    Story 1.5: returns the ULID assigned to the row so callers can link
    downstream artifacts (e.g. ``coach_messages.llm_call_id``). If ``row_id``
    is provided it's used verbatim (so ``complete`` can stamp the same id
    on both the row and the ``GatewayResult``); otherwise one is generated.
    """
    rid = row_id or new_llm_call_id()
    # Story 10.3 — the prometheus spend counter mirrors the metered row (the
    # DB stays the money source of truth; the counter feeds live dashboards).
    try:
        if cost_usd and cost_usd > 0:
            from app.obs import LLM_COST  # noqa: PLC0415

            LLM_COST.labels(tier=tier or "unknown", purpose=purpose).inc(float(cost_usd))
    except Exception:  # pragma: no cover — metrics must never mask the call
        pass
    try:
        from app.db_sync import SessionFactory  # noqa: PLC0415 — deliberate lazy import
        from aimusic_shared.models import LlmCall

        row = LlmCall(
            id=rid,
            user_id=user_id,
            tier=tier,
            purpose=purpose,
            prompt_slug=prompt_slug,
            prompt_version=prompt_version,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_creation_input_tokens=cache_creation_input_tokens,
            cache_read_input_tokens=cache_read_input_tokens,
            cost_usd=cost_usd,
            price_table_version=PRICE_TABLE_VERSION,
            latency_ms=latency_ms,
            outcome=outcome,
            correlation_id=correlation_id,
        )
        with SessionFactory.begin() as s:
            s.add(row)
    except Exception:
        logger.exception(
            "metering write failed (purpose=%s slug=%s outcome=%s) — continuing",
            purpose, prompt_slug, outcome,
        )
    return rid


# ── SDK call boundary: translate anthropic errors → gateway errors ──────────

def _extract_text(message: Any) -> str:
    return "".join(
        getattr(b, "text", "") for b in message.content
        if getattr(b, "type", None) == "text"
    )


async def _call_once(
    client: anthropic.AsyncAnthropic, *, model: str,
    system: str | list[TextBlockParam], user: str,
    max_tokens: int, timeout_s: int,
) -> tuple[str, tuple[int, int, int, int]]:
    """One SDK call. Returns ``(text, usage_counts)`` - see :func:`usage_counts`.
    Translates anthropic exceptions into gateway exceptions (retryable vs not).
    """
    try:
        msg = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
            timeout=float(timeout_s),
        )
    except (anthropic.APITimeoutError, anthropic.APIConnectionError) as e:
        raise LlmTimeoutError(str(e)) from e
    except anthropic.RateLimitError as e:
        raise LlmRateLimitError(str(e)) from e
    except anthropic.InternalServerError as e:
        raise LlmServerError(str(e)) from e
    except anthropic.APIStatusError as e:
        # 4xx (bad request, auth, not found, …) — non-retryable.
        raise LlmInvocationError(str(e)) from e
    except anthropic.AnthropicError as e:
        # Any other SDK error (e.g. response-validation) — non-retryable, but
        # still translated so it can never escape the gateway unmetered.
        raise LlmInvocationError(str(e)) from e
    return _extract_text(msg), usage_counts(msg.usage)


# ── public API ──────────────────────────────────────────────────────────────

async def complete(
    *,
    system: str,
    user: str,
    purpose: str,
    prompt_slug: str | None = None,
    prompt_version: str | None = None,
    model: str | None = None,
    user_id: Any | None = None,
    tier: str | None = None,
    correlation_id: str | None = None,
    max_tokens: int = 16000,  # truncated JSON = a silent failed verdict; billed per token used, not per cap
    timeout_s: int | None = None,
    cached_context: str | None = None,
    cache_system: bool = False,
) -> GatewayResult:
    """Run one metered LLM call. Records exactly one ``llm_calls`` row on every
    return path (success, fake, error). Raises :class:`LlmInvocationError` on
    retry exhaustion or a non-retryable provider error.

    ``cached_context`` / ``cache_system``: prompt caching - see
    :func:`system_param`.
    """
    settings = get_llm_settings()
    timeout_s = settings.llm_timeout_s if timeout_s is None else timeout_s
    from . import lane as _lane  # noqa: PLC0415 — deliberate lazy, next to the budget import
    effective_tier = _lane.resolve_lane(user_id, tier or settings.llm_default_tier)

    # Story 1.4: budget + circuit-breaker guard. Raises LlmBudgetExceeded
    # PRE-call, un-metered. ``budget.check_budget`` is a no-op when
    # LLM_FAKE=1 so dev/CI never sees degraded reports without explicit
    # test setup. Lazy import keeps the gateway free of any DB import path
    # at module load.
    from . import budget as _budget  # noqa: PLC0415 — deliberate lazy
    _budget.check_budget(tier=effective_tier, purpose=purpose, user_id=user_id)

    if settings.use_claude_cli:
        # DEV-ONLY subscription path — shells out to the local `claude` CLI.
        result = await _cli_result(
            system=flat_system(system, cached_context), user=user, purpose=purpose, prompt_slug=prompt_slug,
            prompt_version=prompt_version, user_id=user_id, tier=effective_tier,
            correlation_id=correlation_id,
            timeout_s=settings.llm_timeout_s if timeout_s is None else timeout_s,
        )
        _budget.record_outcome(outcome=result.outcome)
        return result

    if settings.llm_fake:
        result = _fake_result(
            purpose=purpose, prompt_slug=prompt_slug, prompt_version=prompt_version,
            user_id=user_id, tier=effective_tier, correlation_id=correlation_id,
        )
        _budget.record_outcome(outcome="ok")
        return result

    primary = model or settings.llm_default_model
    models_to_try = [primary]
    if settings.llm_fallback_model and settings.llm_fallback_model != primary:
        models_to_try.append(settings.llm_fallback_model)

    g_sem, c_sem = _semaphores()
    t0 = time.monotonic()
    last_exc: Exception | None = None
    last_model = primary
    timeouts = 0
    sys_param = system_param(system, cached_context, cache_system)

    async with _acquire(g_sem, c_sem, purpose):
        client = _get_client()
        try:
            for attempt_model in models_to_try:
                last_model = attempt_model
                give_up = False
                for retry in range(settings.llm_max_retries + 1):
                    try:
                        text, (in_tok, out_tok, cw_tok, cr_tok) = await _call_once(
                            client, model=attempt_model, system=sys_param,
                            user=user, max_tokens=max_tokens, timeout_s=timeout_s,
                        )
                    except _RETRYABLE as e:
                        last_exc = e
                        if isinstance(e, LlmTimeoutError):
                            # A timeout already cost a full timeout_s. Bound
                            # the whole call to MAX_TIMEOUT_ATTEMPTS of them so
                            # it fits the actors' time limit (see
                            # settings.llm_actor_time_limit_ms): go straight to
                            # the fallback model if there is one, else one
                            # more try here; a second timeout ends the call.
                            timeouts += 1
                            if timeouts >= MAX_TIMEOUT_ATTEMPTS:
                                give_up = True
                                break
                            if attempt_model != models_to_try[-1]:
                                break  # → fallback model
                            if retry < settings.llm_max_retries:
                                continue
                            break
                        if retry < settings.llm_max_retries:
                            await asyncio.sleep(_RETRY_BASE_S * (2 ** retry))
                            continue
                        break  # retryable exhausted for this model → try fallback
                    except Exception as e:  # noqa: BLE001
                        # Non-retryable provider error (4xx/auth) OR an
                        # unexpected error: do NOT burn a fallback call, and
                        # never let it escape unmetered. (CancelledError is a
                        # BaseException and correctly propagates.)
                        last_exc = e
                        give_up = True
                        break
                    # success
                    latency_ms = int((time.monotonic() - t0) * 1000)
                    cost = _safe_cost(attempt_model, in_tok, out_tok, cw_tok, cr_tok)
                    call_id = record_llm_call(
                        user_id=user_id, tier=effective_tier, purpose=purpose,
                        prompt_slug=prompt_slug, prompt_version=prompt_version,
                        model=attempt_model, input_tokens=in_tok,
                        output_tokens=out_tok, cost_usd=cost, latency_ms=latency_ms,
                        outcome="ok", correlation_id=correlation_id,
                        cache_creation_input_tokens=cw_tok,
                        cache_read_input_tokens=cr_tok,
                    )
                    _budget.record_outcome(outcome="ok")
                    return GatewayResult(
                        text=text, model=attempt_model, input_tokens=in_tok,
                        output_tokens=out_tok, cost_usd=cost, outcome="ok",
                        latency_ms=latency_ms, llm_call_id=call_id,
                        cache_creation_input_tokens=cw_tok,
                        cache_read_input_tokens=cr_tok,
                    )
                if give_up:
                    break  # non-retryable / unexpected → no fallback attempt
        finally:
            aclose = getattr(client, "aclose", None)
            if aclose is not None:
                await aclose()

    # retries (+ fallback for retryable failures) exhausted → one error row
    latency_ms = int((time.monotonic() - t0) * 1000)
    err_call_id = record_llm_call(
        user_id=user_id, tier=effective_tier, purpose=purpose,
        prompt_slug=prompt_slug, prompt_version=prompt_version,
        model=last_model, input_tokens=0, output_tokens=0, cost_usd=Decimal("0"),
        latency_ms=latency_ms, outcome="error", correlation_id=correlation_id,
    )
    _budget.record_outcome(outcome="error")
    # Story 1.5 code review E-M1: thread the error row's ULID through the
    # raised exception so callers (e.g. the coach actor) can stamp it on
    # ``coach_messages.llm_call_id``. Forensics can then link a user-visible
    # "transient error" back to the metering row that caused it.
    err = LlmInvocationError(
        f"LLM call failed (purpose={purpose} slug={prompt_slug}): {last_exc}"
    )
    err.llm_call_id = err_call_id
    raise err from last_exc


def _safe_cost(
    model: str, input_tokens: Any, output_tokens: Any,
    cache_creation_input_tokens: Any = 0, cache_read_input_tokens: Any = 0,
) -> Decimal:
    """Cost from the price table, defended against malformed token counts so a
    weird ``usage`` shape can never skip the metering row."""
    try:
        return compute_cost_usd(
            model, max(0, int(input_tokens)), max(0, int(output_tokens)),
            max(0, int(cache_creation_input_tokens)), max(0, int(cache_read_input_tokens)),
        )
    except Exception:  # noqa: BLE001
        logger.warning("cost computation failed for model %r — recording 0", model)
        return Decimal("0")


def _acquire(g_sem: asyncio.Semaphore, c_sem: asyncio.Semaphore, purpose: str):
    """Weighted acquisition: coach takes its sub-pool slot THEN a global slot;
    other purposes take only a global slot (AR6)."""
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _ctx():
        if purpose == "coach":
            # Global first, then the coach sub-pool: caps coach at
            # min(global, coach) without holding the scarce coach slot while
            # blocked on the global pool. No reverse-order acquirer exists, so
            # no two-lock deadlock.
            async with g_sem, c_sem:
                yield
        else:
            async with g_sem:
                yield

    return _ctx()


def _run_claude_cli(*, system: str, user: str, timeout_s: int) -> str:
    """DEV-ONLY: invoke the local `claude` CLI (subscription auth) and return
    its stdout text. Ported from the v1 ``CliClient`` — system prompt via a
    tempfile, user message piped on stdin (Windows arg-length cap). Serialized
    by ``_cli_lock`` because the CLI is not concurrency-safe.
    """
    with _cli_lock:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".md", delete=False, encoding="utf-8"
        ) as f:
            f.write(system)
            system_path = Path(f.name)
        try:
            cmd = [
                "claude", "-p",
                "--system-prompt-file", str(system_path),
                "--output-format", "text",
            ]
            try:
                completed = subprocess.run(
                    cmd, input=user.encode("utf-8"),
                    capture_output=True, timeout=timeout_s,
                )
            except subprocess.TimeoutExpired as e:
                raise LlmTimeoutError(f"claude CLI exceeded {timeout_s}s") from e
            except FileNotFoundError as e:
                raise LlmInvocationError(
                    "`claude` CLI not found on PATH — install/login Claude Code "
                    "or unset USE_CLAUDE_CLI."
                ) from e
            if completed.returncode != 0:
                stderr = completed.stderr.decode(errors="replace").strip()
                raise LlmInvocationError(
                    f"claude CLI exited {completed.returncode}: {stderr}"
                )
            return completed.stdout.decode(errors="replace")
        finally:
            system_path.unlink(missing_ok=True)


async def _cli_result(
    *, system: str, user: str, purpose: str, prompt_slug: str | None,
    prompt_version: str | None, user_id: Any | None, tier: str | None,
    correlation_id: str | None, timeout_s: int,
) -> GatewayResult:
    t0 = time.monotonic()
    text = await asyncio.to_thread(
        _run_claude_cli, system=system, user=user, timeout_s=timeout_s
    )
    latency_ms = int((time.monotonic() - t0) * 1000)
    # CLI exposes no token usage → metered as zero (dev-only, see settings).
    call_id = record_llm_call(
        user_id=user_id, tier=tier, purpose=purpose, prompt_slug=prompt_slug,
        prompt_version=prompt_version, model=_CLI_MODEL, input_tokens=0,
        output_tokens=0, cost_usd=Decimal("0"), latency_ms=latency_ms,
        outcome="ok", correlation_id=correlation_id,
    )
    return GatewayResult(
        text=text, model=_CLI_MODEL, input_tokens=0, output_tokens=0,
        cost_usd=Decimal("0"), outcome="ok", latency_ms=latency_ms,
        llm_call_id=call_id,
    )


def _fake_result(
    *, purpose: str, prompt_slug: str | None, prompt_version: str | None,
    user_id: Any | None, tier: str | None, correlation_id: str | None,
) -> GatewayResult:
    text = fake_response_text(purpose=purpose, prompt_slug=prompt_slug)
    # Zero tokens so fake rows never pollute real token-volume dashboards
    # (the docker dev stack runs LLM_FAKE=1 against the shared DB).
    in_tok, out_tok = 0, 0
    call_id = record_llm_call(
        user_id=user_id, tier=tier, purpose=purpose, prompt_slug=prompt_slug,
        prompt_version=prompt_version, model=_FAKE_MODEL, input_tokens=in_tok,
        output_tokens=out_tok, cost_usd=Decimal("0"), latency_ms=0,
        outcome="ok", correlation_id=correlation_id,
    )
    return GatewayResult(
        text=text, model=_FAKE_MODEL, input_tokens=in_tok, output_tokens=out_tok,
        cost_usd=Decimal("0"), outcome="ok", latency_ms=0, llm_call_id=call_id,
    )


def complete_sync(**kwargs: Any) -> GatewayResult:
    """Synchronous wrapper for dramatiq actors (sync ``def``). Runs the async
    core in a fresh event loop per call."""
    return asyncio.run(complete(**kwargs))


# Story 1.6 — streaming entrypoint. Imported at the bottom because
# ``streaming.py`` late-imports ``record_llm_call`` / ``_safe_cost`` /
# ``_acquire`` / ``_semaphores`` from this module, so they must all be
# defined before the streaming module is loaded.
from .streaming import (  # noqa: E402,F401 — late import is deliberate
    GatewayResultLike,
    GatewayStreamEvent,
    stream_complete_sync,
)
