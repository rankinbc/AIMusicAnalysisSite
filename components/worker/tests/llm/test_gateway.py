from __future__ import annotations

import asyncio
from decimal import Decimal

import httpx
import pytest

from app.llm import budget, gateway
from app.llm.gateway import (
    DEGRADATION_REASON_CIRCUIT_BREAKER,
    DEGRADATION_REASON_TIER_BUDGET,
    GatewayResult,
    LlmBudgetExceeded,
    LlmInvocationError,
    LlmTimeoutError,
)

from .conftest import FakeMessage, install_fake_client


def _run(coro):
    return asyncio.run(coro)


def test_success_writes_one_ok_row(configure, metered, monkeypatch):
    configure()
    msgs = install_fake_client(monkeypatch, lambda n, kw: FakeMessage("hello", 100, 50))
    result: GatewayResult = _run(gateway.complete(
        system="sys", user="hi", purpose="specialist", prompt_slug="low_end",
        prompt_version="1.0.0",
    ))
    assert result.text == "hello"
    assert result.outcome == "ok"
    assert result.model == "claude-sonnet-4-5"
    assert result.input_tokens == 100 and result.output_tokens == 50
    assert result.cost_usd > Decimal("0")
    assert len(msgs.calls) == 1
    assert len(metered) == 1
    assert metered[0]["outcome"] == "ok"
    assert metered[0]["purpose"] == "specialist"
    assert metered[0]["prompt_slug"] == "low_end"


def test_retryable_then_success(configure, metered, monkeypatch):
    configure(llm_max_retries=2)

    def responder(n, kw):
        if n == 1:
            return LlmTimeoutError("transient")
        return FakeMessage("recovered")

    msgs = install_fake_client(monkeypatch, responder)
    result = _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert result.text == "recovered"
    assert len(msgs.calls) == 2
    assert len(metered) == 1  # exactly one row per logical call
    assert metered[0]["outcome"] == "ok"


def test_fallback_model_after_primary_exhausted(configure, metered, monkeypatch):
    configure(llm_max_retries=1, llm_default_model="claude-sonnet-4-5",
              llm_fallback_model="claude-haiku-4-5")

    def responder(n, kw):
        if kw["model"] == "claude-sonnet-4-5":
            return LlmTimeoutError("primary down")
        return FakeMessage("from fallback")

    msgs = install_fake_client(monkeypatch, responder)
    result = _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert result.text == "from fallback"
    assert result.model == "claude-haiku-4-5"
    # A timeout is not retried on the same model when a fallback exists:
    # primary 1 call, fallback 1 success → 2 total.
    assert len(msgs.calls) == 2
    assert len(metered) == 1
    assert metered[0]["model"] == "claude-haiku-4-5"


def test_all_exhausted_writes_one_error_row(configure, metered, monkeypatch):
    configure(llm_max_retries=1)
    install_fake_client(monkeypatch, lambda n, kw: LlmTimeoutError("always down"))
    with pytest.raises(LlmInvocationError):
        _run(gateway.complete(system="s", user="u", purpose="triage",
                              prompt_slug="triage"))
    assert len(metered) == 1
    assert metered[0]["outcome"] == "error"
    assert metered[0]["input_tokens"] == 0
    assert metered[0]["cost_usd"] == Decimal("0")


def test_non_retryable_fails_without_retry(configure, metered, monkeypatch):
    configure(llm_max_retries=3, llm_default_model="m1", llm_fallback_model="m1")

    def responder(n, kw):
        return LlmInvocationError("bad request")

    msgs = install_fake_client(monkeypatch, responder)
    with pytest.raises(LlmInvocationError):
        _run(gateway.complete(system="s", user="u", purpose="specialist"))
    # No fallback (equals primary), no transport retry on non-retryable → 1 call.
    assert len(msgs.calls) == 1
    assert len(metered) == 1
    assert metered[0]["outcome"] == "error"


def test_unexpected_error_still_records_one_error_row(configure, metered, monkeypatch):
    # A non-anthropic, non-gateway exception (e.g. a malformed usage shape)
    # must NOT escape unmetered — one error row, raised as LlmInvocationError.
    configure(llm_max_retries=1, llm_default_model="m1", llm_fallback_model="m1")
    install_fake_client(monkeypatch, lambda n, kw: ValueError("unexpected boom"))
    with pytest.raises(LlmInvocationError):
        _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert len(metered) == 1
    assert metered[0]["outcome"] == "error"


