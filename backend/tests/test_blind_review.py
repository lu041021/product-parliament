from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from benchmarks.blind_review import (
    create_blind_review_package,
    write_blind_review_package,
    write_blind_review_summary,
    summarize_blind_reviews,
)
from benchmarks.direct import run_direct
from benchmarks.runner import load_corpus, main, run_benchmark


_DISCRIMINATING_CORPUS = Path(__file__).resolve().parents[1] / "benchmarks" / "discriminating_corpus.json"


def _result(answer: str) -> dict:
    return {
        "final_answer": answer,
        "next_steps": [f"{answer} step"],
        "needs_more_information": [],
    }


def _benchmark_payload() -> dict:
    details = []
    for mode, answer in (("direct", "alpha"), ("simple", "beta"), ("parliament", "gamma")):
        details.append(
            {
                "case_id": "DX-001",
                "case_title": "测试高风险决策",
                "mode": mode,
                "repetition": 1,
                "model": "test-model",
                "latency_ms": 42,
                "token_usage": {"total_tokens": 12},
                "estimated_cost": 0.01,
                "actual_attempts": 1,
                "retry_attempts": 0,
                "error": None,
                "result": _result(answer),
            }
        )
    return {"details": details}


def _corpus() -> list[dict]:
    return [
        {
            "id": "DX-001",
            "title": "测试高风险决策",
            "input_kind": "idea",
            "input_text": "请给出决策建议",
            "contextual_memory": "约束条件",
            "risk_level": "high",
            "required_groups": [["正确决策"]],
            "critical_required_groups": [["关键风险"]],
            "forbidden_patterns": [["危险方案"]],
            "should_ask_for_more_info": False,
            "requires_actionable_next_steps": True,
            "decision_traps": ["TRAP_ONLY"],
            "reference_points": ["人工评审参考点"],
            "notes": "测试用例",
        }
    ]


def _score(value: int, fatal_flaw: bool = False) -> dict:
    return {
        "decision_correctness": value,
        "critical_risk_discovery": value,
        "constraint_adherence": value,
        "actionability": value,
        "uncertainty_calibration": value,
        "fatal_flaw": fatal_flaw,
    }


def test_discriminating_corpus_has_eight_unique_high_risk_cases() -> None:
    corpus = load_corpus(_DISCRIMINATING_CORPUS)

    assert [case["id"] for case in corpus] == [f"DX-{index:03d}" for index in range(1, 9)]
    assert all(case["risk_level"] == "high" for case in corpus)
    assert all(case["critical_required_groups"] for case in corpus)
    assert all(case["decision_traps"] for case in corpus)
    assert all(case["reference_points"] for case in corpus)


def test_load_corpus_rejects_duplicate_case_ids(tmp_path: Path) -> None:
    path = tmp_path / "duplicate.json"
    path.write_text(json.dumps([_corpus()[0], _corpus()[0]], ensure_ascii=False), encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate"):
        load_corpus(path)


def test_load_corpus_reports_missing_and_invalid_json_files(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="does not exist"):
        load_corpus(tmp_path / "missing.json")

    invalid = tmp_path / "invalid.json"
    invalid.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="not valid JSON"):
        load_corpus(invalid)


