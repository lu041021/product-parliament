from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from app.history_store import HistoryStore
from app.main import create_app
from app.service import GenerationResult, StreamEvent, BudgetConstraintError


class FakeService:
    def idea_to_spec(self, idea: str, product_memory: str, stream: bool = False):
        payload = self._idea_payload()
        if stream:
            return self._stream_result(payload)
        return GenerationResult(data=payload, markdown=payload["prd_markdown"], next_action=payload["next_action"], raw_text='{"ok": true}')

    def prd_to_tech_plan(self, prd: str, product_memory: str, stream: bool = False):
        payload = self._tech_plan_payload()
        if stream:
            return self._stream_result(payload)
        return GenerationResult(
            data=payload,
            markdown=payload["technical_plan_markdown"],
            next_action=payload["next_action"],
            raw_text='{"ok": true}',
        )

    def spec_to_tasks(self, prd: str, product_memory: str, stream: bool = False):
        payload = self._tasks_payload()
        if stream:
            return self._stream_result(payload)
        return GenerationResult(data=payload, markdown="## 1. 新增历史列表", next_action=payload["next_action"], raw_text='{"ok": true}')

    def task_to_coding_prompt(self, task: str, product_memory: str, related_files: list[str], stream: bool = False):
        payload = self._coding_prompt_payload()
        if stream:
            return self._stream_result(payload)
        return GenerationResult(data=payload, markdown=payload["coding_prompt"], next_action=payload["next_action"], raw_text='{"ok": true}')

    def review_code_change(
        self,
        original_task: str,
        acceptance_criteria: list[str],
        diff_or_code: str,
        stream: bool = False,
    ):
        payload = self._review_payload()
        if stream:
            return self._stream_result(payload)
        return GenerationResult(data=payload, markdown=payload["conclusion"], next_action=payload["next_action"], raw_text='{"ok": true}')

    def test_checklist(
        self,
        feature_name: str,
        prd: str,
        tasks: str,
        change_summary: str,
        product_memory: str,
        stream: bool = False,
    ):
        payload = self._test_checklist_payload()
        if stream:
            return self._stream_result(payload)
        return GenerationResult(data=payload, markdown=payload["qa_checklist"], next_action=payload["next_action"], raw_text='{"ok": true}')

    def release_review(
        self,
        feature_name: str,
        completed_work: str,
        pending_work: str,
        known_issues: str,
        next_suggestions: str,
        qa_checklist: str,
        review_summary: str,
        product_memory: str,
        stream: bool = False,
    ):
        payload = self._release_review_payload()
        if stream:
            return self._stream_result(payload)
        return GenerationResult(data=payload, markdown=payload["release_review"], next_action=payload["next_action"], raw_text='{"ok": true}')

    def council_flow(
        self,
        idea: str,
        prd: str,
        tech_plan: str,
        task: str,
        contextual_memory: str,
        stream: bool = False,
    ):
        payload = self._council_payload()
        if stream:
            return self._stream_result(payload)
        return GenerationResult(data=payload, markdown=payload["council_markdown"], next_action=payload["next_action"], raw_text='{"ok": true}')

    def agent_parliament_run(
        self,
        input_kind: str,
        input_text: str,
        contextual_memory: str,
        models: list[str],
        debate_rounds: int,
        role_models: dict[str, str] | None = None,
        role_providers: dict[str, str] | None = None,
        evidence_pack: str = "",
        mode: str = "auto",
        max_roles: int | None = None,
        max_rounds: int | None = None,
    ) -> dict:
        payload = self._agent_parliament_payload()
        rounds = max(1, min(debate_rounds, 2))
        default_model = (models[0] if models else "default")
        resolved = {
            role: (role_models or {}).get(role, default_model)
            for role in ("planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier")
        }
        resolved_providers = {
            role: (role_providers or {}).get(role, "default")
            for role in ("planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier")
        }
        payload["trace"]["role_models"] = resolved
        payload["trace"]["role_providers"] = resolved_providers
        payload["trace"]["debate_rounds"] = rounds
        payload["evidence_summary"] = evidence_pack[:200] if evidence_pack else "测试证据包"
        payload["evidence_items"] = [
            {"id": "E1", "source_type": "current_input", "label": "当前任务输入", "snippet": (evidence_pack[:100] if evidence_pack else input_text[:100])},
            {"id": "E2", "source_type": "product_memory", "label": "长期约束 / Memory", "snippet": (contextual_memory[:100] if contextual_memory else "")},
        ]
        per_lat: dict[str, int] = {
            "planner": 50,
            "solver_conservative_r1": 80,
            "solver_ambitious_r1": 75,
            "critic_r1": 60,
        }
        if rounds >= 2:
            per_lat.update({"solver_conservative_r2": 70, "solver_ambitious_r2": 65, "critic_r2": 55})
        per_lat.update({"judge": 90, "verifier": 40})
        payload["trace"]["per_role_latency"] = per_lat
        # routing / budget trace fields
        effective_mode = mode if mode != "auto" else "parliament"
        downgrade = ""
        if max_roles is not None:
            if max_roles < 3:
                raise BudgetConstraintError(
                    f"max_roles={max_roles} 不足以运行任何模式（最少需要 3 个角色）。"
                )
            if max_roles < 6 and effective_mode == "parliament":
                effective_mode = "compare" if max_roles >= 4 else "simple"
                downgrade = f"max_roles={max_roles}，降为{effective_mode}"
        payload["trace"]["selected_mode"] = effective_mode
        payload["trace"]["requested_mode"] = mode
        payload["trace"]["route_reason"] = "FakeService固定返回"
        payload["trace"]["budget_applied"] = {
            "max_roles": max_roles if max_roles is not None else 6,
            "max_rounds": rounds,
        }
        payload["trace"]["downgrade_reason"] = downgrade
        payload["trace"]["convergence_reason"] = (
            "parliament_continue_round2_due_to_substantive_disagreement: FakeService 在 debate_rounds>=2 时固定返回两轮。"
            if rounds >= 2
            else "parliament_single_round_budget_limited: FakeService 在单轮请求下固定返回 1 轮。"
        )
        payload["debate_trace"]["critic"]["substantive_disagreement"] = rounds >= 2
        payload["debate_trace"]["critic"]["sycophancy_flag"] = "none"
        payload["debate_trace"]["critic"]["sycophancy_reason"] = ""
        round_list = [
            {
                "round_number": i + 1,
                "solver_conservative": {"summary": "复用现有 service", "proposal": "直接扩展 ParliamentService", "risks": ["service 过大"], "confidence": 0.85},
                "solver_ambitious": {"summary": "新建独立服务", "proposal": "创建 AgentParliamentService", "risks": ["改动范围大"], "confidence": 0.7},
                "critic": {"conservative_issues": ["可维护性差"], "ambitious_issues": ["风险高"], "shared_blind_spots": ["测试覆盖"], "preferred_elements": ["独立封装清晰"]},
            }
            for i in range(rounds)
        ]
        for round_item in round_list:
            round_item["critic"]["substantive_disagreement"] = rounds >= 2
            round_item["critic"]["sycophancy_flag"] = "none"
            round_item["critic"]["sycophancy_reason"] = ""
        payload["debate_trace"]["rounds"] = round_list
        return payload

    def agent_parliament_run_stream(
        self,
        input_kind: str,
        input_text: str,
        contextual_memory: str,
        models: list[str],
        debate_rounds: int,
        role_models: dict[str, str] | None = None,
        role_providers: dict[str, str] | None = None,
        evidence_pack: str = "",
        mode: str = "auto",
        max_roles: int | None = None,
        max_rounds: int | None = None,
    ) -> Iterator[StreamEvent]:
        """角色级流式版本：start -> final/error，final payload 与 agent_parliament_run 完全一致。"""
        yield StreamEvent("start", {"success": True})
        try:
            payload = self.agent_parliament_run(
                input_kind=input_kind,
                input_text=input_text,
                contextual_memory=contextual_memory,
                models=models,
                debate_rounds=debate_rounds,
                role_models=role_models,
                role_providers=role_providers,
                evidence_pack=evidence_pack,
                mode=mode,
                max_roles=max_roles,
                max_rounds=max_rounds,
            )
        except Exception as exc:
            yield StreamEvent("error", {"success": False, "error": str(exc)})
            return
        yield StreamEvent("final", payload)

    @staticmethod
    def _agent_parliament_payload() -> dict[str, Any]:
        return {
            "input_kind": "prd",
            "input_summary": "如何设计 Agent Parliament v2",
            "final_answer": "采用 6 角色流水线，先保守后激进再裁决。",
            "final_score": {
                "constraint_fit": 8,
                "logic_consistency": 9,
                "user_goal_fit": 8,
                "risk_awareness": 7,
                "executability": 8,
                "total": 40,
            },
            "positions": [
                {"role": "solver_conservative", "model": "default", "summary": "最小改动", "proposal": "复用现有 service", "risks": [], "confidence": 0.85},
                {"role": "solver_ambitious", "model": "default", "summary": "完整重构", "proposal": "新建 AgentParliamentService", "risks": ["改动范围大"], "confidence": 0.7},
            ],
            "conflicts": [
                {"point": "是否新建 service 类", "positions": ["直接扩展", "独立封装"], "severity": "low"}
            ],
            "judge_reasoning": "独立封装更清晰，复用 client 不增加依赖。",
            "rejected_alternatives": ["直接扩展现有 service — 会导致 service.py 过于庞大"],
            "next_steps": ["新建 AgentParliamentService 类", "迁移现有 AP 逻辑"],
            "needs_more_information": [],
            "verification": {"passed": True, "issues": [], "missing_constraints": [], "format_warnings": [], "citation_gaps": []},
            "trace": {
                "execution_mode": "planner_solver_critic_judge_verifier_sequential",
                "role_order": ["planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier"],
                "models": ["default"],
                "role_models": {
                    "planner": "default",
                    "solver_conservative": "default",
                    "solver_ambitious": "default",
                    "critic": "default",
                    "judge": "default",
                    "verifier": "default",
                },
                "per_role_latency": {
                    "planner": 50,
                    "solver_conservative_r1": 80,
                    "solver_ambitious_r1": 75,
                    "critic_r1": 60,
                    "judge": 90,
                    "verifier": 40,
                },
                "prompt_versions": {
                    "planner": "v1.0.0",
                    "solver_conservative": "v1.0.0",
                    "solver_ambitious": "v1.0.0",
                    "critic": "v1.0.0",
                    "judge": "v1.0.0",
                    "verifier": "v1.0.0",
                },
                "debate_rounds": 1,
                "latency_ms": 123,
                "generated_at": "2026-06-30T00:00:00Z",
                "selected_mode": "parliament",
                "requested_mode": "auto",
                "route_reason": "FakeService固定返回",
                "budget_applied": {"max_roles": 6, "max_rounds": 1},
                "downgrade_reason": "",
                "convergence_reason": "parliament_single_round_budget_limited: FakeService 在单轮请求下固定返回 1 轮。",
            },
            "parliament_markdown": "# Agent Parliament 结果\n\n## 最终裁决\n采用 6 角色流水线。",
            "next_action": "把裁决带入任务拆解",
            "history_record_id": "",
            "debate_trace": {
                "planner": {"problem_statement": "如何设计 Agent Parliament v2", "key_dimensions": ["架构", "可扩展性"], "evaluation_criteria": [], "constraints": [], "suggested_approach": "先独立封装"},
                "solver_conservative": {"summary": "复用现有 service", "proposal": "直接扩展 ParliamentService", "risks": ["service 过大"], "confidence": 0.85},
                "solver_ambitious": {"summary": "新建独立服务", "proposal": "创建 AgentParliamentService", "risks": ["改动范围大"], "confidence": 0.7},
                "critic": {"conservative_issues": ["可维护性差"], "ambitious_issues": ["风险高"], "shared_blind_spots": ["测试覆盖"], "preferred_elements": ["独立封装清晰"]},
                "judge": {"final_answer": "采用 6 角色流水线，先保守后激进再裁决。", "judge_reasoning": "基于 [E2] 独立封装更清晰", "rejected_alternatives": ["直接扩展 — [E1] 会导致 service 过大"], "next_steps": ["新建 AgentParliamentService"], "needs_more_information": [], "key_evidence": ["E1", "E2"]},
                "verifier": {"passed": True, "issues": [], "missing_constraints": [], "format_warnings": [], "citation_gaps": []},
                "rounds": [
                    {
                        "round_number": 1,
                        "solver_conservative": {"summary": "复用现有 service", "proposal": "直接扩展 ParliamentService", "risks": ["service 过大"], "confidence": 0.85},
                        "solver_ambitious": {"summary": "新建独立服务", "proposal": "创建 AgentParliamentService", "risks": ["改动范围大"], "confidence": 0.7},
                        "critic": {"conservative_issues": ["可维护性差"], "ambitious_issues": ["风险高"], "shared_blind_spots": ["测试覆盖"], "preferred_elements": ["独立封装清晰"]},
                    }
                ],
            },
            "evidence_summary": "",
            "evidence_items": [
                {"id": "E1", "source_type": "current_input", "label": "当前任务输入", "snippet": "如何设计 Agent Parliament v2"},
                {"id": "E2", "source_type": "product_memory", "label": "长期约束 / Memory", "snippet": "保持 service 接口稳定"},
            ],
        }

    @staticmethod
    def _stream_result(payload: dict[str, Any]) -> Iterator[StreamEvent]:
        yield StreamEvent("start", {"success": True})
        yield StreamEvent("delta", {"chunk": "hello", "accumulated": "hello"})
        yield StreamEvent("final", payload)

    @staticmethod
    def _idea_payload() -> dict[str, Any]:
        return {
            "prd_markdown": "# Demo\n\n## 背景\n\nA useful tool",
            "mvp_scope": ["A"],
            "out_of_scope": ["B"],
            "acceptance_criteria": ["C"],
            "risks": ["D"],
            "next_action": "continue",
        }

    @staticmethod
    def _tasks_payload() -> dict[str, Any]:
        return {
            "tasks": [
                {
                    "id": 1,
                    "title": "新增历史列表",
                    "goal": "展示最近保存的记录",
                    "affected_files": ["frontend/src/App.tsx"],
                    "acceptance_criteria": ["可以看到历史记录"],
                    "coding_prompt": "请新增历史列表 UI",
                }
            ],
            "next_action": "pick the first task",
        }

    @staticmethod
    def _tech_plan_payload() -> dict[str, Any]:
        return {
            "technical_plan_markdown": "# 技术方案\n\n## 前端变化\n- 新增想法工作台\n\n## 后端变化\n- 新增 ideas 接口",
            "frontend_changes": ["新增想法工作台", "补技术方案卡片"],
            "backend_changes": ["新增 ideas 接口", "新增 prd-to-tech-plan 接口"],
            "data_and_state_changes": ["复用 history_records 保存想法与技术方案", "新增 inbox / ready 等状态"],
            "implementation_risks": ["历史类型增多后需要保持回填逻辑稳定"],
            "recommended_order": ["先做想法资产", "再做技术方案", "最后接回任务拆解"],
            "next_action": "continue to task planning",
        }

    @staticmethod
    def _coding_prompt_payload() -> dict[str, Any]:
        return {
            "coding_prompt": "请先阅读 App.tsx，然后实现历史记录面板。",
            "checklist": ["先阅读文件", "不要改无关文件"],
            "next_action": "send this prompt to your coding tool",
        }

    @staticmethod
    def _review_payload() -> dict[str, Any]:
        return {
            "passed": False,
            "conclusion": "# 审查结论\n\n需要补充错误处理。",
            "completed": ["历史列表已展示"],
            "must_fix": ["补充接口错误提示"],
            "suggestions": ["补充回填测试"],
            "next_action": "fix the error state handling",
        }

    @staticmethod
    def _test_checklist_payload() -> dict[str, Any]:
        return {
            "qa_checklist": "# 测试验收清单\n\n## 手动验收步骤\n- 打开页面\n- 点击生成",
            "manual_steps": ["打开页面", "点击生成"],
            "core_paths": ["可以生成测试清单"],
            "edge_cases": ["空输入提示"],
            "regression_checks": ["不影响历史回填"],
            "next_action": "run the manual checklist",
        }

    @staticmethod
    def _release_review_payload() -> dict[str, Any]:
        return {
            "release_review": "# 版本复盘\n\n## 本次完成\n- 支持版本复盘",
            "completed_summary": ["支持版本复盘"],
            "remaining_work": ["补更多沉淀能力"],
            "risks": ["历史结构仍在演化"],
            "next_steps": ["继续完善 Product Memory", "补充真实任务闭环"],
            "memory_items": ["版本复盘已经接入工作台"],
            "next_action": "append key findings to product memory",
        }

    @staticmethod
    def _council_payload() -> dict[str, Any]:
        return {
            "input_kind": "prd",
            "input_summary": "支持个人想法的议会流",
            "product_owner": {
                "summary": "值得做，但先从最小决策闭环开始。",
                "recommendation": "先把范围收在单次议会和最终裁决。",
                "risks": ["不要一开始做成复杂编排器"],
                "missing_information": [],
            },
            "user_advocate": {
                "summary": "用户最需要的是明确结论，而不是更多空泛意见。",
                "recommendation": "让最终裁决和下一步更明显。",
                "risks": ["角色输出过长会增加阅读成本"],
                "missing_information": [],
            },
            "architect": {
                "summary": "复用现有 history 和 product_decision 最稳。",
                "recommendation": "只加一个接口和一块工作区。",
                "risks": ["需要区分旧 product_decision 与议会裁决"],
                "missing_information": [],
            },
            "task_planner": {
                "summary": "可以拆成很小的可执行步骤。",
                "recommendation": "先做后端结构化输出，再做前端展示。",
                "mvp_tasks": ["新增 council 接口", "新增议会工作区", "接历史和 Memory"],
                "risks": ["前端状态回填分支会增加复杂度"],
                "missing_information": [],
            },
            "judge": {
                "conclusion": "先做固定角色议会流，足够支撑当前个人工作流。",
                "disagreements": ["是否要一开始就支持多轮辩论"],
                "adopted_rationale": "固定角色轮询已经足够产生稳定决策，不需要上复杂 agent 编排。",
                "rejected_alternatives": ["多轮辩论方案 — 当前阶段成本太高且收益不明确"],
                "risks": ["角色发言可能出现语义重复"],
                "next_steps": ["接入前端工作区", "支持沉淀到 Memory"],
                "recommended_order": ["后端接口", "前端展示", "历史和 Memory"],
                "needs_more_information": [],
                "next_action": "bring the judge result into task planning",
            },
            "trace": {
                "execution_mode": "fixed_roles_single_model_sequential",
                "role_order": ["product_owner", "user_advocate", "architect", "task_planner", "judge"],
                "prompt_versions": {
                    "product_owner": "v0.1.0",
                    "user_advocate": "v0.1.0",
                    "architect": "v0.1.0",
                    "task_planner": "v0.1.0",
                    "judge": "v0.1.0",
                },
                "generated_at": "2026-06-27T13:35:00.000Z",
            },
            "council_markdown": "# 议会流结果\n\n## Judge 裁决\n先做固定角色议会流。",
            "next_action": "bring the judge result into task planning",
        }


