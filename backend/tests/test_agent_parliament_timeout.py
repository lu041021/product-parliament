from __future__ import annotations

import asyncio

import pytest

from app import agent_parliament_common as common
from app import agent_parliament_execution as execution
from app.agent_parliament_common import (
    RequestBudgetExceededError,
    _APPlannerResult,
)
from app.agent_parliament_runtime import AgentParliamentService
from app.llm_client import LLMClient, LLMCompletionResult, LLMUpstreamTimeoutError
from app.routes import agent_parliament as route
from app.service_common import StreamEvent


def test_ap_budget_defaults_to_165_seconds() -> None:
    assert common._AP_REQUEST_BUDGET_SECONDS == 165


def test_ap_budget_environment_value_must_be_positive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AP_REQUEST_BUDGET_SECONDS", "17.5")
    assert common._read_positive_seconds("AP_REQUEST_BUDGET_SECONDS", 165) == 17.5

    monkeypatch.setenv("AP_REQUEST_BUDGET_SECONDS", "0")
    with pytest.raises(ValueError, match="must be positive"):
        common._read_positive_seconds("AP_REQUEST_BUDGET_SECONDS", 165)


def test_ap_call_limits_upstream_timeout_to_remaining_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=120)
    service = AgentParliamentService(client)
    seen_timeouts: list[float] = []

    def complete_text(*_args, timeout_override: float | None = None, **_kwargs) -> LLMCompletionResult:
        assert timeout_override is not None
        seen_timeouts.append(timeout_override)
        return LLMCompletionResult(content="{}", usage={})

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    service._call(client, "prompt", _APPlannerResult, deadline=105.0)
    service._call(client, "prompt", _APPlannerResult, deadline=200.0)

    assert seen_timeouts == [5.0, 60.0]


def test_ap_call_rechecks_budget_before_json_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)
    calls = 0
    moments = iter([0.0, 0.0, 5.0])

    def complete_text(*_args, **_kwargs) -> LLMCompletionResult:
        nonlocal calls
        calls += 1
        return LLMCompletionResult(content="not json", usage={})

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: next(moments))

    with pytest.raises(RequestBudgetExceededError):
        service._call(client, "prompt", _APPlannerResult, deadline=5.0)

    assert calls == 1


def test_ap_verifier_starts_with_59_seconds_remaining(monkeypatch: pytest.MonkeyPatch) -> None:
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)
    seen_timeouts: list[float] = []

    def complete_text(*_args, timeout_override: float | None = None, **_kwargs) -> LLMCompletionResult:
        assert timeout_override is not None
        seen_timeouts.append(timeout_override)
        return LLMCompletionResult(content="{}", usage={})

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    service._call(
        client,
        "prompt",
        _APPlannerResult,
        deadline=159.0,
        attempt_context={"role": "verifier", "logical_call": "verifier"},
    )

    assert seen_timeouts == [59.0]


def test_ap_verifier_starts_with_one_second_remaining(monkeypatch: pytest.MonkeyPatch) -> None:
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)
    seen_timeouts: list[float] = []

    def complete_text(*_args, timeout_override: float | None = None, **_kwargs) -> LLMCompletionResult:
        assert timeout_override is not None
        seen_timeouts.append(timeout_override)
        return LLMCompletionResult(content="{}", usage={})

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    service._call(
        client,
        "prompt",
        _APPlannerResult,
        deadline=101.0,
        attempt_context={"role": "verifier", "logical_call": "verifier"},
    )

    assert seen_timeouts == [1.0]


def test_ap_verifier_does_not_start_after_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)
    calls = 0

    def complete_text(*_args, **_kwargs) -> LLMCompletionResult:
        nonlocal calls
        calls += 1
        raise AssertionError("verifier must not start after the request deadline")

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    with pytest.raises(RequestBudgetExceededError):
        service._call(
            client,
            "prompt",
            _APPlannerResult,
            deadline=100.0,
            attempt_context={"role": "verifier", "logical_call": "verifier"},
        )

    assert calls == 0


def test_provider_read_timeout_is_not_reclassified_as_budget_exhaustion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)

    def complete_text(*_args, **_kwargs) -> LLMCompletionResult:
        raise LLMUpstreamTimeoutError("read timed out", stage="read_timeout")

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    with pytest.raises(LLMUpstreamTimeoutError) as excinfo:
        service._call(
            client,
            "prompt",
            _APPlannerResult,
            deadline=200.0,
            attempt_context={"role": "verifier", "logical_call": "verifier"},
        )

    assert excinfo.value.stage == "read_timeout"


