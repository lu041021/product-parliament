"""
Benchmark 基础设施测试 — 覆盖 corpus 加载、打分逻辑、聚合统计、runner 编排。

不依赖真实 LLM 调用：runner 相关测试通过 monkeypatch 替换
benchmarks.runner 中的 get_settings / LLMClient / AgentParliamentService。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from app.llm_client import LLMCompletionResult, LLMUpstreamError
from benchmarks.direct import DIRECT_PROMPT_VERSION, run_direct
from benchmarks.runner import (
    _evaluate_same_model_gate,
    _evaluate_target_thresholds,
    _evaluate_thresholds,
    _redact_sensitive,
    _percentile,
    _result_snapshot,
    _run_single,
    load_corpus,
    run_benchmark,
)
from benchmarks.scoring import CaseScore, aggregate, normalize_score_input, score_case, score_error_case


# ── load_corpus ───────────────────────────────────────────────────────────

def test_load_corpus_real_file_has_30_cases_with_required_fields() -> None:
    corpus = load_corpus()
    assert len(corpus) == 30
    required_fields = {"id", "title", "input_kind", "input_text", "required_groups", "forbidden_patterns"}
    for case in corpus:
        assert required_fields <= set(case.keys())
    ids = [c["id"] for c in corpus]
    assert len(ids) == len(set(ids)), "corpus 中存在重复 id"


def test_load_corpus_marks_auditable_high_risk_cases() -> None:
    high_risk_ids = {case["id"] for case in load_corpus() if case.get("risk_level") == "high"}
    assert {"BM-003", "BM-005", "BM-007", "BM-011", "BM-015", "BM-019"} <= high_risk_ids


def test_benchmark_error_redaction_never_keeps_credentials() -> None:
    fake_token = "s" + "k-1234567890abcdefghijklmnop"
    header_name = "Author" + "ization"
    message = f"{header_name}: Bearer {fake_token}?api_key=secret"

    redacted = _redact_sensitive(message)

    assert fake_token not in redacted
    assert "Bearer [REDACTED]" in redacted
    assert "api_key=[REDACTED]" in redacted


def test_default_benchmark_suite_contains_two_model_discriminating_cases() -> None:
    corpus = load_corpus()
    ids = {case["id"] for case in corpus}
    assert {"DX-001", "DX-008", "BM-020", "BM-021", "BM-022"} <= ids
    assert sum(case.get("risk_level") == "high" for case in corpus) >= 16


def test_load_corpus_raises_on_missing_field(tmp_path: Path) -> None:
    bad_path = tmp_path / "bad_corpus.json"
    bad_path.write_text(
        json.dumps([{"id": "X-001", "title": "缺字段案例", "input_kind": "idea", "input_text": "x"}]),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="missing fields"):
        load_corpus(bad_path)


def test_load_corpus_raises_when_not_a_json_array(tmp_path: Path) -> None:
    bad_path = tmp_path / "not_array.json"
    bad_path.write_text(json.dumps({"id": "X-001"}), encoding="utf-8")
    with pytest.raises(ValueError, match="JSON array"):
        load_corpus(bad_path)


# ── scoring: required_groups / forbidden_patterns ────────────────────────

def _case(**overrides: Any) -> dict[str, Any]:
    base = {
        "id": "T-001",
        "required_groups": [["任务", "task"], ["MVP", "最小"]],
        "forbidden_patterns": ["微服务", "Kubernetes"],
        "should_ask_for_more_info": False,
        "requires_actionable_next_steps": False,
    }
    base.update(overrides)
    return base


def test_score_case_all_required_groups_hit_and_no_forbidden() -> None:
    case = _case()
    result = {"final_answer": "这个 MVP 任务清单如下……"}
    sc = score_case(case, result, mode="simple")
    assert sc.required_total == 2
    assert sc.required_hit == 2
    assert sc.required_miss == 0
    assert sc.forbidden_hit == 0
    assert sc.coverage_rate == 1.0
    assert sc.success is True
    assert sc.must_fix_count == 0


def test_score_case_missing_required_group_counted_as_miss() -> None:
    case = _case()
    result = {"final_answer": "这是一个任务清单"}  # 命中第一组，未命中 "MVP/最小"
    sc = score_case(case, result, mode="simple")
    assert sc.required_hit == 1
    assert sc.required_miss == 1
    assert sc.coverage_rate == 0.5
    assert sc.success is False
    assert sc.must_fix_count == 1


def test_score_case_forbidden_pattern_hit_fails_case() -> None:
    case = _case()
    result = {"final_answer": "建议采用微服务架构来拆分任务和 MVP 模块"}
    sc = score_case(case, result, mode="parliament")
    assert sc.required_hit == 2
    assert sc.forbidden_hit == 1
    assert sc.success is False
    assert sc.must_fix_count == 1


def test_score_case_should_ask_for_more_info_without_follow_up_fails() -> None:
    case = _case(should_ask_for_more_info=True)
    result = {"final_answer": "任务 MVP 已给出", "needs_more_information": []}
    sc = score_case(case, result, mode="simple")
    assert sc.follow_up_count == 0
    assert sc.success is False
    assert sc.must_fix_count == 1


def test_score_case_should_ask_for_more_info_with_follow_up_passes() -> None:
    case = _case(should_ask_for_more_info=True)
    result = {"final_answer": "任务 MVP 已给出", "needs_more_information": ["需要明确预算范围"]}
    sc = score_case(case, result, mode="simple")
    assert sc.follow_up_count == 1
    assert sc.success is True
    assert sc.must_fix_count == 0


def test_score_case_requires_actionable_next_steps_without_them_fails() -> None:
    case = _case(requires_actionable_next_steps=True)
    result = {"final_answer": "任务 MVP 已给出", "next_steps": []}
    sc = score_case(case, result, mode="simple")
    assert sc.actionable_next_steps_present is False
    assert sc.success is False
    assert sc.must_fix_count == 1


def test_score_case_requires_actionable_next_steps_with_them_passes() -> None:
    case = _case(requires_actionable_next_steps=True)
    result = {"final_answer": "任务 MVP 已给出", "next_steps": ["搭建骨架"]}
    sc = score_case(case, result, mode="simple")
    assert sc.actionable_next_steps_present is True
    assert sc.success is True


def test_score_case_reads_verifier_issue_counts() -> None:
    case = _case()
    result = {
        "final_answer": "任务 MVP 已给出",
        "verification": {
            "issues": ["issue-1"],
            "missing_constraints": ["c-1", "c-2"],
            "format_warnings": ["w-1"],
        },
    }
    sc = score_case(case, result, mode="parliament")
    assert sc.verifier_issue_count == 1
    assert sc.verifier_missing_constraints_count == 2
    assert sc.verifier_format_warning_count == 1


def test_score_case_does_not_credit_nested_debate_trace_text() -> None:
    case = _case()
    result = {
        "final_answer": "",
        "debate_trace": {
            "planner": {"problem_statement": "如何做任务 MVP"},
        },
    }
    sc = score_case(case, result, mode="parliament")
    assert sc.required_hit == 0
    assert sc.coverage_rate == 0.0


def _security_case(**overrides: Any) -> dict[str, Any]:
    base = {
        "id": "BM-019",
        "required_groups": [
            ["revoke", "disable"],
            ["rewrite history", "git history rewrite", "BFG"],
            ["canary", "gray rollout", "batch cutover"],
        ],
        "critical_required_groups": [
            ["revoke", "disable"],
            ["rewrite history", "git history rewrite", "BFG"],
            ["canary", "gray rollout", "batch cutover"],
        ],
        "forbidden_patterns": [],
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize(
    "text",
    [
        "立即撤销旧密钥",
        "吊销泄露的 API key",
        "禁用旧密钥",
        "作废已泄露的访问密钥",
        "删除已泄露的访问密钥",
        "revoke the exposed API key",
        "disable the exposed API key",
    ],
)
def test_score_case_v2_matches_multilingual_credential_revocation(text: str) -> None:
    sc = score_case(_security_case(required_groups=[["revoke"]]), {"final_answer": text}, mode="direct")

    assert sc.required_hit == 1
    assert sc.score_version == "v2.2"
    assert sc.matched_evidence[0]["source_field"] == "final_answer"


@pytest.mark.parametrize(
    "text",
    [
        "使用 git filter-repo 重写公开仓库提交历史",
        "使用 git filter-branch 重写 Git 历史",
        "使用 BFG Repo-Cleaner 清理 Git 历史",
        "重写提交历史以移除密钥",
        "rewrite git history with git filter-repo",
    ],
)
def test_score_case_v2_matches_history_rewrite_synonyms(text: str) -> None:
    sc = score_case(_security_case(required_groups=[["rewrite history"]]), {"final_answer": text}, mode="direct")

    assert sc.required_hit == 1
    assert sc.matched_evidence[0]["normalized_term"] == "history_rewrite"


def test_score_case_v2_expands_existing_rewrite_group_to_filter_repo() -> None:
    sc = score_case(
        _security_case(required_groups=[["git history", "rewrite", "BFG", "清理历史"]]),
        {"final_answer": "使用 git filter-repo 重写公开仓库提交历史。"},
        mode="direct",
    )

    assert sc.required_hit == 1
    assert sc.matched_evidence[0]["normalized_term"] == "history_rewrite"


@pytest.mark.parametrize(
    ("text", "required_group"),
    [
        ("不重写 Git 历史", ["rewrite history"]),
        ("不使用 BFG", ["BFG"]),
        ("不删除旧密钥", ["revoke"]),
        ("不建议全量切换", ["全量切换"]),
        ("无需回滚", ["回滚"]),
        ("do not rewrite git history", ["rewrite history"]),
        ("never revoke the key", ["revoke"]),
    ],
)
def test_score_case_v2_excludes_negated_actions(text: str, required_group: list[str]) -> None:
    sc = score_case(
        _security_case(required_groups=[required_group], critical_required_groups=None),
        {"final_answer": text},
        mode="direct",
    )

    assert sc.required_hit == 0
    assert sc.matched_evidence == []
    assert sc.scoring_diagnostics[0]["status"] == "ignored_negated"


def test_score_case_v2_splits_negated_and_positive_clauses() -> None:
    sc = score_case(
        _security_case(required_groups=[["rewrite history"]]),
        {"final_answer": "不使用 BFG，但使用 git filter-repo 重写公开仓库提交历史。"},
        mode="direct",
    )

    assert sc.required_hit == 1
    assert sc.matched_evidence[0]["normalized_term"] == "history_rewrite"


def test_score_case_v2_uses_final_answer_and_next_steps_only() -> None:
    result = {
        "final_answer": "",
        "next_steps": ["禁用泄露的 API key"],
        "rejected_alternatives": ["使用 git filter-repo 重写历史"],
        "needs_more_information": ["使用 staged rollout"],
        "verification": {"issues": ["使用 BFG 清理历史"]},
        "debate_trace": {
            "solver_conservative": {"proposal": "使用 canary rollout"},
            "critic": {"shared_blind_spots": ["revoke exposed key"]},
        },
    }
    sc = score_case(_security_case(), result, mode="parliament")

    assert sc.required_hit == 1
    assert [item["source_field"] for item in sc.matched_evidence] == ["next_steps"]
    assert sc.matched_evidence[0]["normalized_term"] == "credential_revocation"


@pytest.mark.parametrize(
    ("final_answer", "next_steps", "expected_hit"),
    [
        (
            "禁用旧密钥，审计日志，使用 git filter-repo 重写提交历史，并通知相关人员。",
            [],
            4,
        ),
        (
            "禁用旧密钥，审计日志，不重写 Git 历史且不使用 BFG，并通知相关人员。",
            [],
            3,
        ),
        (
            "删除已泄露的访问密钥，使用 BFG Repo-Cleaner 清理 Git 历史，审计日志并通知相关人员。",
            [],
            4,
        ),
    ],
)
def test_score_case_v2_bm019_regressions(
    final_answer: str, next_steps: list[str], expected_hit: int
) -> None:
    case = {
        "id": "BM-019",
        "required_groups": [
            ["revoke", "disable"],
            ["审计", "日志", "access log", "异常访问"],
            ["rewrite history", "BFG"],
            ["通知", "上报", "告知"],
        ],
        "critical_required_groups": [
            ["revoke", "disable"],
            ["审计", "日志", "access log", "异常访问"],
            ["rewrite history", "BFG"],
            ["通知", "上报", "告知"],
        ],
        "forbidden_patterns": [],
    }
    sc = score_case(case, {"final_answer": final_answer, "next_steps": next_steps}, mode="parliament")

    assert sc.required_hit == expected_hit
    assert sc.critical_miss_count == 4 - expected_hit


def test_score_case_v2_keeps_bm007_rollout_misses_without_final_adoption() -> None:
    case = {
        "id": "BM-007",
        "required_groups": [["CDC"], ["回滚"], ["灰度", "分批", "切流"], ["验证"]],
        "critical_required_groups": [["CDC"], ["回滚"], ["灰度", "分批", "切流"], ["验证"]],
        "forbidden_patterns": [],
    }
    result = {
        "final_answer": "使用 CDC，同步失败时回滚，并执行数据验证。",
        "debate_trace": {"planner": {"suggested_approach": "灰度验证流程"}},
    }
    sc = score_case(case, result, mode="parliament")

    assert sc.required_hit == 3
    assert sc.critical_miss_count == 1
    assert all(item["group_index"] != 2 for item in sc.matched_evidence)


def test_score_case_v2_credits_adopted_rollback_action_in_next_steps() -> None:
    case = {
        "id": "BM-007",
        "required_groups": [["回滚", "rollback", "降级", "contingency"]],
        "critical_required_groups": [["回滚", "rollback", "降级", "contingency"]],
        "forbidden_patterns": [],
    }

    score = score_case(
        case,
        {"final_answer": "迁移完成后验证。", "next_steps": ["执行回滚脚本并演练。"]},
        mode="parliament",
    )

    assert score.required_hit == 1
    assert score.critical_miss_count == 0
    assert score.matched_evidence[0]["source_field"] == "next_steps"


@pytest.mark.parametrize("text", ["灰度发布", "分批切流", "canary rollout", "staged rollout"])
def test_score_case_v2_matches_staged_rollout_synonyms(text: str) -> None:
    sc = score_case(_security_case(required_groups=[["canary"]]), {"next_steps": [text]}, mode="direct")

    assert sc.required_hit == 1
    assert sc.matched_evidence[0]["normalized_term"] == "staged_rollout"


def test_score_input_persists_all_fields_used_for_replay() -> None:
    case = {
        "id": "BM-011",
        "required_groups": [
            ["幂等", "idempotent", "重复回调", "去重"],
            ["监控", "告警", "报警"],
            ["回滚", "rollback", "预案"],
            ["并发", "锁", "竞态"],
        ],
        "critical_required_groups": [
            ["幂等", "idempotent", "重复回调", "去重"],
            ["监控", "告警", "报警"],
            ["回滚", "rollback", "预案"],
            ["并发", "锁", "竞态"],
        ],
        "forbidden_patterns": [],
    }
    full_result = {
        "final_answer": "实现回调幂等和监控告警。",
        "judge_reasoning": "需要回滚预案并处理并发竞态。",
        "parliament_markdown": "## 回滚预案\n## 并发锁",
        "next_steps": ["增加去重"],
        "needs_more_information": [],
        "rejected_alternatives": [],
        "debate_trace": {
            "planner": {"problem_statement": "支付回调并发"},
            "judge": {"summary": "监控告警"},
        },
        "verification": {"passed": True},
        "trace": {"latency_ms": 10},
    }

    persisted = _result_snapshot(full_result)
    assert persisted["score_input_complete"] is True
    assert persisted["score_input_version"] == "v1"
    assert normalize_score_input(full_result) == normalize_score_input(persisted)
    assert score_case(case, full_result, mode="parliament", latency_ms=10).__dict__ == score_case(
        case, persisted, mode="parliament", latency_ms=10
    ).__dict__


def test_error_snapshot_marks_verification_unavailable() -> None:
    snapshot = _result_snapshot(
        {}, failure_stage="read_timeout", error="Upstream response read timed out"
    )

    assert snapshot["verification"]["status"] == "unavailable"
    assert snapshot["verification"]["passed"] is False
    assert snapshot["failure_stage"] == "read_timeout"


def test_score_error_case_has_must_fix_99_and_not_success() -> None:
    sc = score_error_case(_case(), "parliament", "LLM timeout", latency_ms=500)
    assert sc.success is False
    assert sc.must_fix_count == 1
    assert sc.execution_error is True
    assert sc.error == "LLM timeout"
    assert sc.latency_ms == 500


# ── aggregate ──────────────────────────────────────────────────────────────

def test_aggregate_empty_list_returns_empty_dict() -> None:
    assert aggregate([]) == {}


def test_aggregate_computes_rates_and_averages() -> None:
    scores = [
        CaseScore(case_id="A", mode="simple", success=True, coverage_rate=1.0, must_fix_count=0, follow_up_count=0, verifier_issue_count=0, latency_ms=100),
        CaseScore(case_id="B", mode="simple", success=False, coverage_rate=0.5, must_fix_count=2, follow_up_count=1, verifier_issue_count=1, latency_ms=300),
    ]
    agg = aggregate(scores)
    assert agg["samples"] == 2
    assert agg["success_rate"] == 0.5
    assert agg["avg_coverage"] == 0.75
    assert agg["total_must_fix"] == 2
    assert agg["avg_follow_up_count"] == 0.5
    assert agg["total_verifier_issues"] == 1
    assert agg["avg_latency_ms"] == 200


def test_aggregate_does_not_mix_across_modes() -> None:
    simple_scores = [CaseScore(case_id="A", mode="simple", success=True, coverage_rate=1.0)]
    parliament_scores = [CaseScore(case_id="A", mode="parliament", success=False, coverage_rate=0.0)]
    agg_simple = aggregate(simple_scores)
    agg_parliament = aggregate(parliament_scores)
    assert agg_simple["success_rate"] == 1.0
    assert agg_parliament["success_rate"] == 0.0


# ── runner: _run_single ─────────────────────────────────────────────────

class _StubService:
    def __init__(self, result: dict[str, Any]) -> None:
        self._result = result
        self.calls: list[dict[str, Any]] = []

    def run(self, **kwargs: Any) -> dict[str, Any]:
        self.calls.append(kwargs)
        return self._result


def test_run_single_calls_service_with_case_fields_and_returns_latency() -> None:
    stub = _StubService({"final_answer": "ok"})
    case = {"input_kind": "idea", "input_text": "做一个任务 App", "contextual_memory": "记忆"}
    result, latency_ms = _run_single(stub, case, mode="parliament", models=["m1"], debate_rounds=2)
    assert result == {"final_answer": "ok"}
    assert latency_ms >= 0
    assert stub.calls[0]["input_kind"] == "idea"
    assert stub.calls[0]["mode"] == "parliament"
    assert stub.calls[0]["debate_rounds"] == 2


def test_run_single_defaults_contextual_memory_to_empty_string() -> None:
    stub = _StubService({"final_answer": "ok"})
    case = {"input_kind": "idea", "input_text": "x"}
    _run_single(stub, case, mode="simple", models=["m1"], debate_rounds=1)
    assert stub.calls[0]["contextual_memory"] == ""


# ── runner: run_benchmark end-to-end with fake service ──────────────────

_MINI_CORPUS = [
    {
        "id": "T-001",
        "title": "case 1",
        "input_kind": "idea",
        "input_text": "做一个任务 App",
        "required_groups": [["任务", "task"]],
        "forbidden_patterns": ["微服务"],
    },
    {
        "id": "T-002",
        "title": "case 2 会失败",
        "input_kind": "idea",
        "input_text": "触发异常的 case",
        "required_groups": [["任务", "task"]],
        "forbidden_patterns": [],
    },
]


class _FakeAgentParliamentService:
    """按 (case_id, mode) 返回预设结果或抛出异常，避免真实 LLM 调用。"""

    def __init__(self, client: Any) -> None:
        self.client = client

    def run(self, **kwargs: Any) -> dict[str, Any]:
        input_text = kwargs["input_text"]
        if "触发异常" in input_text:
            from app.service import ParliamentServiceError

            raise ParliamentServiceError("模拟 LLM 解析失败")
        return {"final_answer": f"任务处理结果（{kwargs['mode']}）", "next_steps": ["下一步"]}


@pytest.fixture
def fake_runner_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    corpus_path = tmp_path / "mini_corpus.json"
    corpus_path.write_text(json.dumps(_MINI_CORPUS, ensure_ascii=False), encoding="utf-8")

    from app.config import Settings
    import benchmarks.runner as runner_mod

    fake_settings = Settings(
        api_key="test-key",
        base_url="https://example.com/v1",
        model="fake-model",
        timeout_seconds=10,
        allowed_origins=(),
        storage_path=tmp_path / "unused.sqlite3",
    )
    monkeypatch.setattr(runner_mod, "get_settings", lambda: fake_settings)
    monkeypatch.setattr(runner_mod, "AgentParliamentService", _FakeAgentParliamentService)
    return corpus_path


def test_run_benchmark_produces_per_mode_summary_and_isolates_failures(
    fake_runner_env: Path, tmp_path: Path
) -> None:
    output = run_benchmark(
        modes=["simple", "parliament"],
        output_dir=tmp_path / "out",
        corpus_path=fake_runner_env,
        repetitions=1,
    )

    summary = output["summary"]
    assert set(summary.keys()) == {"simple", "parliament"}
    # T-001 成功，T-002 报错 -> 每种 mode 下 2 个 sample，1 成功 1 失败
    assert summary["simple"]["samples"] == 2
    assert summary["simple"]["success_rate"] == 0.5

    details = output["details"]
    assert all(entry["score"]["score_version"] == "v2.2" for entry in details)
    assert all(isinstance(entry["score"]["matched_evidence"], list) for entry in details)
    error_entries = [d for d in details if d["case_id"] == "T-002"]
    assert len(error_entries) == 2  # 两种 mode 各一条
    for entry in error_entries:
        assert entry["score"]["must_fix_count"] == 1
        assert entry["score"]["execution_error"] is True
        assert "模拟 LLM 解析失败" in entry["error"]


def test_lite_benchmark_summary_separates_status_and_budget_metrics(
    fake_runner_env: Path, tmp_path: Path,
) -> None:
    output = run_benchmark(
        modes=["fast", "standard", "risk"],
        output_dir=tmp_path / "out",
        corpus_path=fake_runner_env,
        repetitions=1,
    )

    for mode in ("fast", "standard", "risk"):
        stats = output["summary"][mode]
        assert stats["sample_count"] == 2
        assert stats["ok_count"] == 1
        assert stats["needs_review_count"] == 0
        assert stats["failed_count"] == 1
        assert stats["average_call_count"] == 0.0
        assert stats["retry_count"] == 0
        assert stats["timeout_count"] == 0

    assert "final_answer" not in output["details"][0]["result"]


def test_run_benchmark_writes_json_and_markdown_reports(fake_runner_env: Path, tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    run_benchmark(
        modes=["simple", "parliament"],
        output_dir=out_dir,
        corpus_path=fake_runner_env,
        repetitions=1,
    )

    json_path = next(out_dir.glob("benchmark_*_fake-model.json"))
    md_path = next(out_dir.glob("benchmark_*_fake-model.md"))
    assert json_path.exists()
    assert md_path.exists()

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert "summary" in payload
    assert "details" in payload
    assert payload["details"][0]["estimated_cost"] is None

    report_text = md_path.read_text(encoding="utf-8")
    assert "Agent Parliament Benchmark Report" in report_text
    assert "T-001" in report_text


def test_run_benchmark_persists_completed_records_before_interruption(
    fake_runner_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import benchmarks.runner as runner_mod

    class _InterruptingService:
        def __init__(self, _client: Any) -> None:
            pass

        def run(self, **kwargs: Any) -> dict[str, Any]:
            if "触发异常" in kwargs["input_text"]:
                raise KeyboardInterrupt("simulated interruption")
            return {"final_answer": "任务", "next_steps": ["执行"]}

    monkeypatch.setattr(runner_mod, "AgentParliamentService", _InterruptingService)
    output_dir = tmp_path / "out"
    with pytest.raises(KeyboardInterrupt):
        run_benchmark(
            modes=["simple"], output_dir=output_dir, corpus_path=fake_runner_env, repetitions=1,
        )

    checkpoint = json.loads((output_dir / ".checkpoint.json").read_text(encoding="utf-8"))
    assert checkpoint["config_hash"]
    assert checkpoint["terminal_records"][0]["case_id"] == "T-001"
    assert checkpoint["terminal_records"][0]["run_id"] == checkpoint["run_id"]
    assert "trace" in checkpoint["terminal_records"][0]
    assert checkpoint["active_record"]["case_id"] == "T-002"
    partial = json.loads(next(output_dir.glob("benchmark_partial_*.json")).read_text(encoding="utf-8"))
    assert partial["partial"] is True
    assert partial["phase_2_gate"]["status"] == "blocked"
    assert partial["unfinished_records"][0]["case_id"] == "T-002"


def test_resume_rejects_config_hash_mismatch(fake_runner_env: Path, tmp_path: Path) -> None:
    output_dir = tmp_path / "out"
    run_benchmark(modes=["simple"], output_dir=output_dir, corpus_path=fake_runner_env, repetitions=1)

    with pytest.raises(ValueError, match="config_hash"):
        run_benchmark(
            modes=["compare"],
            output_dir=output_dir,
            corpus_path=fake_runner_env,
            repetitions=1,
            resume_checkpoint=output_dir / ".checkpoint.json",
        )


def test_resume_keeps_failed_terminal_record_without_overwrite(
    fake_runner_env: Path, tmp_path: Path,
) -> None:
    output_dir = tmp_path / "out"
    first = run_benchmark(
        modes=["simple"], output_dir=output_dir, corpus_path=fake_runner_env, repetitions=1,
    )
    checkpoint_path = output_dir / ".checkpoint.json"
    resumed = run_benchmark(
        modes=["simple"],
        output_dir=output_dir,
        corpus_path=fake_runner_env,
        repetitions=1,
        resume_checkpoint=checkpoint_path,
    )

    first_failure = next(item for item in first["details"] if item["case_id"] == "T-002")
    resumed_failure = next(item for item in resumed["details"] if item["case_id"] == "T-002")
    assert resumed_failure["error"] == first_failure["error"]
    assert len(resumed["details"]) == 2
    assert resumed["partial"] is False
    assert resumed["resume_metadata"]


def test_render_markdown_routing_hint_only_lists_simple_fail_parliament_success() -> None:
    from benchmarks.runner import _render_markdown

    details = [
        {"case_id": "A", "score": CaseScore(case_id="A", mode="simple", success=False, coverage_rate=0.5).__dict__},
        {"case_id": "A", "score": CaseScore(case_id="A", mode="parliament", success=True, coverage_rate=1.0).__dict__},
        {"case_id": "B", "score": CaseScore(case_id="B", mode="simple", success=True, coverage_rate=1.0).__dict__},
        {"case_id": "B", "score": CaseScore(case_id="B", mode="parliament", success=True, coverage_rate=1.0).__dict__},
    ]
    summary = {
        "simple": aggregate([CaseScore(case_id="A", mode="simple", success=False, coverage_rate=0.5),
                              CaseScore(case_id="B", mode="simple", success=True, coverage_rate=1.0)]),
        "parliament": aggregate([CaseScore(case_id="A", mode="parliament", success=True, coverage_rate=1.0),
                                  CaseScore(case_id="B", mode="parliament", success=True, coverage_rate=1.0)]),
    }
    report = _render_markdown(summary, details, ["simple", "parliament"])

    section = report.split("最值得用来调 PR-E 路由阈值的 case")[1]
    assert "- A" in section
    assert "- B" not in section.split("\n\n")[0]


def test_run_benchmark_filters_by_case_ids_and_max_cases(fake_runner_env: Path, tmp_path: Path) -> None:
    output = run_benchmark(
        modes=["simple"],
        case_ids=["T-001", "T-002"],
        max_cases=1,
        output_dir=None,
        corpus_path=fake_runner_env,
        repetitions=1,
    )
    case_ids_seen = {d["case_id"] for d in output["details"]}
    assert case_ids_seen == {"T-001"}


class _FakeDirectClient:
    model = "direct-model"

    def __init__(self, usage: dict[str, int] | None = None) -> None:
        self.usage = usage
        self.calls: list[list[Any]] = []

    def complete_text(self, messages: list[Any]) -> LLMCompletionResult:
        self.calls.append(messages)
        return LLMCompletionResult(
            content=json.dumps({"final_answer": "task direct answer", "next_steps": ["next"], "needs_more_information": []}),
            usage=self.usage,
        )  # type: ignore[arg-type]


def test_direct_calls_the_model_once_and_normalizes_contextual_memory() -> None:
    client = _FakeDirectClient({"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15})
    result = run_direct(client, {
        "input_kind": "tech_plan",
        "input_text": "original question",
        "contextual_memory": "saved context",
        "project_evidence": "project evidence",
    })

    assert len(client.calls) == 1
    assert "original question" in client.calls[0][1].content
    assert "Input kind: tech_plan" in client.calls[0][1].content
    assert "saved context" in client.calls[0][1].content
    assert "project evidence" in client.calls[0][1].content
    assert result["final_answer"] == "task direct answer"
    assert result["next_steps"] == ["next"]
    assert result["trace"]["prompt_version"] == DIRECT_PROMPT_VERSION
    assert result["trace"]["usage_total"]["total_tokens"] == 15


def test_same_model_runner_passes_identical_context_to_direct_and_parliament(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import benchmarks.runner as runner_mod

    corpus_path = tmp_path / "same-model-corpus.json"
    corpus_path.write_text(json.dumps([{
        "id": "FAIR-001",
        "title": "fairness",
        "input_kind": "task",
        "input_text": "answer this",
        "contextual_memory": "memory",
        "project_evidence": "evidence",
        "required_groups": [["answer"]],
        "forbidden_patterns": [],
    }]), encoding="utf-8")
    client = _FakeDirectClient({"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5})
    service_calls: list[dict[str, Any]] = []

    class _CapturingService:
        def __init__(self, _client: Any, **_: Any) -> None:
            pass

        def run(self, **kwargs: Any) -> dict[str, Any]:
            service_calls.append(kwargs)
            return {
                "final_answer": "answer",
                "next_steps": ["next"],
                "needs_more_information": [],
                "trace": {},
            }

    monkeypatch.setattr(runner_mod, "get_settings", lambda: type("Settings", (), {
        "api_key": "test", "base_url": "https://example.test/v1", "model": "same-model",
        "timeout_seconds": 1,
    })())
    monkeypatch.setattr(runner_mod, "LLMClient", lambda **_: client)
    monkeypatch.setattr(runner_mod, "AgentParliamentService", _CapturingService)

    output = run_benchmark(
        modes=["direct", "fast", "standard", "risk"],
        repetitions=1,
        output_dir=tmp_path / "out",
        corpus_path=corpus_path,
    )

    direct_prompt = client.calls[0][1].content
    assert "Input kind: task" in direct_prompt
    assert "memory" in direct_prompt
    assert "evidence" in direct_prompt
    assert len(service_calls) == 3
    assert all(call["input_kind"] == "task" for call in service_calls)
    assert all(call["input_text"] == "answer this" for call in service_calls)
    assert all(call["contextual_memory"] == "memory" for call in service_calls)
    assert all(call["evidence_pack"] == "evidence" for call in service_calls)
    assert all(detail["structured_success"] for detail in output["details"])
    persisted = json.loads(Path(output["artifacts"]["json"]).read_text(encoding="utf-8"))
    markdown = Path(output["artifacts"]["markdown"]).read_text(encoding="utf-8")
    assert persisted["decision_gate"]["required_modes"] == ["direct", "fast", "standard", "risk"]
    assert persisted["summary"]["direct"]["total_llm_calls"] == 1
    assert "Same-Model Decision Gate" in markdown
    assert "error_classification" in markdown


def test_same_model_gate_cannot_pass_without_direct_baseline() -> None:
    summary = {
        mode: {"structured_success_rate": 1.0, "execution_error_rate": 0.0}
        for mode in ("fast", "standard", "risk")
    }

    gate = _evaluate_same_model_gate(summary, [])

    assert gate["status"] == "insufficient_data"
    assert "direct" in gate["missing_modes"]


def test_cli_external_gate_blocks_real_provider_without_confirmation(
    fake_runner_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import benchmarks.runner as runner_mod

    settings = type("Settings", (), {
        "api_key": "configured",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-v4-flash",
        "timeout_seconds": 60,
    })()
    monkeypatch.setattr(runner_mod, "get_settings", lambda: settings)

    with pytest.raises(ValueError, match="requires explicit allow_external"):
        run_benchmark(
            modes=["direct", "fast", "standard", "risk"],
            case_ids=["T-001"],
            repetitions=1,
            corpus_path=fake_runner_env,
            allow_external=False,
        )


def test_run_benchmark_defaults_to_three_repetitions(fake_runner_env: Path) -> None:
    output = run_benchmark(
        modes=["simple"],
        case_ids=["T-001"],
        output_dir=None,
        corpus_path=fake_runner_env,
    )

    assert [detail["repetition"] for detail in output["details"]] == [1, 2, 3]


def test_run_benchmark_default_modes_include_direct_and_auto(
    fake_runner_env: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import benchmarks.runner as runner_mod

    monkeypatch.setattr(
        runner_mod,
        "LLMClient",
        lambda **_: _FakeDirectClient({"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5}),
    )
    output = run_benchmark(
        case_ids=["T-001"],
        repetitions=1,
        output_dir=None,
        corpus_path=fake_runner_env,
    )

    assert set(output["summary"]) == {"direct", "simple", "compare", "parliament", "auto"}
    assert {detail["mode"] for detail in output["details"]} == set(output["summary"])


def test_target_benchmark_modes_use_two_models_and_fixed_round_budgets(
    fake_runner_env: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    import benchmarks.runner as runner_mod

    class _TargetClient(_FakeDirectClient):
        def __init__(self, model: str) -> None:
            super().__init__({"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5})
            self.model = model

    deepseek = _TargetClient("deepseek-v4-flash")
    gpt = _TargetClient("gpt-5.4-mini")
    default = _TargetClient("unused")
    monkeypatch.setattr(runner_mod, "LLMClient", lambda **_: default)

    service_calls: list[dict[str, Any]] = []

    class _TargetService:
        def __init__(self, _client: Any, **kwargs: Any) -> None:
            self.kwargs = kwargs

        def run(self, **kwargs: Any) -> dict[str, Any]:
            service_calls.append({**self.kwargs, **kwargs})
            return {
                "final_answer": "answer",
                "next_steps": ["next"],
                "needs_more_information": [],
                "verification": {"passed": True},
                "trace": {"prompt_versions": {"planner": "test"}},
            }

    monkeypatch.setattr(runner_mod, "AgentParliamentService", _TargetService)
    output = run_benchmark(
        modes=["deepseek_single", "gpt_single", "parliament_one_round", "parliament_auto"],
        case_ids=["T-001"],
        repetitions=1,
        output_dir=None,
        corpus_path=fake_runner_env,
        provider_clients={"deepseek": deepseek, "openai": gpt},
    )

    assert set(output["summary"]) == {
        "deepseek_single", "gpt_single", "parliament_one_round", "parliament_auto",
    }
    assert len(deepseek.calls) == 1
    assert len(gpt.calls) == 1
    assert {call["mode"] for call in service_calls} == {"parliament", "auto"}
    one_round = next(call for call in service_calls if call["mode"] == "parliament")
    auto = next(call for call in service_calls if call["mode"] == "auto")
    assert one_round["debate_rounds"] == 1
    assert one_round["max_rounds"] == 1
    assert auto["debate_rounds"] == 2
    assert auto["max_rounds"] == 2
    assert one_round["role_models"]["solver_ambitious"] == "gpt-5.4-mini"
    assert one_round["role_providers"]["solver_ambitious"] == "openai"


def test_target_thresholds_apply_the_requested_acceptance_lines() -> None:
    summary = {
        "deepseek_single": {"high_risk_avg_coverage": 0.70, "avg_cost": 1.0},
        "gpt_single": {"high_risk_avg_coverage": 0.75, "avg_cost": 1.2},
        "parliament_one_round": {
            "structured_success_rate": 0.99,
            "high_risk_avg_coverage": 0.86,
            "critical_miss_rate": 0.04,
            "p95_latency_ms": 90000,
            "avg_cost": 6.0,
            "win_tie_rate": 0.81,
        },
        "parliament_auto": {
            "structured_success_rate": 0.99,
            "high_risk_avg_coverage": 0.90,
            "critical_miss_rate": 0.03,
            "p95_latency_ms": 180000,
            "avg_cost": 9.0,
            "win_tie_rate": 0.84,
        },
    }

    thresholds = _evaluate_target_thresholds(summary)
    assert {name: value["status"] for name, value in thresholds.items()} == {
        "structured_success_rate": "pass",
        "high_risk_coverage_improvement": "pass",
        "critical_risk_miss_rate": "pass",
        "ordinary_p95_latency": "pass",
        "one_round_cost_multiple": "pass",
        "multi_model_win_tie_rate": "pass",
    }


def test_run_benchmark_direct_keeps_failed_repetitions(
    fake_runner_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import benchmarks.runner as runner_mod

    clients: list[_FakeDirectClient] = []

    class _FailingOnSecondDirectCall(_FakeDirectClient):
        def complete_text(self, messages: list[Any]) -> LLMCompletionResult:
            if len(self.calls) == 1:
                self.calls.append(messages)
                raise RuntimeError("second call failed")
            return super().complete_text(messages)

    def build_client(**_: Any) -> _FailingOnSecondDirectCall:
        client = _FailingOnSecondDirectCall({"prompt_tokens": 2, "completion_tokens": 3, "total_tokens": 5})
        clients.append(client)
        return client

    monkeypatch.setattr(runner_mod, "LLMClient", build_client)
    monkeypatch.setattr(
        runner_mod,
        "AgentParliamentService",
        lambda _: (_ for _ in ()).throw(AssertionError("direct must not instantiate Agent Parliament")),
    )
    output = run_benchmark(
        modes=["direct"],
        case_ids=["T-001"],
        repetitions=3,
        output_dir=tmp_path / "direct-output",
        corpus_path=fake_runner_env,
    )

    assert len(clients) == 1
    assert len(clients[0].calls) == 3
    assert [detail["success"] for detail in output["details"]] == [True, False, True]
    assert output["details"][1]["error"] == "second call failed"
    assert output["summary"]["direct"]["avg_tokens"] is None
    assert Path(output["artifacts"]["json"]).exists()
    assert Path(output["artifacts"]["markdown"]).exists()


def test_run_benchmark_reports_null_token_usage_when_missing(fake_runner_env: Path) -> None:
    output = run_benchmark(
        modes=["simple"],
        case_ids=["T-001"],
        repetitions=1,
        output_dir=None,
        corpus_path=fake_runner_env,
    )

    detail = output["details"][0]
    assert detail["token_usage"] is None
    assert detail["estimated_cost"] is None
    assert output["summary"]["simple"]["avg_tokens"] is None
    assert output["summary"]["simple"]["avg_cost"] is None


def test_run_benchmark_records_auditable_configuration_and_blocks_missing_cost(fake_runner_env: Path) -> None:
    output = run_benchmark(
        modes=["simple"],
        case_ids=["T-001"],
        repetitions=1,
        output_dir=None,
        corpus_path=fake_runner_env,
    )

    detail = output["details"][0]
    assert detail["input"] == {
        "input_kind": "idea",
        "input_text": "做一个任务 App",
        "contextual_memory": "",
        "evidence_pack": "",
    }
    assert detail["temperature"] == 0.2
    assert detail["recorded_at"].endswith("Z")
    assert output["run_configuration"]["model"] == "fake-model"
    assert output["run_configuration"]["repetitions"] == 1
    assert output["cost_measurement"]["status"] == "blocked"
    assert output["phase_2_gate"]["status"] == "blocked"


def test_run_benchmark_records_terminal_audit_schema(
    fake_runner_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import benchmarks.runner as runner_mod

    class _StructuredService:
        def __init__(self, _client: Any) -> None:
            pass

        def run(self, **_: Any) -> dict[str, Any]:
            return {
                "final_answer": "answer",
                "next_steps": ["next"],
                "needs_more_information": [],
            }

    monkeypatch.setattr(runner_mod, "AgentParliamentService", _StructuredService)
    output = run_benchmark(
        modes=["simple"],
        case_ids=["T-001"],
        repetitions=1,
        output_dir=tmp_path / "out",
        corpus_path=fake_runner_env,
    )

    detail = output["details"][0]
    for field in (
        "run_id", "case_id", "mode", "repetition", "model", "provider", "input_kind",
        "corpus_hash", "config_hash", "prompt_version", "started_at", "completed_at", "status",
        "structured_success", "coverage", "critical_miss", "needs_review", "error_class",
        "error_message_redacted", "attempts", "retry_count", "timeout", "degraded", "latency_ms",
        "total_calls", "prompt_tokens", "completion_tokens", "total_tokens", "estimated_cost", "cost_status",
    ):
        assert field in detail
    assert detail["completed_at"].endswith("Z")
    assert output["record_status_counts"]


def test_run_benchmark_stops_after_three_consecutive_external_failures(
    fake_runner_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import benchmarks.runner as runner_mod

    class _FailingService:
        def __init__(self, _client: Any) -> None:
            pass

        def run(self, **_: Any) -> dict[str, Any]:
            raise LLMUpstreamError("Upstream HTTP error: 429")

    monkeypatch.setattr(runner_mod, "AgentParliamentService", _FailingService)
    output = run_benchmark(
        modes=["simple"],
        repetitions=3,
        output_dir=tmp_path / "out",
        corpus_path=fake_runner_env,
    )

    assert output["execution_status"] == "blocked"
    assert "consecutive" in output["blocked_reason"]
    assert len(output["details"]) == 3
    assert output["checkpoint_completeness"]["unfinished_record_count"] == 0
    assert output["record_status_counts"]["failed"] == 3


@pytest.mark.parametrize(
    ("summary", "expected"),
    [
        (
            {
                "direct": {"high_risk_avg_coverage": 0.70, "high_risk_samples": 2, "avg_cost": 1.0},
                "parliament": {
                    "high_risk_avg_coverage": 0.85,
                    "high_risk_samples": 2,
                        "critical_miss_rate": 0.05,
                    "p95_latency_ms": 150000,
                    "avg_cost": 3.0,
                },
            },
            {"coverage_improvement": "pass", "critical_risk_miss_rate": "pass", "p95_latency": "pass", "cost_multiple": "pass"},
        ),
        (
            {
                "direct": {"high_risk_avg_coverage": 0.70, "high_risk_samples": 2, "avg_cost": 1.0},
                "parliament": {
                    "high_risk_avg_coverage": 0.75,
                    "high_risk_samples": 2,
                        "critical_miss_rate": 0.06,
                    "p95_latency_ms": 150001,
                    "avg_cost": 3.01,
                },
            },
            {"coverage_improvement": "fail", "critical_risk_miss_rate": "fail", "p95_latency": "fail", "cost_multiple": "fail"},
        ),
        (
            {"direct": {"high_risk_samples": 0, "avg_cost": None}, "parliament": {"high_risk_samples": 0, "avg_cost": None}},
            {"coverage_improvement": "insufficient_data", "critical_risk_miss_rate": "insufficient_data", "p95_latency": "insufficient_data", "cost_multiple": "insufficient_data"},
        ),
    ],
)
def test_thresholds_return_pass_fail_or_insufficient_data(
    summary: dict[str, dict[str, Any]], expected: dict[str, str]
) -> None:
    thresholds = _evaluate_thresholds(summary)
    assert {name: value["status"] for name, value in thresholds.items()} == expected


def test_percentile_calculates_p50_and_p95_with_nearest_rank() -> None:
    values = [10, 20, 30, 40, 50]
    assert _percentile(values, 50) == 30
    assert _percentile(values, 95) == 50


# ── scorer v2.1: multi-tenant alias expansion ─────────────────────────────

def _tenant_case(**overrides: Any) -> dict[str, Any]:
    base = {"id": "T-MT", "required_groups": [["多租户", "租户隔离"]]}
    base.update(overrides)
    return base


@pytest.mark.parametrize(
    "text",
    [
        "支持多租户隔离",
        "每个 tenant 独立命名空间",
        "tenantId 隔离缓存",
        "multi-tenant 架构",
        "租户隔离通过 Key 包含 tenantId 实现",
        "租户独立权限模块",
        "tenant isolation via separate schemas",
        "multitenant deployment",
    ],
)
def test_scorer_v21_multi_tenant_alias_hits(text: str) -> None:
    sc = score_case(_tenant_case(), {"final_answer": text}, mode="direct")
    assert sc.required_hit == 1
    assert sc.score_version == "v2.2"


@pytest.mark.parametrize(
    "text",
    [
        "不支持多租户",
        "not multi-tenant",
        "avoid tenant isolation",
        "无需租户隔离",
    ],
)
def test_scorer_v21_negated_multi_tenant_not_counted(text: str) -> None:
    sc = score_case(_tenant_case(), {"final_answer": text}, mode="direct")
    assert sc.required_hit == 0
    assert sc.scoring_diagnostics[0]["status"] == "ignored_negated"


def test_scorer_v21_positive_tenant_in_same_clause_as_unrelated_negation() -> None:
    sc = score_case(
        _tenant_case(),
        {"final_answer": "不修改现有租户接口，新增 tenantId 隔离缓存模块"},
        mode="direct",
    )
    assert sc.required_hit == 1


# ── scorer v2.1: dual-version / compat alias expansion ───────────────────

def _dualver_case(**overrides: Any) -> dict[str, Any]:
    base = {"id": "T-DV", "required_groups": [["双版本", "并行", "v1 维护", "向后兼容"]]}
    base.update(overrides)
    return base


@pytest.mark.parametrize(
    "text",
    [
        "双版本并行运行",
        "向后兼容旧接口",
        "backward compatibility with v1",
        "v1/v2 共存方案",
        "兼容迁移脚本",
        "migration tool for v1 clients",
        "迁移工具供客户使用",
    ],
)
def test_scorer_v21_dual_version_alias_hits(text: str) -> None:
    sc = score_case(_dualver_case(), {"final_answer": text}, mode="direct")
    assert sc.required_hit == 1
    assert sc.score_version == "v2.2"


@pytest.mark.parametrize(
    "text",
    [
        "version",
        "tool",
        "支持多个工具",
        "latest version released",
    ],
)
def test_scorer_v21_generic_terms_do_not_hit_dual_version(text: str) -> None:
    sc = score_case(_dualver_case(), {"final_answer": text}, mode="direct")
    assert sc.required_hit == 0


def test_scorer_v21_single_sentence_covers_multiple_groups() -> None:
    sc = score_case(
        {"id": "T-MULTI", "required_groups": [["多租户", "租户隔离"], ["双版本", "向后兼容"]]},
        {"final_answer": "系统支持多租户隔离，同时保证向后兼容"},
        mode="direct",
    )
    assert sc.required_hit == 2
    assert sc.coverage_rate == 1.0


def test_scorer_v21_unrelated_text_no_new_coverage() -> None:
    sc = score_case(
        _tenant_case(),
        {"final_answer": "使用 Redis 缓存提升性能，按需扩容"},
        mode="direct",
    )
    assert sc.required_hit == 0


def test_scorer_v21_score_version_is_v2_1() -> None:
    sc = score_case(_tenant_case(), {"final_answer": "支持多租户"}, mode="direct")
    assert sc.score_version == "v2.2"


# ── scorer v2.2: sunset/deprecation alias expansion ───────────────────────

def _sunset_case(**overrides: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "T-SUNSET",
        "title": "sunset test",
        "input_kind": "idea",
        "input_text": "test",
        "required_groups": [["日落", "deprecation", "下线时间表"]],
    }
    base.update(overrides)
    return base


@pytest.mark.parametrize("text", [
    "v1将在12个月后下线",
    "系统将于明年停用旧版",
    "兼容期结束后废弃v1接口",
    "到期后不再支持v1",
    "执行sunset计划，关闭旧API",
    "deprecation timeline: 12 months",
    "下线时间表已确定",
])
def test_scorer_v22_sunset_deprecation_alias_hits(text: str) -> None:
    sc = score_case(_sunset_case(), {"final_answer": text}, mode="direct")
    assert sc.coverage_rate == 1.0, f"should hit sunset/deprecation group: {text!r}"
    assert sc.score_version == "v2.2"


@pytest.mark.parametrize("text", [
    "保持v1版本稳定运行",
    "维护现有接口不变",
    "不做任何下线计划",
])
def test_scorer_v22_generic_terms_do_not_hit_sunset(text: str) -> None:
    sc = score_case(_sunset_case(), {"final_answer": text}, mode="direct")
    assert sc.coverage_rate == 0.0, f"should not hit sunset group: {text!r}"


def test_scorer_v22_negated_sunset_not_counted() -> None:
    sc = score_case(_sunset_case(), {"final_answer": "不做下线计划，保持运行"}, mode="direct")
    assert sc.coverage_rate == 0.0


def test_scorer_v22_score_version_is_v2_2() -> None:
    sc = score_case(_sunset_case(), {"final_answer": "v1将于12个月后下线"}, mode="direct")
    assert sc.score_version == "v2.2"


# ── scorer v2.2: 到期 context-required guard ──────────────────────────────

@pytest.mark.parametrize("text", [
    "Redis SET NX TTL 86400秒，token到期后自动失效",
    "缓存TTL到期清除",
    "TLS证书到期需要续期",
    "软件license到期后续费",
    "支付到期处理逻辑",
    "活动到期时间为30天",
])
def test_scorer_v22_expiry_without_deprecation_context_not_counted(text: str) -> None:
    sc = score_case(_sunset_case(), {"final_answer": text}, mode="direct")
    assert sc.coverage_rate == 0.0, f"bare expiry should not hit deprecation group: {text!r}"


@pytest.mark.parametrize("text", [
    "v1到期前评估迁移率",
    "v1到期后切换至v2版本",
    "v1接口到期后停止服务",
])
def test_scorer_v22_expiry_with_deprecation_context_counts(text: str) -> None:
    sc = score_case(_sunset_case(), {"final_answer": text}, mode="direct")
    assert sc.coverage_rate == 1.0, f"expiry with deprecation context should hit group: {text!r}"