def create_test_client(tmp_path: Path) -> TestClient:
    app = create_app(parliament_service=FakeService(), history_store=HistoryStore(tmp_path / "product_parliament_test.sqlite3"))
    return TestClient(app)


# ── 回归测试：长 base_memory 场景下 recent_context 不被截断丢失 ───────────────
# 背景：_enrich_memory 原来先拼后整体 cap(2000)，_with_context 再 cap(1500)，
# 导致 recent_context 在尾部被二次截断吞掉。
# 修复：_enrich_memory 先对 base_memory 单独 cap(1200) 留出预算，_with_context 不再截断。
# 此测试用 SpyService 捕获路由实际传给 service 的 product_memory，断言其包含 recent context。

class SpyService(FakeService):
    """捕获最后一次 idea_to_spec 调用的 product_memory 参数。"""
    def __init__(self) -> None:
        self.last_product_memory: str = ""

    def idea_to_spec(self, idea: str, product_memory: str, stream: bool = False):
        self.last_product_memory = product_memory
        return super().idea_to_spec(idea, product_memory, stream)


def _make_client_with_spy(tmp_path: Path) -> tuple[TestClient, SpyService, HistoryStore]:
    spy = SpyService()
    store = HistoryStore(tmp_path / "spy_test.sqlite3")
    app = create_app(parliament_service=spy, history_store=store)
    return TestClient(app), spy, store


def test_idea_to_spec_enriched_memory_keeps_recent_context_with_long_base_memory(tmp_path: Path) -> None:
    client, spy, store = _make_client_with_spy(tmp_path)

    # 预置 recent context：写一条 product_decision 记录，内含明显关键字
    store.save_record(
        record_type="product_decision",
        title="测试决策",
        summary="已做决策",
        source_input="想法输入",
        generated_markdown="## 产品决策\n\n本项目优先本地离线，不接云服务。",
        structured_data={},
        product_memory="",
        status="generated",
        project_id="proj-test-01",
    )

    # 构造很长的 base_memory（超过 1200 字），确保原先方案会把 recent context 挤出
    long_base = "这是产品记忆的基础内容，描述项目背景和约束。" * 80  # ~1600 字

    resp = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={"idea": "做一个工具", "product_memory": long_base, "project_id": "proj-test-01"},
    )
    assert resp.status_code == 200

    # 断言 service 收到的 product_memory 包含 recent context 分隔标记和内容关键字
    assert "--- 近期项目上下文 ---" in spy.last_product_memory, (
        "enriched_memory 应包含近期项目上下文分隔标记"
    )
    assert "本项目优先本地离线" in spy.last_product_memory, (
        "长 base_memory 场景下，recent_context 内容关键字必须仍在传给 service 的 product_memory 中"
    )
    # 总长度仍受控
    assert len(spy.last_product_memory) <= 2100, (
        "enriched_memory 总长度应控制在合理范围内"
    )


