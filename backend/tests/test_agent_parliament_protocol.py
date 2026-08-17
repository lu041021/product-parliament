from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from app.agent_parliament_protocol import (
    DEFAULT_ROLE_PRESET,
    DEFAULT_ROLE_PRESET_NAME,
    DebateStateMachine,
    TranscriptWriter,
    quality_gate_errors,
    role_preset_limits,
    role_preset_models,
    transcript_round,
)
from app.agent_parliament_common import InvalidProviderSelectionError
from app.agent_parliament_runtime import AgentParliamentService
from app.llm_client import LLMClient, LLMCompletionResult
from app.prompts import build_ap_planner_prompt


def test_default_preset_has_six_roles_and_two_models() -> None:
    assert [item.role for item in DEFAULT_ROLE_PRESET] == [
        "planner",
        "solver_conservative",
        "solver_ambitious",
        "critic",
        "judge",
        "verifier",
    ]
    models = role_preset_models()
    assert models["solver_ambitious"] == "gpt-5.4-mini"
    assert set(models.values()) == {"deepseek-v4-flash", "gpt-5.4-mini"}
    assert role_preset_limits()["judge"] == 6144


def test_default_preset_infers_openai_for_gpt_roles_without_cross_routing() -> None:
    deepseek = LLMClient("deepseek-key", "https://api.deepseek.com/v1", "deepseek-v4-flash")
    openai = LLMClient("openai-key", "https://api.openai.com/v1", "")
    service = AgentParliamentService(
        deepseek,
        provider_clients={"openai": openai},
        role_preset=DEFAULT_ROLE_PRESET_NAME,
    )

    provider, selected = service._resolve_client("solver_ambitious", {}, {})

    assert provider == "openai"
    assert selected is openai
    with pytest.raises(InvalidProviderSelectionError, match="需要 provider 'openai'"):
        AgentParliamentService(
            deepseek,
            role_preset=DEFAULT_ROLE_PRESET_NAME,
        )._resolve_client("solver_ambitious", {}, {})


def test_debate_state_machine_rejects_unbounded_or_out_of_order_transition() -> None:
    machine = DebateStateMachine()
    machine.transition("planner")
    machine.transition("solver_conservative")
    machine.transition("solver_ambitious")
    machine.transition("critic")
    machine.transition("judge")
    machine.transition("verifier")
    machine.transition("done")
    with pytest.raises(ValueError, match="invalid debate transition"):
        machine.transition("planner")


def test_transcript_writer_creates_audit_ready_jsonl(tmp_path: Path) -> None:
    writer = TranscriptWriter(tmp_path / "runs", run_id="run-123")
    writer.append(
        round_number=2,
        role="critic",
        model="deepseek-v4-flash",
        prompt="critic prompt",
        response='{"passed":false}',
        usage={"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
        latency_ms=12,
        status="ok",
        logical_call="critic_r2",
    )

    assert writer.path == tmp_path / "runs" / "run-123" / "transcript.jsonl"
    row = json.loads(writer.path.read_text(encoding="utf-8"))
    assert row["run_id"] == "run-123"
    assert row["round"] == 2
    assert row["role"] == "critic"
    assert row["usage"]["total_tokens"] == 5
    assert row["status"] == "ok"


def test_transcript_round_defaults_when_call_has_no_round_suffix() -> None:
    assert transcript_round("planner") == 1
    assert transcript_round("judge_r2") == 2
    assert transcript_round("solver_ambitious_r2_retry") == 2


def test_planner_prompt_caps_input_at_four_thousand_characters() -> None:
    prompt = build_ap_planner_prompt("idea", "x" * 5000, "")
    assert "x" * 3997 in prompt
    assert "x" * 3998 not in prompt


def test_quality_gate_requires_one_disposition_and_evidence_refs_per_constraint() -> None:
    errors = quality_gate_errors(
        constraint_ids=["PC-001", "PC-002"],
        decisions=[
            {
                "status": "adopted",
                "constraint_ids": ["PC-001"],
                "claim_ids": ["SA-R1-C001"],
                "action": "ship a small slice",
            },
            {
                "status": "pending",
                "constraint_ids": ["PC-002"],
                "finding_ids": ["CF-R1-F001"],
                "reason": "needs evidence",
            },
        ],
    )
    assert errors == []


def test_quality_gate_rejects_missing_disposition_or_evidence() -> None:
    errors = quality_gate_errors(
        constraint_ids=["PC-001"],
        decisions=[{"status": "adopted", "constraint_ids": [], "action": "ship"}],
    )
    assert {item["code"] for item in errors} >= {
        "constraint_not_handled",
        "decision_missing_evidence_refs",
    }


def test_production_preset_writes_six_role_transcript_and_trace(tmp_path: Path) -> None:
    client = LLMClient("key", "https://example.test/v1", "legacy-model")
    planner = {
        "problem_statement": "p",
        "key_dimensions": [],
        "evaluation_criteria": [],
        "constraints": ["c1"],
        "suggested_approach": "a",
    }
    solver = {"summary": "s", "proposal": "p", "risks": [], "confidence": 0.8}
    critic = {
        "conservative_issues": [],
        "ambitious_issues": [],
        "shared_blind_spots": [],
        "preferred_elements": [],
    }
    judge = {
        "final_answer": "answer",
        "judge_reasoning": "reason",
        "rejected_alternatives": [],
        "next_steps": ["do"],
        "needs_more_information": [],
        "score": {},
        "conflicts": [],
        "next_action": "next",
        "constraint_dispositions": [{"constraint": "c1", "status": "adopted", "action": "do", "reason": ""}],
    }
    verifier = {"passed": True, "issues": [], "missing_constraints": [], "format_warnings": [], "citation_gaps": []}
    responses = iter([*(json.dumps(item) for item in [planner, solver, solver, critic, judge, verifier])])
    lock = threading.Lock()

    def complete_text(*_args, **_kwargs) -> LLMCompletionResult:
        with lock:
            return LLMCompletionResult(content=next(responses), usage={})

    client.complete_text = complete_text  # type: ignore[method-assign]
    service = AgentParliamentService(
        client,
        role_preset=DEFAULT_ROLE_PRESET_NAME,
        transcript_root=tmp_path / "runs",
    )

    result = service.run(
        input_kind="idea",
        input_text="run transcript",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="parliament",
    )

    trace = result["trace"]
    transcript_path = Path(trace["transcript_path"])
    assert trace["role_preset"] == DEFAULT_ROLE_PRESET_NAME
    assert trace["role_preset_models"]["solver_ambitious"] == "gpt-5.4-mini"
    assert trace["role_max_tokens"]["solver_conservative"] == 1800
    assert transcript_path.exists()
    rows = [json.loads(line) for line in transcript_path.read_text(encoding="utf-8").splitlines()]
    assert len(rows) == 6
    assert {row["role"] for row in rows} == {
        "planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier",
    }
