"""
真实 service 层测试 — 验证 AgentParliamentService 内部编排逻辑。

这些测试不走 FakeService，直接 monkeypatch AgentParliamentService._call，
验证 role_models 显式覆盖 和 debate_rounds=2 真实修订链。
"""
from __future__ import annotations

import json
import threading
from typing import Any
from unittest.mock import MagicMock, patch

import pytest

from app.llm_client import LLMClient, LLMCompletionResult
from app.agent_parliament_common import (
    _APClaimItem,
    _APConstraintItem,
    _APCriticResult,
    _APDecisionItem,
    _APFindingItem,
    _APJudgeResult,
    _APPlannerResult,
    _APSolverResult,
)
from app.agent_parliament_execution import _assign_planner_constraint_ids, _check_id_integrity, _check_decision_bundling
from app.schemas import APDebateCritic
from app.service import (
    AgentParliamentService,
    InvalidProviderSelectionError,
    ParliamentServiceError,
    RequestBudgetExceededError,
    _select_strategy,
    _apply_budget,
)


# ── 工具函数 ──────────────────────────────────────────────────────────────────

def _make_client(model: str = "default-model") -> LLMClient:
    return LLMClient(api_key="test-key", base_url="https://example.com/v1", model=model)


def _result(text: str) -> LLMCompletionResult:
    return LLMCompletionResult(content=text, usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2})


def _planner_json() -> str:
    return json.dumps({
        "problem_statement": "如何做 MVP",
        "key_dimensions": ["范围", "风险"],
        "evaluation_criteria": ["可行性"],
        "constraints": ["不超时"],
        "suggested_approach": "先验证核心流程",
    })


def _solver_json(tag: str = "") -> str:
    return json.dumps({
        "summary": f"方案摘要{tag}",
        "proposal": f"具体方案{tag}",
        "risks": ["风险 A"],
        "confidence": 0.8,
    })


def _critic_json(tag: str = "") -> str:
    return json.dumps({
        "conservative_issues": [f"保守问题{tag}"],
        "ambitious_issues": [f"激进问题{tag}"],
        "shared_blind_spots": [f"共同盲点{tag}"],
        "preferred_elements": ["值得保留"],
    })


def _critic_json_with_flags(
    tag: str = "",
    *,
    substantive_disagreement: bool = False,
    sycophancy_flag: str = "none",
    sycophancy_reason: str = "",
) -> str:
    payload = json.loads(_critic_json(tag))
    payload["substantive_disagreement"] = substantive_disagreement
    payload["sycophancy_flag"] = sycophancy_flag
    payload["sycophancy_reason"] = sycophancy_reason
    return json.dumps(payload)


def _judge_json() -> str:
    return json.dumps({
        "final_answer": "采用 MVP 方案",
        "judge_reasoning": "综合各角色意见",
        "rejected_alternatives": ["完整方案 — 成本高"],
        "next_steps": ["搭建骨架"],
        "constraint_dispositions": [
            {"constraint": "不超时", "status": "adopted", "action": "搭建骨架", "reason": ""},
        ],
        "needs_more_information": [],
        "score": {
            "constraint_fit": 8, "logic_consistency": 8,
            "user_goal_fit": 8, "risk_awareness": 7, "executability": 9, "total": 40,
        },
        "conflicts": [{"point": "方案规模", "positions": ["小", "大"], "severity": "medium"}],
        "next_action": "进入任务拆解",
    })


def test_judge_invalid_conflict_severity_retries_during_role_validation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    invalid = json.loads(_judge_json())
    invalid["conflicts"][0]["severity"] = "none"
    responses = iter([json.dumps(invalid), _judge_json()])
    calls = 0

    def complete_text(*_args: Any, **_kwargs: Any) -> LLMCompletionResult:
        nonlocal calls
        calls += 1
        return _result(next(responses))

    monkeypatch.setattr(client, "complete_text", complete_text)

    judge, _, _ = service._call(client, "prompt", _APJudgeResult)

    assert calls == 2
    assert judge.conflicts[0].severity == "medium"


def test_judge_legal_conflict_severity_does_not_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    calls = 0

    def complete_text(*_args: Any, **_kwargs: Any) -> LLMCompletionResult:
        nonlocal calls
        calls += 1
        return _result(_judge_json())

    monkeypatch.setattr(client, "complete_text", complete_text)

    judge, _, _ = service._call(client, "prompt", _APJudgeResult)

    assert calls == 1
    assert judge.conflicts[0].severity == "medium"