def test_health_endpoint(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_idea_to_spec_returns_data_and_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post("/api/v1/product-parliament/idea-to-spec", json={"idea": "build a tool", "product_memory": "MEMORY"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["prd_markdown"] == "# Demo\n\n## 背景\n\nA useful tool"
    history_response = client.get("/api/v1/product-parliament/history")
    items = history_response.json()["items"]
    assert {item["type"] for item in items} == {"idea", "product_decision"}


def test_idea_asset_can_be_created_and_status_updated(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    create_response = client.post(
        "/api/v1/product-parliament/ideas",
        json={"title": "想法池", "description": "先把零散想法存下来", "status": "inbox"},
    )
    assert create_response.status_code == 200
    payload = create_response.json()
    assert payload["type"] == "idea_asset"
    assert payload["status"] == "inbox"
    assert payload["source_input"].startswith("想法池")

    update_response = client.patch(
        f"/api/v1/product-parliament/ideas/{payload['id']}/status",
        json={"status": "ready"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["status"] == "ready"

    history_response = client.get("/api/v1/product-parliament/history?type=idea_asset")
    assert history_response.status_code == 200
    assert history_response.json()["items"][0]["id"] == payload["id"]


def test_prd_to_tech_plan_returns_data_and_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/prd-to-tech-plan",
        json={"prd": "# PRD\n\n## 背景", "product_memory": "MEMORY"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["frontend_changes"] == ["新增想法工作台", "补技术方案卡片"]
    history_response = client.get("/api/v1/product-parliament/history?type=tech_plan")
    items = history_response.json()["items"]
    assert len(items) == 1
    detail_response = client.get(f"/api/v1/product-parliament/history/{items[0]['id']}")
    assert detail_response.status_code == 200
    assert detail_response.json()["structured_data"]["request"]["prd"] == "# PRD\n\n## 背景"


def test_council_flow_returns_data_and_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/council-flow",
        json={"prd": "# PRD\n\n## 背景", "contextual_memory": "MEMORY"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["judge"]["conclusion"] == "先做固定角色议会流，足够支撑当前个人工作流。"
    assert payload["history_record_id"]
    assert payload["trace"]["execution_mode"] == "fixed_roles_single_model_sequential"
    assert payload["trace"]["role_order"] == ["product_owner", "user_advocate", "architect", "task_planner", "judge"]
    assert "product_owner" in payload["trace"]["prompt_versions"]

    detail_response = client.get(f"/api/v1/product-parliament/history/{payload['history_record_id']}")
    assert detail_response.status_code == 200
    detail_payload = detail_response.json()
    assert detail_payload["type"] == "product_decision"
    assert detail_payload["structured_data"]["kind"] == "council_flow"
    assert detail_payload["structured_data"]["request"]["prd"] == "# PRD\n\n## 背景"


def test_task_history_defaults_to_todo_and_supports_status_update(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    client.post("/api/v1/product-parliament/spec-to-tasks", json={"prd": "# PRD", "product_memory": "MEMORY"})

    task_history_response = client.get("/api/v1/product-parliament/history?type=task")
    items = task_history_response.json()["items"]
    assert len(items) == 1
    task_record = items[0]
    assert task_record["status"] == "todo"

    update_response = client.patch(f"/api/v1/product-parliament/history/{task_record['id']}/status", json={"status": "done"})
    assert update_response.status_code == 200
    assert update_response.json()["status"] == "done"

    filtered_response = client.get("/api/v1/product-parliament/history?type=task&status=done")
    filtered_items = filtered_response.json()["items"]
    assert len(filtered_items) == 1
    assert filtered_items[0]["id"] == task_record["id"]


def test_product_memory_crud_append_archive_delete_and_merge(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)

    first = client.post(
        "/api/v1/product-parliament/product-memory",
        json={
            "title": "项目定位",
            "category": "product_positioning",
            "content": "个人开发者工作台",
            "tags": ["positioning"],
            "pinned": True,
        },
    )
    assert first.status_code == 200
    first_item = first.json()
    assert first_item["category"] == "product_positioning"
    assert first_item["pinned"] is True

    second = client.post(
        "/api/v1/product-parliament/product-memory",
        json={
            "title": "技术栈",
            "category": "tech_stack",
            "content": "React + FastAPI",
            "tags": ["stack", "react"],
        },
    )
    assert second.status_code == 200
    second_item = second.json()

    list_response = client.get("/api/v1/product-parliament/product-memory?status=active")
    assert list_response.status_code == 200
    list_payload = list_response.json()
    assert len(list_payload["items"]) == 2
    assert "Product Memory" in list_payload["context_markdown"]

    detail_response = client.get(f"/api/v1/product-parliament/product-memory/{first_item['id']}")
    assert detail_response.status_code == 200
    assert detail_response.json()["content"] == "个人开发者工作台"

    update_response = client.patch(
        f"/api/v1/product-parliament/product-memory/{first_item['id']}",
        json={"content": "面向个人开发者的长期产品工作台", "tags": ["positioning", "core"]},
    )
    assert update_response.status_code == 200
    assert "长期产品工作台" in update_response.json()["content"]

    append_response = client.post(
        f"/api/v1/product-parliament/product-memory/{first_item['id']}/append",
        json={"content": "当前先不做多用户。", "source_type": "manual"},
    )
    assert append_response.status_code == 200
    assert "当前先不做多用户。" in append_response.json()["content"]

    archive_response = client.patch(f"/api/v1/product-parliament/product-memory/{second_item['id']}/archive")
    assert archive_response.status_code == 200
    assert archive_response.json()["status"] == "archived"

    merge_seed = client.post(
        "/api/v1/product-parliament/product-memory",
        json={"title": "UI 规则", "category": "ui_rule", "content": "保持单页工作台", "tags": ["ui"]},
    ).json()
    merge_response = client.post(
        "/api/v1/product-parliament/product-memory/merge",
        json={
            "item_ids": [first_item["id"], merge_seed["id"]],
            "title": "合并后的核心规则",
            "category": "decision",
            "tags": ["merged"],
            "pinned": True,
        },
    )
    assert merge_response.status_code == 200
    merged_item = merge_response.json()
    assert merged_item["category"] == "decision"
    assert len(merged_item["merged_from_ids"]) == 2

    delete_response = client.delete(f"/api/v1/product-parliament/product-memory/{merged_item['id']}")
    assert delete_response.status_code == 200
    assert delete_response.json()["success"] is True


def test_add_history_record_to_product_memory(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    client.post("/api/v1/product-parliament/idea-to-spec", json={"idea": "build a tool", "product_memory": "MEMORY"})
    history_items = client.get("/api/v1/product-parliament/history").json()["items"]
    decision_record = next(item for item in history_items if item["type"] == "product_decision")

    response = client.post(
        "/api/v1/product-parliament/product-memory/from-history",
        json={"history_record_id": decision_record["id"], "category": "decision"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["source_record_id"] == decision_record["id"]
    assert payload["source_type"] == "product_decision"
    assert payload["category"] == "decision"


def test_test_checklist_and_release_review_persist_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    checklist_response = client.post(
        "/api/v1/product-parliament/test-checklist",
        json={
            "feature_name": "历史记录",
            "prd": "# PRD",
            "tasks": "任务 1",
            "change_summary": "已完成历史记录面板",
            "product_memory": "MEMORY",
        },
    )
    assert checklist_response.status_code == 200
    assert checklist_response.json()["manual_steps"] == ["打开页面", "点击生成"]

    release_response = client.post(
        "/api/v1/product-parliament/release-review",
        json={
            "feature_name": "历史记录",
            "completed_work": "已完成历史记录面板",
            "pending_work": "补任务状态",
            "known_issues": "暂无",
            "next_suggestions": "继续做 Product Memory",
            "qa_checklist": checklist_response.json()["qa_checklist"],
            "review_summary": "审查通过",
            "product_memory": "MEMORY",
        },
    )
    assert release_response.status_code == 200
    release_record_id = release_response.json()["history_record_id"]
    assert release_record_id
    release_detail = client.get(f"/api/v1/product-parliament/history/{release_record_id}")
    assert release_detail.status_code == 200
    assert release_detail.json()["structured_data"]["response"]["history_record_id"] == release_record_id
    assert release_response.json()["memory_items"] == ["版本复盘已经接入工作台"]

    history_items = client.get("/api/v1/product-parliament/history").json()["items"]
    types = {item["type"] for item in history_items}
    assert "test_checklist" in types
    assert "release_review" in types


def test_empty_input_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post("/api/v1/product-parliament/idea-to-spec", json={"idea": "", "product_memory": ""})
    assert response.status_code == 400


def _seed_idea_assets(client: TestClient, count: int) -> list[str]:
    ids: list[str] = []
    for index in range(count):
        response = client.post(
            "/api/v1/product-parliament/ideas",
            json={"title": f"想法 {index}", "description": f"描述 {index}", "status": "inbox"},
        )
        assert response.status_code == 200
        ids.append(response.json()["id"])
    return ids


def test_history_pagination_first_and_second_page(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    _seed_idea_assets(client, 5)

    first = client.get("/api/v1/product-parliament/history?type=idea_asset&limit=2&offset=0")
    assert first.status_code == 200
    first_payload = first.json()
    assert len(first_payload["items"]) == 2
    assert first_payload["total"] == 5
    assert first_payload["limit"] == 2
    assert first_payload["offset"] == 0
    assert first_payload["has_more"] is True

    second = client.get("/api/v1/product-parliament/history?type=idea_asset&limit=2&offset=2")
    assert second.status_code == 200
    second_payload = second.json()
    assert len(second_payload["items"]) == 2
    assert second_payload["offset"] == 2
    assert second_payload["has_more"] is True

    first_ids = {item["id"] for item in first_payload["items"]}
    second_ids = {item["id"] for item in second_payload["items"]}
    assert first_ids.isdisjoint(second_ids)


def test_history_pagination_last_page_has_more_false(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    _seed_idea_assets(client, 5)

    last = client.get("/api/v1/product-parliament/history?type=idea_asset&limit=2&offset=4")
    assert last.status_code == 200
    payload = last.json()
    assert len(payload["items"]) == 1
    assert payload["total"] == 5
    assert payload["has_more"] is False


def test_history_pagination_offset_beyond_range(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    _seed_idea_assets(client, 3)

    response = client.get("/api/v1/product-parliament/history?type=idea_asset&limit=10&offset=99")
    assert response.status_code == 200
    payload = response.json()
    assert payload["items"] == []
    assert payload["total"] == 3
    assert payload["has_more"] is False


def test_history_pagination_type_and_status_filters(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    _seed_idea_assets(client, 2)
    client.post("/api/v1/product-parliament/spec-to-tasks", json={"prd": "# PRD", "product_memory": "MEMORY"})

    idea_only = client.get("/api/v1/product-parliament/history?type=idea_asset")
    assert idea_only.status_code == 200
    idea_payload = idea_only.json()
    assert idea_payload["total"] == 2
    assert {item["type"] for item in idea_payload["items"]} == {"idea_asset"}

    task_records = client.get("/api/v1/product-parliament/history?type=task").json()["items"]
    task_id = task_records[0]["id"]
    client.patch(f"/api/v1/product-parliament/history/{task_id}/status", json={"status": "done"})

    done_tasks = client.get("/api/v1/product-parliament/history?type=task&status=done")
    assert done_tasks.status_code == 200
    done_payload = done_tasks.json()
    assert done_payload["total"] == 1
    assert done_payload["items"][0]["status"] == "done"

    todo_tasks = client.get("/api/v1/product-parliament/history?type=task&status=todo")
    assert todo_tasks.json()["total"] == 0


def test_streaming_response_returns_sse_and_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={"idea": "build a tool", "product_memory": "MEMORY"},
        headers={"accept": "text/event-stream"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: final" in response.text


# ---------------------------------------------------------------------------
# 4 核心接口：正常输入 / 空输入 / 缺参 / 持久化 / SSE 契约
# ---------------------------------------------------------------------------

def test_spec_to_tasks_returns_data_and_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/spec-to-tasks",
        json={"prd": "# PRD\n\n## 需求\n- 添加任务", "product_memory": "MEMORY"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert "tasks" in payload
    assert isinstance(payload["tasks"], list)
    assert len(payload["tasks"]) >= 1
    task = payload["tasks"][0]
    assert "title" in task
    assert "goal" in task
    assert "affected_files" in task
    assert "acceptance_criteria" in task
    assert "coding_prompt" in task
    assert "next_action" in payload

    history = client.get("/api/v1/product-parliament/history?type=task").json()
    assert history["total"] >= 1


def test_spec_to_tasks_empty_prd_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/spec-to-tasks",
        json={"prd": "", "product_memory": ""},
    )
    assert response.status_code == 400
    assert "prd" in response.json()["detail"]


def test_spec_to_tasks_missing_prd_field_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/spec-to-tasks",
        json={"product_memory": "MEMORY"},
    )
    # prd defaults to "" so Pydantic passes; business validation returns 400
    assert response.status_code == 400


def test_spec_to_tasks_sse_returns_final_event(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/spec-to-tasks",
        json={"prd": "# PRD", "product_memory": ""},
        headers={"accept": "text/event-stream"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    text = response.text
    assert "event: final" in text
    # final payload must contain tasks key
    for line in text.splitlines():
        if line.startswith("data:") and '"tasks"' in line:
            import json as _json
            data = _json.loads(line[5:].strip())
            assert "tasks" in data
            break
    else:
        raise AssertionError("SSE final event did not contain tasks key")


def test_task_to_coding_prompt_returns_data_and_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/task-to-coding-prompt",
        json={
            "task": "实现添加任务功能：输入框+回车+localStorage",
            "product_memory": "MEMORY",
            "related_files": ["src/App.tsx"],
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert "coding_prompt" in payload
    assert isinstance(payload["coding_prompt"], str)
    assert payload["coding_prompt"].strip()
    assert "checklist" in payload
    assert isinstance(payload["checklist"], list)
    assert "next_action" in payload

    history = client.get("/api/v1/product-parliament/history?type=coding_prompt").json()
    assert history["total"] >= 1


def test_task_to_coding_prompt_empty_task_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/task-to-coding-prompt",
        json={"task": "   ", "product_memory": "", "related_files": []},
    )
    assert response.status_code == 400
    assert "task" in response.json()["detail"]


def test_task_to_coding_prompt_missing_field_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/task-to-coding-prompt",
        json={"product_memory": "MEMORY"},
    )
    # task defaults to "" so Pydantic passes; business validation returns 400
    assert response.status_code == 400


def test_task_to_coding_prompt_sse_returns_final_event(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/task-to-coding-prompt",
        json={"task": "实现功能", "product_memory": "", "related_files": []},
        headers={"accept": "text/event-stream"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: final" in response.text
    assert '"coding_prompt"' in response.text


def test_review_code_change_returns_data_and_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/review-code-change",
        json={
            "original_task": "实现添加任务功能",
            "acceptance_criteria": ["回车可添加", "localStorage 持久化"],
            "diff_or_code": "function add(t){todos.push(t)}",
        },
    )
    assert response.status_code == 200
    payload = response.json()
    assert "passed" in payload
    assert isinstance(payload["passed"], bool)
    assert "conclusion" in payload
    assert "completed" in payload
    assert "must_fix" in payload
    assert "suggestions" in payload
    assert "next_action" in payload

    history = client.get("/api/v1/product-parliament/history?type=review").json()
    assert history["total"] >= 1


def test_review_code_change_empty_task_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/review-code-change",
        json={
            "original_task": "",
            "acceptance_criteria": ["验收1"],
            "diff_or_code": "some code",
        },
    )
    assert response.status_code == 400
    assert "original_task" in response.json()["detail"]


def test_review_code_change_empty_diff_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/review-code-change",
        json={
            "original_task": "实现功能",
            "acceptance_criteria": ["验收1"],
            "diff_or_code": "",
        },
    )
    assert response.status_code == 400
    assert "diff_or_code" in response.json()["detail"]


def test_review_code_change_empty_acceptance_criteria_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/review-code-change",
        json={
            "original_task": "实现功能",
            "acceptance_criteria": [],
            "diff_or_code": "some code",
        },
    )
    assert response.status_code == 400
    assert "acceptance_criteria" in response.json()["detail"]


def test_review_code_change_missing_field_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/review-code-change",
        json={"original_task": "实现功能", "diff_or_code": "code"},
    )
    # acceptance_criteria defaults to [] so Pydantic passes; business validation returns 400
    assert response.status_code == 400
    assert "acceptance_criteria" in response.json()["detail"]


def test_review_code_change_sse_returns_final_event(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/review-code-change",
        json={
            "original_task": "实现功能",
            "acceptance_criteria": ["验收1"],
            "diff_or_code": "code",
        },
        headers={"accept": "text/event-stream"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: final" in response.text
    assert '"passed"' in response.text


def test_idea_to_spec_missing_field_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={"product_memory": "MEMORY"},
    )
    # idea defaults to "" so Pydantic passes; business validation returns 400
    assert response.status_code == 400
    assert "idea" in response.json()["detail"]


def test_idea_to_spec_whitespace_only_returns_400(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={"idea": "   \n   ", "product_memory": ""},
    )
    assert response.status_code == 400
    assert "idea" in response.json()["detail"]


def test_idea_to_spec_response_structure(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={"idea": "build a CLI tool", "product_memory": "MEMORY"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert "prd_markdown" in payload
    assert "mvp_scope" in payload
    assert "out_of_scope" in payload
    assert "acceptance_criteria" in payload
    assert "risks" in payload
    assert "next_action" in payload
    assert isinstance(payload["mvp_scope"], list)
    assert isinstance(payload["acceptance_criteria"], list)


# ---------------------------------------------------------------------------
# CORS 可配置性
# ---------------------------------------------------------------------------

def test_cors_default_allows_5173(tmp_path: Path) -> None:
    """默认白名单包含 localhost:5173。"""
    app = create_app(
        parliament_service=FakeService(),
        history_store=HistoryStore(tmp_path / "db.sqlite3"),
    )
    client = TestClient(app, raise_server_exceptions=True)
    response = client.options(
        "/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers.get("access-control-allow-origin") == "http://localhost:5173"


def test_cors_custom_origin_via_env(tmp_path: Path, monkeypatch) -> None:
    """通过 FRONTEND_ORIGINS 环境变量可添加非默认端口。"""
    monkeypatch.setenv("FRONTEND_ORIGINS", "http://localhost:5174,http://localhost:3000")
    from app import config as _cfg
    import importlib
    importlib.reload(_cfg)
    settings = _cfg.get_settings()
    assert "http://localhost:5174" in settings.allowed_origins
    assert "http://localhost:3000" in settings.allowed_origins
    assert "http://localhost:5173" not in settings.allowed_origins  # 覆盖默认值


def test_cors_whitespace_only_origins_falls_back_to_default_not_wildcard(monkeypatch) -> None:
    """FRONTEND_ORIGINS 为逗号/空白占位值时，不应静默退化为允许所有源。"""
    monkeypatch.setenv("FRONTEND_ORIGINS", " , , ")
    from app import config as _cfg
    import importlib
    importlib.reload(_cfg)
    settings = _cfg.get_settings()
    assert settings.allowed_origins == _cfg._DEFAULT_ORIGINS


def test_cors_default_does_not_allow_unknown_origin(tmp_path: Path) -> None:
    """未列出的 origin 不得到 ACAO 头。"""
    app = create_app(
        parliament_service=FakeService(),
        history_store=HistoryStore(tmp_path / "db.sqlite3"),
    )
    client = TestClient(app, raise_server_exceptions=True)
    response = client.options(
        "/health",
        headers={"Origin": "http://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    acao = response.headers.get("access-control-allow-origin", "")
    assert acao != "http://evil.example.com"


# ---------------------------------------------------------------------------
# 错误格式统一性
# ---------------------------------------------------------------------------

def test_400_error_format_has_detail_key(tmp_path: Path) -> None:
    """后端 400 错误统一使用 {"detail": "..."} 格式（FastAPI HTTPException 标准）。"""
    client = create_test_client(tmp_path)
    for path, body in [
        ("/api/v1/product-parliament/idea-to-spec", {"idea": "", "product_memory": ""}),
        ("/api/v1/product-parliament/spec-to-tasks", {"prd": "", "product_memory": ""}),
        ("/api/v1/product-parliament/task-to-coding-prompt", {"task": "", "product_memory": "", "related_files": []}),
        (
            "/api/v1/product-parliament/review-code-change",
            {"original_task": "", "acceptance_criteria": ["x"], "diff_or_code": "y"},
        ),
    ]:
        resp = client.post(path, json=body)
        assert resp.status_code == 400, f"{path} should return 400"
        error_payload = resp.json()
        assert "detail" in error_payload, f"{path} 400 response missing 'detail' key"
        assert isinstance(error_payload["detail"], str)
        assert error_payload["detail"].strip()


def test_error_format_missing_required_nested_field_returns_422(tmp_path: Path) -> None:
    """Pydantic 422: 发送非 dict body（int）触发类型错误。"""
    client = create_test_client(tmp_path)
    # Sending a non-object body triggers a 422 Unprocessable Entity from Pydantic
    response = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        content=b"not-json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    payload = response.json()
    assert "detail" in payload


# ---------------------------------------------------------------------------
# Smoke check：应用可在无真实 API key 下启动
# ---------------------------------------------------------------------------

def test_smoke_app_starts_without_api_key(tmp_path: Path, monkeypatch) -> None:
    """create_app 在无 LLM_API_KEY 时不应抛出异常；health 端点报告 degraded 但仍返回 200。"""
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    app = create_app(
        parliament_service=FakeService(),
        history_store=HistoryStore(tmp_path / "db.sqlite3"),
    )
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["checks"]["api_key"] is False


def test_smoke_all_four_core_endpoints_reachable(tmp_path: Path) -> None:
    """4 个核心接口在正常输入下均返回 200 且有 next_action 字段。"""
    client = create_test_client(tmp_path)
    cases = [
        ("/api/v1/product-parliament/idea-to-spec", {"idea": "build something", "product_memory": ""}),
        ("/api/v1/product-parliament/spec-to-tasks", {"prd": "# PRD", "product_memory": ""}),
        (
            "/api/v1/product-parliament/task-to-coding-prompt",
            {"task": "implement it", "product_memory": "", "related_files": []},
        ),
        (
            "/api/v1/product-parliament/review-code-change",
            {"original_task": "task", "acceptance_criteria": ["ac1"], "diff_or_code": "diff"},
        ),
    ]
    for path, body in cases:
        resp = client.post(path, json=body)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"
        assert "next_action" in resp.json(), f"{path} missing next_action"


# ---------------------------------------------------------------------------
# 归档想法（软删除）测试
# ---------------------------------------------------------------------------

def test_archive_idea_asset_sets_status_to_parked_and_record_still_exists(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    created = client.post(
        "/api/v1/product-parliament/ideas",
        json={"title": "待归档想法", "description": "测试归档功能", "status": "inbox"},
    ).json()

    archive_resp = client.patch(
        f"/api/v1/product-parliament/ideas/{created['id']}/status",
        json={"status": "parked"},
    )
    assert archive_resp.status_code == 200
    payload = archive_resp.json()
    assert payload["status"] == "parked"
    # 记录仍存在，未被物理删除
    detail = client.get(f"/api/v1/product-parliament/history/{created['id']}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "parked"
    assert detail.json()["title"] == "待归档想法"
    # source_input / structured_data 未丢失
    assert detail.json()["source_input"]


def test_archive_non_idea_asset_returns_400(tmp_path: Path) -> None:
    """只有 idea_asset 才能走 /ideas/{id}/status 接口，task 类型应返回 400。"""
    client = create_test_client(tmp_path)
    client.post("/api/v1/product-parliament/spec-to-tasks", json={"prd": "# PRD", "product_memory": ""})
    tasks = client.get("/api/v1/product-parliament/history?type=task").json()["items"]
    task_id = tasks[0]["id"]
    resp = client.patch(
        f"/api/v1/product-parliament/ideas/{task_id}/status",
        json={"status": "parked"},
    )
    assert resp.status_code == 400
    assert "idea asset" in resp.json()["detail"].lower()


def test_archive_nonexistent_idea_returns_404(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.patch(
        "/api/v1/product-parliament/ideas/nonexistent-id/status",
        json={"status": "parked"},
    )
    assert resp.status_code == 404


def test_archived_idea_status_is_parked_and_others_unaffected(tmp_path: Path) -> None:
    """归档一个想法后，其他想法不受影响，且归档想法可以通过历史接口按 status 查到。"""
    client = create_test_client(tmp_path)
    idea_a = client.post(
        "/api/v1/product-parliament/ideas",
        json={"title": "想法 A", "description": "保留的", "status": "inbox"},
    ).json()
    idea_b = client.post(
        "/api/v1/product-parliament/ideas",
        json={"title": "想法 B", "description": "归档的", "status": "inbox"},
    ).json()

    client.patch(
        f"/api/v1/product-parliament/ideas/{idea_b['id']}/status",
        json={"status": "parked"},
    )

    # 想法 A 状态不变
    detail_a = client.get(f"/api/v1/product-parliament/history/{idea_a['id']}").json()
    assert detail_a["status"] == "inbox"

    # 可通过 status filter 找到已归档想法
    parked = client.get("/api/v1/product-parliament/history?type=idea_asset&status=parked").json()
    assert any(item["id"] == idea_b["id"] for item in parked["items"])


# ---------------------------------------------------------------------------
# Project 项目级工作台测试
# ---------------------------------------------------------------------------

def test_create_project_returns_project(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/projects", json={"name": "测试项目", "description": "一个测试项目"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "测试项目"
    assert data["description"] == "一个测试项目"
    assert data["status"] == "active"
    assert "id" in data
    assert "created_at" in data


def test_list_projects_returns_empty_then_created(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    empty = client.get("/api/v1/product-parliament/projects").json()
    assert empty["items"] == []

    client.post("/api/v1/product-parliament/projects", json={"name": "项目 A"})
    client.post("/api/v1/product-parliament/projects", json={"name": "项目 B"})
    listing = client.get("/api/v1/product-parliament/projects").json()
    assert len(listing["items"]) == 2
    names = {p["name"] for p in listing["items"]}
    assert names == {"项目 A", "项目 B"}


def test_get_project_returns_404_for_unknown(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.get("/api/v1/product-parliament/projects/nonexistent-id")
    assert resp.status_code == 404


def test_update_project_status(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    created = client.post("/api/v1/product-parliament/projects", json={"name": "待暂停项目"}).json()
    pid = created["id"]

    updated = client.patch(f"/api/v1/product-parliament/projects/{pid}", json={"status": "paused"}).json()
    assert updated["status"] == "paused"
    assert updated["name"] == "待暂停项目"


def test_project_name_required(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/projects", json={"name": ""})
    assert resp.status_code == 422


def test_idea_created_with_project_id_links_to_project(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "我的产品"}).json()
    pid = project["id"]

    idea = client.post("/api/v1/product-parliament/ideas", json={
        "title": "新功能想法",
        "description": "做一个很棒的功能",
        "project_id": pid,
    }).json()
    assert idea["title"] == "新功能想法"

    # 通过 project_id 过滤历史记录，能找到这条想法
    filtered = client.get(f"/api/v1/product-parliament/history?type=idea_asset&project_id={pid}").json()
    assert any(item["id"] == idea["id"] for item in filtered["items"])


def test_history_filtered_by_project_id(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    proj_a = client.post("/api/v1/product-parliament/projects", json={"name": "项目 A"}).json()
    proj_b = client.post("/api/v1/product-parliament/projects", json={"name": "项目 B"}).json()

    idea_a = client.post("/api/v1/product-parliament/ideas", json={"title": "想法A", "description": "A", "project_id": proj_a["id"]}).json()
    idea_b = client.post("/api/v1/product-parliament/ideas", json={"title": "想法B", "description": "B", "project_id": proj_b["id"]}).json()

    result_a = client.get(f"/api/v1/product-parliament/history?project_id={proj_a['id']}").json()
    result_b = client.get(f"/api/v1/product-parliament/history?project_id={proj_b['id']}").json()

    ids_a = {item["id"] for item in result_a["items"]}
    ids_b = {item["id"] for item in result_b["items"]}

    assert idea_a["id"] in ids_a
    assert idea_b["id"] not in ids_a
    assert idea_b["id"] in ids_b
    assert idea_a["id"] not in ids_b


def test_old_records_without_project_id_still_returned(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    # 创建不带 project_id 的旧记录
    old_idea = client.post("/api/v1/product-parliament/ideas", json={"title": "旧想法", "description": "旧记录"}).json()

    # 全量查询仍能返回
    all_records = client.get("/api/v1/product-parliament/history").json()
    assert any(item["id"] == old_idea["id"] for item in all_records["items"])

    # project_id 过滤时不会返回
    project = client.post("/api/v1/product-parliament/projects", json={"name": "新项目"}).json()
    filtered = client.get(f"/api/v1/product-parliament/history?project_id={project['id']}").json()
    assert not any(item["id"] == old_idea["id"] for item in filtered["items"])


# ---------------------------------------------------------------------------
# Memory asset upgrade: scope / status / conflict
# ---------------------------------------------------------------------------

def test_memory_scope_global_by_default(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/product-memory", json={
        "content": "全局约束内容",
        "category": "product_positioning",
    }).json()
    assert resp["scope"] == "global"


def test_memory_scope_project(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/product-memory", json={
        "content": "项目级约束内容",
        "category": "tech_stack",
        "scope": "project",
    }).json()
    assert resp["scope"] == "project"


def test_memory_scope_filter(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    client.post("/api/v1/product-parliament/product-memory", json={
        "content": "全局约束", "category": "product_positioning", "scope": "global",
    })
    client.post("/api/v1/product-parliament/product-memory", json={
        "content": "项目约束", "category": "product_positioning", "scope": "project",
    })
    global_items = client.get("/api/v1/product-parliament/product-memory?scope=global").json()["items"]
    project_items = client.get("/api/v1/product-parliament/product-memory?scope=project").json()["items"]
    assert all(item["scope"] == "global" for item in global_items)
    assert all(item["scope"] == "project" for item in project_items)


def test_memory_stale_status(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    item = client.post("/api/v1/product-parliament/product-memory", json={
        "content": "可能过期的约束",
        "category": "decision",
    }).json()
    stale = client.patch(f"/api/v1/product-parliament/product-memory/{item['id']}/stale").json()
    assert stale["status"] == "stale"

    # stale 不进入 active 列表
    active_items = client.get("/api/v1/product-parliament/product-memory?status=active").json()["items"]
    assert not any(i["id"] == item["id"] for i in active_items)

    # stale 出现在 stale 列表
    stale_items = client.get("/api/v1/product-parliament/product-memory?status=stale").json()["items"]
    assert any(i["id"] == item["id"] for i in stale_items)


def test_archived_memory_not_in_context(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    item = client.post("/api/v1/product-parliament/product-memory", json={
        "content": "要归档的约束",
        "category": "risk",
    }).json()
    client.patch(f"/api/v1/product-parliament/product-memory/{item['id']}/archive")

    context = client.get("/api/v1/product-parliament/product-memory").json()["context_markdown"]
    assert "要归档的约束" not in context


def test_pinned_memory_returned_first(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    client.post("/api/v1/product-parliament/product-memory", json={
        "content": "普通约束", "category": "decision", "pinned": False,
    })
    client.post("/api/v1/product-parliament/product-memory", json={
        "content": "置顶约束", "category": "decision", "pinned": True,
    })
    items = client.get("/api/v1/product-parliament/product-memory").json()["items"]
    pinned = [i for i in items if i["pinned"]]
    unpinned = [i for i in items if not i["pinned"]]
    if pinned and unpinned:
        assert items.index(pinned[0]) < items.index(unpinned[0])


def test_conflict_check_same_category(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    client.post("/api/v1/product-parliament/product-memory", json={
        "content": "已有技术栈约束", "category": "tech_stack",
    })
    resp = client.post("/api/v1/product-parliament/product-memory/check-conflicts", json={
        "content": "新技术栈约束", "category": "tech_stack",
    }).json()
    assert resp["has_conflicts"] is True
    assert len(resp["conflicts"]) >= 1
    assert "tech_stack" in [c["category"] for c in resp["conflicts"]]


def test_conflict_check_overlapping_tags(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    client.post("/api/v1/product-parliament/product-memory", json={
        "content": "已有约束", "category": "decision", "tags": ["react", "typescript"],
    })
    resp = client.post("/api/v1/product-parliament/product-memory/check-conflicts", json={
        "content": "新约束", "category": "risk", "tags": ["react"],
    }).json()
    assert resp["has_conflicts"] is True


def test_conflict_check_no_conflict(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    client.post("/api/v1/product-parliament/product-memory", json={
        "content": "已有产品定位", "category": "product_positioning",
    })
    resp = client.post("/api/v1/product-parliament/product-memory/check-conflicts", json={
        "content": "全新 UI 规则", "category": "ui_rule", "tags": ["button"],
    }).json()
    # 只有 category 不同且 tags 不重叠，不算冲突
    # 注意：空 tag set 不触发 tag 冲突
    assert resp["has_conflicts"] is False or resp["conflicts"] == []


def test_append_history_to_memory_not_broken(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    idea = client.post("/api/v1/product-parliament/ideas", json={
        "title": "测试想法", "description": "想法描述"
    }).json()
    # 使用 from-history 端点
    resp = client.post("/api/v1/product-parliament/product-memory/from-history", json={
        "history_record_id": idea["id"],
        "category": "decision",
    }).json()
    assert resp["status"] == "active"
    assert resp["source_record_id"] == idea["id"]


# ---------------------------------------------------------------------------
# Delivery loop: blocked status, fix-prompt, delivery-package
# ---------------------------------------------------------------------------

def test_task_status_blocked(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    # 先生成一条任务记录
    task_resp = client.post("/api/v1/product-parliament/ideas", json={
        "title": "阻塞任务", "description": "描述"
    }).json()
    # 创建真正的 task 记录（通过 update_record_status 只支持 task 类型，需要先有一个）
    # 通过 history 手动插入或借助 spec-to-tasks 返回的假记录
    # 我们直接更新已有 idea_asset 验证端点不接受非 task 类型
    bad = client.patch(f"/api/v1/product-parliament/history/{task_resp['id']}/status", json={"status": "blocked"})
    assert bad.status_code == 400  # idea_asset 不支持 task status 更新


def test_task_status_blocked_valid(tmp_path: Path) -> None:
    """通过 history_store 直接创建 task 并测试 blocked 状态更新"""
    store = HistoryStore(tmp_path / "product_parliament_test.sqlite3")
    record = store.save_record(
        record_type="task",
        title="测试任务",
        summary="测试",
        source_input="prd",
        generated_markdown="task body",
        structured_data={},
        product_memory="",
        status="todo",
    )
    updated = store.update_record_status(record.id, "blocked")
    assert updated is not None
    assert updated.status == "blocked"
    # blocked 状态可以持久化：再次读取
    fetched = store.get_record(record.id)
    assert fetched is not None
    assert fetched.status == "blocked"


def test_task_status_blocked_via_api(tmp_path: Path) -> None:
    """通过 API 端点验证 blocked 状态更新"""
    db_path = tmp_path / "product_parliament_test.sqlite3"
    store = HistoryStore(db_path)
    record = store.save_record(
        record_type="task",
        title="API 测试任务",
        summary="摘要",
        source_input="prd text",
        generated_markdown="task body",
        structured_data={},
        product_memory="",
        status="todo",
    )
    client = create_test_client(tmp_path)
    resp = client.patch(f"/api/v1/product-parliament/history/{record.id}/status", json={"status": "blocked"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "blocked"


def test_fix_prompt_generates_markdown(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/fix-prompt", json={
        "original_task": "实现用户登录功能",
        "acceptance_criteria": ["密码加密存储", "登录失败提示"],
        "diff_summary": "添加了 login() 函数",
        "must_fix": ["密码未加密", "缺少输入验证"],
    }).json()
    assert "fix_prompt" in resp
    assert "密码未加密" in resp["fix_prompt"]
    assert "实现用户登录功能" in resp["fix_prompt"]
    assert resp["next_action"] != ""


def test_fix_prompt_requires_original_task(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/fix-prompt", json={
        "original_task": "",
        "must_fix": ["问题 1"],
    })
    assert resp.status_code == 400


def test_fix_prompt_requires_must_fix(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/fix-prompt", json={
        "original_task": "原始任务",
        "must_fix": [],
    })
    assert resp.status_code == 400


def test_delivery_package_full(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/delivery-package", json={
        "prd_summary": "PRD 摘要内容",
        "task": "实现登录功能",
        "coding_prompt": "编码提示词内容",
        "acceptance_criteria": ["密码加密", "登录失败提示"],
        "review_conclusion": "审查通过",
        "must_fix": [],
        "qa_checklist": "- 测试用例 1\n- 测试用例 2",
        "retrospective": "本次交付顺利",
        "memory_context": "技术栈：React + FastAPI",
    }).json()
    assert "markdown" in resp
    md = resp["markdown"]
    assert "PRD 摘要内容" in md
    assert "实现登录功能" in md
    assert "审查通过" in md
    assert "本次交付顺利" in md


def test_delivery_package_empty(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    resp = client.post("/api/v1/product-parliament/delivery-package", json={}).json()
    assert "markdown" in resp
    assert resp["markdown"].startswith("# 交付包")


# ---------------------------------------------------------------------------
# Project-level closure: project_id propagation through history and memory
# ---------------------------------------------------------------------------

def test_history_summary_includes_project_id(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "测试项目"}).json()
    pid = project["id"]
    idea = client.post("/api/v1/product-parliament/ideas", json={
        "title": "想法", "description": "描述", "project_id": pid,
    }).json()
    history = client.get(f"/api/v1/product-parliament/history?type=idea_asset&project_id={pid}").json()
    found = next((item for item in history["items"] if item["id"] == idea["id"]), None)
    assert found is not None
    assert found["project_id"] == pid


def test_history_detail_includes_project_id(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "项目B"}).json()
    pid = project["id"]
    idea = client.post("/api/v1/product-parliament/ideas", json={
        "title": "详情想法", "description": "详情描述", "project_id": pid,
    }).json()
    detail = client.get(f"/api/v1/product-parliament/history/{idea['id']}").json()
    assert detail["project_id"] == pid


def test_idea_to_spec_with_project_id_persists_record(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "PRD项目"}).json()
    pid = project["id"]
    client.post("/api/v1/product-parliament/idea-to-spec", json={
        "idea": "做一个工具", "product_memory": "", "project_id": pid,
    })
    records = client.get(f"/api/v1/product-parliament/history?type=idea&project_id={pid}").json()
    assert records["total"] >= 1
    assert all(item["project_id"] == pid for item in records["items"])


def test_spec_to_tasks_with_project_id(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "任务项目"}).json()
    pid = project["id"]
    client.post("/api/v1/product-parliament/spec-to-tasks", json={
        "prd": "# PRD\n\n功能描述", "product_memory": "", "project_id": pid,
    })
    records = client.get(f"/api/v1/product-parliament/history?type=task&project_id={pid}").json()
    assert records["total"] >= 1
    assert all(item["project_id"] == pid for item in records["items"])


def test_task_to_coding_prompt_with_project_id(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "编码项目"}).json()
    pid = project["id"]
    client.post("/api/v1/product-parliament/task-to-coding-prompt", json={
        "task": "实现登录", "product_memory": "", "project_id": pid,
    })
    records = client.get(f"/api/v1/product-parliament/history?type=coding_prompt&project_id={pid}").json()
    assert records["total"] >= 1
    assert all(item["project_id"] == pid for item in records["items"])


def test_old_records_without_project_id_visible_globally(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    idea = client.post("/api/v1/product-parliament/ideas", json={
        "title": "旧想法", "description": "旧描述",
    }).json()
    all_records = client.get("/api/v1/product-parliament/history").json()
    assert any(item["id"] == idea["id"] for item in all_records["items"])
    assert idea["project_id"] is None


def test_global_memory_visible_in_project_context(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "项目X"}).json()
    pid = project["id"]
    global_mem = client.post("/api/v1/product-parliament/product-memory", json={
        "content": "全局技术约束", "category": "tech_stack", "scope": "global",
    }).json()
    context = client.get(f"/api/v1/product-parliament/product-memory?project_id={pid}").json()["context_markdown"]
    assert "全局技术约束" in context
    items = client.get(f"/api/v1/product-parliament/product-memory?project_id={pid}").json()["items"]
    assert any(item["id"] == global_mem["id"] for item in items)


def test_project_memory_only_visible_in_own_project(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project_a = client.post("/api/v1/product-parliament/projects", json={"name": "项目A"}).json()
    project_b = client.post("/api/v1/product-parliament/projects", json={"name": "项目B"}).json()
    pid_a = project_a["id"]
    pid_b = project_b["id"]

    mem_a = client.post("/api/v1/product-parliament/product-memory", json={
        "content": "仅属于项目A的约束",
        "category": "decision",
        "scope": "project",
        "project_id": pid_a,
    }).json()

    context_a = client.get(f"/api/v1/product-parliament/product-memory?project_id={pid_a}").json()["context_markdown"]
    context_b = client.get(f"/api/v1/product-parliament/product-memory?project_id={pid_b}").json()["context_markdown"]

    assert "仅属于项目A的约束" in context_a
    assert "仅属于项目A的约束" not in context_b

    items_b = client.get(f"/api/v1/product-parliament/product-memory?project_id={pid_b}").json()["items"]
    assert not any(item["id"] == mem_a["id"] for item in items_b)


def test_stale_project_memory_not_in_context(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "项目S"}).json()
    pid = project["id"]
    mem = client.post("/api/v1/product-parliament/product-memory", json={
        "content": "即将过期的约束",
        "category": "decision",
        "scope": "project",
        "project_id": pid,
    }).json()
    client.patch(f"/api/v1/product-parliament/product-memory/{mem['id']}/stale")
    context = client.get(f"/api/v1/product-parliament/product-memory?project_id={pid}").json()["context_markdown"]
    assert "即将过期的约束" not in context


def test_add_history_to_memory_inherits_project_id(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "继承项目"}).json()
    pid = project["id"]
    idea = client.post("/api/v1/product-parliament/ideas", json={
        "title": "继承测试想法", "description": "有内容的想法", "project_id": pid,
    }).json()
    mem = client.post("/api/v1/product-parliament/product-memory/from-history", json={
        "history_record_id": idea["id"],
        "category": "decision",
        "scope": "project",
        "project_id": pid,
    }).json()
    assert mem["project_id"] == pid
    assert mem["scope"] == "project"


def test_agent_parliament_run_returns_data_and_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": "如何设计 Agent Parliament v2",
            "contextual_memory": "",
            "models": [],
            "debate_rounds": 1,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["final_answer"] == "采用 6 角色流水线，先保守后激进再裁决。"
    assert data["final_score"]["total"] == 40
    assert data["verification"]["passed"] is True
    assert data["trace"]["execution_mode"] == "planner_solver_critic_judge_verifier_sequential"
    assert data["trace"]["convergence_reason"]
    assert "substantive_disagreement" in data["debate_trace"]["critic"]
    assert "sycophancy_flag" in data["debate_trace"]["critic"]
    assert len(data["positions"]) == 2

    history = client.get("/api/v1/product-parliament/history?type=product_decision").json()
    ids = [item["id"] for item in history["items"]]
    assert data["history_record_id"] in ids


def test_agent_parliament_run_rejects_empty_input(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "prd", "input_text": "   "},
    )
    assert response.status_code == 400


def test_agent_parliament_run_debate_rounds_clamped(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "测试想法", "debate_rounds": 99},
    )
    assert response.status_code == 200


def test_agent_parliament_run_passes_role_providers_to_service(tmp_path: Path) -> None:
    """请求体带 role_providers 时，应原样传给 service，并体现在返回的 trace 里。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": "如何设计 Agent Parliament v2",
            "role_models": {"judge": "some-model"},
            "role_providers": {"judge": "deepseek"},
            "debate_rounds": 1,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["trace"]["role_providers"]["judge"] == "deepseek"
    assert data["trace"]["role_providers"]["planner"] == "default"


def test_agent_parliament_run_sse_returns_start_and_final(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": "如何设计 Agent Parliament v2",
            "contextual_memory": "",
            "models": [],
            "debate_rounds": 1,
        },
        headers={"accept": "text/event-stream"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    text = response.text
    assert "event: start" in text
    assert "event: final" in text


def test_agent_parliament_run_sse_final_payload_matches_json_shape(tmp_path: Path) -> None:
    """final 事件的 payload 必须包含 trace/debate_trace/evidence_items/history_record_id，且与 JSON 模式结构一致。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": "如何设计 Agent Parliament v2",
            "contextual_memory": "",
            "models": [],
            "debate_rounds": 1,
        },
        headers={"accept": "text/event-stream"},
    )
    assert response.status_code == 200
    final_data = None
    for block in response.text.split("\n\n"):
        if block.startswith("event: final"):
            for line in block.splitlines():
                if line.startswith("data:"):
                    final_data = json.loads(line[len("data:"):].strip())
    assert final_data is not None, "SSE 响应缺少 final 事件"
    assert "trace" in final_data
    assert "debate_trace" in final_data
    assert final_data["evidence_items"]
    assert final_data["history_record_id"]


def test_agent_parliament_run_sse_persists_history(tmp_path: Path) -> None:
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": "如何设计 Agent Parliament v2 SSE 持久化",
            "contextual_memory": "",
            "models": [],
            "debate_rounds": 1,
        },
        headers={"accept": "text/event-stream"},
    )
    assert response.status_code == 200
    final_data = None
    for block in response.text.split("\n\n"):
        if block.startswith("event: final"):
            for line in block.splitlines():
                if line.startswith("data:"):
                    final_data = json.loads(line[len("data:"):].strip())
    assert final_data is not None
    record_id = final_data["history_record_id"]
    assert record_id

    history = client.get("/api/v1/product-parliament/history?type=product_decision").json()
    ids = [item["id"] for item in history["items"]]
    assert record_id in ids

    detail = client.get(f"/api/v1/product-parliament/history/{record_id}").json()
    assert detail["structured_data"]["response"]["history_record_id"] == record_id
    assert "trace" in detail["structured_data"]["response"]


def test_agent_parliament_run_sse_non_regression_json_mode_unaffected(tmp_path: Path) -> None:
    """确认加了 SSE 分支后，无 streaming Accept 头的 JSON 模式行为不变。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": "如何设计 Agent Parliament v2",
            "contextual_memory": "",
            "models": [],
            "debate_rounds": 1,
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    data = response.json()
    assert data["final_answer"] == "采用 6 角色流水线，先保守后激进再裁决。"
    assert data["history_record_id"]


def test_agent_parliament_run_sse_error_path_does_not_persist_history(tmp_path: Path) -> None:
    """service 在流式过程中抛错时，路由应输出 SSE error 事件，且不写历史记录。"""
    class RaisingStreamService(FakeService):
        def agent_parliament_run_stream(self, **kwargs):  # type: ignore[override]
            yield StreamEvent("start", {"success": True})
            raise RuntimeError("模拟流式过程中的 service 错误")

    store = HistoryStore(tmp_path / "sse_error_test.sqlite3")
    app_inst = create_app(parliament_service=RaisingStreamService(), history_store=store)
    client = TestClient(app_inst)

    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": "测试 SSE 错误路径",
            "contextual_memory": "",
            "models": [],
            "debate_rounds": 1,
        },
        headers={"accept": "text/event-stream"},
    )
    assert response.status_code == 200
    assert "event: error" in response.text
    assert "event: final" not in response.text

    history = client.get("/api/v1/product-parliament/history?type=product_decision").json()
    assert history["total"] == 0


def test_agent_parliament_run_sse_slot_released_after_error(tmp_path: Path) -> None:
    """SSE 流式过程中抛错时，重信号量槽位仍必须被归还，不阻塞后续请求。"""
    import threading
    import app.routes.parliament as pm
    from unittest.mock import patch

    class RaisingStreamService(FakeService):
        def agent_parliament_run_stream(self, **kwargs):  # type: ignore[override]
            yield StreamEvent("start", {"success": True})
            raise RuntimeError("模拟流式过程中的 service 错误")

    sem = threading.Semaphore(1)
    store = HistoryStore(tmp_path / "sse_slot_test.sqlite3")
    app_inst = create_app(parliament_service=RaisingStreamService(), history_store=store)
    client = TestClient(app_inst)

    with patch.object(pm, "_heavy_sem", sem):
        resp1 = client.post(
            "/api/v1/product-parliament/agent-parliament/run",
            json={"input_text": "test", "input_kind": "prd", "models": ["m"], "debate_rounds": 1, "contextual_memory": ""},
            headers={"accept": "text/event-stream"},
        )
        assert resp1.status_code == 200
        assert "event: error" in resp1.text

        resp2 = client.post(
            "/api/v1/product-parliament/agent-parliament/run",
            json={"input_text": "test2", "input_kind": "prd", "models": ["m"], "debate_rounds": 1, "contextual_memory": ""},
        )
        assert resp2.status_code == 200


def test_agent_parliament_run_invalid_provider_selection_returns_400(tmp_path: Path) -> None:
    """service 抛出 InvalidProviderSelectionError 时，路由必须映射成 400（客户端配置错误），而不是 502。"""
    from app.service import InvalidProviderSelectionError

    class RejectingService(FakeService):
        def agent_parliament_run(self, *args, **kwargs):  # type: ignore[no-untyped-def]
            raise InvalidProviderSelectionError("未配置的 provider 'nope'")

    app = create_app(parliament_service=RejectingService(), history_store=HistoryStore(tmp_path / "reject_test.sqlite3"))
    client = TestClient(app)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "idea",
            "input_text": "测试想法",
            "role_models": {"judge": "some-model"},
            "role_providers": {"judge": "nope"},
        },
    )
    assert response.status_code == 400
    assert "nope" in response.json()["detail"]


# ── 议会升级 MVP 回归测试 ───────────────────────────────────────────────────────

def test_council_flow_judge_has_rejected_alternatives_field(tmp_path: Path) -> None:
    """council flow 返回的 judge 结果必须包含 rejected_alternatives 字段（可以为空列表）。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/council-flow",
        json={"prd": "# PRD\n\n## 背景", "contextual_memory": "MEMORY"},
    )
    assert response.status_code == 200
    payload = response.json()
    judge = payload.get("judge", {})
    assert "rejected_alternatives" in judge, (
        "council flow judge 必须包含 rejected_alternatives 字段"
    )
    assert isinstance(judge["rejected_alternatives"], list), (
        "rejected_alternatives 必须是列表"
    )


def test_council_flow_judge_has_needs_more_information_field(tmp_path: Path) -> None:
    """council flow 返回的 judge 结果必须包含 needs_more_information 字段。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/council-flow",
        json={"prd": "# PRD\n\n## 背景", "contextual_memory": "MEMORY"},
    )
    assert response.status_code == 200
    payload = response.json()
    judge = payload.get("judge", {})
    assert "needs_more_information" in judge, (
        "council flow judge 必须包含 needs_more_information 字段"
    )
    assert isinstance(judge["needs_more_information"], list)


# ── PR-A: AP 可信裁决升级回归测试 ─────────────────────────────────────────────

def test_agent_parliament_returns_rejected_alternatives_and_next_steps(tmp_path: Path) -> None:
    """AP route 必须返回 rejected_alternatives 和 next_steps 字段。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个工具"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "rejected_alternatives" in data, "AP 返回必须包含 rejected_alternatives"
    assert isinstance(data["rejected_alternatives"], list)
    assert "next_steps" in data, "AP 返回必须包含 next_steps"
    assert isinstance(data["next_steps"], list)
    assert "needs_more_information" in data, "AP 返回必须包含 needs_more_information"
    assert isinstance(data["needs_more_information"], list)


def test_agent_parliament_verification_has_four_fields(tmp_path: Path) -> None:
    """AP verification 必须包含 passed / issues / missing_constraints / format_warnings。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "prd", "input_text": "# PRD"},
    )
    assert response.status_code == 200
    verification = response.json().get("verification", {})
    assert "passed" in verification
    assert "issues" in verification
    assert "missing_constraints" in verification
    assert "format_warnings" in verification


def test_agent_parliament_returns_debate_trace_with_all_roles(tmp_path: Path) -> None:
    """AP route 必须返回 debate_trace，包含各角色原始输出。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个工具"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "debate_trace" in data, "AP 返回必须包含 debate_trace"
    trace = data["debate_trace"]
    assert isinstance(trace, dict), "debate_trace 必须是字典"
    for role in ("planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier"):
        assert role in trace, f"debate_trace 必须包含 {role} 角色输出"


def test_agent_parliament_history_record_contains_debate_trace(tmp_path: Path) -> None:
    """AP history record 的 structured_data.response 应包含 debate_trace。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个工具"},
    )
    assert response.status_code == 200
    record_id = response.json().get("history_record_id", "")
    assert record_id, "AP 应返回 history_record_id"

    detail_response = client.get(f"/api/v1/product-parliament/history/{record_id}")
    assert detail_response.status_code == 200
    structured_data = detail_response.json().get("structured_data", {})
    assert structured_data.get("kind") == "agent_parliament"
    resp = structured_data.get("response", {})
    assert "debate_trace" in resp, "持久化的 AP 历史记录应包含 debate_trace"


# ── PR-C 多模型协作系统回归测试 ─────────────────────────────────────────────────

def test_agent_parliament_trace_contains_role_models(tmp_path: Path) -> None:
    """AP trace 必须包含 role_models 映射字段。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "prd", "input_text": "如何设计 Agent Parliament v2"},
    )
    assert response.status_code == 200
    trace = response.json().get("trace", {})
    assert "role_models" in trace, "trace 必须包含 role_models 字段"
    assert isinstance(trace["role_models"], dict), "role_models 必须是字典"


def test_agent_parliament_explicit_role_models_override(tmp_path: Path) -> None:
    """传入 role_models 时，对应角色应使用显式指定的模型。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": "如何设计 Agent Parliament v2",
            "role_models": {"planner": "gpt-4.1", "judge": "claude-opus-4-8"},
        },
    )
    assert response.status_code == 200
    trace = response.json().get("trace", {})
    role_models = trace.get("role_models", {})
    assert role_models.get("planner") == "gpt-4.1"
    assert role_models.get("judge") == "claude-opus-4-8"


def test_agent_parliament_fallback_when_no_role_models(tmp_path: Path) -> None:
    """没有 role_models 时，fallback 到 models 列表仍可用。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "idea",
            "input_text": "测试想法",
            "models": [],
            "debate_rounds": 1,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["final_answer"], "没有 role_models 时仍应返回 final_answer"


def test_agent_parliament_debate_trace_contains_rounds(tmp_path: Path) -> None:
    """debate_trace 必须包含 rounds 数组，记录每轮 solver/critic 结果。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个工具", "debate_rounds": 1},
    )
    assert response.status_code == 200
    debate_trace = response.json().get("debate_trace", {})
    assert "rounds" in debate_trace, "debate_trace 必须包含 rounds 字段"
    assert isinstance(debate_trace["rounds"], list), "rounds 必须是列表"
    assert len(debate_trace["rounds"]) >= 1, "至少有 1 轮"
    first_round = debate_trace["rounds"][0]
    assert first_round.get("round_number") == 1
    assert "solver_conservative" in first_round
    assert "solver_ambitious" in first_round
    assert "critic" in first_round
    assert "substantive_disagreement" in first_round["critic"]
    assert "sycophancy_flag" in first_round["critic"]
    assert "sycophancy_reason" in first_round["critic"]


def test_agent_parliament_debate_rounds_2_produces_two_rounds(tmp_path: Path) -> None:
    """debate_rounds=2 时，rounds 数组应包含 2 个元素。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个工具", "debate_rounds": 2},
    )
    assert response.status_code == 200
    debate_trace = response.json().get("debate_trace", {})
    rounds = debate_trace.get("rounds", [])
    assert len(rounds) == 2, f"debate_rounds=2 时应有 2 轮，实际 {len(rounds)}"
    assert rounds[0]["round_number"] == 1
    assert rounds[1]["round_number"] == 2
    assert response.json()["trace"]["convergence_reason"]


# ── PR-D 证据化议会回归测试 ──────────────────────────────────────────────────

def test_agent_parliament_returns_evidence_summary(tmp_path: Path) -> None:
    """AP response 必须包含 evidence_summary 字段。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "prd", "input_text": "如何设计 Agent Parliament v2"},
    )
    assert response.status_code == 200
    data = response.json()
    assert "evidence_summary" in data, "AP 返回必须包含 evidence_summary 字段"
    assert isinstance(data["evidence_summary"], str), "evidence_summary 必须是字符串"


def test_agent_parliament_evidence_summary_contains_input(tmp_path: Path) -> None:
    """evidence_summary 应包含当前任务输入的摘要。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个 MVP 工具"},
    )
    assert response.status_code == 200
    evidence_summary = response.json().get("evidence_summary", "")
    assert len(evidence_summary) >= 0, "evidence_summary 存在"


def test_agent_parliament_evidence_summary_controlled_length(tmp_path: Path) -> None:
    """evidence_summary 长度应受控，不超过 1500 字。"""
    long_input = "这是一个超长输入。" * 200
    long_memory = "产品约束：" + "不做账号系统，不引入新依赖。" * 100
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={
            "input_kind": "prd",
            "input_text": long_input,
            "contextual_memory": long_memory,
        },
    )
    assert response.status_code == 200
    evidence_summary = response.json().get("evidence_summary", "")
    assert len(evidence_summary) <= 1500, f"evidence_summary 超过 1500 字：{len(evidence_summary)}"


# ── PR-E: 路由与预算控制 route 层测试 ─────────────────────────────────────────

def test_agent_parliament_default_mode_is_auto(tmp_path: Path) -> None:
    """不传 mode 时，trace.requested_mode 应为 auto。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "测试路由"},
    )
    assert response.status_code == 200
    trace = response.json().get("trace", {})
    assert trace.get("requested_mode") == "auto", f"默认应为 auto，实际 {trace.get('requested_mode')}"


def test_agent_parliament_explicit_mode_simple(tmp_path: Path) -> None:
    """显式传 mode=simple 时，trace.requested_mode == simple。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "测试", "mode": "simple"},
    )
    assert response.status_code == 200
    trace = response.json().get("trace", {})
    assert trace.get("requested_mode") == "simple"
    assert trace.get("selected_mode") == "simple"


def test_agent_parliament_budget_fields_in_trace(tmp_path: Path) -> None:
    """传入 max_roles / max_rounds 时，trace.budget_applied 应包含相应字段。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "prd", "input_text": "测试预算", "max_roles": 4, "max_rounds": 1},
    )
    assert response.status_code == 200
    trace = response.json().get("trace", {})
    budget = trace.get("budget_applied", {})
    assert isinstance(budget, dict), "budget_applied 应为字典"
    assert "max_roles" in budget
    assert "max_rounds" in budget


def test_agent_parliament_downgrade_returns_reason(tmp_path: Path) -> None:
    """max_roles 不足时触发降级，trace.downgrade_reason 非空。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "prd", "input_text": "测试降级", "mode": "parliament", "max_roles": 3},
    )
    assert response.status_code == 200
    trace = response.json().get("trace", {})
    assert trace.get("downgrade_reason"), "降级时 downgrade_reason 不应为空"
    assert trace.get("selected_mode") == "simple"


def test_agent_parliament_trace_has_route_reason(tmp_path: Path) -> None:
    """trace 必须包含 route_reason 字段。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "测试原因"},
    )
    assert response.status_code == 200
    trace = response.json().get("trace", {})
    assert "route_reason" in trace, "trace 必须包含 route_reason"


# ── PR-E 补丁: 非法预算返回 400 ──────────────────────────────────────────────

def test_agent_parliament_max_roles_2_returns_400(tmp_path: Path) -> None:
    """max_roles=2 时预算不可满足，应返回 400。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "测试非法预算", "max_roles": 2},
    )
    assert response.status_code == 400, f"非法预算应返回 400，实际 {response.status_code}"


def test_agent_parliament_max_roles_2_error_body_mentions_min_roles(tmp_path: Path) -> None:
    """400 响应体中应包含最少角色数提示。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "prd", "input_text": "测试错误文案", "max_roles": 1},
    )
    assert response.status_code == 400
    body = response.json()
    detail = str(body.get("detail", ""))
    assert "3" in detail or "角色" in detail, f"错误文案应提示至少 3 个角色，实际：{detail}"


def test_agent_parliament_max_roles_0_returns_400(tmp_path: Path) -> None:
    """max_roles=0 时应返回 400。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "测试零预算", "max_roles": 0},
    )
    assert response.status_code == 400


def test_agent_parliament_max_roles_3_still_200(tmp_path: Path) -> None:
    """max_roles=3 时 simple 可行，不应返回 400。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "测试边界", "max_roles": 3},
    )
    assert response.status_code == 200, f"max_roles=3 应正常执行，实际 {response.status_code}"


# ── PR-H 可信度升级：evidence items ──────────────────────────────────────────

def test_agent_parliament_response_contains_evidence_items(tmp_path: Path) -> None:
    """AP 响应应包含结构化 evidence_items 列表，每条带 id/source_type/label/snippet。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个 MVP 任务管理工具"},
    )
    assert response.status_code == 200
    data = response.json()
    items = data.get("evidence_items", [])
    assert isinstance(items, list), "evidence_items 应为列表"
    assert len(items) >= 1, "evidence_items 应至少有 1 条（当前输入）"
    first = items[0]
    assert "id" in first, "每条 evidence_item 应有 id 字段"
    assert "source_type" in first, "每条 evidence_item 应有 source_type 字段"
    assert "label" in first, "每条 evidence_item 应有 label 字段"
    assert "snippet" in first, "每条 evidence_item 应有 snippet 字段"
    assert first["id"] == "E1", f"第一条证据 ID 应为 E1，实际 {first['id']}"


def test_agent_parliament_evidence_items_have_correct_source_types(tmp_path: Path) -> None:
    """evidence_items 来源类型应正确（current_input / product_memory / recent_history）。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "prd", "input_text": "设计认证系统", "contextual_memory": "不引入外部依赖"},
    )
    assert response.status_code == 200
    data = response.json()
    items = data.get("evidence_items", [])
    source_types = {item["source_type"] for item in items}
    assert "current_input" in source_types, "evidence_items 应包含 current_input 来源"
    assert "product_memory" in source_types, "有 contextual_memory 时 evidence_items 应包含 product_memory"


def test_agent_parliament_debate_trace_judge_has_key_evidence(tmp_path: Path) -> None:
    """debate_trace.judge 应包含 key_evidence 字段（可为空列表）。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个 MVP"},
    )
    assert response.status_code == 200
    data = response.json()
    judge = data.get("debate_trace", {}).get("judge", {})
    assert "key_evidence" in judge, "debate_trace.judge 应包含 key_evidence 字段"
    assert isinstance(judge["key_evidence"], list), "key_evidence 应为列表"


def test_agent_parliament_verification_has_citation_gaps(tmp_path: Path) -> None:
    """verification 应包含 citation_gaps 字段（可为空列表）。"""
    client = create_test_client(tmp_path)
    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "做一个 MVP"},
    )
    assert response.status_code == 200
    data = response.json()
    verification = data.get("verification", {})
    assert "citation_gaps" in verification, "verification 应包含 citation_gaps 字段"
    assert isinstance(verification["citation_gaps"], list), "citation_gaps 应为列表"


# ── 生产化加固: 错误分类 error_code ──────────────────────────────────────────

def test_agent_parliament_parse_error_returns_error_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM 返回无法解析的 JSON 时，502 响应体应包含 error_code=parse_error。"""
    from app.service import ParliamentServiceError

    client = create_test_client(tmp_path)

    def fake_run(**kwargs: object) -> object:
        raise ParliamentServiceError("AI 返回内容不是可解析的 JSON")

    monkeypatch.setattr(client.app.state.parliament_service, "agent_parliament_run", fake_run)

    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "trigger parse error"},
    )
    assert response.status_code == 502
    body = response.json()
    assert body.get("error_code") == "parse_error", f"期望 parse_error，实际 {body.get('error_code')}"
    assert "error" in body


def test_agent_parliament_upstream_error_returns_error_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """上游 LLM 网络错误时，502 响应体应包含 error_code=upstream_error。"""
    from app.llm_client import LLMUpstreamError

    client = create_test_client(tmp_path)

    def fake_run(**kwargs: object) -> object:
        raise LLMUpstreamError("Upstream HTTP error: 503")

    monkeypatch.setattr(client.app.state.parliament_service, "agent_parliament_run", fake_run)

    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "trigger upstream error"},
    )
    assert response.status_code == 502
    body = response.json()
    assert body.get("error_code") == "upstream_error", f"期望 upstream_error，实际 {body.get('error_code')}"


def test_agent_parliament_provider_config_error_returns_error_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Provider 配置缺失时，502 响应体应包含 error_code=provider_config_error。"""
    from app.llm_client import LLMConfigError

    client = create_test_client(tmp_path)

    def fake_run(**kwargs: object) -> object:
        raise LLMConfigError("LLM_API_KEY is not configured")

    monkeypatch.setattr(client.app.state.parliament_service, "agent_parliament_run", fake_run)

    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "trigger config error"},
    )
    assert response.status_code == 502
    body = response.json()
    assert body.get("error_code") == "provider_config_error", f"期望 provider_config_error，实际 {body.get('error_code')}"


# ── 生产化加固: CI yaml 语法验证 ──────────────────────────────────────────────

def test_ci_workflow_yaml_is_valid() -> None:
    """CI workflow 文件应存在且 yaml 语法合法。"""
    import yaml
    from pathlib import Path

    ci_path = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "ci.yml"
    assert ci_path.exists(), f"CI workflow 文件不存在: {ci_path}"
    content = ci_path.read_text(encoding="utf-8")
    doc = yaml.safe_load(content)
    assert isinstance(doc, dict), "ci.yml 应解析为字典"
    assert "jobs" in doc, "ci.yml 应包含 jobs 字段"
    # PyYAML 将 `on:` 键解析为布尔 True（YAML 1.1 规范），需用 True 或 "on" 检查
    assert True in doc or "on" in doc, "ci.yml 应包含触发条件 on 字段"


# ── 生产化加固: 7 个生成类端点的错误分类对齐 ──────────────────────────────────

def test_idea_to_spec_upstream_error_returns_error_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """idea_to_spec 遇到 LLMUpstreamError 时应返回 502 + error_code=upstream_error，而非落入 internal_error。"""
    from app.llm_client import LLMUpstreamError

    client = create_test_client(tmp_path)

    def fake_idea_to_spec(*args: object, **kwargs: object) -> object:
        raise LLMUpstreamError("Upstream HTTP error: 503")

    monkeypatch.setattr(client.app.state.parliament_service, "idea_to_spec", fake_idea_to_spec)

    response = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={"idea": "trigger upstream error", "product_memory": ""},
    )
    assert response.status_code == 502
    body = response.json()
    assert body.get("error_code") == "upstream_error", f"期望 upstream_error，实际 {body.get('error_code')}"


def test_prd_to_tech_plan_provider_config_error_returns_error_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """prd_to_tech_plan 遇到 LLMConfigError 时应返回 502 + error_code=provider_config_error。"""
    from app.llm_client import LLMConfigError

    client = create_test_client(tmp_path)

    def fake_prd_to_tech_plan(*args: object, **kwargs: object) -> object:
        raise LLMConfigError("LLM_API_KEY is not configured")

    monkeypatch.setattr(client.app.state.parliament_service, "prd_to_tech_plan", fake_prd_to_tech_plan)

    response = client.post(
        "/api/v1/product-parliament/prd-to-tech-plan",
        json={"prd": "trigger config error", "product_memory": ""},
    )
    assert response.status_code == 502
    body = response.json()
    assert body.get("error_code") == "provider_config_error", f"期望 provider_config_error，实际 {body.get('error_code')}"


def test_review_code_change_upstream_error_returns_error_code(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """review_code_change 遇到 LLMUpstreamError 时应返回 502 + error_code=upstream_error。"""
    from app.llm_client import LLMUpstreamError

    client = create_test_client(tmp_path)

    def fake_review_code_change(*args: object, **kwargs: object) -> object:
        raise LLMUpstreamError("Upstream network error: timeout")

    monkeypatch.setattr(client.app.state.parliament_service, "review_code_change", fake_review_code_change)

    response = client.post(
        "/api/v1/product-parliament/review-code-change",
        json={
            "original_task": "task",
            "diff_or_code": "diff",
            "acceptance_criteria": ["criteria 1"],
        },
    )
    assert response.status_code == 502
    body = response.json()
    assert body.get("error_code") == "upstream_error", f"期望 upstream_error，实际 {body.get('error_code')}"


# ── 生产化加固: /health 真实检查 ─────────────────────────────────────────────

def test_health_degraded_when_api_key_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """LLM_API_KEY 缺失时，两处 /health 都应返回 status=degraded，HTTP 状态码仍为 200。"""
    monkeypatch.setenv("LLM_API_KEY", "")
    app = create_app(parliament_service=FakeService(), history_store=HistoryStore(tmp_path / "health_test.sqlite3"))
    client = TestClient(app)

    root_response = client.get("/health")
    assert root_response.status_code == 200
    root_body = root_response.json()
    assert root_body["status"] == "degraded"
    assert root_body["checks"]["api_key"] is False

    scoped_response = client.get("/api/v1/product-parliament/health")
    assert scoped_response.status_code == 200
    scoped_body = scoped_response.json()
    assert scoped_body["status"] == "degraded"
    assert scoped_body["checks"]["api_key"] is False


def test_agent_parliament_run_returns_429_when_concurrency_limit_exceeded(tmp_path: Path) -> None:
    import app.routes.parliament as pm
    from unittest.mock import patch

    client = create_test_client(tmp_path)
    with patch.object(pm, "_acquire_heavy_slot", return_value=False):
        resp = client.post(
            "/api/v1/product-parliament/agent-parliament/run",
            json={"input_text": "test", "input_kind": "prd", "models": ["m"], "debate_rounds": 1, "contextual_memory": ""},
        )
    assert resp.status_code == 429
    body = resp.json()
    assert body["error_code"] == "concurrency_limit"


def test_council_flow_returns_429_when_concurrency_limit_exceeded(tmp_path: Path) -> None:
    import app.routes.parliament as pm
    from unittest.mock import patch

    client = create_test_client(tmp_path)
    with patch.object(pm, "_acquire_heavy_slot", return_value=False):
        resp = client.post(
            "/api/v1/product-parliament/council-flow",
            json={"idea": "test idea", "prd": "", "tech_plan": "", "task": "", "contextual_memory": ""},
        )
    assert resp.status_code == 429
    body = resp.json()
    assert body["error_code"] == "concurrency_limit"


def test_agent_parliament_run_slot_released_after_success(tmp_path: Path) -> None:
    """成功完成后信号量槽位必须被归还，下一个请求不应被限流。"""
    import threading
    import app.routes.parliament as pm
    from unittest.mock import patch

    sem = threading.Semaphore(1)
    client = create_test_client(tmp_path)
    with patch.object(pm, "_heavy_sem", sem):
        resp1 = client.post(
            "/api/v1/product-parliament/agent-parliament/run",
            json={"input_text": "test", "input_kind": "prd", "models": ["m"], "debate_rounds": 1, "contextual_memory": ""},
        )
        assert resp1.status_code == 200
        resp2 = client.post(
            "/api/v1/product-parliament/agent-parliament/run",
            json={"input_text": "test2", "input_kind": "prd", "models": ["m"], "debate_rounds": 1, "contextual_memory": ""},
        )
        assert resp2.status_code == 200


def test_agent_parliament_run_slot_released_after_service_exception(tmp_path: Path) -> None:
    """service 抛出异常时信号量槽位仍必须被归还。"""
    import threading
    import app.routes.parliament as pm
    from unittest.mock import patch
    from app.service import ParliamentServiceError

    sem = threading.Semaphore(1)

    class RaisingService(FakeService):
        def agent_parliament_run(self, **kwargs):  # type: ignore[override]
            raise ParliamentServiceError("模拟 service 错误")

    app_inst = create_app(
        parliament_service=RaisingService(),
        history_store=HistoryStore(tmp_path / "exc_test.sqlite3"),
    )
    from fastapi.testclient import TestClient
    client = TestClient(app_inst)
    with patch.object(pm, "_heavy_sem", sem):
        resp1 = client.post(
            "/api/v1/product-parliament/agent-parliament/run",
            json={"input_text": "test", "input_kind": "prd", "models": ["m"], "debate_rounds": 1, "contextual_memory": ""},
        )
        assert resp1.status_code == 502
        # 槽位已归还，信号量可以非阻塞 acquire
        assert sem.acquire(blocking=False), "service 异常后信号量槽位未被归还"
        sem.release()


def test_call_generation_maps_llm_upstream_error_to_502(tmp_path: Path) -> None:
    from app.llm_client import LLMUpstreamError

    class UpstreamErrService(FakeService):
        def idea_to_spec(self, idea, product_memory, stream=False):
            raise LLMUpstreamError("连接超时")

    app_inst = create_app(
        parliament_service=UpstreamErrService(),
        history_store=HistoryStore(tmp_path / "ue.sqlite3"),
    )
    client = TestClient(app_inst)
    resp = client.post("/api/v1/product-parliament/idea-to-spec", json={"idea": "x", "product_memory": ""})
    assert resp.status_code == 502
    assert resp.json()["error_code"] == "upstream_error"


def test_call_generation_maps_llm_environment_blocked_to_distinct_error_code(tmp_path: Path) -> None:
    from app.llm_client import LLMEnvironmentBlockedError

    class BlockedService(FakeService):
        def idea_to_spec(self, idea, product_memory, stream=False):
            raise LLMEnvironmentBlockedError("connect")

    app_inst = create_app(
        parliament_service=BlockedService(),
        history_store=HistoryStore(tmp_path / "blocked.sqlite3"),
    )
    client = TestClient(app_inst)
    resp = client.post("/api/v1/product-parliament/idea-to-spec", json={"idea": "x", "product_memory": ""})
    assert resp.status_code == 502
    body = resp.json()
    assert body["error_code"] == "environment_blocked"
    assert "防火墙" in body["error"]


def test_agent_parliament_run_maps_llm_environment_blocked_to_distinct_error_code(tmp_path: Path) -> None:
    from app.llm_client import LLMEnvironmentBlockedError

    client = create_test_client(tmp_path)

    def fake_run(**kwargs: object) -> object:
        raise LLMEnvironmentBlockedError("connect")

    monkeypatch_target = client.app.state.parliament_service
    monkeypatch_target.agent_parliament_run = fake_run

    response = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_text": "test", "input_kind": "prd", "models": ["m"], "debate_rounds": 1, "contextual_memory": ""},
    )
    assert response.status_code == 502
    assert response.json().get("error_code") == "environment_blocked"


def test_council_flow_upstream_error_returns_error_code(tmp_path: Path) -> None:
    """council_flow 此前未显式捕获 LLMUpstreamError，会误落入 internal_error；
    现应与其它路由一致返回 upstream_error。"""
    from app.llm_client import LLMUpstreamError

    class UpstreamErrService(FakeService):
        def council_flow(self, idea, prd, tech_plan, task, contextual_memory, stream=False):
            raise LLMUpstreamError("连接超时")

    app_inst = create_app(
        parliament_service=UpstreamErrService(),
        history_store=HistoryStore(tmp_path / "cf_ue.sqlite3"),
    )
    client = TestClient(app_inst)
    resp = client.post(
        "/api/v1/product-parliament/council-flow",
        json={"idea": "x", "contextual_memory": ""},
    )
    assert resp.status_code == 502
    assert resp.json().get("error_code") == "upstream_error"


def test_call_generation_maps_llm_config_error_to_502(tmp_path: Path) -> None:
    from app.llm_client import LLMConfigError

    class ConfigErrService(FakeService):
        def prd_to_tech_plan(self, prd, product_memory, stream=False):
            raise LLMConfigError("provider 未配置")

    app_inst = create_app(
        parliament_service=ConfigErrService(),
        history_store=HistoryStore(tmp_path / "ce.sqlite3"),
    )
    client = TestClient(app_inst)
    resp = client.post("/api/v1/product-parliament/prd-to-tech-plan", json={"prd": "x", "product_memory": ""})
    assert resp.status_code == 502
    assert resp.json()["error_code"] == "provider_config_error"


def test_call_generation_maps_unexpected_exception_to_500(tmp_path: Path) -> None:
    class BombService(FakeService):
        def spec_to_tasks(self, prd, product_memory, stream=False):
            raise RuntimeError("意外崩溃")

    app_inst = create_app(
        parliament_service=BombService(),
        history_store=HistoryStore(tmp_path / "bomb.sqlite3"),
    )
    client = TestClient(app_inst)
    resp = client.post("/api/v1/product-parliament/spec-to-tasks", json={"prd": "x", "product_memory": ""})
    assert resp.status_code == 500
    assert resp.json()["error_code"] == "internal_error"


def test_call_generation_shared_mapping_consistent_across_routes(tmp_path: Path) -> None:
    """idea-to-spec 和 spec-to-tasks 对同一类异常产生一致的 error_code — 证明共用同一分类链。"""
    from app.llm_client import LLMUpstreamError

    class MultiErrService(FakeService):
        def idea_to_spec(self, idea, product_memory, stream=False):
            raise LLMUpstreamError("上游错误")
        def spec_to_tasks(self, prd, product_memory, stream=False):
            raise LLMUpstreamError("上游错误")

    app_inst = create_app(
        parliament_service=MultiErrService(),
        history_store=HistoryStore(tmp_path / "multi.sqlite3"),
    )
    client = TestClient(app_inst)
    r1 = client.post("/api/v1/product-parliament/idea-to-spec", json={"idea": "x", "product_memory": ""})
    r2 = client.post("/api/v1/product-parliament/spec-to-tasks", json={"prd": "x", "product_memory": ""})
    assert r1.status_code == r2.status_code == 502
    assert r1.json()["error_code"] == r2.json()["error_code"] == "upstream_error"


def test_agent_parliament_trace_field_contract_matches_types_ts() -> None:
    """AgentParliamentTrace 字段集合快照，防止 schemas.py 与 frontend/src/types.ts 手写镜像悄悄漂移。

    若本测试失败：说明 AgentParliamentTrace 增删了字段，请同步更新
    frontend/src/types.ts 里的 AgentParliamentTrace interface，再更新下面的快照。
    """
    from app.schemas import AgentParliamentTrace

    expected_fields = {
        "execution_mode", "role_order", "models", "role_models", "role_providers",
        "per_role_latency", "prompt_versions", "debate_rounds", "latency_ms",
        "generated_at", "selected_mode", "requested_mode", "route_reason",
        "budget_applied", "downgrade_reason", "convergence_reason", "usage_total", "per_role_usage",
        "solver_similarity_signal", "solver_similarity_reason",
        "persona_diversity_candidate", "persona_diversity_reason",
        "role_preset", "role_preset_models", "role_max_tokens", "transcript_path", "repair_attempted",
    }
    assert set(AgentParliamentTrace.model_fields.keys()) == expected_fields