def test_non_retryable_does_not_burn_fallback(configure, metered, monkeypatch):
    # 4xx/auth on the primary must NOT trigger a billed fallback call.
    configure(llm_max_retries=2, llm_default_model="primary-m",
              llm_fallback_model="fallback-m")
    msgs = install_fake_client(monkeypatch, lambda n, kw: LlmInvocationError("400"))
    with pytest.raises(LlmInvocationError):
        _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert len(msgs.calls) == 1  # primary only — no retry, no fallback
    assert msgs.calls[0]["model"] == "primary-m"
    assert len(metered) == 1
    assert metered[0]["outcome"] == "error"


def test_anthropic_timeout_is_translated_and_retried(configure, metered, monkeypatch):
    configure(llm_max_retries=1)
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")

    def responder(n, kw):
        if n == 1:
            return gateway.anthropic.APITimeoutError(request=req)
        return FakeMessage("ok after sdk timeout")

    install_fake_client(monkeypatch, responder)
    result = _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert result.text == "ok after sdk timeout"
    assert metered[0]["outcome"] == "ok"


def test_fake_mode_no_sdk_zero_cost(configure, metered, monkeypatch):
    configure(llm_fake=True)

    def _boom():
        raise AssertionError("SDK client must not be constructed in fake mode")

    monkeypatch.setattr(gateway, "_get_client", _boom)
    result = _run(gateway.complete(system="s", user="u", purpose="specialist",
                                   prompt_slug="low_end"))
    assert result.model == "fake"
    assert result.cost_usd == Decimal("0")
    assert len(metered) == 1
    assert metered[0]["outcome"] == "ok"
    # canned response is valid JSON with a verdicts array
    import json
    assert "verdicts" in json.loads(result.text)


def test_complete_sync_wraps_async(configure, metered, monkeypatch):
    configure()
    install_fake_client(monkeypatch, lambda n, kw: FakeMessage("sync path"))
    result = gateway.complete_sync(system="s", user="u", purpose="specialist")
    assert result.text == "sync path"
    assert len(metered) == 1


# ── Story 1.4: budget + circuit breaker integration with the gateway ────────


def test_budget_exceeded_raises_before_any_sdk_call(configure, metered, monkeypatch):
    """AC1: budget guard fires PRE-call, NO sdk client constructed, NO row."""
    configure(llm_budget_free_usd=Decimal("5.00"))
    monkeypatch.setattr(
        budget, "_aggregate_tier_spend",
        lambda tier, *, include_all_tiers=False: Decimal("5.00"),
    )

    def _boom():
        raise AssertionError("SDK client must not be constructed when budget blown")

    monkeypatch.setattr(gateway, "_get_client", _boom)

    with pytest.raises(LlmBudgetExceeded) as exc:
        _run(gateway.complete(system="s", user="u", purpose="specialist",
                              tier="free"))
    assert exc.value.reason == DEGRADATION_REASON_TIER_BUDGET
    # AC1 explicitly: no metering row for a budget-rejected call.
    assert len(metered) == 0


def test_circuit_breaker_open_blocks_calls(configure, metered, monkeypatch):
    """An open breaker raises before the SDK client is built."""
    configure(llm_circuit_breaker_threshold=2, llm_circuit_breaker_cooldown_s=600)
    # Push two errors directly into the breaker state.
    budget.record_outcome(outcome="error")
    budget.record_outcome(outcome="error")

    def _boom():
        raise AssertionError("SDK client must not be constructed when breaker is OPEN")

    monkeypatch.setattr(gateway, "_get_client", _boom)

    with pytest.raises(LlmBudgetExceeded) as exc:
        _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert exc.value.reason == DEGRADATION_REASON_CIRCUIT_BREAKER
    assert len(metered) == 0


def test_success_path_resets_breaker_counter(configure, metered, monkeypatch):
    """Each successful gateway call calls record_outcome("ok"), which clears
    the breaker's consecutive-error counter (AC4 — automatic recovery)."""
    configure()
    install_fake_client(monkeypatch, lambda n, kw: FakeMessage("ok"))
    # Pre-load some failures to verify the counter clears.
    budget.record_outcome(outcome="error")
    budget.record_outcome(outcome="error")
    assert budget._breaker.consecutive_errors == 2

    _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert budget._breaker.consecutive_errors == 0