def test_ap_stream_budget_error_has_stable_code() -> None:
    service = AgentParliamentService(LLMClient("key", "https://example.test/v1", "model"))

    def exhausted_roles(*_args, **_kwargs):
        raise RequestBudgetExceededError("budget exhausted")

    service._run_roles_stream = exhausted_roles  # type: ignore[method-assign]

    events = list(service.run_stream(
        input_kind="idea",
        input_text="timeout",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="simple",
    ))

    assert [event.event_type for event in events] == ["start", "error"]
    assert events[-1].payload == {"success": False, "code": "timeout_error", "error": "budget exhausted"}


def test_sse_budget_error_skips_history_and_releases_slot_once(monkeypatch: pytest.MonkeyPatch) -> None:
    released: list[bool] = []
    finalized: list[dict] = []

    class FakeRequest:
        async def is_disconnected(self) -> bool:
            return False

    def stream():
        yield StreamEvent("start", {"success": True})
        raise RequestBudgetExceededError("budget exhausted")

    monkeypatch.setattr(route._pm, "_release_heavy_slot", lambda: released.append(True))

    async def consume() -> list[str]:
        chunks: list[str] = []
        async for chunk in route._agent_parliament_stream(FakeRequest(), stream(), finalized.append):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(consume())

    assert any("timeout_error" in chunk for chunk in chunks)
    assert not any("event: final" in chunk for chunk in chunks)
    assert finalized == []
    assert released == [True]


# ── Phase 6A: verifier timeout fallback ───────────────────────────────────────

_PLANNER_JSON = (
    '{"problem_statement":"p","key_dimensions":[],"evaluation_criteria":[],'
    '"constraints":["c1"],"suggested_approach":""}'
)
_SOLVER_JSON = (
    '{"summary":"s","proposal":"pr","risks":[],"confidence":0.9,'
    '"constraint_ids":["PC-1"],"claims":[]}'
)
_CRITIC_JSON = (
    '{"conservative_issues":[],"ambitious_issues":[],"shared_blind_spots":[],'
    '"preferred_elements":[],"substantive_disagreement":false,'
    '"sycophancy_flag":"none","sycophancy_reason":"","findings":[]}'
)
_JUDGE_JSON = (
    '{"final_answer":"judge_answer","judge_reasoning":"jr",'
    '"rejected_alternatives":[],"next_steps":["ns1"],'
    '"needs_more_information":[],"score":{"constraint_fit":8,'
    '"logic_consistency":8,"user_goal_fit":8,"risk_awareness":8,'
    '"executability":8,"total":40},"conflicts":[],"next_action":"next",'
    '"key_evidence":[],'
    '"constraint_dispositions":[{"constraint":"c1","status":"adopted",'
    '"action":"do it","reason":"ok"}],'
    '"decisions":[{"id":"D-1","status":"adopted","constraint_ids":["PC-1"],'
    '"claim_ids":[],"finding_ids":[],"action":"do it","reason":"ok"}]}'
)
_VERIFIER_JSON = (
    '{"passed":true,"issues":[],"missing_constraints":[],'
    '"format_warnings":[],"citation_gaps":[]}'
)


def _make_parliament_service(monkeypatch: pytest.MonkeyPatch, *, verifier_raises=None):
    """Wire all roles to succeed; optionally raise on verifier call.

    Uses call-order indexing (parliament mode, 1 round):
      1: planner, 2-3: solver×2 (concurrent), 4: critic, 5: judge, 6: verifier
    Content-based dispatch is unreliable because later prompts embed earlier
    roles' JSON output, causing keyword collisions.
    """
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)

    verifier_resp = verifier_raises if verifier_raises is not None else LLMCompletionResult(content=_VERIFIER_JSON, usage={})
    # index → response/exception; solvers share same JSON so order doesn't matter
    _responses = [
        LLMCompletionResult(content=_PLANNER_JSON, usage={}),   # 0: planner
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),    # 1: solver_conservative
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),    # 2: solver_ambitious
        LLMCompletionResult(content=_CRITIC_JSON, usage={}),    # 3: critic
        LLMCompletionResult(content=_JUDGE_JSON, usage={}),     # 4: judge
        verifier_resp,                                           # 5: verifier
    ]
    call_count = [0]

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        i = call_count[0]
        call_count[0] += 1
        resp = _responses[i]
        if isinstance(resp, Exception):
            raise resp
        return resp

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)
    return service, call_count


def _run_with_verifier_timeout(monkeypatch: pytest.MonkeyPatch) -> dict:
    service, _ = _make_parliament_service(
        monkeypatch,
        verifier_raises=LLMUpstreamTimeoutError("read timed out", stage="read_timeout"),
    )
    return service.run(
        input_kind="idea",
        input_text="verifier timeout test input",
        contextual_memory="",
        models=["model"],
        debate_rounds=1,
        mode="parliament",
    )


