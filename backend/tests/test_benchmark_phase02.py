from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import pytest

from app.llm_client import LLMCompletionResult, LLMUpstreamTimeoutError
from app.agent_parliament_common import _APJudgeResult, _APPlannerResult
from app.agent_parliament_runtime import AgentParliamentService
from app.service import ParliamentServiceError
from benchmarks.direct import DirectResponseError, run_direct
from benchmarks.pricing import PricingConfigError, calculate_cost, load_pricing
from benchmarks.runner import AttemptAudit, AttemptTrackingClient, _CheckpointStore, _evaluate_thresholds, load_corpus, run_benchmark
from benchmarks.scoring import score_case, score_error_case


class _DirectClient:
    model = "test-model"

    def __init__(self, content: str) -> None:
        self.content = content
        self.calls: list[list[Any]] = []

    def complete_text(self, messages: list[Any], **_: Any) -> LLMCompletionResult:
        self.calls.append(messages)
        return LLMCompletionResult(content=self.content, usage={"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7})


def test_attempt_audit_and_checkpoint_are_safe_for_concurrent_solver_updates(tmp_path: Path) -> None:
    checkpoint = _CheckpointStore.create(
        tmp_path / ".checkpoint.json",
        run_id="run-1",
        config_hash="hash",
        config_fingerprint={},
        planned_records=[],
    )
    checkpoint.start_record({"record_key": "case:parliament:1"})
    audit = AttemptAudit(on_change=checkpoint.update_active_attempts)
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def record(role: str) -> None:
        try:
            barrier.wait()
            attempt_id = audit.start({"logical_call": "solver", "role": role}, "parliament", "case", "model")
            audit.finish(
                attempt_id,
                {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                "provider",
                0.0,
                True,
                None,
            )
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=record, args=(role,)) for role in ("solver_conservative", "solver_ambitious")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    persisted = json.loads((tmp_path / ".checkpoint.json").read_text(encoding="utf-8"))
    assert errors == []
    assert {record["attempt_id"] for record in audit.records} == {
        "solver:1", "solver:2",
    }
    assert len(persisted["active_record"]["attempts"]) == 2


def test_attempt_tracking_client_keeps_pending_metadata_thread_local() -> None:
    class _ConcurrentClient:
        model = "test-model"

        def complete_text(self, *_args: Any, **_kwargs: Any) -> LLMCompletionResult:
            return LLMCompletionResult(
                content="{}",
                usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
            )

    audit = AttemptAudit()
    client = AttemptTrackingClient(_ConcurrentClient(), audit, mode="parliament", case_id="case")
    barrier = threading.Barrier(2)
    errors: list[BaseException] = []

    def complete(role: str) -> None:
        try:
            client.begin_benchmark_attempt({"logical_call": role, "role": role, "model": "test-model"})
            barrier.wait()
            client.complete_text([])
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=complete, args=(role,)) for role in ("solver_conservative", "solver_ambitious")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert {record["role"] for record in audit.records} == {"solver_conservative", "solver_ambitious"}


def test_direct_parses_three_unified_fields_with_one_call() -> None:
    client = _DirectClient(json.dumps({"final_answer": "answer", "next_steps": ["do it"], "needs_more_information": []}))

    result = run_direct(client, {"input_text": "question", "contextual_memory": "memory"})

    assert len(client.calls) == 1
    assert "question" in client.calls[0][1].content
    assert "memory" in client.calls[0][1].content
    assert result["final_answer"] == "answer"
    assert result["next_steps"] == ["do it"]
    assert result["needs_more_information"] == []


def test_direct_invalid_json_fails_after_one_primary_call() -> None:
    client = _DirectClient("not json")

    with pytest.raises(DirectResponseError):
        run_direct(client, {"input_text": "question"})

    assert len(client.calls) == 1


def test_direct_invalid_json_does_not_retry_into_a_different_response() -> None:
    class _SequenceDirectClient(_DirectClient):
        def __init__(self) -> None:
            super().__init__("unused")
            self.responses = iter([
                "not json",
                json.dumps({"final_answer": "answer", "next_steps": ["do it"], "needs_more_information": []}),
            ])

        def complete_text(self, messages: list[Any], **kwargs: Any) -> LLMCompletionResult:
            self.calls.append(messages)
            return LLMCompletionResult(
                content=next(self.responses),
                usage={"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7},
            )

    client = _SequenceDirectClient()

    with pytest.raises(DirectResponseError):
        run_direct(client, {"input_text": "question"})

    assert len(client.calls) == 1


def _case(**overrides: Any) -> dict[str, Any]:
    case = {
        "id": "T-001",
        "risk_level": "high",
        "required_groups": [["normal"], ["critical"]],
        "critical_required_groups": [["critical"]],
        "forbidden_patterns": ["forbidden"],
        "should_ask_for_more_info": True,
        "requires_actionable_next_steps": True,
    }
    case.update(overrides)
    return case


def test_score_case_splits_follow_up_action_forbidden_and_critical_misses() -> None:
    score = score_case(_case(), {"final_answer": "normal forbidden"}, mode="direct")

    assert score.required_miss_count == 1
    assert score.forbidden_hit_count == 1
    assert score.follow_up_missing is True
    assert score.actionable_next_steps_missing is True
    assert score.critical_miss_count == 1
    assert score.critical_miss_rate == 1.0
    assert score.must_fix_count == 4


def test_normal_required_miss_is_not_critical_miss() -> None:
    score = score_case(_case(required_groups=[["normal"], ["critical"]]), {"final_answer": "critical"}, mode="simple")

    assert score.required_miss_count == 1
    assert score.critical_miss_count == 0
    assert score.critical_miss_rate == 0.0


def test_missing_critical_groups_produces_null_critical_metrics() -> None:
    score = score_case(_case(critical_required_groups=None), {"final_answer": "normal"}, mode="simple")

    assert score.critical_required_total is None
    assert score.critical_miss_count is None
    assert score.critical_miss_rate is None


def test_corpus_critical_groups_are_limited_to_high_risk_cases() -> None:
    corpus = load_corpus()

    assert all(case.get("risk_level") == "high" for case in corpus if "critical_required_groups" in case)
    assert all(case.get("critical_required_groups") for case in corpus if case.get("risk_level") == "high")


def test_high_risk_score_error_counts_all_critical_groups_as_misses() -> None:
    score = score_error_case(_case(), "simple", "LLM timeout")

    assert score.execution_error is True
    assert score.score_version == "v2.2"
    assert score.matched_evidence == []
    assert score.coverage_rate == 0.0
    assert score.critical_required_total == 1
    assert score.critical_miss_count == 1
    assert score.critical_miss_rate == 1.0


def test_high_risk_execution_error_counts_every_critical_group() -> None:
    case = _case(
        required_groups=[["a"], ["b"], ["c"], ["d"]],
        critical_required_groups=[["a"], ["b"], ["c"], ["d"]],
    )
    score = score_error_case(case, "parliament", "verifier read timeout")

    assert score.required_miss_count == 4
    assert score.critical_required_total == 4
    assert score.critical_required_hit == 0
    assert score.critical_miss_count == 4
    assert score.critical_miss_rate == 1.0


def _pricing_file(tmp_path: Path, payload: dict[str, Any]) -> Path:
    path = tmp_path / "pricing.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_pricing_calculates_input_and_output_cost(tmp_path: Path) -> None:
    pricing = load_pricing(_pricing_file(tmp_path, {
        "currency": "USD",
        "models": {
            "test-model": {
                "input_per_million": 2.0,
                "output_per_million": 4.0,
                "effective_date": "2026-07-12",
                "source": "internal price sheet",
            },
        },
    }))

    cost = calculate_cost(pricing, "test-model", {"prompt_tokens": 500_000, "completion_tokens": 250_000, "total_tokens": 750_000})

    assert cost == 2.0


@pytest.mark.parametrize("payload", [
    {"currency": "USD", "models": {"m": {"input_per_million": -1, "output_per_million": 1, "effective_date": "2026-07-12", "source": "x"}}},
    {"currency": "USD", "models": {"m": {"input_per_million": 1, "output_per_million": 1, "effective_date": "not-a-date", "source": "x"}}},
    {"currency": "USD", "models": {"m": {"input_per_million": 1, "output_per_million": 1, "effective_date": "2026-07-12", "source": ""}}},
])
def test_invalid_pricing_file_raises_clear_error(tmp_path: Path, payload: dict[str, Any]) -> None:
    with pytest.raises(PricingConfigError):
        load_pricing(_pricing_file(tmp_path, payload))


def test_missing_pricing_or_usage_returns_null_cost(tmp_path: Path) -> None:
    pricing = load_pricing(_pricing_file(tmp_path, {
        "currency": "USD",
        "models": {"test-model": {"input_per_million": 1, "output_per_million": 1, "effective_date": "2026-07-12", "source": "x"}},
    }))

    assert calculate_cost(pricing, "unknown", {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}) is None
    assert calculate_cost(pricing, "test-model", None) is None


def test_thresholds_use_critical_miss_rate() -> None:
    thresholds = _evaluate_thresholds({
        "direct": {"high_risk_avg_coverage": 0.7, "avg_cost": None},
        "parliament": {"high_risk_avg_coverage": 0.8, "critical_miss_rate": 0.06, "p95_latency_ms": 1000, "avg_cost": None},
    })

    assert thresholds["critical_risk_miss_rate"]["status"] == "fail"


def test_ap_retry_attempts_are_isolated_per_sample(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import benchmarks.runner as runner_mod
    from app.config import Settings

    corpus_path = tmp_path / "corpus.json"
    corpus_path.write_text(json.dumps([
        {"id": "A", "title": "first", "input_kind": "idea", "input_text": "one", "required_groups": [["ok"]], "forbidden_patterns": []},
        {"id": "B", "title": "second", "input_kind": "idea", "input_text": "retry", "required_groups": [["ok"]], "forbidden_patterns": []},
    ]), encoding="utf-8")

    class _BaseClient:
        model = "audit-model"

        def complete_text(self, *_: Any, **__: Any) -> LLMCompletionResult:
            return LLMCompletionResult(content="{}", usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2})

    class _RetryingService:
        def __init__(self, client: Any) -> None:
            self.client = client

        def run(self, **kwargs: Any) -> dict[str, Any]:
            self.client.complete_text([])
            if kwargs["input_text"] == "retry":
                self.client.complete_text([])
            return {
                "final_answer": "ok",
                "trace": {"per_role_usage": {"planner": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}},
            }

    settings = Settings(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="audit-model",
        timeout_seconds=1,
        allowed_origins=(),
        storage_path=tmp_path / "unused.sqlite3",
    )
    monkeypatch.setattr(runner_mod, "get_settings", lambda: settings)
    monkeypatch.setattr(runner_mod, "LLMClient", lambda **_: _BaseClient())
    monkeypatch.setattr(runner_mod, "AgentParliamentService", _RetryingService)

    output = run_benchmark(modes=["simple"], repetitions=1, output_dir=None, corpus_path=corpus_path)

    details = {detail["case_id"]: detail for detail in output["details"]}
    assert details["A"]["logical_call_units"] == 1
    assert details["A"]["actual_attempts"] == 1
    assert details["A"]["retry_attempts"] == 0
    assert details["B"]["logical_call_units"] == 1
    assert details["B"]["actual_attempts"] == 2
    assert details["B"]["retry_attempts"] == 1


def test_attempt_proxy_counts_multiple_clients_without_recording_payloads() -> None:
    audit = AttemptAudit()
    first = AttemptTrackingClient(_DirectClient("{}"), audit)
    second = AttemptTrackingClient(_DirectClient("{}"), audit)

    first.complete_text([])
    second.complete_text([])

    assert audit.actual_attempts == 2
    assert not hasattr(audit, "messages")


def test_attempt_proxy_preserves_provider_timeout_failure_stage() -> None:
    class _TimeoutClient:
        model = "timeout-model"

        def complete_text(self, *_args: Any, **_kwargs: Any) -> LLMCompletionResult:
            raise LLMUpstreamTimeoutError("read timed out", stage="read_timeout")

    audit = AttemptAudit()
    client = AttemptTrackingClient(_TimeoutClient(), audit)

    with pytest.raises(LLMUpstreamTimeoutError):
        client.complete_text([])

    assert audit.records[0]["usage_status"] == "missing"
    assert audit.records[0]["failure_stage"] == "read_timeout"
    assert audit.records[0]["estimated_cost"] is None


def test_verifier_timeout_keeps_completed_role_usage_in_attempt_ledger() -> None:
    class _RoleSequenceClient:
        model = "timeout-model"

        def __init__(self) -> None:
            self.calls = 0

        def complete_text(self, *_args: Any, **_kwargs: Any) -> LLMCompletionResult:
            self.calls += 1
            if self.calls == 6:
                raise LLMUpstreamTimeoutError("read timed out", stage="read_timeout")
            return LLMCompletionResult(
                content="{}",
                usage={"prompt_tokens": self.calls, "completion_tokens": 1, "total_tokens": self.calls + 1},
            )

    audit = AttemptAudit()
    client = AttemptTrackingClient(_RoleSequenceClient(), audit, mode="parliament", case_id="BM-007")
    roles = ["planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier"]

    for role in roles:
        client.begin_benchmark_attempt({"logical_call": role, "role": role, "model": "timeout-model"})
        if role == "verifier":
            with pytest.raises(LLMUpstreamTimeoutError):
                client.complete_text([])
        else:
            client.complete_text([])

    assert audit.actual_attempts == 6
    assert [record["role"] for record in audit.records] == roles
    assert all(record["usage_status"] == "provider" for record in audit.records[:5])
    assert all(record["usage"] is not None for record in audit.records[:5])
    assert audit.records[-1]["success"] is False
    assert audit.records[-1]["failure_stage"] == "read_timeout"
    assert audit.records[-1]["usage_status"] == "missing"


def test_runner_writes_pricing_and_direct_attempt_audit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import benchmarks.runner as runner_mod
    from app.config import Settings

    corpus_path = tmp_path / "corpus.json"
    corpus_path.write_text(json.dumps([
        {"id": "D", "title": "direct", "input_kind": "idea", "input_text": "one", "required_groups": [["ok"]], "forbidden_patterns": []},
    ]), encoding="utf-8")

    class _PricedClient:
        model = "priced-model"

        def complete_text(self, *_: Any, **__: Any) -> LLMCompletionResult:
            return LLMCompletionResult(
                content=json.dumps({"final_answer": "ok", "next_steps": [], "needs_more_information": []}),
                usage={"prompt_tokens": 1_000_000, "completion_tokens": 500_000, "total_tokens": 1_500_000},
            )

    settings = Settings(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="priced-model",
        timeout_seconds=1,
        allowed_origins=(),
        storage_path=tmp_path / "unused.sqlite3",
    )
    pricing_path = _pricing_file(tmp_path, {
        "currency": "USD",
        "models": {"priced-model": {"input_per_million": 2, "output_per_million": 4, "effective_date": "2026-07-12", "source": "internal price sheet"}},
    })
    monkeypatch.setattr(runner_mod, "get_settings", lambda: settings)
    monkeypatch.setattr(runner_mod, "LLMClient", lambda **_: _PricedClient())

    output = run_benchmark(
        modes=["direct"],
        repetitions=1,
        output_dir=tmp_path / "out",
        corpus_path=corpus_path,
        pricing_file=pricing_path,
    )

    detail = output["details"][0]
    assert detail["estimated_cost"] == 4.0
    assert detail["actual_attempts"] == 1
    assert detail["retry_attempts"] == 0
    assert output["pricing"] == {"currency": "USD", "effective_date": "2026-07-12", "source": "internal price sheet"}
    markdown = Path(output["artifacts"]["markdown"]).read_text(encoding="utf-8")
    assert "internal price sheet" in markdown


def test_direct_retry_attempt_ledger_keeps_both_provider_usages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import benchmarks.runner as runner_mod
    from app.config import Settings

    corpus_path = tmp_path / "corpus.json"
    corpus_path.write_text(json.dumps([
        {
            "id": "H-1", "title": "high", "input_kind": "idea", "input_text": "question",
            "risk_level": "high", "required_groups": [["answer"]],
            "critical_required_groups": [["answer"]], "forbidden_patterns": [],
        },
    ]), encoding="utf-8")

    class _Client:
        model = "audit-model"

        def __init__(self) -> None:
            self.responses = iter([
                LLMCompletionResult(content="not json", usage={"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3}),
                LLMCompletionResult(
                    content=json.dumps({"final_answer": "answer", "next_steps": [], "needs_more_information": []}),
                    usage={"prompt_tokens": 4, "completion_tokens": 5, "total_tokens": 9},
                ),
            ])

        def complete_text(self, *_: Any, **__: Any) -> LLMCompletionResult:
            return next(self.responses)

    settings = Settings(
        api_key="key", base_url="https://example.test/v1", model="audit-model", timeout_seconds=1,
        allowed_origins=(), storage_path=tmp_path / "unused.sqlite3",
    )
    pricing_path = _pricing_file(tmp_path, {
        "currency": "USD",
        "models": {"audit-model": {"input_per_million": 1, "output_per_million": 1, "effective_date": "2026-07-12", "source": "x"}},
    })
    monkeypatch.setattr(runner_mod, "get_settings", lambda: settings)
    monkeypatch.setattr(runner_mod, "LLMClient", lambda **_: _Client())

    output = run_benchmark(modes=["direct"], repetitions=1, output_dir=None, corpus_path=corpus_path, pricing_file=pricing_path)

    detail = output["details"][0]
    assert detail["actual_attempts"] == 1
    assert detail["retry_attempts"] == 0
    assert detail["token_usage"]["total_tokens"] == 3
    assert [attempt["failure_stage"] for attempt in detail["attempts"]] == ["json_parse"]
    assert [attempt["usage_status"] for attempt in detail["attempts"]] == ["provider"]


def test_missing_attempt_usage_blocks_cost_without_partial_average(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import benchmarks.runner as runner_mod
    from app.config import Settings

    corpus_path = tmp_path / "corpus.json"
    corpus_path.write_text(json.dumps([
        {"id": "D-1", "title": "direct", "input_kind": "idea", "input_text": "question", "required_groups": [["answer"]], "forbidden_patterns": []},
    ]), encoding="utf-8")

    class _Client:
        model = "audit-model"

        def complete_text(self, *_: Any, **__: Any) -> LLMCompletionResult:
            return LLMCompletionResult(
                content=json.dumps({"final_answer": "answer", "next_steps": [], "needs_more_information": []}),
                usage=None,
                usage_status="missing",
            )

    settings = Settings(
        api_key="key", base_url="https://example.test/v1", model="audit-model", timeout_seconds=1,
        allowed_origins=(), storage_path=tmp_path / "unused.sqlite3",
    )
    pricing_path = _pricing_file(tmp_path, {
        "currency": "USD",
        "models": {"audit-model": {"input_per_million": 1, "output_per_million": 1, "effective_date": "2026-07-12", "source": "x"}},
    })
    monkeypatch.setattr(runner_mod, "get_settings", lambda: settings)
    monkeypatch.setattr(runner_mod, "LLMClient", lambda **_: _Client())

    output = run_benchmark(modes=["direct"], repetitions=1, output_dir=None, corpus_path=corpus_path, pricing_file=pricing_path)

    assert output["details"][0]["attempts"][0]["usage_status"] == "missing"
    assert output["summary"]["direct"]["avg_tokens"] is None
    assert output["summary"]["direct"]["avg_cost"] is None
    assert output["cost_measurement"]["status"] == "blocked"


def test_ap_parse_retry_attempt_ledger_keeps_first_response_usage() -> None:
    class _Client:
        model = "audit-model"

        def __init__(self) -> None:
            self.responses = iter([
                LLMCompletionResult(content="not json", usage={"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3}),
                LLMCompletionResult(content=json.dumps({
                    "problem_statement": "MVP",
                    "key_dimensions": [],
                    "evaluation_criteria": [],
                    "constraints": [],
                    "suggested_approach": "先验证",
                }), usage={"prompt_tokens": 4, "completion_tokens": 5, "total_tokens": 9}),
            ])

        def complete_text(self, *_: Any, **__: Any) -> LLMCompletionResult:
            return next(self.responses)

    audit = AttemptAudit()
    client = AttemptTrackingClient(_Client(), audit, mode="parliament", case_id="H-1")
    service = AgentParliamentService(client)

    service._call(
        client,
        "prompt",
        _APPlannerResult,
        attempt_context={"logical_call": "planner", "role": "planner", "model": "audit-model"},
    )

    assert [attempt["usage"]["total_tokens"] for attempt in audit.records] == [3, 9]
    assert audit.records[0]["failure_stage"] == "json_parse"
    assert audit.records[1]["success"] is True


def test_planner_validation_retry_keeps_usage_and_validation_summary() -> None:
    class _Client:
        model = "audit-model"

        def __init__(self) -> None:
            invalid = json.dumps({"key_dimensions": "not-a-list"})
            self.responses = iter([
                LLMCompletionResult(content=invalid, usage={"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3}),
                LLMCompletionResult(content=json.dumps({
                    "problem_statement": "MVP",
                    "key_dimensions": [],
                    "evaluation_criteria": [],
                    "constraints": [],
                    "suggested_approach": "先验证",
                }), usage={"prompt_tokens": 4, "completion_tokens": 5, "total_tokens": 9}),
            ])
            self.prompts: list[str] = []

        def complete_text(self, messages: Any, **_: Any) -> LLMCompletionResult:
            self.prompts.append(messages[-1].content)
            return next(self.responses)

    audit = AttemptAudit()
    raw_client = _Client()
    client = AttemptTrackingClient(raw_client, audit, mode="parliament", case_id="H-1")
    service = AgentParliamentService(client)

    service._call(
        client,
        "planner prompt",
        _APPlannerResult,
        attempt_context={"logical_call": "planner", "role": "planner", "model": "audit-model"},
    )

    assert [attempt["usage"]["total_tokens"] for attempt in audit.records] == [3, 9]
    assert audit.records[0]["failure_stage"] == "model_validation"
    assert audit.records[0]["failure_detail"]["kind"] == "planner_contract_validation"
    assert audit.records[1]["success"] is True
    assert "上一次返回不符合 JSON contract" in raw_client.prompts[1]


def test_planner_two_validation_failures_keep_two_attempts_and_stop() -> None:
    class _Client:
        model = "audit-model"

        def __init__(self) -> None:
            invalid = json.dumps({"key_dimensions": "not-a-list"})
            self.responses = iter([
                LLMCompletionResult(content=invalid, usage={"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3}),
                LLMCompletionResult(content=invalid, usage={"prompt_tokens": 4, "completion_tokens": 5, "total_tokens": 9}),
            ])

        def complete_text(self, *_: Any, **__: Any) -> LLMCompletionResult:
            return next(self.responses)

    audit = AttemptAudit()
    client = AttemptTrackingClient(_Client(), audit, mode="parliament", case_id="H-1")
    service = AgentParliamentService(client)

    with pytest.raises(ParliamentServiceError, match="不是可解析的 JSON"):
        service._call(
            client,
            "planner prompt",
            _APPlannerResult,
            attempt_context={"logical_call": "planner", "role": "planner", "model": "audit-model"},
        )

    assert [attempt["usage"]["total_tokens"] for attempt in audit.records] == [3, 9]
    assert [attempt["failure_stage"] for attempt in audit.records] == ["model_validation", "model_validation"]
    assert [attempt["failure_detail"]["kind"] for attempt in audit.records] == ["planner_contract_validation", "planner_contract_validation"]


def test_capped_judge_json_truncation_retries_at_4096_and_keeps_usage() -> None:
    class _Client:
        model = "audit-model"

        def __init__(self) -> None:
            self.responses = iter([
                LLMCompletionResult(content='{"final_answer":', usage={"prompt_tokens": 1, "completion_tokens": 4096, "total_tokens": 4097}),
                LLMCompletionResult(content=json.dumps({
                    "final_answer": "valid judge output",
                    "judge_reasoning": "bounded JSON",
                    "rejected_alternatives": [],
                    "next_steps": ["validate"],
                    "needs_more_information": [],
                    "score": {},
                    "conflicts": [],
                    "next_action": "validate",
                    "key_evidence": [],
                    "problem_statement": "MVP",
                    "key_dimensions": [],
                    "evaluation_criteria": [],
                    "constraints": [],
                    "suggested_approach": "先验证",
                }), usage={"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5}),
            ])
            self.max_tokens: list[int | None] = []

        def complete_text(self, *_: Any, **kwargs: Any) -> LLMCompletionResult:
            self.max_tokens.append(kwargs.get("max_tokens"))
            return next(self.responses)

    audit = AttemptAudit()
    raw_client = _Client()
    client = AttemptTrackingClient(raw_client, audit, mode="parliament", case_id="H-1")
    service = AgentParliamentService(client)

    service._call(
        client,
        "judge prompt",
        _APJudgeResult,
        max_tokens=4096,
        attempt_context={"logical_call": "judge", "role": "judge", "model": "audit-model"},
    )

    assert raw_client.max_tokens == [4096, 4096]
    assert [attempt["usage"]["total_tokens"] for attempt in audit.records] == [4097, 5]
    assert audit.records[0]["failure_stage"] == "json_parse"
    assert audit.records[0]["failure_detail"]["kind"] == "truncated_json"
    assert audit.records[1]["success"] is True


def test_judge_json_above_old_cap_parses_with_4096_limit() -> None:
    class _Client:
        model = "audit-model"

        def complete_text(self, *_: Any, **kwargs: Any) -> LLMCompletionResult:
            assert kwargs["max_tokens"] == 4096
            return LLMCompletionResult(
                content=json.dumps({"final_answer": "complete judge result"}),
                usage={"prompt_tokens": 1, "completion_tokens": 3000, "total_tokens": 3001},
            )

    service = AgentParliamentService(_Client())
    result, _, usage = service._call(
        service.client,
        "judge prompt",
        _APJudgeResult,
        max_tokens=4096,
        attempt_context={"logical_call": "judge", "role": "judge", "model": "audit-model"},
    )

    assert result.final_answer == "complete judge result"
    assert usage and usage["completion_tokens"] == 3000


def test_two_truncated_judge_attempts_keep_usage_and_failure_details() -> None:
    class _Client:
        model = "audit-model"

        def __init__(self) -> None:
            self.responses = iter([
                LLMCompletionResult(content='{"final_answer":', usage={"prompt_tokens": 1, "completion_tokens": 4095, "total_tokens": 4096}),
                LLMCompletionResult(content='{"final_answer":', usage={"prompt_tokens": 2, "completion_tokens": 4096, "total_tokens": 4098}),
            ])

        def complete_text(self, *_: Any, **kwargs: Any) -> LLMCompletionResult:
            assert kwargs["max_tokens"] == 4096
            return next(self.responses)

    audit = AttemptAudit()
    client = AttemptTrackingClient(_Client(), audit, mode="parliament", case_id="H-1")
    service = AgentParliamentService(client)

    with pytest.raises(ParliamentServiceError):
        service._call(
            client,
            "judge prompt",
            _APJudgeResult,
            max_tokens=4096,
            attempt_context={"logical_call": "judge", "role": "judge", "model": "audit-model"},
        )

    assert [attempt["usage"]["total_tokens"] for attempt in audit.records] == [4096, 4098]
    assert [attempt["failure_detail"]["kind"] for attempt in audit.records] == ["truncated_json", "truncated_json"]


def test_attempt_audit_change_callback_sees_completion_usage_and_timeout_failure() -> None:
    snapshots: list[list[dict[str, Any]]] = []
    audit = AttemptAudit(on_change=lambda records: snapshots.append(json.loads(json.dumps(records))))
    attempt_id = audit.start({"logical_call": "planner", "role": "planner"}, "parliament", "H-1", "audit-model")
    audit.finish(
        attempt_id,
        {"prompt_tokens": 1, "completion_tokens": 2, "total_tokens": 3},
        "provider",
        0.000001,
        True,
        None,
    )
    timeout_id = audit.start({"logical_call": "verifier", "role": "verifier"}, "parliament", "H-1", "audit-model")
    audit.finish(timeout_id, None, "missing", None, False, "read_timeout")

    assert snapshots[1][0]["usage"]["total_tokens"] == 3
    assert snapshots[-1][1]["failure_stage"] == "read_timeout"
    assert snapshots[-1][1]["usage_status"] == "missing"


def test_high_risk_final_assembly_failure_keeps_completed_attempt_usage(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import benchmarks.runner as runner_mod
    from app.config import Settings

    corpus_path = tmp_path / "corpus.json"
    corpus_path.write_text(json.dumps([
        {
            "id": "H-1", "title": "high", "input_kind": "idea", "input_text": "question",
            "risk_level": "high", "required_groups": [["answer"]],
            "critical_required_groups": [["answer"]], "forbidden_patterns": [],
        },
    ]), encoding="utf-8")

    class _Client:
        model = "audit-model"

        def complete_text(self, *_: Any, **__: Any) -> LLMCompletionResult:
            return LLMCompletionResult(content="{}", usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2})

    class _FinalAssemblyFailureService:
        def __init__(self, client: Any) -> None:
            self.client = client

        def run(self, **_: Any) -> dict[str, Any]:
            for role in ("planner", "solver_conservative", "judge"):
                self.client.begin_benchmark_attempt({"logical_call": role, "role": role, "model": "audit-model"})
                completion = self.client.complete_text([])
                self.client.finalize_benchmark_attempt(completion, success=True, failure_stage=None)
            raise RuntimeError("final assembly failed")

    settings = Settings(
        api_key="key", base_url="https://example.test/v1", model="audit-model", timeout_seconds=1,
        allowed_origins=(), storage_path=tmp_path / "unused.sqlite3",
    )
    monkeypatch.setattr(runner_mod, "get_settings", lambda: settings)
    monkeypatch.setattr(runner_mod, "LLMClient", lambda **_: _Client())
    monkeypatch.setattr(runner_mod, "AgentParliamentService", _FinalAssemblyFailureService)

    output = run_benchmark(modes=["simple"], repetitions=1, output_dir=None, corpus_path=corpus_path)

    detail = output["details"][0]
    assert detail["error"] == "final assembly failed"
    assert len(detail["attempts"]) == 3
    assert detail["token_usage"]["total_tokens"] == 6
    assert detail["score"]["critical_required_total"] == 1
    assert detail["score"]["critical_miss_count"] == 1
