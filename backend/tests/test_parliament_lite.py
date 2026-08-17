from __future__ import annotations

import json
import re
from collections import defaultdict

import pytest

from app.agent_parliament_common import _AP_REQUEST_BUDGET_SECONDS
from app.agent_parliament_routing import _apply_budget, _select_strategy
from app.agent_parliament_runtime import AgentParliamentService
from app.llm_client import LLMCompletionResult, LLMUpstreamError
from app.schemas_agent_parliament import AgentParliamentRequest


def _response_for(role: str, *, passed: bool = True) -> str:
    if role == "verifier":
        return json.dumps({"passed": passed, "issues": [] if passed else ["missing assumption"]})
    return json.dumps(
        {
            "summary": f"{role} summary",
            "recommendation": f"{role} recommendation",
            "risks": ["bounded risk"],
            "next_steps": ["run a small validation"],
            "evidence": ["current input"],
            "final_answer": f"{role} final answer",
        }
    )


class FakeLiteClient:
    model = "fake-lite-model"
    timeout_seconds = 10.0

    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.invalid_roles: set[str] = set()
        self.failed_roles: set[str] = set()
        self.verifier_results: list[bool] = [True]
        self._role_attempts: defaultdict[str, int] = defaultdict(int)

    def complete_text(self, messages, **kwargs):  # type: ignore[no-untyped-def]
        prompt = messages[-1].content
        role = re.search(r"LITE_ROLE=([a-z_]+)", prompt)
        role_name = role.group(1) if role else "unknown"
        self.calls.append({"role": role_name, "prompt": prompt, **kwargs})
        self._role_attempts[role_name] += 1
        if role_name in self.failed_roles:
            raise LLMUpstreamError(f"{role_name} unavailable")
        if role_name in self.invalid_roles:
            return LLMCompletionResult(content="not json", usage={})
        if role_name == "verifier":
            index = min(self._role_attempts[role_name] - 1, len(self.verifier_results) - 1)
            return LLMCompletionResult(content=_response_for(role_name, passed=self.verifier_results[index]), usage={})
        return LLMCompletionResult(content=_response_for(role_name), usage={})


class BenchmarkAwareLiteClient(FakeLiteClient):
    def __init__(self) -> None:
        super().__init__()
        self.attempt_metadata: list[dict[str, str]] = []
        self.finalized_attempts: list[tuple[bool, str | None]] = []

    def begin_benchmark_attempt(self, metadata: dict[str, str]) -> None:
        self.attempt_metadata.append(metadata)

    def finalize_benchmark_attempt(
        self,
        _completion: LLMCompletionResult,
        *,
        success: bool,
        failure_stage: str | None,
    ) -> None:
        self.finalized_attempts.append((success, failure_stage))


def _service(client: FakeLiteClient) -> AgentParliamentService:
    return AgentParliamentService(client, role_preset=None)


def test_auto_routes_only_to_lite_modes() -> None:
    assert _select_strategy("给一个简单的产品建议", "", "idea", "auto", lite=True)[0] == "fast"
    assert _select_strategy("设计前端和后端的迁移方案", "", "idea", "auto", lite=True)[0] == "standard"
    assert _select_strategy("安全 权限 资金 扣款", "", "idea", "auto", lite=True)[0] == "risk"


def test_auto_never_selects_full_parliament() -> None:
    for text in ("", "架构 安全 权限 多模块 跨阶段", "x" * 1200):
        assert _select_strategy(text, "", "idea", "auto", lite=True)[0] in {"fast", "standard", "risk"}


def test_lite_budget_downgrades_without_entering_full_parliament() -> None:
    assert _apply_budget("risk", 4, None)[0] == "standard"
    assert _apply_budget("standard", 3, None)[0] == "fast"
    assert _apply_budget("fast", 1, None)[0] == "fast"


def test_request_accepts_lite_modes() -> None:
    for mode in ("fast", "standard", "risk", "auto"):
        assert AgentParliamentRequest(input_text="x", mode=mode).mode == mode


@pytest.mark.parametrize(
    ("mode", "expected_calls"),
    [("fast", 1), ("standard", 4), ("risk", 5)],
)
def test_lite_modes_use_bounded_call_counts(mode: str, expected_calls: int) -> None:
    client = FakeLiteClient()

    result = _service(client).run(
        input_kind="idea",
        input_text="评估一个本地产品决策工作台",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode=mode,
    )

    assert len(client.calls) == expected_calls
    assert result["status"] == "ok"
    assert result["final_answer"]
    assert result["next_steps"]
    assert result["verification"]["passed"] is True
    assert result["trace"]["selected_mode"] == mode


def test_lite_json_failure_returns_readable_needs_review_within_call_budget() -> None:
    client = FakeLiteClient()
    client.invalid_roles.add("judge")
    calls_before = len(client.calls)

    # Lite must preserve a readable result without consuming a second call for repair.
    result = _service(client).run(
        input_kind="idea",
        input_text="需要一个可执行的判断",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="fast",
    )

    assert len(client.calls) - calls_before == 1
    assert result["status"] == "needs_review"
    assert result["final_answer"]
    assert "raw_outputs" not in result["meta"]


def test_lite_solver_failure_returns_needs_review_instead_of_crashing() -> None:
    client = FakeLiteClient()
    client.failed_roles.add("solver_conservative")

    result = _service(client).run(
        input_kind="idea",
        input_text="比较两个实现方案",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="standard",
    )

    assert result["status"] == "needs_review"
    assert result["final_answer"]
    assert any("solver_conservative" in item for item in result["verification"]["issues"])


def test_lite_benchmark_audit_tracks_each_role_without_retaining_content() -> None:
    client = BenchmarkAwareLiteClient()

    _service(client).run(
        input_kind="idea",
        input_text="比较两个实现方案",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="standard",
    )

    assert [item["logical_call"] for item in client.attempt_metadata] == [
        "planner",
        "solver_conservative_r1",
        "solver_ambitious_r1",
        "judge",
    ]
    assert client.finalized_attempts == [(True, None)] * 4


def test_risk_verifier_failure_returns_needs_review_without_extra_calls() -> None:
    client = FakeLiteClient()
    client.verifier_results = [False]

    result = _service(client).run(
        input_kind="idea",
        input_text="审查一个高风险方案",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="risk",
    )

    assert len(client.calls) == 5
    assert [call["role"] for call in client.calls].count("verifier") == 1
    assert result["status"] == "needs_review"
    assert result["verification"]["passed"] is False


def test_auto_executes_the_lite_path_without_a_role_preset() -> None:
    client = FakeLiteClient()

    result = _service(client).run(
        input_kind="idea",
        input_text="给一个简短的产品建议",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="auto",
    )

    assert result["trace"]["selected_mode"] == "fast"
    assert len(client.calls) == 1


def test_lite_result_keeps_compatible_contract() -> None:
    result = _service(FakeLiteClient()).run(
        input_kind="idea",
        input_text="输出一个结论",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="fast",
    )

    assert {"status", "final_answer", "evidence_summary", "next_steps", "risks", "verification", "meta"} <= set(result)
    assert result["meta"]["mode"] == "fast"
    assert result["meta"]["roles_used"] == ["judge"]
    assert result["status"] in {"ok", "needs_review"}
    assert _AP_REQUEST_BUDGET_SECONDS > 0