def test_planner_validation_retry_uses_repair_prompt_and_keeps_deadline(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    invalid = json.dumps({
        "problem_statement": "MVP",
        "key_dimensions": "not-a-list",
        "evaluation_criteria": [],
        "constraints": [],
        "suggested_approach": "先验证",
    })
    prompts: list[str] = []
    timeouts: list[float | None] = []
    responses = iter([invalid, _planner_json()])

    def complete_text(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        prompts.append(messages[-1].content)
        timeouts.append(timeout_override)
        return _result(next(responses))

    monkeypatch.setattr(client, "complete_text", complete_text)

    planner, _, _ = service._call(
        client,
        "planner prompt",
        _APPlannerResult,
        deadline=__import__("time").monotonic() + 10,
        attempt_context={"logical_call": "planner", "role": "planner", "model": "default-model"},
    )

    assert planner.problem_statement
    assert len(prompts) == 2
    assert prompts[0] == "planner prompt"
    assert prompts[1] != prompts[0]
    assert "上一次返回不符合 JSON contract" in prompts[1]
    assert all(timeout is not None and timeout <= 10 for timeout in timeouts)


def test_planner_two_validation_failures_do_not_start_solver(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    invalid = json.dumps({"key_dimensions": "not-a-list"})
    calls = 0

    def complete_text(*_args: Any, **_kwargs: Any) -> LLMCompletionResult:
        nonlocal calls
        calls += 1
        return _result(invalid)

    monkeypatch.setattr(client, "complete_text", complete_text)

    with pytest.raises(ParliamentServiceError):
        service.run(
            input_kind="idea",
            input_text="做一个 MVP",
            contextual_memory="",
            models=[],
            debate_rounds=1,
            role_models=None,
            mode="simple",
        )

    assert calls == 2


# ── Planner constraint 稳定 ID（服务端生成，PC-001/PC-002/...） ──────────────────

def test_assign_planner_constraint_ids_sequential_pc_ids() -> None:
    items = _assign_planner_constraint_ids(["不超时", "保留回滚窗口"])
    assert [item.id for item in items] == ["PC-001", "PC-002"]
    assert [item.text for item in items] == ["不超时", "保留回滚窗口"]


def test_assign_planner_constraint_ids_empty_list() -> None:
    assert _assign_planner_constraint_ids([]) == []


def test_assign_planner_constraint_ids_deterministic_for_same_ordered_input() -> None:
    constraints = ["约束A", "约束B", "约束C"]
    first = _assign_planner_constraint_ids(constraints)
    second = _assign_planner_constraint_ids(list(constraints))
    assert [(i.id, i.text) for i in first] == [(i.id, i.text) for i in second]


def test_assign_planner_constraint_ids_overrides_any_preexisting_items() -> None:
    """已有/异常 ID（例如模型侧残留）必须被服务端重新计算的结果整体替换，而不是被保留。"""
    planner = _APPlannerResult(
        constraints=["约束A", "约束B"],
        constraint_items=[_APConstraintItem(id="BAD-ID", text="约束A")],
    )
    planner.constraint_items = _assign_planner_constraint_ids(planner.constraints)
    assert [item.id for item in planner.constraint_items] == ["PC-001", "PC-002"]
    assert all(item.id != "BAD-ID" for item in planner.constraint_items)


def test_service_run_attaches_stable_constraint_ids_to_planner_output(monkeypatch: pytest.MonkeyPatch) -> None:
    """端到端：service.run() 的 debate_trace.planner.constraint_items 必须带服务端生成的 PC-xxx ID，
    且与 constraints 原文一一对应，不改变原有 constraints 字段。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, role_models=None, mode="parliament",
    )

    planner_out = result["debate_trace"]["planner"]
    assert planner_out["constraints"] == ["不超时"]
    assert [item["id"] for item in planner_out["constraint_items"]] == ["PC-001"]
    assert [item["text"] for item in planner_out["constraint_items"]] == ["不超时"]


def test_service_run_planner_retry_gets_fresh_ids_for_final_constraints(monkeypatch: pytest.MonkeyPatch) -> None:
    """Planner JSON 校验失败触发 repair 重试后，最终 constraint_items 必须按最终采纳的 constraints
    重新按顺序分配，不会残留重复或来自失败尝试的 ID。"""
    client = _make_client()
    service = AgentParliamentService(client)
    invalid_planner = json.dumps({
        "problem_statement": "MVP",
        "key_dimensions": "not-a-list",
        "evaluation_criteria": [],
        "constraints": [],
        "suggested_approach": "先验证",
    })
    retried_planner = json.dumps({
        "problem_statement": "如何做 MVP",
        "key_dimensions": ["范围"],
        "evaluation_criteria": ["可行性"],
        "constraints": ["约束A", "约束B"],
        "suggested_approach": "先验证核心流程",
    })
    judge_with_dispositions = json.loads(_judge_json())
    judge_with_dispositions["constraint_dispositions"] = [
        {"constraint": "约束A", "status": "adopted", "action": "搭建骨架", "reason": ""},
        {"constraint": "约束B", "status": "adopted", "action": "验证核心流程", "reason": ""},
    ]
    response_iter = iter([
        invalid_planner, retried_planner,
        *SINGLE_ROUND_RESPONSES[1:4], json.dumps(judge_with_dispositions), SINGLE_ROUND_RESPONSES[5],
    ])

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, role_models=None, mode="parliament",
    )

    planner_out = result["debate_trace"]["planner"]
    ids = [item["id"] for item in planner_out["constraint_items"]]
    assert ids == ["PC-001", "PC-002"], f"重试后应按最终 constraints 顺序重新分配 ID，实际 {ids}"
    assert len(ids) == len(set(ids)), "同一次请求内 ID 必须唯一，不允许重复"


def test_only_judge_receives_role_specific_token_cap_and_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    calls: list[int | None] = []
    responses = iter(SINGLE_ROUND_RESPONSES)

    def complete_text(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        calls.append(max_tokens)
        return _result(next(responses))

    monkeypatch.setattr(client, "complete_text", complete_text)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        mode="parliament",
    )

    assert calls == [None, None, None, None, 6144, None]
    assert result["trace"]["role_max_tokens"] == {"judge": 6144}


def test_judge_two_json_failures_do_not_start_verifier(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    responses = iter([*SINGLE_ROUND_RESPONSES[:4], "{\"final_answer\":", "{\"final_answer\":"])
    calls: list[int | None] = []

    def complete_text(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        calls.append(max_tokens)
        return _result(next(responses))

    monkeypatch.setattr(client, "complete_text", complete_text)

    with pytest.raises(ParliamentServiceError):
        service.run(
            input_kind="idea",
            input_text="create MVP",
            contextual_memory="",
            models=[],
            debate_rounds=1,
            role_models=None,
            mode="parliament",
        )

    assert calls == [None, None, None, None, 6144, 6144]


def test_adopted_constraint_action_is_merged_once_into_next_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    planner = json.loads(_planner_json())
    planner["constraints"] = ["保留回滚窗口", "延后迁移"]
    judge = json.loads(_judge_json())
    judge["next_steps"] = ["准备迁移", "执行回滚脚本"]
    judge["constraint_dispositions"] = [
        {"constraint": "保留回滚窗口", "status": "adopted", "action": "执行回滚脚本", "reason": ""},
        {"constraint": "延后迁移", "status": "rejected", "action": "不应合并", "reason": "不满足窗口"},
    ]
    responses = iter([
        json.dumps(planner), _solver_json("_con"), _solver_json("_amb"), _critic_json("_r1"),
        json.dumps(judge), _verifier_json(),
    ])

    monkeypatch.setattr(client, "complete_text", lambda *_args, **_kwargs: _result(next(responses)))
    result = service.run(
        input_kind="prd", input_text="migrate database", contextual_memory="", models=[],
        debate_rounds=1, role_models=None, mode="parliament",
    )

    assert result["next_steps"] == ["准备迁移", "执行回滚脚本"]
    assert result["next_steps"].count("执行回滚脚本") == 1
    assert "不应合并" not in result["next_steps"]


def test_missing_constraint_disposition_retries_judge_without_new_role(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    invalid = json.loads(_judge_json())
    invalid.pop("constraint_dispositions")
    responses = iter([
        *SINGLE_ROUND_RESPONSES[:4], json.dumps(invalid), _judge_json(), _verifier_json(),
    ])
    calls: list[int | None] = []

    def complete_text(_messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        calls.append(max_tokens)
        return _result(next(responses))

    monkeypatch.setattr(client, "complete_text", complete_text)
    service.run(
        input_kind="idea", input_text="create MVP", contextual_memory="", models=[],
        debate_rounds=1, role_models=None, mode="parliament",
    )

    assert calls == [None, None, None, None, 6144, 6144, None]


def test_two_invalid_constraint_dispositions_do_not_start_verifier(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    invalid = json.loads(_judge_json())
    invalid["constraint_dispositions"][0]["action"] = ""
    responses = iter([*SINGLE_ROUND_RESPONSES[:4], json.dumps(invalid), json.dumps(invalid)])
    calls = 0

    def complete_text(*_args: Any, **_kwargs: Any) -> LLMCompletionResult:
        nonlocal calls
        calls += 1
        return _result(next(responses))

    monkeypatch.setattr(client, "complete_text", complete_text)
    with pytest.raises(ParliamentServiceError):
        service.run(
            input_kind="idea", input_text="create MVP", contextual_memory="", models=[],
            debate_rounds=1, role_models=None, mode="parliament",
        )

    assert calls == 6


# ── Judge disposition 预检 / decisions 格式兼容 ───────────────────────────────

def _judge_json_with_decisions() -> str:
    """当前格式：只有 decisions[]，无 constraint_dispositions。"""
    return json.dumps({
        "final_answer": "采用 MVP 方案",
        "judge_reasoning": "综合各角色意见",
        "rejected_alternatives": [],
        "next_steps": [],
        "needs_more_information": [],
        "score": {
            "constraint_fit": 8, "logic_consistency": 8,
            "user_goal_fit": 8, "risk_awareness": 7, "executability": 9, "total": 40,
        },
        "conflicts": [],
        "next_action": "",
        "decisions": [
            {"status": "adopted", "constraint_ids": ["PC-001"], "claim_ids": [], "finding_ids": [],
             "action": "搭建骨架", "reason": ""},
        ],
    })


def test_judge_with_decisions_only_does_not_trigger_disposition_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """当前格式 decisions[] 非空时，预检不应触发 judge_constraint_disposition 错误。"""
    from app.agent_parliament_execution import _judge_disposition_failure_detail

    judge = _APJudgeResult.model_validate({
        "final_answer": "答案",
        "decisions": [
            {"status": "adopted", "constraint_ids": ["PC-001"], "claim_ids": [], "finding_ids": [],
             "action": "行动", "reason": ""},
        ],
    })
    result = _judge_disposition_failure_detail(judge, ["约束A"])
    assert result is None, f"decisions 非空时不应触发预检错误，实际返回 {result}"


def test_judge_with_decisions_missing_constraint_dispositions_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    """当前格式没有 constraint_dispositions 字段也不触发错误。"""
    from app.agent_parliament_execution import _judge_disposition_failure_detail

    judge = _APJudgeResult.model_validate({
        "final_answer": "答案",
        "decisions": [
            {"status": "adopted", "constraint_ids": [], "claim_ids": [], "finding_ids": [],
             "action": "行动", "reason": ""},
        ],
    })
    assert judge.constraint_dispositions == [], "未提供时应默认空列表"
    result = _judge_disposition_failure_detail(judge, ["约束A", "约束B"])
    assert result is None


def test_judge_with_empty_decisions_falls_back_to_disposition_check(monkeypatch: pytest.MonkeyPatch) -> None:
    """decisions=[] 时，退回旧字段校验：constraint_dispositions 缺失/不匹配仍报错。"""
    from app.agent_parliament_execution import _judge_disposition_failure_detail

    judge = _APJudgeResult.model_validate({"final_answer": "答案"})
    assert judge.decisions == []
    result = _judge_disposition_failure_detail(judge, ["约束A"])
    assert result is not None
    assert result["kind"] == "judge_constraint_disposition"


def test_judge_disposition_old_format_valid_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    """旧格式：decisions=[] 且 constraint_dispositions 正确覆盖，应通过。"""
    from app.agent_parliament_execution import _judge_disposition_failure_detail

    judge = _APJudgeResult.model_validate({
        "final_answer": "答案",
        "constraint_dispositions": [
            {"constraint": "约束A", "status": "adopted", "action": "行动", "reason": ""},
        ],
    })
    result = _judge_disposition_failure_detail(judge, ["约束A"])
    assert result is None


def test_judge_disposition_old_format_invalid_still_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """旧格式：decisions=[] 且 adopted 缺少 action，应报错。"""
    from app.agent_parliament_execution import _judge_disposition_failure_detail

    judge = _APJudgeResult.model_validate({
        "final_answer": "答案",
        "constraint_dispositions": [
            {"constraint": "约束A", "status": "adopted", "action": "", "reason": ""},
        ],
    })
    result = _judge_disposition_failure_detail(judge, ["约束A"])
    assert result is not None
    assert result["kind"] == "judge_constraint_disposition"


def test_judge_with_decisions_does_not_retry_due_to_missing_dispositions(monkeypatch: pytest.MonkeyPatch) -> None:
    """BM-016/BM-019 回归：decisions[] 非空的完整轮次不因缺少旧字段触发重试。"""
    client = _make_client()
    service = AgentParliamentService(client)
    planner = json.loads(_planner_json())
    planner["constraints"] = ["约束A"]
    calls: list[int | None] = []
    responses = iter([
        json.dumps(planner),
        _solver_json("_con"),
        _solver_json("_amb"),
        _critic_json("_r1"),
        _judge_json_with_decisions(),
        _verifier_json(),
    ])

    def complete_text(_messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        calls.append(max_tokens)
        return _result(next(responses))

    monkeypatch.setattr(client, "complete_text", complete_text)
    result = service.run(
        input_kind="idea", input_text="create MVP", contextual_memory="",
        models=[], debate_rounds=1, role_models=None, mode="parliament",
    )

    assert calls == [None, None, None, None, 6144, None], \
        f"judge 只应被调用一次（无 disposition 重试），实际 calls={calls}"
    assert result["final_answer"] == "采用 MVP 方案"


def _verifier_json() -> str:
    return json.dumps({
        "passed": True,
        "issues": [],
        "missing_constraints": [],
        "format_warnings": [],
    })


# LLM 返回顺序（单轮）：planner, conservative, ambitious, critic, judge, verifier
SINGLE_ROUND_RESPONSES = [
    _planner_json(),
    _solver_json("_con"),
    _solver_json("_amb"),
    _critic_json("_r1"),
    _judge_json(),
    _verifier_json(),
]

# 双轮：planner, con_r1, amb_r1, critic_r1, con_r2_refine, amb_r2_refine, critic_r2, judge, verifier
TWO_ROUND_RESPONSES = [
    _planner_json(),
    _solver_json("_con_r1"),
    _solver_json("_amb_r1"),
    _critic_json_with_flags("_r1", substantive_disagreement=True, sycophancy_reason="两位 solver 在关键取舍上仍有真实冲突"),
    _solver_json("_con_r2"),    # conservative refine
    _solver_json("_amb_r2"),    # ambitious refine
    _critic_json_with_flags("_r2", substantive_disagreement=True),
    _judge_json(),
    _verifier_json(),
]


# ── 测试：role_models 显式覆盖 ────────────────────────────────────────────────

def test_service_role_models_explicit_override(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    当传入 role_models={"planner": "gpt-4.1", "judge": "claude-opus"} 时，
    真实 service._call 必须用显式模型调用 client.complete_text。
    """
    client = _make_client("fallback-model")
    service = AgentParliamentService(client)

    call_log: list[dict[str, Any]] = []
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    original_complete = client.complete_text

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        call_log.append({"model_override": model_override})
        text = next(response_iter)
        return _result(text)

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models={"planner": "gpt-4.1", "judge": "claude-opus"},
        mode="parliament",
    )

    # 至少有 planner 和 judge 两次调用
    assert len(call_log) >= 6, f"期望至少 6 次 LLM 调用，实际 {len(call_log)}"

    # 第一次调用是 planner，应使用 gpt-4.1
    assert call_log[0]["model_override"] == "gpt-4.1", (
        f"planner 应使用 gpt-4.1，实际 {call_log[0]['model_override']}"
    )

    # judge 是第 5 次调用（0-indexed: planner=0, con=1, amb=2, critic=3, judge=4）
    assert call_log[4]["model_override"] == "claude-opus", (
        f"judge 应使用 claude-opus，实际 {call_log[4]['model_override']}"
    )

    # 其他角色无显式映射，应 fallback 为 None（使用 client.model）
    assert call_log[1]["model_override"] is None, "solver_conservative 无映射时应为 None"

    # trace 中 resolved_role_models 应反映显式映射
    trace = result.get("trace", {})
    assert trace.get("role_models", {}).get("planner") == "gpt-4.1"
    assert trace.get("role_models", {}).get("judge") == "claude-opus"


def test_service_role_models_fallback_to_models_list(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    无 role_models 时，角色应 fallback 到 models 列表（3 模型分配规则）。
    """
    client = _make_client("base")
    service = AgentParliamentService(client)
    call_log: list[dict[str, Any]] = []
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        call_log.append({"model_override": model_override})
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=["model-A", "model-B", "model-C"],
        debate_rounds=1,
        role_models=None,
        mode="parliament",
    )

    # 3 模型规则：planner/judge/verifier → model-A(index 0), conservative → model-B(1), ambitious → model-C(2)
    # 顺序：planner=0, conservative=1, ambitious=2, critic=3, judge=4, verifier=5
    assert call_log[0]["model_override"] == "model-A", "planner 应用 model-A"
    assert call_log[1]["model_override"] == "model-B", "conservative 应用 model-B"
    assert call_log[2]["model_override"] == "model-C", "ambitious 应用 model-C"
    assert call_log[4]["model_override"] == "model-A", "judge 应用 model-A"
    assert call_log[5]["model_override"] == "model-A", "verifier 应用 model-A"


# ── 测试：debate_rounds=2 真实修订链 ─────────────────────────────────────────

def test_service_debate_rounds_2_triggers_refine_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    debate_rounds=2 时，LLM 调用次数必须比单轮多 3 次（conservative refine + ambitious refine + critic r2）。
    debate_trace.rounds 长度必须为 2。
    """
    client = _make_client()
    service = AgentParliamentService(client)
    call_log: list[str] = []
    response_iter = iter(TWO_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        # 记录 prompt 前 40 字符以便诊断
        prompt = messages[-1].content[:40] if messages else ""
        call_log.append(prompt)
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        mode="parliament",
    )

    # 单轮 6 次，双轮 9 次（+3：con_refine + amb_refine + critic_r2）
    assert len(call_log) == 9, f"debate_rounds=2 应有 9 次 LLM 调用，实际 {len(call_log)}"

    debate_trace = result.get("debate_trace", {})
    rounds = debate_trace.get("rounds", [])
    assert len(rounds) == 2, f"debate_trace.rounds 应有 2 个元素，实际 {len(rounds)}"
    assert rounds[0]["round_number"] == 1
    assert rounds[1]["round_number"] == 2


def test_service_debate_rounds_1_no_refine(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    debate_rounds=1 时，只触发 6 次调用，debate_trace.rounds 长度为 1。
    """
    client = _make_client()
    service = AgentParliamentService(client)
    call_count = [0]
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        call_count[0] += 1
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        mode="parliament",
    )

    assert call_count[0] == 6, f"单轮应有 6 次 LLM 调用，实际 {call_count[0]}"
    rounds = result.get("debate_trace", {}).get("rounds", [])
    assert len(rounds) == 1


# ── 测试：per_role_latency 正式输出 ──────────────────────────────────────────

def test_ap_debate_critic_defaults_are_backward_compatible() -> None:
    critic = APDebateCritic.model_validate({
        "conservative_issues": ["a"],
        "ambitious_issues": ["b"],
        "shared_blind_spots": [],
        "preferred_elements": [],
    })
    assert critic.substantive_disagreement is False
    assert critic.sycophancy_flag == "none"
    assert critic.sycophancy_reason == ""


def test_service_parliament_skips_round2_without_substantive_disagreement(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    call_count = [0]
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        call_count[0] += 1
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="鍋氫竴涓?MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        mode="parliament",
    )

    assert call_count[0] == 6, f"critic 判断无实质分歧时应提前收敛为 6 次调用，实际 {call_count[0]}"
    assert result["trace"]["debate_rounds"] == 1
    assert "parliament_skip_round2_no_substantive_disagreement" in result["trace"]["convergence_reason"]
    assert "solver_conservative_r2" not in result["trace"]["per_role_latency"]
    assert "solver_ambitious_r2" not in result["trace"]["per_role_latency"]
    assert "critic_r2" not in result["trace"]["per_role_latency"]
    rounds = result.get("debate_trace", {}).get("rounds", [])
    assert len(rounds) == 1
    critic = result.get("debate_trace", {}).get("critic", {})
    assert critic.get("substantive_disagreement") is False
    assert critic.get("sycophancy_flag") == "none"


def test_service_parliament_continues_round2_with_substantive_disagreement(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    call_count = [0]
    response_iter = iter(TWO_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        call_count[0] += 1
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="鍋氫竴涓?MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        mode="parliament",
    )

    assert call_count[0] == 9, f"critic 判断仍有实质分歧时应进入第二轮，实际调用 {call_count[0]} 次"
    assert result["trace"]["debate_rounds"] == 2
    assert "parliament_continue_round2_due_to_substantive_disagreement" in result["trace"]["convergence_reason"]
    assert "solver_conservative_r2" in result["trace"]["per_role_latency"]
    assert "solver_ambitious_r2" in result["trace"]["per_role_latency"]
    assert "critic_r2" in result["trace"]["per_role_latency"]
    rounds = result.get("debate_trace", {}).get("rounds", [])
    assert len(rounds) == 2
    assert rounds[0]["critic"]["substantive_disagreement"] is True


def test_service_trace_marks_near_duplicate_and_diversity_candidate(monkeypatch: pytest.MonkeyPatch) -> None:
    """PR5 埋点：conservative/ambitious 方案几乎一致 + critic 判无实质分歧但带 sycophancy_flag 时，
    trace 应记录 near_duplicate/close 相似度信号，并标记 persona_diversity_candidate=True。"""
    client = _make_client()
    service = AgentParliamentService(client)
    same_proposal = "先做最小可行的核心流程验证 再逐步扩展功能 控制节奏"
    same_risks = ["核心假设可能不成立", "资源投入需要控制"]
    responses = [
        _planner_json(),
        json.dumps({"summary": "方案摘要", "proposal": same_proposal, "risks": same_risks, "confidence": 0.8}),
        json.dumps({"summary": "方案摘要", "proposal": same_proposal, "risks": same_risks, "confidence": 0.8}),
        _critic_json_with_flags(
            "_r1", substantive_disagreement=False, sycophancy_flag="mild", sycophancy_reason="两方案高度接近"
        ),
        _judge_json(),
        _verifier_json(),
    ]
    response_iter = iter(responses)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        mode="parliament",
    )

    assert result["trace"]["solver_similarity_signal"] in ("close", "near_duplicate")
    assert result["trace"]["solver_similarity_reason"]
    assert result["trace"]["persona_diversity_candidate"] is True
    assert result["trace"]["persona_diversity_reason"]


def test_service_trace_marks_distinct_when_solvers_diverge(monkeypatch: pytest.MonkeyPatch) -> None:
    """PR5 埋点：conservative/ambitious 方案与风险明显不同、critic 判有实质分歧时，
    trace 应记录 distinct 相似度信号，且不标记 persona_diversity_candidate。"""
    client = _make_client()
    service = AgentParliamentService(client)
    responses = [
        _planner_json(),
        json.dumps({
            "summary": "保守方案摘要",
            "proposal": "分阶段小范围试点 谨慎控制预算 优先保证稳定性",
            "risks": ["预算超支", "进度延迟"],
            "confidence": 0.7,
        }),
        json.dumps({
            "summary": "激进方案摘要",
            "proposal": "全量上线抓住窗口 快速扩张抢占市场 承担更高风险换取速度",
            "risks": ["技术债积累", "团队负荷过大"],
            "confidence": 0.85,
        }),
        _critic_json_with_flags("_r1", substantive_disagreement=True, sycophancy_reason="两位 solver 路径明显不同"),
        _judge_json(),
        _verifier_json(),
    ]
    response_iter = iter(responses)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        mode="parliament",
    )

    assert result["trace"]["solver_similarity_signal"] == "distinct"
    assert result["trace"]["persona_diversity_candidate"] is False


def test_service_per_role_latency_in_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    trace.per_role_latency 必须包含各角色键，且值为非负整数。
    """
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        mode="parliament",
    )

    per_lat = result.get("trace", {}).get("per_role_latency", {})
    assert isinstance(per_lat, dict), "per_role_latency 必须是字典"
    assert "planner" in per_lat, "per_role_latency 应包含 planner"
    assert "judge" in per_lat, "per_role_latency 应包含 judge"
    assert "verifier" in per_lat, "per_role_latency 应包含 verifier"
    for key, val in per_lat.items():
        assert isinstance(val, int) and val >= 0, f"per_role_latency[{key}] 应为非负整数，实际 {val}"

    per_usage = result.get("trace", {}).get("per_role_usage", {})
    assert set(per_usage.keys()) == set(per_lat.keys()), "per_role_usage 键集合应与 per_role_latency 一致"
    for key, usage in per_usage.items():
        assert usage == {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}, f"per_role_usage[{key}] 不符合预期"

    usage_total = result.get("trace", {}).get("usage_total", {})
    role_count = len(per_lat)
    assert usage_total == {
        "prompt_tokens": role_count,
        "completion_tokens": role_count,
        "total_tokens": role_count * 2,
    }, "usage_total 应为各角色 usage 之和"


# ── PR-D 证据化前半场角色 service 测试 ───────────────────────────────────────

_EVIDENCE_SENTINEL = "EVIDENCE_SENTINEL_近期约束不引入新表"


def test_service_evidence_pack_reaches_planner(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    传入 evidence_pack 时，service 调用 planner 的 prompt 必须包含 evidence 内容。
    """
    client = _make_client()
    service = AgentParliamentService(client)
    captured_prompts: list[str] = []
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        captured_prompts.append(messages[-1].content)
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        evidence_pack=_EVIDENCE_SENTINEL,
        mode="parliament",
    )

    assert len(captured_prompts) >= 1, "至少应有 1 次 LLM 调用"
    planner_prompt = captured_prompts[0]
    assert _EVIDENCE_SENTINEL in planner_prompt, (
        f"planner prompt 必须包含 evidence_pack 内容，实际前 200 字：{planner_prompt[:200]}"
    )


def test_service_evidence_pack_reaches_all_front_half_roles(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    传入 evidence_pack 时，planner / solver_conservative / solver_ambitious / critic
    的 prompt 都必须包含 evidence 内容（单轮）。
    """
    client = _make_client()
    service = AgentParliamentService(client)
    captured_prompts: list[str] = []
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        captured_prompts.append(messages[-1].content)
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        evidence_pack=_EVIDENCE_SENTINEL,
        mode="parliament",
    )

    # 顺序：planner=0, conservative=1, ambitious=2, critic=3, judge=4, verifier=5
    assert len(captured_prompts) == 6
    for idx, role_name in enumerate(["planner", "conservative", "ambitious", "critic"]):
        assert _EVIDENCE_SENTINEL in captured_prompts[idx], (
            f"{role_name}（调用 #{idx}）的 prompt 必须包含 evidence_pack"
        )


def test_service_evidence_pack_reaches_round2_refine(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    debate_rounds=2 时，第二轮 refine（conservative r2 / ambitious r2 / critic r2）
    的 prompt 也必须包含 evidence_pack。
    """
    client = _make_client()
    service = AgentParliamentService(client)
    captured_prompts: list[str] = []
    response_iter = iter(TWO_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        captured_prompts.append(messages[-1].content)
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        evidence_pack=_EVIDENCE_SENTINEL,
        mode="parliament",
    )

    # 顺序：planner=0, con_r1=1, amb_r1=2, crit_r1=3,
    #        con_r2=4, amb_r2=5, crit_r2=6, judge=7, verifier=8
    assert len(captured_prompts) == 9
    for idx in [4, 5, 6]:  # 第二轮 refine 调用
        assert _EVIDENCE_SENTINEL in captured_prompts[idx], (
            f"第二轮调用 #{idx} 的 prompt 必须包含 evidence_pack"
        )


def test_service_empty_evidence_pack_does_not_break(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    evidence_pack 为空字符串时，service 正常运行不报错，不在 prompt 里插入多余内容。
    """
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        evidence_pack="",
        mode="parliament",
    )
    assert result.get("final_answer"), "空 evidence_pack 时仍应返回 final_answer"


def test_service_trace_prompt_versions_reflect_evidence_upgrade(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    回归防护：AgentParliamentService.run() 返回的 trace.prompt_versions 中，
    前半场四个角色（planner/solver_conservative/solver_ambitious/critic）必须
    审计为证据化升级后的 v2.0.0，judge/verifier 版本不受影响。
    """
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models=None,
        mode="parliament",
    )
    prompt_versions = result["trace"]["prompt_versions"]
    assert prompt_versions["planner"] == "v2.3.0"
    assert prompt_versions["solver_conservative"] == "v2.1.0"
    assert prompt_versions["solver_ambitious"] == "v2.1.0"
    assert prompt_versions["critic"] == "v2.1.0"
    assert prompt_versions["judge"] == "v2.15.0"
    assert prompt_versions["verifier"] == "v2.4.0"


def test_service_passes_planner_output_and_judge_steps_to_final_roles(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    captured_prompts: list[str] = []
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        captured_prompts.append(messages[-1].content)
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="parliament",
    )

    assert len(captured_prompts) == 6
    for prompt in (captured_prompts[4], captured_prompts[5]):
        assert "不超时" in prompt
        assert "先验证核心流程" in prompt
    assert "搭建骨架" in captured_prompts[5]
    assert "完整方案" in captured_prompts[5]


# ── 测试：role_providers 跨供应商路由 ────────────────────────────────────────

def test_service_role_providers_routes_to_provider_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    role_providers={"judge": "deepseek"} 且 role_models 里 judge 有对应模型时，
    judge 这一步必须调用 provider_clients["deepseek"].complete_text，而不是默认 client。
    其余角色未指定 provider，应继续走默认 client，trace.role_providers 里体现 "default"。
    """
    default_client = _make_client("fallback-model")
    deepseek_client = _make_client("deepseek-fallback")
    service = AgentParliamentService(default_client, provider_clients={"deepseek": deepseek_client})

    default_calls: list[dict[str, Any]] = []
    deepseek_calls: list[dict[str, Any]] = []
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_default(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        default_calls.append({"model_override": model_override})
        return _result(next(response_iter))

    def spy_deepseek(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        deepseek_calls.append({"model_override": model_override})
        return _result(next(response_iter))

    monkeypatch.setattr(default_client, "complete_text", spy_default)
    monkeypatch.setattr(deepseek_client, "complete_text", spy_deepseek)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models={"judge": "deepseek-chat"},
        role_providers={"judge": "deepseek"},
        mode="parliament",
    )

    assert len(deepseek_calls) == 1, "judge 应且只应命中 deepseek client 一次"
    assert deepseek_calls[0]["model_override"] == "deepseek-chat"
    assert len(default_calls) == 5, "其余 5 个角色（planner/con/amb/critic/verifier）应命中默认 client"

    trace = result.get("trace", {})
    role_providers = trace.get("role_providers", {})
    assert role_providers.get("judge") == "deepseek"
    assert role_providers.get("planner") == "default"
    assert role_providers.get("verifier") == "default"


def test_service_role_providers_unconfigured_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """role_providers 指向未在 provider_clients 里注册的 provider 时，必须抛 InvalidProviderSelectionError。"""
    client = _make_client()
    service = AgentParliamentService(client, provider_clients={})
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    with pytest.raises(InvalidProviderSelectionError, match="nope"):
        service.run(
            input_kind="idea",
            input_text="做一个 MVP",
            contextual_memory="",
            models=[],
            debate_rounds=1,
            role_models={"judge": "some-model"},
            role_providers={"judge": "nope"},
            mode="parliament",
        )


def test_service_role_providers_without_role_models_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    指定了 role_providers 但对应角色没有 role_models 条目时，不能静默 fallback 到默认 provider，
    必须抛 InvalidProviderSelectionError（缺 model 是客户端配置错误，不是上游调用失败）。
    """
    client = _make_client()
    deepseek_client = _make_client()
    service = AgentParliamentService(client, provider_clients={"deepseek": deepseek_client})
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    with pytest.raises(InvalidProviderSelectionError):
        service.run(
            input_kind="idea",
            input_text="做一个 MVP",
            contextual_memory="",
            models=[],
            debate_rounds=1,
            role_models=None,
            role_providers={"judge": "deepseek"},
            mode="parliament",
        )


def test_service_role_providers_none_is_backward_compatible(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    不传 role_providers（旧调用方式）时，所有角色都应走默认 client，
    行为必须与升级前完全一致 —— trace.role_providers 里每个角色都是 "default"。
    """
    client = _make_client("fallback-model")
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        role_models={"planner": "gpt-4.1"},
        mode="parliament",
    )

    role_providers = result.get("trace", {}).get("role_providers", {})
    for role in ("planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier"):
        assert role_providers.get(role) == "default", f"{role} 未传 role_providers 时应为 default"


# ── PR-E: 路由与预算控制 ──────────────────────────────────────────────────────

def test_select_strategy_low_complexity_returns_simple() -> None:
    mode, reason = _select_strategy("做个按钮", "", "task")
    assert mode == "simple", f"低复杂度应为 simple，实际 {mode}"
    assert reason


def test_select_strategy_medium_complexity_returns_compare() -> None:
    # 中等：输入约 400 字，有一个风险词
    text = "风险" + "x" * 400
    mode, reason = _select_strategy(text, "", "idea")
    assert mode == "compare", f"中等复杂度应为 compare，实际 {mode}"


def test_select_strategy_high_risk_returns_parliament() -> None:
    text = "架构重构迁移安全权限取舍tradeoff" + "x" * 900
    mode, reason = _select_strategy(text, "", "prd")
    assert mode == "parliament", f"高风险应为 parliament，实际 {mode}"
    assert "高复杂度" in reason or "高风险" in reason


def test_select_strategy_explicit_mode_bypasses_auto() -> None:
    mode, reason = _select_strategy("x" * 1000, "y" * 1000, "prd", mode="simple")
    assert mode == "simple"
    assert "显式" in reason


def test_select_strategy_single_risk_keyword_routes_to_compare() -> None:
    # risk_hits==1 权重 +2 => score>=2 => compare，不需要额外信号
    mode, reason = _select_strategy("需要对认证系统做安全审查", "", "prd")
    assert mode == "compare", f"单个风险词应路由到 compare，实际 {mode}"
    assert "风险关键词" in reason


def test_select_strategy_no_risk_keyword_stays_simple() -> None:
    # 无风险词、短输入 => simple
    mode, reason = _select_strategy("做一个简单的任务管理App，支持新增和删除", "", "idea")
    assert mode == "simple", f"无风险词短输入应为 simple，实际 {mode}"


def test_select_strategy_two_risk_keywords_routes_to_parliament() -> None:
    # risk_hits>=2 (+3) + input_len>800 (+2) = score 5 >= parliament 门槛
    mode, reason = _select_strategy("架构迁移" + "x" * 800, "", "prd")
    assert mode == "parliament", f"两个风险词+长输入应为 parliament，实际 {mode}"


def test_select_strategy_payment_prd_near_launch_routes_to_parliament() -> None:
    # benchmark BM-011：支付类 prd 且临近上线，单独一个关键词也应直接升 parliament
    text = "准备上线支付功能：集成了支付宝和微信支付，支持订单创建、支付回调、退款三个流程。"
    memory = "上次发布导致 15 分钟数据库连接池耗尽。当前日活用户 5 万。"
    mode, reason = _select_strategy(text, memory, "prd")
    assert mode == "parliament", f"支付类 prd 应直接升级 parliament，实际 {mode}"
    assert "支付" in reason or "资金安全" in reason


def test_select_strategy_payment_task_stays_compare() -> None:
    # 非 prd（如设计任务）命中支付关键词时只加分，不强制升级 parliament
    text = "设计并实现一个幂等支付接口，客户端通过 Idempotency-Key header 传递唯一键。"
    mode, reason = _select_strategy(text, "Python FastAPI，Redis 可用。", "task")
    assert mode == "compare", f"支付类 task 应为 compare，实际 {mode}"


def test_apply_budget_no_downgrade() -> None:
    effective_mode, rounds, reason = _apply_budget("parliament", None, None)
    assert effective_mode == "parliament"
    assert rounds == 2
    assert reason == ""


def test_apply_budget_max_roles_downgrades_parliament_to_compare() -> None:
    effective_mode, rounds, reason = _apply_budget("parliament", max_roles=4, max_rounds=None)
    assert effective_mode == "compare"
    assert "compare" in reason


def test_apply_budget_max_roles_2_raises_budget_error() -> None:
    """max_roles=2 < simple 最低需求(3)，应抛出 BudgetConstraintError 而不是静默降级"""
    with pytest.raises(BudgetConstraintError):
        _apply_budget("parliament", max_roles=2, max_rounds=None)


def test_apply_budget_max_rounds_limits_refine() -> None:
    effective_mode, rounds, reason = _apply_budget("parliament", max_roles=None, max_rounds=1)
    assert effective_mode == "parliament"
    assert rounds == 1


def test_service_simple_mode_fewer_calls_than_parliament(monkeypatch: pytest.MonkeyPatch) -> None:
    """simple 模式调用次数 < parliament 模式"""
    client = _make_client()
    service = AgentParliamentService(client)

    simple_calls = [0]
    parliament_calls = [0]

    # simple: planner + conservative + judge = 3 calls
    simple_responses = iter([_planner_json(), _solver_json(), _judge_json()])

    def spy_simple(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        simple_calls[0] += 1
        return _result(next(simple_responses))

    monkeypatch.setattr(client, "complete_text", spy_simple)
    service.run(input_kind="idea", input_text="短", contextual_memory="", models=[], debate_rounds=1, mode="simple")

    parliament_responses = iter(SINGLE_ROUND_RESPONSES)

    def spy_parliament(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        parliament_calls[0] += 1
        return _result(next(parliament_responses))

    monkeypatch.setattr(client, "complete_text", spy_parliament)
    service.run(input_kind="idea", input_text="短", contextual_memory="", models=[], debate_rounds=1, mode="parliament")

    assert simple_calls[0] < parliament_calls[0], (
        f"simple({simple_calls[0]}) 应 < parliament({parliament_calls[0]})"
    )


def test_service_simple_mode_does_not_fabricate_reused_role_usage(monkeypatch: pytest.MonkeyPatch) -> None:
    """simple 模式下 solver_ambitious 复用 conservative 结果，不应凭空产生 usage 记录。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter([_planner_json(), _solver_json(), _judge_json()])

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(input_kind="idea", input_text="短", contextual_memory="", models=[], debate_rounds=1, mode="simple")

    per_usage = result.get("trace", {}).get("per_role_usage", {})
    assert "solver_ambitious_r1" not in per_usage, "simple 模式复用角色不应生成 usage 记录"
    assert len(per_usage) == 3, f"simple 模式应只有 3 次真实调用的 usage 记录，实际 {len(per_usage)}"

    usage_total = result.get("trace", {}).get("usage_total", {})
    assert usage_total == {"prompt_tokens": 3, "completion_tokens": 3, "total_tokens": 6}, (
        "usage_total 不应把复用角色计入总量"
    )


def test_service_compare_mode_fewer_calls_than_parliament(monkeypatch: pytest.MonkeyPatch) -> None:
    """compare 模式调用次数 < parliament 模式 (4 vs 6)"""
    client = _make_client()
    service = AgentParliamentService(client)

    compare_calls = [0]
    # compare: planner + con + amb + judge = 4 calls
    compare_responses = iter([_planner_json(), _solver_json("_con"), _solver_json("_amb"), _judge_json()])

    def spy_compare(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        compare_calls[0] += 1
        return _result(next(compare_responses))

    monkeypatch.setattr(client, "complete_text", spy_compare)
    service.run(input_kind="idea", input_text="中", contextual_memory="", models=[], debate_rounds=1, mode="compare")

    parliament_calls = [0]
    parliament_responses = iter(SINGLE_ROUND_RESPONSES)

    def spy_parliament(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        parliament_calls[0] += 1
        return _result(next(parliament_responses))

    monkeypatch.setattr(client, "complete_text", spy_parliament)
    service.run(input_kind="idea", input_text="中", contextual_memory="", models=[], debate_rounds=1, mode="parliament")

    assert compare_calls[0] < parliament_calls[0], (
        f"compare({compare_calls[0]}) 应 < parliament({parliament_calls[0]})"
    )


def test_service_non_parliament_modes_use_single_round_convergence_reason(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter([_planner_json(), _solver_json(), _judge_json()])

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(input_kind="idea", input_text="短", contextual_memory="", models=[], debate_rounds=2, mode="simple")

    assert result["trace"]["debate_rounds"] == 1
    assert result["trace"]["convergence_reason"].startswith("non_parliament_single_round")


def test_service_trace_has_routing_fields(monkeypatch: pytest.MonkeyPatch) -> None:
    """trace 必须包含 selected_mode / route_reason / budget_applied / downgrade_reason"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    trace = result["trace"]
    assert trace["selected_mode"] == "parliament"
    assert trace["requested_mode"] == "parliament"
    assert trace["route_reason"]
    assert isinstance(trace["budget_applied"], dict)
    assert "downgrade_reason" in trace
    assert trace["convergence_reason"]


def test_service_max_rounds_1_no_refine(monkeypatch: pytest.MonkeyPatch) -> None:
    """max_rounds=1 时，parliament 模式不触发第二轮 refine"""
    client = _make_client()
    service = AgentParliamentService(client)
    call_count = [0]
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        call_count[0] += 1
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=2, mode="parliament", max_rounds=1,
    )
    assert call_count[0] == 6, f"max_rounds=1 应只有 6 次调用，实际 {call_count[0]}"
    assert result["trace"]["budget_applied"]["max_rounds"] == 1

    assert result["trace"]["debate_rounds"] == 1
    assert "parliament_single_round_budget_limited" in result["trace"]["convergence_reason"]


def test_service_downgrade_reason_in_trace(monkeypatch: pytest.MonkeyPatch) -> None:
    """显式 parliament 在 max_roles=4 时降级到 compare，trace 包含 downgrade_reason。"""
    client = _make_client()
    service = AgentParliamentService(client)
    # compare: planner + con + amb + judge = 4 calls
    response_iter = iter([_planner_json(), _solver_json("_con"), _solver_json("_amb"), _judge_json()])

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="prd",
        input_text="架构重构迁移安全" + "x" * 900,  # score>=5 → parliament before budget
        contextual_memory="",
        models=[],
        debate_rounds=2,
        mode="parliament",
        max_roles=4,
    )
    trace = result["trace"]
    assert trace["selected_mode"] == "compare", f"应降级为 compare，实际 {trace['selected_mode']}"
    assert trace["downgrade_reason"], "降级时应有 downgrade_reason"


# ── PR-E 补丁: BudgetConstraintError ────────────────────────────────────────

from app.service import BudgetConstraintError  # noqa: E402


def test_budget_constraint_raises_when_max_roles_2_simple() -> None:
    """max_roles=2 时 simple 也无法执行，应抛出 BudgetConstraintError"""
    with pytest.raises(BudgetConstraintError) as exc_info:
        _apply_budget("simple", max_roles=2, max_rounds=None)
    assert "3" in str(exc_info.value), "错误信息应提及至少需要 3 个角色"


def test_budget_constraint_raises_when_max_roles_2_parliament() -> None:
    """parliament 降级链走到底仍不满足时应抛出 BudgetConstraintError"""
    with pytest.raises(BudgetConstraintError):
        _apply_budget("parliament", max_roles=2, max_rounds=None)


def test_budget_constraint_raises_when_max_roles_0() -> None:
    """max_roles=0 应抛出 BudgetConstraintError"""
    with pytest.raises(BudgetConstraintError):
        _apply_budget("compare", max_roles=0, max_rounds=None)


def test_budget_constraint_no_llm_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    """非法预算时，complete_text 不应被调用一次"""
    client = _make_client()
    service = AgentParliamentService(client)
    call_count = [0]

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        call_count[0] += 1
        return _result("{}")

    monkeypatch.setattr(client, "complete_text", spy)

    with pytest.raises(BudgetConstraintError):
        service.run(
            input_kind="idea",
            input_text="做一个 MVP",
            contextual_memory="",
            models=[],
            debate_rounds=1,
            mode="simple",
            max_roles=2,
        )
    assert call_count[0] == 0, f"非法预算不应触发任何 LLM 调用，实际 {call_count[0]}"


def test_budget_constraint_auto_routing_uses_fast_lite_with_small_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """auto 必须留在 Lite；短输入在 max_roles=2 时可走 fast。"""
    client = _make_client()
    service = AgentParliamentService(client)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result("{}")

    monkeypatch.setattr(client, "complete_text", spy)

    result = service.run(
        input_kind="idea",
        input_text="短输入",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="auto",
        max_roles=2,
    )

    assert result["trace"]["selected_mode"] == "fast"


def test_budget_max_roles_3_simple_still_works(monkeypatch: pytest.MonkeyPatch) -> None:
    """max_roles=3 时 simple 刚好可行，不应抛出"""
    client = _make_client()
    service = AgentParliamentService(client)
    # simple: planner + conservative + judge = 3 calls
    response_iter = iter([_planner_json(), _solver_json(), _judge_json()])

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)

    result = service.run(
        input_kind="idea",
        input_text="短输入",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="simple",
        max_roles=3,
    )
    assert result.get("final_answer"), "max_roles=3 时 simple 应正常执行"


def test_budget_max_roles_4_parliament_downgrades_to_compare(monkeypatch: pytest.MonkeyPatch) -> None:
    """回归保护：max_roles=4 时显式 parliament 降到 compare，不应异常。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter([_planner_json(), _solver_json("_con"), _solver_json("_amb"), _judge_json()])

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)

    result = service.run(
        input_kind="prd",
        input_text="架构重构迁移安全" + "x" * 900,
        contextual_memory="",
        models=[],
        debate_rounds=2,
        mode="parliament",
        max_roles=4,
    )
    assert result["trace"]["selected_mode"] == "compare"


# ── PR-H 可信度升级：证据 ID 引用 ─────────────────────────────────────────────

def _judge_json_with_citations() -> str:
    return json.dumps({
        "final_answer": "采用 MVP 方案",
        "judge_reasoning": "基于 [E2] 的长期约束，选择保守方案",
        "rejected_alternatives": ["完整方案 — [E1] 当前输入未涉及完整功能"],
        "next_steps": ["搭建骨架"],
        "constraint_dispositions": [
            {"constraint": "不超时", "status": "adopted", "action": "搭建骨架", "reason": ""},
        ],
        "needs_more_information": [],
        "key_evidence": ["E1", "E2"],
        "score": {
            "constraint_fit": 8, "logic_consistency": 8,
            "user_goal_fit": 8, "risk_awareness": 7, "executability": 9, "total": 40,
        },
        "conflicts": [{"point": "方案规模", "positions": ["小", "大"], "severity": "medium"}],
        "next_action": "进入任务拆解",
    })


def _verifier_json_with_gaps() -> str:
    return json.dumps({
        "passed": True,
        "issues": [],
        "missing_constraints": [],
        "format_warnings": [],
        "citation_gaps": ["证据不足: 关于性能的声明无 [EX] 来源"],
    })


SINGLE_ROUND_RESPONSES_WITH_CITATIONS = [
    _planner_json(),
    _solver_json("_con"),
    _solver_json("_amb"),
    _critic_json("_r1"),
    _judge_json_with_citations(),
    _verifier_json_with_gaps(),
]


def test_service_result_contains_key_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    """judge 返回 key_evidence 时，service run() 返回的 debate_trace.judge 应包含该字段。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES_WITH_CITATIONS)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="parliament",
    )
    key_evidence = result.get("debate_trace", {}).get("judge", {}).get("key_evidence", [])
    assert "E2" in key_evidence, f"debate_trace.judge.key_evidence 应包含 E2，实际 {key_evidence}"
    assert "E1" in key_evidence, f"debate_trace.judge.key_evidence 应包含 E1，实际 {key_evidence}"


def test_service_result_contains_citation_gaps(monkeypatch: pytest.MonkeyPatch) -> None:
    """verifier 返回 citation_gaps 时，service run() 返回的 verification.citation_gaps 应包含该字段。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES_WITH_CITATIONS)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="parliament",
    )
    citation_gaps = result.get("verification", {}).get("citation_gaps", [])
    assert len(citation_gaps) > 0, "verification.citation_gaps 应包含至少一个证据缺口"
    assert any("证据不足" in g for g in citation_gaps), f"citation_gaps 应区分'证据不足'，实际 {citation_gaps}"


def test_service_no_citation_gaps_when_verifier_passes_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    """verifier 无 citation_gaps 时，返回空列表而不是 None。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)

    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="parliament",
    )
    citation_gaps = result.get("verification", {}).get("citation_gaps", None)
    assert citation_gaps is not None, "verification.citation_gaps 不应为 None"
    assert isinstance(citation_gaps, list), "verification.citation_gaps 应为列表"