def test_error_path_increments_breaker_counter(configure, metered, monkeypatch):
    """Final-error path must call record_outcome("error") so the breaker
    can open under persistent provider failure."""
    configure(llm_max_retries=1, llm_default_model="m1", llm_fallback_model="m1")
    install_fake_client(monkeypatch, lambda n, kw: LlmTimeoutError("always down"))

    with pytest.raises(LlmInvocationError):
        _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert budget._breaker.consecutive_errors == 1
    # One metering error row (story 1.3 contract) — still upheld.
    assert len(metered) == 1
    assert metered[0]["outcome"] == "error"


def test_fake_mode_still_advances_breaker_state(configure, metered, monkeypatch):
    """Fake mode short-circuits to a canned response but must still call
    record_outcome("ok") so the breaker doesn't stay stuck in dev/CI."""
    configure(llm_fake=True)
    budget.record_outcome(outcome="error")
    budget.record_outcome(outcome="error")
    assert budget._breaker.consecutive_errors == 2

    _run(gateway.complete(system="s", user="u", purpose="specialist",
                          prompt_slug="low_end"))
    assert budget._breaker.consecutive_errors == 0


# ── timeout budget (PRPs/structure-detection-background-ux Task B) ──────────
# A call makes at most MAX_TIMEOUT_ATTEMPTS timed-out attempts in total, so it
# always fits the actors' time limit (settings.llm_actor_time_limit_ms).

def test_timeouts_are_bounded_across_primary_and_fallback(configure, metered, monkeypatch):
    configure(llm_max_retries=2, llm_default_model="primary-m", llm_fallback_model="fallback-m")
    msgs = install_fake_client(monkeypatch, lambda n, kw: LlmTimeoutError("slow"))
    with pytest.raises(LlmInvocationError):
        _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert [c["model"] for c in msgs.calls] == ["primary-m", "fallback-m"]
    assert len(metered) == 1 and metered[0]["outcome"] == "error"


def test_single_model_timeout_gets_exactly_one_more_try(configure, metered, monkeypatch):
    configure(llm_max_retries=5, llm_default_model="m1", llm_fallback_model="m1")
    msgs = install_fake_client(monkeypatch, lambda n, kw: LlmTimeoutError("slow"))
    with pytest.raises(LlmInvocationError):
        _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert len(msgs.calls) == 2


def test_server_errors_keep_the_full_retry_budget(configure, metered, monkeypatch):
    from app.llm.errors import LlmServerError

    configure(llm_max_retries=2, llm_default_model="m1", llm_fallback_model="m1")
    monkeypatch.setattr(gateway, "_RETRY_BASE_S", 0)
    msgs = install_fake_client(monkeypatch, lambda n, kw: LlmServerError("503"))
    with pytest.raises(LlmInvocationError):
        _run(gateway.complete(system="s", user="u", purpose="specialist"))
    assert len(msgs.calls) == 3


def test_actor_time_limits_cover_the_timeout_budget(configure):
    from app.coach_actor import coach_reply
    from app.llm import settings as llm_settings
    from app.triage_actor import run_triage
    from app.verdict_actor import run_specialist

    s = llm_settings.get_llm_settings()
    floor_ms = llm_settings.MAX_TIMEOUT_ATTEMPTS * s.llm_timeout_s * 1000
    for actor in (run_specialist, coach_reply, run_triage):
        assert actor.options["time_limit"] > floor_ms, actor.actor_name


def test_time_limit_helper_tracks_settings():
    from app.llm.settings import LlmSettings, llm_actor_time_limit_ms

    api = LlmSettings(llm_timeout_s=100, use_claude_cli=False)
    assert llm_actor_time_limit_ms(settings=api) == (2 * 100 + 60) * 1000
    assert llm_actor_time_limit_ms(calls=2, settings=api) == (4 * 100 + 60) * 1000
    # Dev CLI transport serializes calls behind one lock: allow for the queue.
    cli = LlmSettings(llm_timeout_s=100, use_claude_cli=True)
    assert llm_actor_time_limit_ms(settings=cli) == (2 * 100 + 60 + 4 * 100) * 1000
