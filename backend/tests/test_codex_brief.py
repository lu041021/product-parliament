from app.agent_parliament_common import _APJudgeResult, _APPlannerResult, _APSolverResult
from app.agent_parliament_runtime import AgentParliamentService
from app.prompts import build_ap_judge_prompt, build_ap_lite_prompt


def test_codex_artifacts_render_structured_brief_and_prompt() -> None:
    planner = _APPlannerResult(
        problem_statement="用户无法把模糊想法交给 Codex",
        evaluation_criteria=["用户能复制完整提示词"],
        constraints=["复用现有 API"],
    )
    judge = _APJudgeResult(
        final_answer="完成一份可执行的需求说明",
        next_steps=["输入想法", "复制提示词"],
        requirements=["生成结构化 Codex Brief"],
        non_goals=["不做项目管理"],
        user_scenarios=["用户只有一句模糊想法"],
        acceptance_criteria=["复制内容可以直接交给 Codex"],
        constraints=["复用现有 API"],
        tradeoffs=["保留旧工作流以兼容历史"],
    )

    artifacts = AgentParliamentService._build_codex_artifacts(
        "做一个需求整理工具",
        planner,
        judge,
        conservative=_APSolverResult(risks=["需要验证历史恢复"]),
    )

    assert artifacts["decision_status"] == "ready_for_codex"
    assert artifacts["codex_brief"].startswith("# Codex Brief")
    assert "## 十一、给 Codex 的最终提示词" in artifacts["codex_brief"]
    assert "生成结构化 Codex Brief" in artifacts["codex_prompt"]


def test_codex_artifacts_stop_at_clarification() -> None:
    judge = _APJudgeResult(
        decision_status="needs_clarification",
        clarifying_questions=["谁是目标用户？", "什么平台？", "何时必须完成？", "不要提出第四个问题"],
    )

    artifacts = AgentParliamentService._build_codex_artifacts("做一个工具", _APPlannerResult(), judge)

    assert artifacts["decision_status"] == "needs_clarification"
    assert artifacts["clarifying_questions"] == ["谁是目标用户？", "什么平台？", "何时必须完成？"]
    assert artifacts["codex_prompt"] == ""
    assert "当前状态：需要补充信息" in artifacts["codex_brief"]


def test_agent_parliament_prompts_define_product_brief_contract() -> None:
    judge_prompt = build_ap_judge_prompt("idea", "做一个工具", "", {}, {}, {})
    lite_prompt = build_ap_lite_prompt("solver_conservative", "idea", "做一个工具")

    for field in ("decision_status", "clarifying_questions", "requirements", "non_goals", "acceptance_criteria", "codex_prompt"):
        assert field in judge_prompt
        assert field in lite_prompt
    assert "Product Owner" in judge_prompt
    assert "User Representative" in lite_prompt