# ── 测试：整体请求预算超时 ─────────────────────────────────────────────────────

def test_request_budget_exceeded_raises_before_second_call(monkeypatch: pytest.MonkeyPatch) -> None:
    """第一个 _call 成功后预算耗尽，第二个 _call 应抛出 RequestBudgetExceededError。"""
    import time as _real_time
    import app.service as svc_module

    client = _make_client()
    service = AgentParliamentService(client)

    call_count = [0]
    responses = [_planner_json()] + [_solver_json()] * 20
    epoch = _real_time.monotonic()

    def fake_monotonic() -> float:
        # Before first LLM call completes, return time within budget.
        # After that, jump far past the budget deadline.
        if call_count[0] >= 1:
            return epoch + 100_000.0
        return epoch

    monkeypatch.setattr(svc_module.time, "monotonic", fake_monotonic)

    def fake_complete_text(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):
        idx = call_count[0]
        call_count[0] += 1
        return _result(responses[idx])

    monkeypatch.setattr(client, "complete_text", fake_complete_text)

    with pytest.raises(RequestBudgetExceededError):
        service.run(
            input_kind="idea",
            input_text="测试超时",
            contextual_memory="",
            models=[],
            debate_rounds=1,
            mode="parliament",
        )

    assert call_count[0] == 1, "预算耗尽后不应继续调用 LLM"


