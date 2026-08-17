"""One-shot script: appends Phase 6A tests to test_agent_parliament_timeout.py."""
import pathlib

TESTS = r'''

# ── Phase 6A: verifier timeout fallback ───────────────────────────────────────

_PLANNER_JSON = (
    '{"problem_statement":"p","key_dimensions":[],"evaluation_criteria":[],'
    '"constraints":["c1"],"suggested_approach":"",'
    '"constraint_items":[{"id":"PC-1","text":"c1"}]}'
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
    """Wire all roles to succeed; optionally raise on verifier call."""
    client = LLMClient("key", "https://example.test/v1", "model", timeout_seconds=60)
    service = AgentParliamentService(client)
    call_count = [0]

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        call_count[0] += 1
        last = messages[-1].content
        if "problem_statement" in last or "constraint_items" in last:
            return LLMCompletionResult(content=_PLANNER_JSON, usage={})
        if "conservative_issues" in last:
            return LLMCompletionResult(content=_CRITIC_JSON, usage={})
        # Judge prompt contains "final_answer"; verifier prompt contains "missing_constraints"
        if "missing_constraints" in last:
            if verifier_raises is not None:
                raise verifier_raises
            return LLMCompletionResult(content=_VERIFIER_JSON, usage={})
        if "final_answer" in last:
            return LLMCompletionResult(content=_JUDGE_JSON, usage={})
        if "proposal" in last:
            return LLMCompletionResult(content=_SOLVER_JSON, usage={})
        if verifier_raises is not None:
            raise verifier_raises
        return LLMCompletionResult(content=_VERIFIER_JSON, usage={})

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
    assert result["next_steps"] == ["ns1"]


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

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        last = messages[-1].content
        if "problem_statement" in last or "constraint_items" in last:
            return LLMCompletionResult(content=_PLANNER_JSON, usage={})
        if "conservative_issues" in last:
            return LLMCompletionResult(content=_CRITIC_JSON, usage={})
        if "proposal" in last:
            return LLMCompletionResult(content=_SOLVER_JSON, usage={})
        return LLMCompletionResult(content="NOT VALID JSON AT ALL", usage={})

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

    def complete_text(messages, *, model_override=None, timeout_override=None, max_tokens=None, **_):
        last = messages[-1].content
        if "problem_statement" in last or "constraint_items" in last:
            return LLMCompletionResult(content=_PLANNER_JSON, usage={})
        if "conservative_issues" in last:
            return LLMCompletionResult(content=_CRITIC_JSON, usage={})
        if "proposal" in last:
            return LLMCompletionResult(content=_SOLVER_JSON, usage={})
        raise LLMUpstreamTimeoutError("judge timed out", stage="read_timeout")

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
'''

target = pathlib.Path(r"C:\Users\wulu\Desktop\Product Parliament\backend\tests\test_agent_parliament_timeout.py")
with target.open("a", encoding="utf-8") as fh:
    fh.write(TESTS)
print("appended ok, lines now:", len(target.read_text(encoding="utf-8").splitlines()))