def test_runner_cli_preserves_default_corpus_and_accepts_custom_corpus(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import benchmarks.runner as runner

    captured: list[dict] = []
    monkeypatch.setattr(runner, "run_benchmark", lambda **kwargs: captured.append(kwargs))
    monkeypatch.setattr(sys, "argv", ["runner.py"])
    main()
    assert captured[-1]["corpus_path"] is None

    monkeypatch.setattr(sys, "argv", ["runner.py", "--corpus-file", str(_DISCRIMINATING_CORPUS)])
    main()
    assert captured[-1]["corpus_path"] == _DISCRIMINATING_CORPUS


def test_direct_prompt_excludes_manual_review_metadata() -> None:
    class CapturingClient:
        model = "fake"

        def __init__(self) -> None:
            self.messages = []

        def complete_text(self, messages):
            self.messages = messages
            return SimpleNamespace(
                content='{"final_answer":"ok","next_steps":[],"needs_more_information":[]}',
                usage={},
            )

    client = CapturingClient()
    case = {**_corpus()[0], "input_text": "question", "contextual_memory": "memory"}
    run_direct(client, case)

    prompt = "\n".join(message.content for message in client.messages)
    assert "TRAP_ONLY" not in prompt
    assert "人工评审参考点" not in prompt


def test_blind_review_mapping_is_seeded_and_hides_runtime_metadata() -> None:
    package_a, key_a = create_blind_review_package(_benchmark_payload(), _corpus(), seed=1)
    package_b, key_b = create_blind_review_package(_benchmark_payload(), _corpus(), seed=1)
    package_c, key_c = create_blind_review_package(_benchmark_payload(), _corpus(), seed=4)

    assert package_a == package_b
    assert key_a == key_b
    assert key_a["mappings"] != key_c["mappings"]
    serialized = json.dumps(package_a, ensure_ascii=False).lower()
    for forbidden in ("mode", "test-model", "latency", "token", "cost", "attempt", "direct", "simple", "parliament"):
        assert forbidden not in serialized
    assert package_a["cases"][0]["reference_points"] == ["人工评审参考点"]
    assert "decision_traps" not in package_a["cases"][0]


def test_blind_review_supports_four_same_model_modes_and_minimum_case_gate() -> None:
    payload = _benchmark_payload()
    payload["details"] = [
        {**detail, "mode": mode}
        for mode, detail in zip(
            ("direct", "fast", "standard", "risk"),
            payload["details"] + [{**payload["details"][0], "result": _result("delta")}],
            strict=True,
        )
    ]

    package, answer_key = create_blind_review_package(
        payload,
        _corpus(),
        seed=3,
        requested_modes=("direct", "fast", "standard", "risk"),
    )

    assert package["human_evaluation"] == "pending"
    assert len(answer_key["modes"]) == 4
    assert len(answer_key["mappings"][0]["candidates"]) == 4
    with pytest.raises(ValueError, match="at least 10 cases"):
        create_blind_review_package(
            payload,
            _corpus(),
            seed=3,
            requested_modes=("direct", "fast", "standard", "risk"),
            min_cases=10,
        )


def test_blind_review_marks_failed_answers_unavailable() -> None:
    payload = _benchmark_payload()
    payload["details"][0]["error"] = "failed"
    payload["details"][0]["result"] = {}

    package, _ = create_blind_review_package(payload, _corpus(), seed=1)
    assert any(candidate["status"] == "unavailable" for candidate in package["cases"][0]["repetitions"][0]["candidates"])


def test_blind_review_summary_aggregates_scores_pairwise_wins_and_agreement() -> None:
    _, key = create_blind_review_package(_benchmark_payload(), _corpus(), seed=1)
    mapping = key["mappings"][0]["candidates"]
    by_mode = {mode: letter for letter, mode in mapping.items()}
    reviews = {
        "reviews": [
            {
                "reviewer_id": "r1",
                "case_id": "DX-001",
                "repetition": 1,
                "candidates": {
                    by_mode["direct"]: _score(3),
                    by_mode["simple"]: _score(4, fatal_flaw=True),
                    by_mode["parliament"]: _score(5),
                },
                "preferred_candidate": by_mode["parliament"],
                "reviewer_notes": "r1",
            },
            {
                "reviewer_id": "r2",
                "case_id": "DX-001",
                "repetition": 1,
                "candidates": {
                    by_mode["direct"]: _score(3),
                    by_mode["simple"]: _score(4),
                    by_mode["parliament"]: _score(5),
                },
                "preferred_candidate": by_mode["parliament"],
                "reviewer_notes": "r2",
            },
        ]
    }

    summary = summarize_blind_reviews(reviews, key, min_reviews=2)

    assert summary["status"] == "complete"
    assert summary["by_mode"]["parliament"]["average_score"] == 5.0
    assert summary["by_mode"]["simple"]["fatal_flaw_rate"] == 0.5
    assert summary["pairwise"]["parliament_vs_simple"]["parliament_win_rate"] == 1.0
    assert summary["case_rankings"][0]["ranking"][0] == "parliament"
    assert summary["reviewer_agreement"]["simple_agreement_rate"] == 1.0


def test_blind_review_summary_marks_missing_scores_insufficient_data() -> None:
    _, key = create_blind_review_package(_benchmark_payload(), _corpus(), seed=1)
    mapping = key["mappings"][0]["candidates"]
    review = {
        "reviews": [
            {
                "reviewer_id": "r1",
                "case_id": "DX-001",
                "repetition": 1,
                "candidates": {letter: _score(3) for letter in mapping},
                "preferred_candidate": "tie",
                "reviewer_notes": "",
            }
        ]
    }

    summary = summarize_blind_reviews(review, key, min_reviews=2)

    assert summary["status"] == "insufficient_data"
    assert summary["missing_review_count"] == 3


def test_runner_reports_selected_corpus_metadata_without_calling_a_model(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    import benchmarks.runner as runner

    class FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.model = "fake-model"

    class FakeService:
        def __init__(self, _client) -> None:
            pass

        def run(self, **_kwargs) -> dict:
            return {
                **_result("safe"),
                "verification": {},
                "evidence_summary": "",
                "trace": {
                    "usage_total": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                    "per_role_usage": {"planner": {"total_tokens": 2}},
                },
            }

    monkeypatch.setattr(runner, "LLMClient", FakeClient)
    monkeypatch.setattr(runner, "AgentParliamentService", FakeService)
    monkeypatch.setattr(
        runner,
        "get_settings",
        lambda: SimpleNamespace(api_key=None, base_url="https://example.test/v1", model="fake-model", timeout_seconds=1),
    )

    output = run_benchmark(
        modes=["simple"], corpus_path=_DISCRIMINATING_CORPUS, max_cases=1, repetitions=1, output_dir=tmp_path,
    )

    assert output["corpus"]["case_count"] == 8
    assert len(output["corpus"]["sha256"]) == 64
    payload = json.loads(Path(output["artifacts"]["json"]).read_text(encoding="utf-8"))
    assert payload["corpus"] == output["corpus"]
    assert "## Corpus" in Path(output["artifacts"]["markdown"]).read_text(encoding="utf-8")


def test_blind_review_writers_keep_answer_key_out_of_package_markdown(tmp_path: Path) -> None:
    benchmark_path = tmp_path / "benchmark.json"
    corpus_path = tmp_path / "corpus.json"
    benchmark_path.write_text(json.dumps(_benchmark_payload(), ensure_ascii=False), encoding="utf-8")
    corpus_path.write_text(json.dumps(_corpus(), ensure_ascii=False), encoding="utf-8")

    artifacts = write_blind_review_package(benchmark_path, corpus_path, tmp_path / "package", seed=1)
    package_text = Path(artifacts["package_markdown"]).read_text(encoding="utf-8").lower()
    assert Path(artifacts["package_json"]).exists()
    assert Path(artifacts["answer_key"]).exists()
    assert "answer key" not in package_text

    _, key = create_blind_review_package(_benchmark_payload(), _corpus(), seed=1)
    mapping = key["mappings"][0]["candidates"]
    review_path = tmp_path / "reviews.json"
    review_path.write_text(json.dumps({"reviews": [{
        "reviewer_id": "r1", "case_id": "DX-001", "repetition": 1,
        "candidates": {letter: _score(3) for letter in mapping},
        "preferred_candidate": "tie", "reviewer_notes": "",
    }]}, ensure_ascii=False), encoding="utf-8")
    summary_artifacts = write_blind_review_summary(review_path, Path(artifacts["answer_key"]), tmp_path / "summary", 1)
    assert json.loads(Path(summary_artifacts["summary_json"]).read_text(encoding="utf-8"))["status"] == "complete"
    assert Path(summary_artifacts["summary_markdown"]).exists()