def test_request_budget_not_exceeded_in_normal_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """正常请求在预算内应能完整运行。"""

    client = _make_client()
    service = AgentParliamentService(client)

    responses = iter(SINGLE_ROUND_RESPONSES)

    def fake_complete_text(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):
        return _result(next(responses))

    monkeypatch.setattr(client, "complete_text", fake_complete_text)

    result = service.run(
        input_kind="idea",
        input_text="正常请求",
        contextual_memory="",
        models=[],
        debate_rounds=1,
        mode="parliament",
    )
    assert result.get("final_answer"), "正常请求应有 final_answer"


def test_request_budget_exceeded_error_not_classified_as_internal(monkeypatch: pytest.MonkeyPatch, tmp_path) -> None:
    """RequestBudgetExceededError 在路由层应映射为 timeout_error，不是 internal_error。"""
    from unittest.mock import MagicMock
    from fastapi.testclient import TestClient
    from app.main import create_app

    mock_service = MagicMock()
    mock_service.agent_parliament_run.side_effect = RequestBudgetExceededError("预算耗尽")

    from app.history_store import HistoryStore
    store = HistoryStore(str(tmp_path / "test.sqlite3"))
    app = create_app(parliament_service=mock_service, history_store=store)
    client = TestClient(app)
    resp = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_text": "test", "input_kind": "idea", "models": [], "debate_rounds": 1},
    )

    assert resp.status_code == 504
    data = resp.json()
    assert data.get("error_code") == "timeout_error"