def test_verifier_timeout_response_is_non_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_verifier_timeout(monkeypatch)
    assert result["final_answer"] == "judge_answer"


def test_verifier_timeout_next_steps_preserved(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_verifier_timeout(monkeypatch)
    # next_steps is derived from judge decisions; assert it is non-empty
    # (verifier timeout must not wipe out judge-derived content)
    assert len(result["next_steps"]) > 0


def test_verifier_timeout_passed_is_false(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_verifier_timeout(monkeypatch)
    assert result["verification"]["passed"] is False


def test_verifier_timeout_status_is_stable_code(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_verifier_timeout(monkeypatch)
    assert result["verification"]["verification_status"] == "verifier_timeout"


def test_verifier_timeout_issues_non_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_verifier_timeout(monkeypatch)
    assert len(result["verification"]["issues"]) > 0


def test_verifier_timeout_debate_trace_judge_preserved(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_verifier_timeout(monkeypatch)
    assert result["debate_trace"]["judge"]["final_answer"] == "judge_answer"


def test_verifier_timeout_debate_trace_planner_preserved(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_verifier_timeout(monkeypatch)
    assert result["debate_trace"]["planner"]["problem_statement"] == "p"


def test_verifier_timeout_score_from_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_verifier_timeout(monkeypatch)
    assert result["final_score"]["total"] == 40


def test_verifier_timeout_no_retry_no_extra_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    service, call_count = _make_parliament_service(
        monkeypatch,
        verifier_raises=LLMUpstreamTimeoutError("read timed out", stage="read_timeout"),
    )
    before = call_count[0]
    service.run(
        input_kind="idea",
        input_text="verifier timeout test input",
        contextual_memory="",
        models=["model"],
        debate_rounds=1,
        mode="parliament",
    )
    # planner + conservative + ambitious + critic + judge + verifier(raises) = 6
    assert call_count[0] - before == 6


def test_judge_parse_failure_not_classified_as_verifier_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.service_common import ParliamentServiceError

    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)

    _responses = [
        LLMCompletionResult(content=_PLANNER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content=_CRITIC_JSON, usage={}),
        LLMCompletionResult(content="NOT VALID JSON AT ALL", usage={}),  # judge attempt 0
        LLMCompletionResult(content="NOT VALID JSON AT ALL", usage={}),  # judge attempt 1 (retry)
    ]
    idx = [0]

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        i = idx[0]; idx[0] += 1
        return _responses[i]

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    with pytest.raises(ParliamentServiceError):
        service.run(
            input_kind="idea",
            input_text="judge parse failure test",
            contextual_memory="",
            models=["model"],
            debate_rounds=1,
            mode="parliament",
        )


def test_judge_timeout_propagates_without_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)

    _responses = [
        LLMCompletionResult(content=_PLANNER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content=_CRITIC_JSON, usage={}),
        LLMUpstreamTimeoutError("judge timed out", stage="read_timeout"),  # judge attempt 0
        LLMUpstreamTimeoutError("judge timed out", stage="read_timeout"),  # judge attempt 1 (retry)
    ]
    idx = [0]

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        i = idx[0]; idx[0] += 1
        resp = _responses[i]
        if isinstance(resp, Exception):
            raise resp
        return resp

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    with pytest.raises(LLMUpstreamTimeoutError):
        service.run(
            input_kind="idea",
            input_text="judge timeout test",
            contextual_memory="",
            models=["model"],
            debate_rounds=1,
            mode="parliament",
        )


# ── Phase 6G-1: budget-exhausted fallback when verifier cannot start ──────────

def _run_with_budget_exhausted_at_verifier(monkeypatch: pytest.MonkeyPatch) -> dict:
    service, _ = _make_parliament_service(
        monkeypatch,
        verifier_raises=RequestBudgetExceededError("整体请求预算已耗尽"),
    )
    return service.run(
        input_kind="idea",
        input_text="budget exhausted test input",
        contextual_memory="",
        models=["model"],
        debate_rounds=1,
        mode="parliament",
    )


def test_budget_exhausted_at_verifier_response_is_non_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_budget_exhausted_at_verifier(monkeypatch)
    assert result["final_answer"] == "judge_answer"


def test_budget_exhausted_at_verifier_final_answer_matches_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_budget_exhausted_at_verifier(monkeypatch)
    assert result["final_answer"] == result["debate_trace"]["judge"]["final_answer"]


def test_budget_exhausted_at_verifier_next_steps_from_judge(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_budget_exhausted_at_verifier(monkeypatch)
    assert len(result["next_steps"]) > 0


def test_budget_exhausted_at_verifier_passed_is_false(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_budget_exhausted_at_verifier(monkeypatch)
    assert result["verification"]["passed"] is False


def test_budget_exhausted_at_verifier_status_is_stable_code(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_budget_exhausted_at_verifier(monkeypatch)
    assert result["verification"]["verification_status"] == "budget_exhausted"


def test_budget_exhausted_at_verifier_issues_contain_error_code(monkeypatch: pytest.MonkeyPatch) -> None:
    result = _run_with_budget_exhausted_at_verifier(monkeypatch)
    assert any("request_budget_exhausted" in issue for issue in result["verification"]["issues"])


def test_budget_exhausted_at_verifier_no_extra_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    service, call_count = _make_parliament_service(
        monkeypatch,
        verifier_raises=RequestBudgetExceededError("整体请求预算已耗尽"),
    )
    service.run(
        input_kind="idea",
        input_text="budget exhausted test input",
        contextual_memory="",
        models=["model"],
        debate_rounds=1,
        mode="parliament",
    )
    # planner + conservative + ambitious + critic + judge + verifier(raises) = 6
    assert call_count[0] == 6


def test_budget_exhausted_at_judge_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    """RequestBudgetExceededError at judge stage (judge not complete) must propagate."""
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)

    _responses = [
        LLMCompletionResult(content=_PLANNER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content=_CRITIC_JSON, usage={}),
        RequestBudgetExceededError("budget exhausted before judge"),
    ]
    idx = [0]

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        i = idx[0]; idx[0] += 1
        resp = _responses[i]
        if isinstance(resp, Exception):
            raise resp
        return resp

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    with pytest.raises(RequestBudgetExceededError):
        service.run(
            input_kind="idea",
            input_text="judge not completed test",
            contextual_memory="",
            models=["model"],
            debate_rounds=1,
            mode="parliament",
        )


def test_critic_json_failure_degrades_to_needs_review(monkeypatch: pytest.MonkeyPatch) -> None:
    """Critic JSON failure should preserve the decision path as needs_review."""
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)

    _responses = [
        LLMCompletionResult(content=_PLANNER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content="NOT JSON", usage={}),  # critic attempt 0
        LLMCompletionResult(content="NOT JSON", usage={}),  # critic attempt 1
        LLMCompletionResult(content=_JUDGE_JSON, usage={}),
        LLMCompletionResult(content=_VERIFIER_JSON, usage={}),
    ]
    idx = [0]

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        i = idx[0]; idx[0] += 1
        return _responses[i]

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    result = service.run(
        input_kind="idea",
        input_text="critic json failure test",
        contextual_memory="",
        models=["model"],
        debate_rounds=1,
        mode="parliament",
    )

    assert result["status"] == "needs_review"
    assert result["verification"]["passed"] is False
    assert any("critic_r1" in issue for issue in result["verification"]["issues"])


def test_single_role_upstream_timeout_not_classified_as_budget_exhausted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Single-role LLMUpstreamTimeoutError at critic must propagate, not budget_exhausted."""
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)

    _responses = [
        LLMCompletionResult(content=_PLANNER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMCompletionResult(content=_SOLVER_JSON, usage={}),
        LLMUpstreamTimeoutError("critic timed out", stage="read_timeout"),
    ]
    idx = [0]

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        i = idx[0]; idx[0] += 1
        resp = _responses[i]
        if isinstance(resp, Exception):
            raise resp
        return resp

    monkeypatch.setattr(client, "complete_text", complete_text)
    monkeypatch.setattr(execution.time, "monotonic", lambda: 100.0)

    with pytest.raises(LLMUpstreamTimeoutError) as excinfo:
        service.run(
            input_kind="idea",
            input_text="critic upstream timeout test",
            contextual_memory="",
            models=["model"],
            debate_rounds=1,
            mode="parliament",
        )
    assert excinfo.value.stage == "read_timeout"


def test_verifier_budget_unavailable_also_returns_degraded(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.agent_parliament_common import VerifierBudgetUnavailableError

    service, _ = _make_parliament_service(
        monkeypatch,
        verifier_raises=VerifierBudgetUnavailableError("no budget for verifier"),
    )
    result = service.run(
        input_kind="idea",
        input_text="verifier budget unavailable test",
        contextual_memory="",
        models=["model"],
        debate_rounds=1,
        mode="parliament",
    )
    assert result["final_answer"] == "judge_answer"
    assert result["verification"]["verification_status"] == "budget_exhausted"
    assert result["verification"]["passed"] is False