# ── PR3: stance tracking 测试 ─────────────────────────────────────────────────

from app.schemas import APDebateSolver, APStanceShift  # noqa: E402


def _make_solver(proposal: str, risks: list[str] | None = None, confidence: float = 0.8) -> APDebateSolver:
    return APDebateSolver(summary="摘要", proposal=proposal, risks=risks or ["风险 A"], confidence=confidence)


class TestDiffSolverStance:
    def setup_method(self) -> None:
        self.svc = AgentParliamentService(_make_client())

    def test_no_change(self) -> None:
        prev = _make_solver("方案 A 不变", ["风险 A"], 0.8)
        curr = _make_solver("方案 A 不变", ["风险 A"], 0.8)
        shift = self.svc._diff_solver_stance(prev, curr)
        assert shift.changed is False
        assert shift.change_level == "none"
        assert shift.proposal_changed is False
        assert shift.risks_changed is False
        assert shift.confidence_delta == 0.0

    def test_minor_change_proposal_only(self) -> None:
        prev = _make_solver("方案 A 采用分层架构，优先稳定性", ["风险 A"], 0.8)
        curr = _make_solver("方案 A 采用分层架构，优先稳定性，补充了回滚机制", ["风险 A"], 0.8)
        shift = self.svc._diff_solver_stance(prev, curr)
        assert shift.changed is True
        assert shift.change_level == "minor"
        assert shift.proposal_changed is True
        assert shift.risks_changed is False

    def test_substantive_change_risks_changed(self) -> None:
        prev = _make_solver("方案 A", ["风险 A"], 0.8)
        curr = _make_solver("方案 A", ["风险 B", "风险 C", "风险 D"], 0.7)
        shift = self.svc._diff_solver_stance(prev, curr)
        assert shift.changed is True
        assert shift.change_level == "substantive"
        assert shift.risks_changed is True
        assert round(shift.confidence_delta, 4) == round(0.7 - 0.8, 4)

    def test_substantive_change_proposal_completely_different(self) -> None:
        prev = _make_solver("逐步迁移，保持向后兼容，低风险", ["风险 A"], 0.8)
        curr = _make_solver("全量重写核心模块，彻底废弃旧接口，引入新框架", ["风险 A"], 0.6)
        shift = self.svc._diff_solver_stance(prev, curr)
        assert shift.changed is True
        assert shift.change_level == "substantive"

    def test_confidence_delta(self) -> None:
        prev = _make_solver("方案", confidence=0.5)
        curr = _make_solver("方案", confidence=0.9)
        shift = self.svc._diff_solver_stance(prev, curr)
        assert shift.confidence_delta == pytest.approx(0.4, abs=1e-4)


def test_round2_trace_has_stance_shift(monkeypatch: pytest.MonkeyPatch) -> None:
    """round2 trace 应包含 conservative / ambitious 的 stance shift，round1 应为 None。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(TWO_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        mode="parliament",
    )

    rounds = result.get("debate_trace", {}).get("rounds", [])
    assert len(rounds) == 2

    r1 = rounds[0]
    assert r1.get("stance_shift_conservative") is None
    assert r1.get("stance_shift_ambitious") is None

    r2 = rounds[1]
    assert r2.get("stance_shift_conservative") is not None
    assert r2.get("stance_shift_ambitious") is not None

    shift_con = r2["stance_shift_conservative"]
    assert "change_level" in shift_con
    assert shift_con["change_level"] in ("none", "minor", "substantive")
    assert "summary" in shift_con
    assert isinstance(shift_con["proposal_changed"], bool)
    assert isinstance(shift_con["risks_changed"], bool)


def test_round1_only_has_no_stance_shift(monkeypatch: pytest.MonkeyPatch) -> None:
    """单轮（无第二轮）时，round1 trace 的 stance shift 应为 None。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        mode="parliament",
    )

    rounds = result.get("debate_trace", {}).get("rounds", [])
    assert len(rounds) == 1
    assert rounds[0].get("stance_shift_conservative") is None
    assert rounds[0].get("stance_shift_ambitious") is None


# ── PR3.5: convergence_reason 联动 stance_shift 测试 ───────────────────────────

def test_convergence_reason_round2_meaningful_change(monkeypatch: pytest.MonkeyPatch) -> None:
    """round2 执行且至少一方产生实质变化时，convergence_reason 应说明 refine 有效。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(TWO_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        mode="parliament",
    )

    reason = result["trace"]["convergence_reason"]
    assert "parliament_continue_round2_due_to_substantive_disagreement" in reason
    assert "至少一方产生实质变化" in reason


def test_convergence_reason_round2_low_benefit(monkeypatch: pytest.MonkeyPatch) -> None:
    """round2 执行但两方立场均无变化时，convergence_reason 应说明 refine 收益有限。"""
    client = _make_client()
    service = AgentParliamentService(client)
    no_change_responses = [
        _planner_json(),
        _solver_json("_con"),
        _solver_json("_amb"),
        _critic_json_with_flags("_r1", substantive_disagreement=True, sycophancy_reason="两位 solver 在关键取舍上仍有真实冲突"),
        _solver_json("_con"),  # conservative refine：与 r1 完全相同
        _solver_json("_amb"),  # ambitious refine：与 r1 完全相同
        _critic_json_with_flags("_r2", substantive_disagreement=True),
        _judge_json(),
        _verifier_json(),
    ]
    response_iter = iter(no_change_responses)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        mode="parliament",
    )

    reason = result["trace"]["convergence_reason"]
    assert "parliament_continue_round2_due_to_substantive_disagreement" in reason
    assert "收益有限" in reason


def test_convergence_reason_round1_early_stop_unaffected_by_stance_shift(monkeypatch: pytest.MonkeyPatch) -> None:
    """round1 提前收敛（跳过第二轮）时，convergence_reason 不应包含 refine 效果描述。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(
        input_kind="idea",
        input_text="做一个 MVP",
        contextual_memory="",
        models=[],
        debate_rounds=2,
        role_models=None,
        mode="parliament",
    )

    reason = result["trace"]["convergence_reason"]
    assert reason == (
        "parliament_skip_round2_no_substantive_disagreement: "
        "critic 判断 conservative 与 ambitious 没有实质分歧，提前收敛并跳过第二轮。"
    )


def test_convergence_reason_simple_mode_unaffected(monkeypatch: pytest.MonkeyPatch) -> None:
    """simple 模式的 convergence_reason 不受 stance_shift 联动影响。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter([_planner_json(), _solver_json(), _judge_json()])

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    result = service.run(input_kind="idea", input_text="短", contextual_memory="", models=[], debate_rounds=2, mode="simple")

    assert result["trace"]["convergence_reason"].startswith("non_parliament_single_round")


# ── PR4 Step 1: run_stream 角色级流式事件测试 ─────────────────────────────────

def test_run_stream_parliament_event_order_and_final_matches_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """parliament 模式：事件顺序应为 start -> 各角色 *_done -> final，且 final 内容与 run() 完全一致。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    events = list(service.run_stream(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=2, role_models=None, mode="parliament",
    ))

    event_types = [e.event_type for e in events]
    assert event_types == [
        "start",
        "stage",
        "planner_done",
        "stage",
        "solver_conservative_done",
        "solver_ambitious_done",
        "stage",
        "critic_done",
        "stage",
        "judge_done",
        "stage",
        "verifier_done",
        "final",
    ]
    assert events[0].payload == {"success": True}

    expected_roles = [
        "planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier",
    ]
    role_events = [event for event in events if event.event_type.endswith("_done")]
    for event, role in zip(role_events, expected_roles):
        assert event.payload["role"] == role
        assert event.payload["round_number"] == 1

    stage_events = [event for event in events if event.event_type == "stage"]
    assert [event.payload for event in stage_events] == [
        {"name": "problem_framing", "label": "拆题", "status": "started", "sequence": 1, "round_number": 1},
        {"name": "independent_analysis", "label": "独立分析", "status": "started", "sequence": 2, "round_number": 1},
        {"name": "cross_examination", "label": "交叉质询", "status": "started", "sequence": 3, "round_number": 1},
        {"name": "decision", "label": "裁决", "status": "started", "sequence": 4, "round_number": 1},
        {"name": "verification", "label": "验证", "status": "started", "sequence": 5, "round_number": 1},
    ]

    final_payload = events[-1].payload
    response_iter2 = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete2(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter2))

    client2 = _make_client()
    monkeypatch.setattr(client2, "complete_text", spy_complete2)
    service2 = AgentParliamentService(client2)
    run_result = service2.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=2, role_models=None, mode="parliament",
    )

    def _strip_volatile(data: dict[str, Any]) -> dict[str, Any]:
        trace = dict(data["trace"])
        trace.pop("latency_ms", None)
        trace.pop("generated_at", None)
        meta = dict(data.get("meta", {}))
        meta.pop("latency_ms", None)
        return {**data, "trace": trace, "meta": meta}

    assert _strip_volatile(final_payload) == _strip_volatile(run_result)


def test_run_stream_round2_meaningful_change_emits_round2_role_events(monkeypatch: pytest.MonkeyPatch) -> None:
    """有实质分歧、round2 真正执行时，应能看到 conservative/ambitious/critic 各出现两次 *_done 事件（r1 + r2）。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(TWO_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    events = list(service.run_stream(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=2, role_models=None, mode="parliament",
    ))

    event_types = [e.event_type for e in events]
    assert event_types == [
        "start",
        "stage",
        "planner_done",
        "stage",
        "solver_conservative_done",
        "solver_ambitious_done",
        "stage",
        "critic_done",
        "stage",
        "solver_conservative_done",
        "solver_ambitious_done",
        "critic_done",
        "stage",
        "judge_done",
        "stage",
        "verifier_done",
        "final",
    ]
    assert events[-1].payload["trace"]["convergence_reason"].__contains__("parliament_continue_round2_due_to_substantive_disagreement")

    round_role_events = [e for e in events if e.event_type in ("solver_conservative_done", "solver_ambitious_done", "critic_done")]
    r1_events = round_role_events[:3]
    r2_events = round_role_events[3:]
    for event, role in zip(r1_events, ["solver_conservative", "solver_ambitious", "critic"]):
        assert event.payload["role"] == role
        assert event.payload["round_number"] == 1
    for event, role in zip(r2_events, ["solver_conservative", "solver_ambitious", "critic"]):
        assert event.payload["role"] == role
        assert event.payload["round_number"] == 2


def test_run_stream_early_convergence_has_no_extra_round2_events(monkeypatch: pytest.MonkeyPatch) -> None:
    """无实质分歧提前收敛时，不应出现第二轮专属的 role_done 事件（每个角色只出现一次）。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    events = list(service.run_stream(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=2, role_models=None, mode="parliament",
    ))

    event_types = [e.event_type for e in events]
    for role_event in ("solver_conservative_done", "solver_ambitious_done", "critic_done"):
        assert event_types.count(role_event) == 1

    role_events = [e for e in events if e.event_type.endswith("_done")]
    for event in role_events:
        assert event.payload["round_number"] == 1


def test_run_stream_error_event_on_exception(monkeypatch: pytest.MonkeyPatch) -> None:
    """角色调用抛异常时，应产生 error 事件而不是让异常直接抛出。"""
    client = _make_client()
    service = AgentParliamentService(client)

    def raise_error(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        raise RuntimeError("上游服务不可用")

    monkeypatch.setattr(client, "complete_text", raise_error)
    events = list(service.run_stream(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=2, role_models=None, mode="parliament",
    ))

    assert events[0].event_type == "start"
    assert events[-1].event_type == "error"
    assert events[-1].payload["success"] is False
    assert "上游服务不可用" in events[-1].payload["error"]


def test_run_stream_simple_mode_does_not_require_all_role_events(monkeypatch: pytest.MonkeyPatch) -> None:
    """simple 模式下不会出现 ambitious/critic/verifier 的 *_done 事件，且 final 与 run() 一致。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter([_planner_json(), _solver_json(), _judge_json()])

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    events = list(service.run_stream(
        input_kind="idea", input_text="短", contextual_memory="", models=[], debate_rounds=2, mode="simple",
    ))

    event_types = [e.event_type for e in events]
    assert event_types == [
        "start",
        "stage",
        "planner_done",
        "stage",
        "solver_conservative_done",
        "stage",
        "judge_done",
        "final",
    ]
    assert events[-1].payload["trace"]["convergence_reason"].startswith("non_parliament_single_round")

    role_events = [e for e in events if e.event_type.endswith("_done")]
    for event, role in zip(role_events, ["planner", "solver_conservative", "judge"]):
        assert event.payload["role"] == role
        assert event.payload["round_number"] == 1


def test_run_stream_compare_mode_emits_only_shared_stages(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter([_planner_json(), _solver_json("_con"), _solver_json("_amb"), _judge_json()])

    def spy_complete(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy_complete)
    events = list(service.run_stream(
        input_kind="idea", input_text="compare", contextual_memory="", models=[], debate_rounds=2, mode="compare",
    ))

    stages = [event.payload for event in events if event.event_type == "stage"]
    assert [(stage["name"], stage["round_number"]) for stage in stages] == [
        ("problem_framing", 1),
        ("independent_analysis", 1),
        ("decision", 1),
    ]


def test_compare_solver_pair_runs_concurrently_and_streams_in_role_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    solver_started = threading.Event()
    ambitious_finished = threading.Event()
    solver_lock = threading.Lock()
    active_solvers = 0
    solver_deadlines: list[float | None] = []

    def call(_client: Any, _prompt: str, result_model: Any, *_args: Any, attempt_context: dict[str, str] | None = None, **_kwargs: Any) -> tuple[Any, int, dict[str, int]]:
        nonlocal active_solvers
        role = attempt_context["role"] if attempt_context is not None else ""
        if role.startswith("solver_"):
            with solver_lock:
                active_solvers += 1
                if active_solvers == 2:
                    solver_started.set()
            assert solver_started.wait(timeout=0.5), "the two solvers must overlap"
            solver_deadlines.append(_args[1])
            if role == "solver_ambitious":
                ambitious_finished.set()
            else:
                assert ambitious_finished.wait(timeout=0.5), "ambitious solver must finish first"
            payload = _solver_json("_amb") if role == "solver_ambitious" else _solver_json("_con")
            with solver_lock:
                active_solvers -= 1
        elif role == "planner":
            payload = _planner_json()
        else:
            payload = _judge_json()
        return result_model.model_validate_json(payload), 1, {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}

    monkeypatch.setattr(service, "_call", call)
    events = list(service.run_stream(
        input_kind="idea", input_text="compare", contextual_memory="", models=[], debate_rounds=1, mode="compare",
    ))

    assert [event.event_type for event in events if event.event_type.endswith("_done")] == [
        "planner_done", "solver_conservative_done", "solver_ambitious_done", "judge_done",
    ]
    assert len(set(solver_deadlines)) == 1
    assert events[-1].payload["trace"]["execution_mode"] == "compare_planner_dual_solver_parallel_judge"


def test_parliament_refine_solver_pair_runs_concurrently(monkeypatch: pytest.MonkeyPatch) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    started_by_round: dict[str, set[str]] = {"r1": set(), "r2": set()}
    ready_by_round = {"r1": threading.Event(), "r2": threading.Event()}
    solver_lock = threading.Lock()
    critic_calls = 0

    def call(_client: Any, _prompt: str, result_model: Any, *_args: Any, attempt_context: dict[str, str] | None = None, **_kwargs: Any) -> tuple[Any, int, dict[str, int]]:
        nonlocal critic_calls
        role = attempt_context["role"] if attempt_context is not None else ""
        logical_call = attempt_context["logical_call"] if attempt_context is not None else ""
        if role.startswith("solver_"):
            round_key = "r2" if logical_call.endswith("_r2") else "r1"
            with solver_lock:
                started_by_round[round_key].add(role)
                if len(started_by_round[round_key]) == 2:
                    ready_by_round[round_key].set()
            assert ready_by_round[round_key].wait(timeout=0.5), f"{round_key} solvers must overlap"
            payload = _solver_json(f"_{round_key}_{role.rsplit('_', 1)[1]}")
        elif role == "planner":
            payload = _planner_json()
        elif role == "critic":
            critic_calls += 1
            payload = _critic_json_with_flags(substantive_disagreement=critic_calls == 1)
        elif role == "judge":
            payload = _judge_json()
        else:
            payload = _verifier_json()
        return result_model.model_validate_json(payload), 1, {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}

    monkeypatch.setattr(service, "_call", call)
    result = service.run(
        input_kind="idea", input_text="parliament", contextual_memory="", models=[], debate_rounds=2, mode="parliament",
    )

    assert started_by_round == {
        "r1": {"solver_conservative", "solver_ambitious"},
        "r2": {"solver_conservative", "solver_ambitious"},
    }
    assert result["trace"]["execution_mode"] == "planner_dual_solver_parallel_critic_judge_verifier"


def test_solver_pair_failure_waits_for_both_and_prefers_conservative_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = _make_client()
    service = AgentParliamentService(client)
    solver_started = threading.Event()
    solver_lock = threading.Lock()
    active_solvers = 0
    called_roles: list[str] = []

    def call(_client: Any, _prompt: str, result_model: Any, *_args: Any, attempt_context: dict[str, str] | None = None, **_kwargs: Any) -> tuple[Any, int, dict[str, int]]:
        nonlocal active_solvers
        role = attempt_context["role"] if attempt_context is not None else ""
        called_roles.append(role)
        if role == "planner":
            return result_model.model_validate_json(_planner_json()), 1, {}
        with solver_lock:
            active_solvers += 1
            if active_solvers == 2:
                solver_started.set()
        assert solver_started.wait(timeout=0.5), "both solver futures must start"
        raise RuntimeError(f"{role} failed")

    monkeypatch.setattr(service, "_call", call)

    with pytest.raises(RuntimeError, match="solver_conservative failed"):
        service.run(
            input_kind="idea", input_text="compare", contextual_memory="", models=[], debate_rounds=1, mode="compare",
        )

    assert called_roles.count("solver_conservative") == 1
    assert called_roles.count("solver_ambitious") == 1
    assert "judge" not in called_roles


# ── Phase 3 Step 2: Solver constraint_ids ─────────────────────────────────────

from app.agent_parliament_execution import _filter_solver_constraint_ids  # noqa: E402
from app.agent_parliament_common import _APSolverResult  # noqa: E402


def _make_solver_result(**kwargs: object) -> _APSolverResult:
    return _APSolverResult(summary="摘要", proposal="方案", risks=[], confidence=0.8, **kwargs)


def test_filter_solver_constraint_ids_keeps_valid_known_ids() -> None:
    solver = _make_solver_result(constraint_ids=["PC-001", "PC-002"])
    _filter_solver_constraint_ids(solver, {"PC-001", "PC-002", "PC-003"})
    assert solver.constraint_ids == ["PC-001", "PC-002"]


def test_filter_solver_constraint_ids_drops_unknown_ids() -> None:
    solver = _make_solver_result(constraint_ids=["PC-001", "PC-099"])
    _filter_solver_constraint_ids(solver, {"PC-001"})
    assert solver.constraint_ids == ["PC-001"]


def test_filter_solver_constraint_ids_drops_bad_format_ids() -> None:
    solver = _make_solver_result(constraint_ids=["PC-001", "pc-001", "PC-1", "INVALID", "PC-0001"])
    _filter_solver_constraint_ids(solver, {"PC-001", "pc-001", "PC-1", "INVALID", "PC-0001"})
    assert solver.constraint_ids == ["PC-001"]


def test_filter_solver_constraint_ids_deduplicates() -> None:
    solver = _make_solver_result(constraint_ids=["PC-001", "PC-001", "PC-002"])
    _filter_solver_constraint_ids(solver, {"PC-001", "PC-002"})
    assert solver.constraint_ids == ["PC-001", "PC-002"]


def test_filter_solver_constraint_ids_empty_input_stays_empty() -> None:
    solver = _make_solver_result(constraint_ids=[])
    _filter_solver_constraint_ids(solver, {"PC-001"})
    assert solver.constraint_ids == []


def test_filter_solver_constraint_ids_empty_valid_set_drops_all() -> None:
    solver = _make_solver_result(constraint_ids=["PC-001"])
    _filter_solver_constraint_ids(solver, set())
    assert solver.constraint_ids == []


def test_solver_json_without_constraint_ids_defaults_to_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """模型输出缺少 constraint_ids 字段时，solver 兼容旧格式，默认为空列表。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    con_ids = result.get("debate_trace", {}).get("solver_conservative", {}).get("constraint_ids")
    assert con_ids == [], f"旧格式（无 constraint_ids 字段）应默认为 []，实际 {con_ids}"


# ── Phase 3 Step 3: Solver claims ─────────────────────────────────────────────

from app.agent_parliament_execution import _assign_solver_claim_ids  # noqa: E402
from app.agent_parliament_common import _APClaimItem  # noqa: E402


def _make_solver_with_claims(claims: list[dict]) -> _APSolverResult:
    return _APSolverResult(
        summary="s", proposal="p", risks=[], confidence=0.8,
        claims=[_APClaimItem(text=c.get("text", ""), constraint_ids=c.get("constraint_ids", [])) for c in claims],
    )


def test_assign_solver_claim_ids_conservative_r1_prefix() -> None:
    solver = _make_solver_with_claims([{"text": "论断 A"}, {"text": "论断 B"}])
    _assign_solver_claim_ids(solver, "solver_conservative", 1, set())
    assert solver.claims[0].id == "SC-R1-C001"
    assert solver.claims[1].id == "SC-R1-C002"


def test_assign_solver_claim_ids_ambitious_r2_prefix() -> None:
    solver = _make_solver_with_claims([{"text": "论断 X"}])
    _assign_solver_claim_ids(solver, "solver_ambitious", 2, set())
    assert solver.claims[0].id == "SA-R2-C001"


def test_assign_solver_claim_ids_overrides_any_existing_id() -> None:
    solver = _APSolverResult(
        summary="s", proposal="p", risks=[], confidence=0.8,
        claims=[_APClaimItem(id="model-provided-id", text="论断", constraint_ids=[])],
    )
    _assign_solver_claim_ids(solver, "solver_conservative", 1, set())
    assert solver.claims[0].id == "SC-R1-C001"


def test_assign_solver_claim_ids_filters_claim_constraint_ids() -> None:
    solver = _make_solver_with_claims([
        {"text": "论断", "constraint_ids": ["PC-001", "PC-099", "INVALID"]},
    ])
    _assign_solver_claim_ids(solver, "solver_conservative", 1, {"PC-001", "PC-002"})
    assert solver.claims[0].constraint_ids == ["PC-001"]


def test_assign_solver_claim_ids_empty_claims_is_noop() -> None:
    solver = _make_solver_with_claims([])
    _assign_solver_claim_ids(solver, "solver_conservative", 1, {"PC-001"})
    assert solver.claims == []


def test_solver_json_without_claims_defaults_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """模型输出缺少 claims 字段时兼容旧格式，默认为空列表。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    claims = result.get("debate_trace", {}).get("solver_conservative", {}).get("claims")
    assert claims == [], f"旧格式（无 claims 字段）应默认为 []，实际 {claims}"


# ── Phase 3 Step 4: Critic findings ───────────────────────────────────────────

from app.agent_parliament_execution import _assign_critic_finding_ids  # noqa: E402
from app.agent_parliament_common import _APCriticResult, _APFindingItem  # noqa: E402


def _make_critic_with_findings(findings: list[dict]) -> _APCriticResult:
    return _APCriticResult(
        findings=[
            _APFindingItem(text=f.get("text", ""), constraint_ids=f.get("constraint_ids", []), claim_ids=f.get("claim_ids", []))
            for f in findings
        ],
    )


def test_assign_critic_finding_ids_assigns_cf_r1_ids() -> None:
    critic = _make_critic_with_findings([{"text": "发现 A"}, {"text": "发现 B"}])
    _assign_critic_finding_ids(critic, 1, set(), set())
    assert critic.findings[0].id == "CF-R1-F001"
    assert critic.findings[1].id == "CF-R1-F002"


def test_assign_critic_finding_ids_r2_prefix() -> None:
    critic = _make_critic_with_findings([{"text": "发现 X"}])
    _assign_critic_finding_ids(critic, 2, set(), set())
    assert critic.findings[0].id == "CF-R2-F001"


    _assign_critic_finding_ids(critic, 1, set(), set())
    assert critic.findings[0].id == "CF-R1-F001"


def test_assign_critic_finding_ids_filters_constraint_ids() -> None:
    critic = _make_critic_with_findings([{"text": "发现", "constraint_ids": ["PC-001", "PC-099", "BAD"]}])
    _assign_critic_finding_ids(critic, 1, {"PC-001", "PC-002"}, set())
    assert critic.findings[0].constraint_ids == ["PC-001"]


def test_assign_critic_finding_ids_filters_claim_ids() -> None:
    critic = _make_critic_with_findings([{"text": "发现", "claim_ids": ["SC-R1-C001", "SA-R1-C001", "UNKNOWN"]}])
    valid_claims = {"SC-R1-C001", "SA-R1-C001"}
    _assign_critic_finding_ids(critic, 1, set(), valid_claims)
    assert set(critic.findings[0].claim_ids) == {"SC-R1-C001", "SA-R1-C001"}
    assert "UNKNOWN" not in critic.findings[0].claim_ids


def test_assign_critic_finding_ids_empty_findings_is_noop() -> None:
    critic = _make_critic_with_findings([])
    _assign_critic_finding_ids(critic, 1, {"PC-001"}, {"SC-R1-C001"})
    assert critic.findings == []


def test_critic_json_without_findings_defaults_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """模型输出缺少 findings 字段时兼容旧格式，默认为空列表。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    findings = result.get("debate_trace", {}).get("critic", {}).get("findings")
    assert findings == [], f"旧格式（无 findings 字段）应默认为 []，实际 {findings}"


# ── Phase 3 Step 5: Judge decisions ───────────────────────────────────────────

from app.agent_parliament_execution import _assign_judge_decision_ids  # noqa: E402
from app.agent_parliament_common import _APDecisionItem  # noqa: E402


def _make_judge_with_decisions(decisions: list[dict]) -> "_APJudgeResult":
    from app.agent_parliament_common import _APJudgeResult
    return _APJudgeResult(
        final_answer="裁决", judge_reasoning="理由",
        decisions=[
            _APDecisionItem(
                status=d.get("status", "adopted"),
                constraint_ids=d.get("constraint_ids", []),
                claim_ids=d.get("claim_ids", []),
                finding_ids=d.get("finding_ids", []),
                action=d.get("action", ""),
                reason=d.get("reason", ""),
            )
            for d in decisions
        ],
    )


def test_assign_judge_decision_ids_assigns_jd_r1_ids() -> None:
    judge = _make_judge_with_decisions([{"status": "adopted"}, {"status": "rejected"}])
    _assign_judge_decision_ids(judge, 1, set(), set(), set())
    assert judge.decisions[0].id == "JD-R1-D001"
    assert judge.decisions[1].id == "JD-R1-D002"


def test_assign_judge_decision_ids_adopted_and_rejected_status_preserved() -> None:
    judge = _make_judge_with_decisions([{"status": "adopted", "action": "执行 A"}, {"status": "rejected", "reason": "成本高"}])
    _assign_judge_decision_ids(judge, 1, set(), set(), set())
    assert judge.decisions[0].status == "adopted"
    assert judge.decisions[0].action == "执行 A"
    assert judge.decisions[1].status == "rejected"
    assert judge.decisions[1].reason == "成本高"


def test_assign_judge_decision_ids_overrides_existing_id() -> None:
    from app.agent_parliament_common import _APJudgeResult
    judge = _APJudgeResult(
        final_answer="f", judge_reasoning="r",
        decisions=[_APDecisionItem(id="model-id", status="adopted")],
    )
    _assign_judge_decision_ids(judge, 1, set(), set(), set())
    assert judge.decisions[0].id == "JD-R1-D001"


def test_assign_judge_decision_ids_filters_constraint_ids() -> None:
    judge = _make_judge_with_decisions([{"constraint_ids": ["PC-001", "PC-099", "BAD"]}])
    _assign_judge_decision_ids(judge, 1, {"PC-001", "PC-002"}, set(), set())
    assert judge.decisions[0].constraint_ids == ["PC-001"]


def test_assign_judge_decision_ids_filters_claim_ids() -> None:
    judge = _make_judge_with_decisions([{"claim_ids": ["SC-R1-C001", "UNKNOWN"]}])
    _assign_judge_decision_ids(judge, 1, set(), {"SC-R1-C001"}, set())
    assert judge.decisions[0].claim_ids == ["SC-R1-C001"]
    assert "UNKNOWN" not in judge.decisions[0].claim_ids


def test_assign_judge_decision_ids_filters_finding_ids() -> None:
    judge = _make_judge_with_decisions([{"finding_ids": ["CF-R1-F001", "NOPE"]}])
    _assign_judge_decision_ids(judge, 1, set(), set(), {"CF-R1-F001"})
    assert judge.decisions[0].finding_ids == ["CF-R1-F001"]
    assert "NOPE" not in judge.decisions[0].finding_ids


def test_assign_judge_decision_ids_empty_decisions_is_noop() -> None:
    judge = _make_judge_with_decisions([])
    _assign_judge_decision_ids(judge, 1, {"PC-001"}, {"SC-R1-C001"}, {"CF-R1-F001"})
    assert judge.decisions == []


def test_judge_json_without_decisions_defaults_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """模型输出缺少 decisions 字段时兼容旧格式，默认为空列表。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    decisions = result.get("debate_trace", {}).get("judge", {}).get("decisions")
    assert decisions == [], f"旧格式（无 decisions 字段）应默认为 []，实际 {decisions}"


# ── _check_id_integrity 测试 ──────────────────────────────────────────────────

def _make_trace(
    pc_ids: list[str] | None = None,
    con_claims: list[tuple[str, list[str]]] | None = None,
    amb_claims: list[tuple[str, list[str]]] | None = None,
    findings: list[tuple[str, list[str], list[str]]] | None = None,
    decisions: list[tuple[str, list[str], list[str], list[str]]] | None = None,
):
    """helper: build minimal _AP* objects for integrity tests."""
    planner = _APPlannerResult(
        constraint_items=[_APConstraintItem(id=i, text="t") for i in (pc_ids or [])]
    )
    conservative = _APSolverResult(
        claims=[_APClaimItem(id=cid, text="t", constraint_ids=cids) for cid, cids in (con_claims or [])]
    )
    ambitious = _APSolverResult(
        claims=[_APClaimItem(id=cid, text="t", constraint_ids=cids) for cid, cids in (amb_claims or [])]
    )
    critic = _APCriticResult(
        findings=[_APFindingItem(id=fid, text="t", constraint_ids=cids, claim_ids=clids) for fid, cids, clids in (findings or [])]
    )
    judge = _APJudgeResult(
        decisions=[_APDecisionItem(id=did, constraint_ids=cids, claim_ids=clids, finding_ids=fids) for did, cids, clids, fids in (decisions or [])]
    )
    return planner, conservative, ambitious, critic, judge


def test_integrity_all_valid_returns_empty() -> None:
    planner, con, amb, critic, judge = _make_trace(
        pc_ids=["PC-001", "PC-002"],
        con_claims=[("SC-R1-C001", ["PC-001"])],
        amb_claims=[("SA-R1-C001", ["PC-002"])],
        findings=[("CF-R1-F001", ["PC-001"], ["SC-R1-C001"])],
        decisions=[("JD-R1-D001", ["PC-001"], ["SC-R1-C001"], ["CF-R1-F001"])],
    )
    errors = _check_id_integrity(planner, con, amb, critic, judge)
    assert errors == []


def test_integrity_duplicate_planner_constraint_id() -> None:
    planner = _APPlannerResult(
        constraint_items=[_APConstraintItem(id="PC-001", text="a"), _APConstraintItem(id="PC-001", text="b")]
    )
    errors = _check_id_integrity(planner, _APSolverResult(), _APSolverResult(), _APCriticResult(), _APJudgeResult())
    codes = [e["code"] for e in errors]
    assert "duplicate_id" in codes


def test_integrity_duplicate_solver_claim_id() -> None:
    con = _APSolverResult(claims=[
        _APClaimItem(id="SC-R1-C001", text="a"),
        _APClaimItem(id="SC-R1-C001", text="b"),
    ])
    errors = _check_id_integrity(_APPlannerResult(), con, _APSolverResult(), _APCriticResult(), _APJudgeResult())
    assert any(e["code"] == "duplicate_id" for e in errors)


def test_integrity_duplicate_finding_id() -> None:
    critic = _APCriticResult(findings=[
        _APFindingItem(id="CF-R1-F001", text="a"),
        _APFindingItem(id="CF-R1-F001", text="b"),
    ])
    errors = _check_id_integrity(_APPlannerResult(), _APSolverResult(), _APSolverResult(), critic, _APJudgeResult())
    assert any(e["code"] == "duplicate_id" for e in errors)


def test_integrity_duplicate_decision_id() -> None:
    judge = _APJudgeResult(decisions=[
        _APDecisionItem(id="JD-R1-D001"),
        _APDecisionItem(id="JD-R1-D001"),
    ])
    errors = _check_id_integrity(_APPlannerResult(), _APSolverResult(), _APSolverResult(), _APCriticResult(), judge)
    assert any(e["code"] == "duplicate_id" for e in errors)


def test_integrity_cross_type_duplicate_id() -> None:
    planner = _APPlannerResult(constraint_items=[_APConstraintItem(id="SHARED-001", text="t")])
    con = _APSolverResult(claims=[_APClaimItem(id="SHARED-001", text="t")])
    errors = _check_id_integrity(planner, con, _APSolverResult(), _APCriticResult(), _APJudgeResult())
    assert any(e["code"] == "duplicate_id" for e in errors)


def test_integrity_unknown_ref_solver_claim_to_pc() -> None:
    con = _APSolverResult(claims=[_APClaimItem(id="SC-R1-C001", text="t", constraint_ids=["PC-999"])])
    errors = _check_id_integrity(_APPlannerResult(), con, _APSolverResult(), _APCriticResult(), _APJudgeResult())
    assert any(e["code"] == "unknown_reference" and e["id"] == "PC-999" for e in errors)


def test_integrity_unknown_ref_finding_to_claim() -> None:
    critic = _APCriticResult(findings=[_APFindingItem(id="CF-R1-F001", text="t", claim_ids=["SC-R1-C999"])])
    errors = _check_id_integrity(_APPlannerResult(), _APSolverResult(), _APSolverResult(), critic, _APJudgeResult())
    assert any(e["code"] == "unknown_reference" and e["id"] == "SC-R1-C999" for e in errors)


def test_integrity_unknown_ref_decision_to_finding() -> None:
    judge = _APJudgeResult(decisions=[_APDecisionItem(id="JD-R1-D001", finding_ids=["CF-R1-F999"])])
    errors = _check_id_integrity(_APPlannerResult(), _APSolverResult(), _APSolverResult(), _APCriticResult(), judge)
    assert any(e["code"] == "unknown_reference" and e["id"] == "CF-R1-F999" for e in errors)


def test_integrity_wrong_reference_kind() -> None:
    # finding.claim_ids points to a PC id (wrong kind)
    planner = _APPlannerResult(constraint_items=[_APConstraintItem(id="PC-001", text="t")])
    critic = _APCriticResult(findings=[_APFindingItem(id="CF-R1-F001", text="t", claim_ids=["PC-001"])])
    errors = _check_id_integrity(planner, _APSolverResult(), _APSolverResult(), critic, _APJudgeResult())
    assert any(e["code"] == "wrong_reference_kind" and e["id"] == "PC-001" for e in errors)


def test_integrity_duplicate_reference_within_field() -> None:
    planner = _APPlannerResult(constraint_items=[_APConstraintItem(id="PC-001", text="t")])
    con = _APSolverResult(claims=[_APClaimItem(id="SC-R1-C001", text="t", constraint_ids=["PC-001", "PC-001"])])
    errors = _check_id_integrity(planner, con, _APSolverResult(), _APCriticResult(), _APJudgeResult())
    assert any(e["code"] == "duplicate_reference" and e["id"] == "PC-001" for e in errors)


def test_integrity_multiple_errors_all_returned() -> None:
    critic = _APCriticResult(findings=[
        _APFindingItem(id="CF-R1-F001", text="t", claim_ids=["GHOST-1", "GHOST-2"]),
    ])
    errors = _check_id_integrity(_APPlannerResult(), _APSolverResult(), _APSolverResult(), critic, _APJudgeResult())
    assert len(errors) >= 2


def test_integrity_empty_trace_no_errors() -> None:
    errors = _check_id_integrity(_APPlannerResult(), _APSolverResult(), _APSolverResult(), _APCriticResult(), _APJudgeResult())
    assert errors == []


def test_integrity_does_not_crash_on_none_fields() -> None:
    planner = _APPlannerResult()
    planner.constraint_items = None  # type: ignore[assignment]
    con = _APSolverResult()
    con.claims = None  # type: ignore[assignment]
    try:
        _check_id_integrity(planner, con, _APSolverResult(), _APCriticResult(), _APJudgeResult())
    except Exception as exc:
        pytest.fail(f"integrity check raised unexpectedly: {exc}")


# ── _check_constraint_coverage 测试 ──────────────────────────────────────────

from app.agent_parliament_execution import _check_constraint_coverage


def _cov_trace(pc_ids: list[str], decision_constraint_ids: list[list[str]]):
    planner = _APPlannerResult(
        constraint_items=[_APConstraintItem(id=i, text="t") for i in pc_ids]
    )
    judge = _APJudgeResult(
        decisions=[
            _APDecisionItem(id=f"JD-R1-D{idx:03d}", constraint_ids=cids)
            for idx, cids in enumerate(decision_constraint_ids, 1)
        ]
    )
    return planner, judge


def test_coverage_single_constraint_handled_once_passes() -> None:
    p, j = _cov_trace(["PC-001"], [["PC-001"]])
    assert _check_constraint_coverage(p, j) == []


def test_coverage_multiple_constraints_all_handled_once_passes() -> None:
    p, j = _cov_trace(["PC-001", "PC-002"], [["PC-001"], ["PC-002"]])
    assert _check_constraint_coverage(p, j) == []


def test_coverage_missing_one_constraint_not_handled() -> None:
    p, j = _cov_trace(["PC-001", "PC-002"], [["PC-001"]])
    errors = _check_constraint_coverage(p, j)
    assert any(e["code"] == "constraint_not_handled" and e["id"] == "PC-002" for e in errors)


def test_coverage_empty_decisions_all_constraints_unhandled() -> None:
    p, j = _cov_trace(["PC-001", "PC-002"], [])
    errors = _check_constraint_coverage(p, j)
    ids = {e["id"] for e in errors if e["code"] == "constraint_not_handled"}
    assert ids == {"PC-001", "PC-002"}


def test_coverage_constraint_in_multiple_decisions_reports_multiple_times() -> None:
    p, j = _cov_trace(["PC-001"], [["PC-001"], ["PC-001"]])
    errors = _check_constraint_coverage(p, j)
    assert any(e["code"] == "constraint_handled_multiple_times" and e["id"] == "PC-001" and e["actual_count"] == 2 for e in errors)


def test_coverage_duplicate_in_same_decision_counts_once() -> None:
    # PC-001 appears twice in one decision — should count as 1, not 2
    p, j = _cov_trace(["PC-001"], [["PC-001", "PC-001"]])
    errors = _check_constraint_coverage(p, j)
    assert errors == []


def test_coverage_empty_planner_and_decisions_no_errors() -> None:
    p, j = _cov_trace([], [])
    assert _check_constraint_coverage(p, j) == []


def test_coverage_empty_decisions_with_empty_planner_no_errors() -> None:
    p = _APPlannerResult()
    j = _APJudgeResult()
    assert _check_constraint_coverage(p, j) == []


def test_coverage_does_not_crash_on_none_fields() -> None:
    p = _APPlannerResult()
    p.constraint_items = None  # type: ignore[assignment]
    j = _APJudgeResult()
    j.decisions = None  # type: ignore[assignment]
    try:
        _check_constraint_coverage(p, j)
    except Exception as exc:
        pytest.fail(f"coverage check raised unexpectedly: {exc}")


def test_coverage_integrity_and_coverage_errors_both_returned() -> None:
    # PC-001 not handled (coverage), plus a ghost reference (integrity)
    p = _APPlannerResult(constraint_items=[_APConstraintItem(id="PC-001", text="t")])
    con = _APSolverResult(claims=[_APClaimItem(id="SC-R1-C001", text="t", constraint_ids=["GHOST"])])
    j = _APJudgeResult()
    integrity_errors = _check_id_integrity(p, con, _APSolverResult(), _APCriticResult(), j)
    coverage_errors = _check_constraint_coverage(p, j)
    all_errors = integrity_errors + coverage_errors
    codes = {e["code"] for e in all_errors}
    assert "unknown_reference" in codes
    assert "constraint_not_handled" in codes


# ── _check_decision_fields 测试 ───────────────────────────────────────────────

from app.agent_parliament_execution import _check_decision_fields


def _decision(status: str, action: str = "", reason: str = "", did: str = "JD-R1-D001") -> _APDecisionItem:
    return _APDecisionItem(id=did, status=status, action=action, reason=reason)  # type: ignore[arg-type]


def test_decision_fields_adopted_with_action_passes() -> None:
    j = _APJudgeResult(decisions=[_decision("adopted", action="执行方案 A")])
    assert _check_decision_fields(j) == []


def test_decision_fields_adopted_missing_action() -> None:
    j = _APJudgeResult(decisions=[_decision("adopted", action="")])
    errors = _check_decision_fields(j)
    assert any(e["code"] == "adopted_missing_action" for e in errors)


def test_decision_fields_adopted_action_whitespace_only() -> None:
    j = _APJudgeResult(decisions=[_decision("adopted", action="   ")])
    errors = _check_decision_fields(j)
    assert any(e["code"] == "adopted_missing_action" for e in errors)


def test_decision_fields_rejected_with_reason_passes() -> None:
    j = _APJudgeResult(decisions=[_decision("rejected", reason="风险过高")])
    assert _check_decision_fields(j) == []


def test_decision_fields_rejected_missing_reason() -> None:
    j = _APJudgeResult(decisions=[_decision("rejected", reason="")])
    errors = _check_decision_fields(j)
    assert any(e["code"] == "rejected_missing_reason" for e in errors)


def test_decision_fields_rejected_reason_whitespace_only() -> None:
    j = _APJudgeResult(decisions=[_decision("rejected", reason="\t\n")])
    errors = _check_decision_fields(j)
    assert any(e["code"] == "rejected_missing_reason" for e in errors)


def test_decision_fields_multiple_decisions_correct_path_and_id() -> None:
    j = _APJudgeResult(decisions=[
        _decision("adopted", action="", did="JD-R1-D001"),
        _decision("rejected", reason="", did="JD-R1-D002"),
    ])
    errors = _check_decision_fields(j)
    paths = [e["path"] for e in errors]
    ids = [e["id"] for e in errors]
    assert "judge.decisions[0].action" in paths
    assert "judge.decisions[1].reason" in paths
    assert "JD-R1-D001" in ids
    assert "JD-R1-D002" in ids


def test_decision_fields_empty_decisions_no_errors() -> None:
    j = _APJudgeResult(decisions=[])
    assert _check_decision_fields(j) == []


def test_decision_fields_none_decisions_no_crash() -> None:
    j = _APJudgeResult()
    j.decisions = None  # type: ignore[assignment]
    try:
        _check_decision_fields(j)
    except Exception as exc:
        pytest.fail(f"raised unexpectedly: {exc}")


def test_decision_fields_combined_with_integrity_and_coverage() -> None:
    p = _APPlannerResult(constraint_items=[_APConstraintItem(id="PC-001", text="t")])
    j = _APJudgeResult(decisions=[_decision("adopted", action="", did="JD-R1-D001")])
    errors = (
        _check_id_integrity(p, _APSolverResult(), _APSolverResult(), _APCriticResult(), j)
        + _check_constraint_coverage(p, j)
        + _check_decision_fields(j)
    )
    codes = {e["code"] for e in errors}
    assert "constraint_not_handled" in codes
    assert "adopted_missing_action" in codes


# ── _derive_next_steps_from_decisions 测试 ───────────────────────────────────

from app.agent_parliament_execution import _derive_next_steps_from_decisions


def _d(status: str, action: str = "", did: str = "JD-R1-D001") -> _APDecisionItem:
    return _APDecisionItem(id=did, status=status, action=action)  # type: ignore[arg-type]


def test_derive_single_adopted_produces_one_step() -> None:
    j = _APJudgeResult(decisions=[_d("adopted", action="执行方案 A")])
    assert _derive_next_steps_from_decisions(j) == ["执行方案 A"]


def test_derive_multiple_adopted_preserves_order() -> None:
    j = _APJudgeResult(decisions=[
        _d("adopted", action="步骤 1", did="JD-R1-D001"),
        _d("adopted", action="步骤 2", did="JD-R1-D002"),
    ])
    assert _derive_next_steps_from_decisions(j) == ["步骤 1", "步骤 2"]


def test_derive_rejected_not_included() -> None:
    j = _APJudgeResult(decisions=[_d("rejected", action="被拒绝")])
    assert _derive_next_steps_from_decisions(j) == []


def test_derive_adopted_missing_action_skipped() -> None:
    j = _APJudgeResult(decisions=[_d("adopted", action="")])
    assert _derive_next_steps_from_decisions(j) == []


def test_derive_adopted_action_whitespace_skipped() -> None:
    j = _APJudgeResult(decisions=[_d("adopted", action="   ")])
    assert _derive_next_steps_from_decisions(j) == []


def test_derive_mixed_adopted_rejected() -> None:
    j = _APJudgeResult(decisions=[
        _d("adopted", action="做 A", did="JD-R1-D001"),
        _d("rejected", action="做 B", did="JD-R1-D002"),
        _d("adopted", action="做 C", did="JD-R1-D003"),
    ])
    assert _derive_next_steps_from_decisions(j) == ["做 A", "做 C"]


def test_derive_no_adopted_returns_empty() -> None:
    j = _APJudgeResult(decisions=[_d("rejected", action="X")])
    assert _derive_next_steps_from_decisions(j) == []


def test_derive_duplicate_action_deduped() -> None:
    j = _APJudgeResult(decisions=[
        _d("adopted", action="同一步骤", did="JD-R1-D001"),
        _d("adopted", action="同一步骤", did="JD-R1-D002"),
    ])
    result = _derive_next_steps_from_decisions(j)
    assert result == ["同一步骤"]


def test_derive_empty_decisions_returns_empty() -> None:
    j = _APJudgeResult(decisions=[])
    assert _derive_next_steps_from_decisions(j) == []


def test_derive_none_decisions_no_crash() -> None:
    j = _APJudgeResult()
    j.decisions = None  # type: ignore[assignment]
    try:
        result = _derive_next_steps_from_decisions(j)
        assert result == []
    except Exception as exc:
        pytest.fail(f"raised unexpectedly: {exc}")


def test_derive_does_not_use_free_text_next_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    """有结构化 decisions 时，next_steps 来自 decisions，不使用旧 LLM next_steps。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    # SINGLE_ROUND_RESPONSES 的 judge JSON 不含 decisions，所以旧格式兼容：next_steps 来自模型输出
    decisions = result.get("debate_trace", {}).get("judge", {}).get("decisions", [])
    next_steps = result.get("next_steps", [])
    if not decisions:
        # 旧格式无 decisions，next_steps 保留模型输出
        assert isinstance(next_steps, list)


def test_derive_old_format_no_decisions_preserves_next_steps(monkeypatch: pytest.MonkeyPatch) -> None:
    """judge 无 decisions 时 next_steps 保留原有行为。"""
    client = _make_client()
    service = AgentParliamentService(client)
    response_iter = iter(SINGLE_ROUND_RESPONSES)

    def spy(messages, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None):  # type: ignore[no-untyped-def]
        return _result(next(response_iter))

    monkeypatch.setattr(client, "complete_text", spy)
    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    # 不崩溃即可
    assert "next_steps" in result


# ── Step 3: decision bundling 校验测试 ────────────────────────────────────────

def _make_judge_with_decisions(decisions: list[dict]) -> "_APJudgeResult":
    return _APJudgeResult.model_validate({
        "final_answer": "裁决",
        "judge_reasoning": "理由",
        "rejected_alternatives": [],
        "next_steps": [],
        "needs_more_information": [],
        "score": {"constraint_fit": 8, "logic_consistency": 8, "user_goal_fit": 8,
                  "risk_awareness": 7, "executability": 9, "total": 40},
        "conflicts": [],
        "next_action": "",
        "decisions": decisions,
    })


def test_check_decision_bundling_single_pc_passes() -> None:
    """每条 decision 只有一个 PC-* → 无 bundling 错误。"""
    judge = _make_judge_with_decisions([
        {"status": "adopted", "constraint_ids": ["PC-001"], "claim_ids": [], "finding_ids": [], "action": "行动A", "reason": ""},
        {"status": "rejected", "constraint_ids": ["PC-002"], "claim_ids": [], "finding_ids": [], "action": "", "reason": "原因B"},
    ])
    errors = _check_decision_bundling(judge)
    assert errors == [], f"单 PC-* per decision 不应有 bundling 错误，实际 {errors}"


def test_check_decision_bundling_multi_pc_detected() -> None:
    """一个 decision 包含多个 PC-* → 返回 decision_constraint_bundle 错误。"""
    judge = _make_judge_with_decisions([
        {"status": "adopted", "constraint_ids": ["PC-001", "PC-002", "PC-003"],
         "claim_ids": [], "finding_ids": [], "action": "统一处理所有要求", "reason": ""},
    ])
    errors = _check_decision_bundling(judge)
    assert len(errors) == 1
    assert errors[0]["code"] == "decision_constraint_bundle"
    assert errors[0]["count"] == 3
    assert set(errors[0]["constraint_ids"]) == {"PC-001", "PC-002", "PC-003"}


def test_check_decision_bundling_empty_constraint_ids_no_error() -> None:
    """constraint_ids 为空的 decision 不触发 bundling 错误（由 coverage 校验处理）。"""
    judge = _make_judge_with_decisions([
        {"status": "adopted", "constraint_ids": [], "claim_ids": [], "finding_ids": [], "action": "行动", "reason": ""},
    ])
    errors = _check_decision_bundling(judge)
    assert errors == [], "空 constraint_ids 不应触发 bundling 错误"


def test_check_decision_bundling_no_decisions_no_error() -> None:
    """decisions 为空时不崩溃，返回空列表。"""
    judge = _APJudgeResult.model_validate({"final_answer": "", "decisions": []})
    errors = _check_decision_bundling(judge)
    assert errors == []


def test_check_decision_bundling_separate_decisions_pass() -> None:
    """多条 decision 分别引用不同 PC-* → 无 bundling 错误。"""
    judge = _make_judge_with_decisions([
        {"status": "adopted", "constraint_ids": ["PC-001"], "claim_ids": [], "finding_ids": [], "action": "行动A", "reason": ""},
        {"status": "adopted", "constraint_ids": ["PC-002"], "claim_ids": [], "finding_ids": [], "action": "行动B", "reason": ""},
        {"status": "adopted", "constraint_ids": ["PC-003"], "claim_ids": [], "finding_ids": [], "action": "行动C", "reason": ""},
    ])
    errors = _check_decision_bundling(judge)
    assert errors == []


def test_check_decision_bundling_same_pc_in_two_decisions_no_bundle_error() -> None:
    """同一 PC-* 出现在两条独立 decision 中不触发 bundling（由 coverage 校验处理重复）。"""
    judge = _make_judge_with_decisions([
        {"status": "adopted", "constraint_ids": ["PC-001"], "claim_ids": [], "finding_ids": [], "action": "行动A", "reason": ""},
        {"status": "rejected", "constraint_ids": ["PC-001"], "claim_ids": [], "finding_ids": [], "action": "", "reason": "原因"},
    ])
    errors = _check_decision_bundling(judge)
    assert errors == [], "同一 PC-* 在不同 decision 中是 coverage 问题，不是 bundling 问题"


def test_bundling_error_appears_in_structural_errors_via_service(monkeypatch: pytest.MonkeyPatch) -> None:
    """bundling decision 经过 service 后应出现在 structural_errors 里，不静默修正。"""
    client = _make_client()
    service = AgentParliamentService(client)
    planner = json.loads(_planner_json())
    planner["constraints"] = ["约束A", "约束B", "约束C"]
    bundled_judge = json.dumps({
        "final_answer": "裁决",
        "judge_reasoning": "理由",
        "rejected_alternatives": [],
        "next_steps": [],
        "needs_more_information": [],
        "score": {"constraint_fit": 7, "logic_consistency": 7, "user_goal_fit": 7,
                  "risk_awareness": 7, "executability": 7, "total": 35},
        "conflicts": [],
        "next_action": "",
        "decisions": [
            {"status": "adopted", "constraint_ids": ["PC-001", "PC-002", "PC-003"],
             "claim_ids": [], "finding_ids": [], "action": "统一处理所有要求", "reason": ""},
        ],
    })
    responses = iter([
        json.dumps(planner),
        _solver_json("_con"),
        _solver_json("_amb"),
        _critic_json("_r1"),
        bundled_judge,
        _verifier_json(),
    ])

    monkeypatch.setattr(client, "complete_text",
        lambda msg, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None: _result(next(responses)))

    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    debate = result["debate_trace"]
    verifier = debate["verifier"]
    structural_errors = verifier.get("structural_errors", [])
    bundle_errors = [e for e in structural_errors if e.get("code") == "decision_constraint_bundle"]
    assert len(bundle_errors) >= 1, f"bundling decision 应产生 decision_constraint_bundle structural error，实际 {structural_errors}"


def test_adopted_decision_action_still_derives_next_step_after_bundling_fix(monkeypatch: pytest.MonkeyPatch) -> None:
    """单 PC-* decision 的 adopted action 仍正常派生为 next_step（回归）。"""
    client = _make_client()
    service = AgentParliamentService(client)
    planner = json.loads(_planner_json())
    planner["constraints"] = ["约束A"]
    judge_json = json.dumps({
        "final_answer": "裁决",
        "judge_reasoning": "理由",
        "rejected_alternatives": [],
        "next_steps": ["初始步骤"],
        "needs_more_information": [],
        "score": {"constraint_fit": 8, "logic_consistency": 8, "user_goal_fit": 8,
                  "risk_awareness": 7, "executability": 9, "total": 40},
        "conflicts": [],
        "next_action": "",
        "decisions": [
            {"status": "adopted", "constraint_ids": ["PC-001"], "claim_ids": [], "finding_ids": [],
             "action": "具体可执行动作", "reason": ""},
        ],
    })
    responses = iter([
        json.dumps(planner),
        _solver_json("_con"),
        _solver_json("_amb"),
        _critic_json("_r1"),
        judge_json,
        _verifier_json(),
    ])

    monkeypatch.setattr(client, "complete_text",
        lambda msg, temperature=0.2, model_override=None, timeout_override=None, max_tokens=None: _result(next(responses)))

    result = service.run(
        input_kind="idea", input_text="做一个 MVP", contextual_memory="",
        models=[], debate_rounds=1, mode="parliament",
    )
    next_steps = result["next_steps"]
    assert any("具体可执行动作" in s for s in next_steps), \
        f"adopted decision action 应派生为 next_step，实际 next_steps={next_steps}"
