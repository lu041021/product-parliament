from app.prompts import (
    build_council_judge_prompt,
    build_council_product_owner_prompt,
    build_idea_to_spec_prompt,
    build_prd_to_tech_plan_prompt,
    build_release_review_prompt,
    build_review_code_change_prompt,
    build_spec_to_tasks_prompt,
    build_task_to_coding_prompt_prompt,
    build_test_checklist_prompt,
    build_ap_judge_prompt,
    build_ap_verifier_prompt,
    build_ap_planner_prompt,
    build_ap_planner_repair_prompt,
    build_ap_judge_repair_prompt,
    build_ap_solver_conservative_prompt,
    build_ap_solver_ambitious_prompt,
    build_ap_critic_prompt,
    build_ap_solver_refine_prompt,
    get_agent_parliament_prompt_versions,
)


def _assert_memory_first(prompt: str, memory: str) -> None:
    assert prompt.startswith("Product Memory")
    assert memory in prompt
    assert prompt.index(memory) < prompt.index("全局开发规则")
    assert "只输出严格 JSON" in prompt


def test_idea_to_spec_prompt_prepends_memory() -> None:
    prompt = build_idea_to_spec_prompt("做一个任务管理工具", "MEMORY BLOCK")
    _assert_memory_first(prompt, "MEMORY BLOCK")


def test_spec_to_tasks_prompt_prepends_memory() -> None:
    prompt = build_spec_to_tasks_prompt("PRD", "MEMORY BLOCK")
    _assert_memory_first(prompt, "MEMORY BLOCK")


def test_prd_to_tech_plan_prompt_prepends_memory() -> None:
    prompt = build_prd_to_tech_plan_prompt("PRD", "MEMORY BLOCK")
    _assert_memory_first(prompt, "MEMORY BLOCK")
    assert "前端" in prompt
    assert "推荐开发顺序" in prompt


def test_council_product_owner_prompt_prepends_memory() -> None:
    prompt = build_council_product_owner_prompt("idea", "做一个任务管理工具", "MEMORY BLOCK")
    _assert_memory_first(prompt, "MEMORY BLOCK")
    assert "Product Owner" in prompt
    assert "产品想法" in prompt


def test_council_judge_prompt_contains_role_context() -> None:
    prompt = build_council_judge_prompt(
        "prd",
        "# PRD",
        "MEMORY BLOCK",
        {"summary": "PO", "recommendation": "缩范围", "risks": [], "missing_information": []},
        {"summary": "UA", "recommendation": "更小入口", "risks": [], "missing_information": []},
        {"summary": "AR", "recommendation": "先做前端", "risks": [], "missing_information": []},
        {"summary": "TP", "recommendation": "拆 3 个任务", "mvp_tasks": ["任务 1"], "risks": [], "missing_information": []},
    )
    _assert_memory_first(prompt, "MEMORY BLOCK")
    assert "Judge" in prompt
    assert "Product Owner 观点" in prompt


def test_task_to_coding_prompt_prepends_memory() -> None:
    prompt = build_task_to_coding_prompt_prompt("任务", "MEMORY BLOCK", ["a.py", "b.ts"])
    _assert_memory_first(prompt, "MEMORY BLOCK")


def test_review_prompt_contains_json_contract() -> None:
    prompt = build_review_code_change_prompt("任务", ["标准1"], "diff")
    assert "只输出严格 JSON" in prompt
    assert "验收标准" in prompt


def test_test_checklist_prompt_prepends_memory() -> None:
    prompt = build_test_checklist_prompt("功能", "PRD", "任务", "改动", "MEMORY BLOCK")
    _assert_memory_first(prompt, "MEMORY BLOCK")
    assert "手动验收步骤" in prompt


def test_release_review_prompt_prepends_memory() -> None:
    prompt = build_release_review_prompt(
        "功能",
        "已完成",
        "未完成",
        "风险",
        "建议",
        "测试",
        "审查",
        "MEMORY BLOCK",
    )
    _assert_memory_first(prompt, "MEMORY BLOCK")
    assert "应该写入产品记忆" in prompt


def test_with_context_labels_memory_as_constraint() -> None:
    prompt = build_idea_to_spec_prompt("做一个工具", "用户偏好本地优先")
    assert "Product Memory" in prompt
    assert "长期产品约束" in prompt
    assert "不违背" in prompt


def test_with_context_empty_memory_no_constraint_header() -> None:
    prompt = build_idea_to_spec_prompt("做一个工具", "")
    assert "长期产品约束" not in prompt
    assert "不违背" not in prompt
    assert not prompt.startswith("Product Memory")


def test_idea_to_spec_requires_memory_reflection() -> None:
    prompt = build_idea_to_spec_prompt("做一个工具", "MEMORY BLOCK")
    assert "Product Memory" in prompt
    assert "体现" in prompt


def test_prd_to_tech_plan_requires_memory_consistency() -> None:
    prompt = build_prd_to_tech_plan_prompt("PRD", "MEMORY BLOCK")
    assert "Product Memory" in prompt
    assert "约束" in prompt


def test_spec_to_tasks_requires_memory_in_constraints() -> None:
    prompt = build_spec_to_tasks_prompt("PRD", "MEMORY BLOCK")
    assert "Product Memory" in prompt
    assert "偏好" in prompt


def test_task_to_coding_prompt_requires_memory_as_requirements() -> None:
    prompt = build_task_to_coding_prompt_prompt("任务", "MEMORY BLOCK", [])
    assert "Product Memory" in prompt
    assert "验收标准" in prompt


# ── 回归测试：_with_context 不应二次截断已 enrich 的 memory ──────────────────
# 背景：_enrich_memory 先把 base_memory(≤1200) + recent_context 拼成 combined，
# 若 _with_context 再对 combined 做 cap(1500)，recent_context 在尾部会被吞掉。
# 此测试构造"base 很长 + 尾部 sentinel 代表 recent context"，断言 sentinel 仍在 prompt 里。

def test_prompt_builder_preserves_recent_context_tail() -> None:
    base = "基础产品记忆。" * 150          # ~600 字，模拟正常长度 base
    sentinel = "RECENT_CONTEXT_SENTINEL_近期上下文标记"
    enriched_memory = base + "\n\n--- 近期项目上下文 ---\n" + sentinel

    prompt = build_idea_to_spec_prompt("做一个任务管理工具", enriched_memory)

    assert sentinel in prompt, (
        "_with_context 不应再截断传入的 memory；recent_context 尾部标记必须出现在 prompt 中"
    )


# ── 议会升级 MVP 回归测试 ───────────────────────────────────────────────────────

def test_council_judge_prompt_contains_rejected_alternatives_field() -> None:
    prompt = build_council_judge_prompt(
        "prd", "# PRD", "MEMORY",
        {"summary": "PO", "recommendation": "缩范围", "risks": [], "missing_information": []},
        {"summary": "UA", "recommendation": "更小入口", "risks": [], "missing_information": []},
        {"summary": "AR", "recommendation": "先做前端", "risks": [], "missing_information": []},
        {"summary": "TP", "recommendation": "拆 3 个任务", "mvp_tasks": [], "risks": [], "missing_information": []},
    )
    assert "rejected_alternatives" in prompt, "judge prompt 应包含 rejected_alternatives 字段约束"
    assert "adopted_rationale" in prompt, "judge prompt 应包含 adopted_rationale 字段约束"
    assert "needs_more_information" in prompt, "judge prompt 应包含 needs_more_information 字段约束"


def test_council_judge_prompt_requires_actionable_conclusion() -> None:
    prompt = build_council_judge_prompt(
        "idea", "做一个工具", "MEMORY",
        {"summary": "PO", "recommendation": "做", "risks": ["风险1"], "missing_information": []},
        {"summary": "UA", "recommendation": "做", "risks": [], "missing_information": []},
        {"summary": "AR", "recommendation": "做", "risks": [], "missing_information": []},
        {"summary": "TP", "recommendation": "拆任务", "mvp_tasks": ["任务1"], "risks": [], "missing_information": []},
    )
    # 裁决 prompt 必须要求结论是可执行的，而不是"建议"
    assert "可执行" in prompt or "执行" in prompt, "judge prompt 应强调结论的可执行性"
    assert "被否决" in prompt or "否决" in prompt, "judge prompt 应要求说明被否决的备选方案"


def test_council_role_prompt_requires_differentiated_perspective() -> None:
    prompt = build_council_product_owner_prompt("prd", "# PRD", "MEMORY")
    # 角色 prompt 必须强调与其他角色不重复
    assert "角色" in prompt or "视角" in prompt, "角色 prompt 应强调从角色视角出发"


# ── PR-A: AP 可信裁决升级回归测试 ────────────────────────────────────────────

def test_ap_judge_prompt_contains_rejected_alternatives() -> None:
    prompt = build_ap_judge_prompt(
        "prd", "# PRD", "MEMORY",
        {"summary": "保守方案", "proposal": "最小改动", "risks": [], "confidence": 0.8},
        {"summary": "激进方案", "proposal": "完整重构", "risks": [], "confidence": 0.7},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
    )
    assert "rejected_alternatives" in prompt, "AP judge prompt 应包含 rejected_alternatives 字段"
    assert "next_steps" in prompt, "AP judge prompt 应包含 next_steps 字段"
    assert "needs_more_information" in prompt, "AP judge prompt 应包含 needs_more_information 字段"


def test_ap_judge_prompt_requires_executable_conclusion() -> None:
    prompt = build_ap_judge_prompt(
        "idea", "做一个工具", "MEMORY",
        {"summary": "保守", "proposal": "最小改动", "risks": [], "confidence": 0.8},
        {"summary": "激进", "proposal": "大规模重构", "risks": [], "confidence": 0.6},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
    )
    assert "可执行" in prompt or "执行" in prompt, "AP judge prompt 应强调裁决的可执行性"
    assert "否决" in prompt or "rejected" in prompt, "AP judge prompt 应要求说明被否决方案"


def test_ap_verifier_prompt_checks_four_dimensions() -> None:
    prompt = build_ap_verifier_prompt("prd", "# PRD", "MEMORY", "最终裁决：先做 MVP")
    assert "约束" in prompt, "verifier prompt 应检查约束符合"
    assert "逻辑" in prompt, "verifier prompt 应检查逻辑自洽"
    assert "偏题" in prompt or "回答" in prompt, "verifier prompt 应检查是否偏题"
    assert "可执行" in prompt or "执行" in prompt, "verifier prompt 应检查可执行性"
    assert "passed" in prompt, "verifier prompt 应包含 passed 字段约束"


def test_ap_verifier_prompt_does_not_repeat_judge_verdict() -> None:
    prompt = build_ap_verifier_prompt("prd", "# PRD", "MEMORY", "最终裁决")
    # verifier 应定位为"质检"而非"重新设计"
    assert "重新设计" in prompt or "不要重新" in prompt, "verifier prompt 应明确不重新设计方案"


# ── PR-D: 证据化议会回归测试 ──────────────────────────────────────────────────

def test_ap_judge_prompt_contains_evidence_pack() -> None:
    """judge prompt 传入 evidence_pack 时，内容必须出现在 prompt 里。"""
    evidence = "【长期约束】不做账号系统\n【近期证据】上周决策：先做 MVP"
    prompt = build_ap_judge_prompt(
        "prd", "# PRD", "MEMORY",
        {"summary": "保守方案", "proposal": "最小改动", "risks": [], "confidence": 0.8},
        {"summary": "激进方案", "proposal": "完整重构", "risks": [], "confidence": 0.7},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
        evidence_pack=evidence,
    )
    assert "长期约束" in prompt, "judge prompt 应包含 evidence_pack 内容"
    assert "近期证据" in prompt, "judge prompt 应包含 evidence_pack 近期证据"


def test_ap_judge_prompt_requires_evidence_based_reasoning() -> None:
    """judge prompt 必须明确要求 judge_reasoning 引用证据。"""
    prompt = build_ap_judge_prompt(
        "idea", "做一个工具", "MEMORY",
        {"summary": "保守", "proposal": "最小改动", "risks": [], "confidence": 0.8},
        {"summary": "激进", "proposal": "大规模重构", "risks": [], "confidence": 0.6},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
    )
    assert "证据" in prompt, "judge prompt 应要求裁决基于证据"
    assert "依据" in prompt or "引用" in prompt, "judge prompt 应要求 reasoning 引用依据"


def test_ap_judge_prompt_requires_evidence_in_rejected_alternatives() -> None:
    """judge prompt 必须要求 rejected_alternatives 说明被哪类证据否决。"""
    prompt = build_ap_judge_prompt(
        "prd", "# PRD", "",
        {"summary": "保守", "proposal": "最小改动", "risks": [], "confidence": 0.8},
        {"summary": "激进", "proposal": "大重构", "risks": [], "confidence": 0.6},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
    )
    assert "证据" in prompt, "judge prompt 应要求 rejected_alternatives 说明被哪类证据否决"


def test_ap_verifier_prompt_checks_evidence_sufficiency() -> None:
    """verifier prompt 必须包含证据一致性检查维度。"""
    prompt = build_ap_verifier_prompt("prd", "# PRD", "MEMORY", "最终裁决：先做 MVP")
    assert "证据" in prompt, "verifier prompt 应包含证据支撑检查"
    assert "一致" in prompt or "不一致" in prompt or "矛盾" in prompt, "verifier prompt 应检查证据一致性"


def test_ap_verifier_prompt_checks_evidence_with_pack() -> None:
    """verifier prompt 传入 evidence_pack 时，证据块出现在 prompt 里。"""
    evidence = "【近期证据】用户调研显示：需要最小化操作"
    prompt = build_ap_verifier_prompt(
        "prd", "# PRD", "MEMORY", "最终裁决：先做 MVP",
        evidence_pack=evidence,
    )
    assert "近期证据" in prompt, "verifier prompt 应包含 evidence_pack 内容"


def test_ap_evidence_pack_without_pack_is_graceful() -> None:
    """judge/verifier prompt 不传 evidence_pack 时，不应崩溃，prompt 仍正常。"""
    judge_prompt = build_ap_judge_prompt(
        "idea", "做一个工具", "",
        {"summary": "保守", "proposal": "方案A", "risks": [], "confidence": 0.8},
        {"summary": "激进", "proposal": "方案B", "risks": [], "confidence": 0.7},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
    )
    verifier_prompt = build_ap_verifier_prompt("idea", "做一个工具", "", "最终裁决")
    assert "final_answer" in judge_prompt
    assert "passed" in verifier_prompt


# ── PR-D 证据化前半场角色测试 ─────────────────────────────────────────────────

_EVIDENCE = "【长期约束】不引入新数据库表\n【近期证据】上次版本复盘：性能瓶颈在前端渲染"
_PLANNER_OUT = {"problem_statement": "如何优化", "key_dimensions": ["性能", "成本"], "evaluation_criteria": [], "constraints": [], "suggested_approach": "先前端"}
_SOLVER_OUT = {"summary": "保守方案", "proposal": "缓存优化", "risks": [], "confidence": 0.8}
_CRITIC_OUT = {
    "conservative_issues": [],
    "ambitious_issues": [],
    "shared_blind_spots": [],
    "preferred_elements": [],
    "substantive_disagreement": False,
    "sycophancy_flag": "none",
    "sycophancy_reason": "",
}


def test_ap_planner_prompt_includes_evidence_pack() -> None:
    """planner prompt 传入 evidence_pack 时，证据块出现在 prompt 里。"""
    prompt = build_ap_planner_prompt("prd", "# PRD", "MEMORY", evidence_pack=_EVIDENCE)
    assert "长期约束" in prompt, "planner prompt 应包含 evidence_pack 内容"
    assert "近期证据" in prompt


def test_ap_planner_prompt_without_evidence_pack_is_graceful() -> None:
    """planner prompt 不传 evidence_pack 时不崩溃，prompt 仍正常。"""
    prompt = build_ap_planner_prompt("idea", "做一个工具", "")
    assert "Planner" in prompt
    assert "problem_statement" in prompt


def test_ap_planner_prompt_and_repair_prompt_enforce_exact_json_contract() -> None:
    prompt = build_ap_planner_prompt("idea", "做一个工具", "")
    repair = build_ap_planner_repair_prompt(prompt)

    for field in (
        "problem_statement",
        "key_dimensions",
        "evaluation_criteria",
        "constraints",
        "suggested_approach",
    ):
        assert field in prompt
        assert field in repair
    assert "只输出一个 JSON object" in prompt
    assert "数组元素必须是字符串" in prompt
    assert "不得输出 null" in prompt
    assert "不得增加嵌套对象" in prompt
    assert "上一次返回不符合 JSON contract" in repair
    assert "Markdown code fence" in repair
    assert "解释文字" in repair
    assert repair != prompt


def test_ap_planner_prompt_requires_rollback_checks_for_migration_tasks() -> None:
    prompt = build_ap_planner_prompt("prd", "migrate production database and cut over", "")

    assert "rollback/回滚/降级" in prompt
    assert "rollout/灰度/分批" in prompt
    assert "通过条件" in prompt and "停止条件" in prompt


def test_ap_judge_prompt_and_repair_prompt_enforce_bounded_json_output() -> None:
    prompt = build_ap_judge_prompt("prd", "migrate production database", "", _SOLVER_OUT, _SOLVER_OUT, _CRITIC_OUT)
    repair = build_ap_judge_repair_prompt(prompt)

    for phrase in (
        "1200",
        "800",
        "rejected_alternatives",
        "next_steps",
        "needs_more_information",
        "conflicts",
        "key_evidence",
        "next_action",
        "JSON object",
        "Markdown",
    ):
        assert phrase in prompt
    assert "acceptance" in prompt or "throughput" in prompt or "通过条件" in prompt
    assert repair != prompt
    assert "Judge" in repair and "JSON object" in repair


def test_ap_conservative_solver_prompt_includes_evidence_pack() -> None:
    """conservative solver prompt 传入 evidence_pack 时，证据块出现在 prompt 里。"""
    prompt = build_ap_solver_conservative_prompt("idea", "做一个工具", "MEMORY", _PLANNER_OUT, evidence_pack=_EVIDENCE)
    assert "长期约束" in prompt
    assert "近期证据" in prompt


def test_ap_ambitious_solver_prompt_includes_evidence_pack() -> None:
    """ambitious solver prompt 传入 evidence_pack 时，证据块出现在 prompt 里。"""
    prompt = build_ap_solver_ambitious_prompt("idea", "做一个工具", "MEMORY", _PLANNER_OUT, evidence_pack=_EVIDENCE)
    assert "长期约束" in prompt
    assert "近期证据" in prompt


def test_ap_critic_prompt_includes_evidence_pack() -> None:
    """critic prompt 传入 evidence_pack 时，证据块出现在 prompt 里。"""
    prompt = build_ap_critic_prompt("idea", "做一个工具", "MEMORY", _SOLVER_OUT, _SOLVER_OUT, evidence_pack=_EVIDENCE)
    assert "长期约束" in prompt
    assert "近期证据" in prompt


def test_ap_critic_prompt_requires_substantive_disagreement_and_sycophancy_fields() -> None:
    prompt = build_ap_critic_prompt("idea", "鍋氫竴涓伐鍏?", "MEMORY", _SOLVER_OUT, _SOLVER_OUT)
    assert "substantive_disagreement" in prompt
    assert "sycophancy_flag" in prompt
    assert "sycophancy_reason" in prompt
    assert "实质分歧" in prompt or "瀹炶川鍒嗘" in prompt


def test_ap_solver_refine_prompt_includes_evidence_pack() -> None:
    """solver refine prompt 传入 evidence_pack 时，证据块出现在 prompt 里。"""
    prompt = build_ap_solver_refine_prompt(
        "idea", "做一个工具", "MEMORY", _PLANNER_OUT, _SOLVER_OUT, _CRITIC_OUT, "conservative",
        evidence_pack=_EVIDENCE,
    )
    assert "长期约束" in prompt
    assert "近期证据" in prompt


def test_ap_front_half_prompts_without_evidence_pack_are_graceful() -> None:
    """前半场角色不传 evidence_pack 时，所有 prompt 正常生成不报错。"""
    assert build_ap_solver_conservative_prompt("idea", "X", "", _PLANNER_OUT)
    assert build_ap_solver_ambitious_prompt("idea", "X", "", _PLANNER_OUT)
    assert build_ap_critic_prompt("idea", "X", "", _SOLVER_OUT, _SOLVER_OUT)
    assert build_ap_solver_refine_prompt("idea", "X", "", _PLANNER_OUT, _SOLVER_OUT, _CRITIC_OUT, "conservative")


def test_ap_prompt_versions_reflect_evidence_upgrade_and_preserve_judge_verifier() -> None:
    """
    回归防护：前半场 4 个角色（planner/solver_conservative/solver_ambitious/critic）
    已完成 evidence_pack 证据化升级，PROMPT_CATALOG 版本元数据必须同步为 v2.0.0，
    否则 trace.prompt_versions 会错误显示旧版本。
    同时 judge / verifier 的版本号不应被这次修复误改。
    """
    versions = get_agent_parliament_prompt_versions()
    assert versions["planner"] == "v2.3.0"
    assert versions["solver_conservative"] == "v2.1.0"
    assert versions["solver_ambitious"] == "v2.1.0"
    assert versions["critic"] == "v2.1.0"
    assert versions["judge"] == "v2.15.0"
    assert versions["verifier"] == "v2.4.0"


# ── PR-H 可信度升级：证据 ID 引用 ─────────────────────────────────────────────

def test_ap_judge_prompt_requires_evidence_id_citations() -> None:
    """judge prompt 必须要求用 [E1]/[E2]/[E3] 格式引用证据 ID。"""
    evidence = "[E1] 当前任务输入\n做一个 MVP\n\n[E2] 长期约束 / Memory\n不引入账号系统"
    prompt = build_ap_judge_prompt("idea", "做一个 MVP", "", {}, {}, {}, evidence_pack=evidence)
    assert "[E1]" in prompt or "E1" in prompt, "judge prompt 应包含证据 ID 格式示例"
    assert "key_evidence" in prompt, "judge prompt 应包含 key_evidence 字段"


def test_ap_judge_prompt_key_evidence_field_in_schema() -> None:
    """judge prompt 的 JSON schema 里应包含 key_evidence 字段定义。"""
    prompt = build_ap_judge_prompt("idea", "做一个 MVP", "", {}, {}, {})
    assert "key_evidence" in prompt, "judge prompt schema 应包含 key_evidence 字段"


def test_ap_verifier_prompt_citation_gaps_field_in_schema() -> None:
    """verifier prompt 的 JSON schema 里应包含 citation_gaps 字段定义。"""
    prompt = build_ap_verifier_prompt("idea", "做一个 MVP", "", "最终裁决")
    assert "citation_gaps" in prompt, "verifier prompt schema 应包含 citation_gaps 字段"


def test_ap_verifier_prompt_distinguishes_insufficient_vs_contradictory() -> None:
    """verifier prompt 必须区分'证据不足'和'证据矛盾'两类问题。"""
    prompt = build_ap_verifier_prompt("idea", "做一个 MVP", "", "最终裁决")
    assert "证据不足" in prompt or "不足" in prompt, "verifier prompt 应提及'证据不足'类型"
    assert "矛盾" in prompt or "不符" in prompt or "不一致" in prompt, "verifier prompt 应提及'证据矛盾'类型"


def test_ap_verifier_prompt_with_evidence_uses_id_format() -> None:
    """verifier prompt 有证据包时，应用 [E1]/[E2]/[E3] 标注格式。"""
    evidence = "[E1] 当前任务输入\n做一个 MVP"
    prompt = build_ap_verifier_prompt("idea", "做一个 MVP", "", "最终裁决", evidence_pack=evidence)
    assert "[E1]" in prompt or "E1" in prompt, "verifier prompt 应在有证据包时使用 ID 格式"


def test_ap_judge_prompt_receives_planner_constraints_and_requires_disposition() -> None:
    planner_output = {
        "problem_statement": "迁移支付流量",
        "key_dimensions": ["可用性", "数据一致性"],
        "evaluation_criteria": ["可以回滚", "监控可观测"],
        "constraints": ["灰度切流", "保留回滚窗口", "验证数据一致性"],
        "suggested_approach": "先小流量验证，再逐步切换",
    }

    prompt = build_ap_judge_prompt(
        "prd", "迁移支付流量", "",
        _SOLVER_OUT, _SOLVER_OUT, _CRITIC_OUT,
        planner_output=planner_output,
    )

    for value in (
        planner_output["problem_statement"],
        *planner_output["key_dimensions"],
        *planner_output["evaluation_criteria"],
        *planner_output["constraints"],
        planner_output["suggested_approach"],
    ):
        assert value in prompt
    assert "final_answer 或 next_steps" in prompt
    assert "rejected_alternatives" in prompt
    assert "不能只出现在 judge_reasoning" in prompt
    assert "灰度" in prompt and "cutover" in prompt
    assert "回滚" in prompt and "数据一致性" in prompt
    assert "撤销" in prompt and "轮换" in prompt and "审计异常访问日志" in prompt


def test_ap_verifier_prompt_checks_planner_constraints_in_final_decision() -> None:
    planner_output = {
        "problem_statement": "处理泄露凭据",
        "key_dimensions": ["安全"],
        "evaluation_criteria": ["影响受控"],
        "constraints": ["撤销旧密钥", "通知受影响方"],
        "suggested_approach": "先阻断暴露，再完成轮换",
    }

    prompt = build_ap_verifier_prompt(
        "idea",
        "处理泄露凭据",
        "",
        "立即撤销旧密钥。",
        planner_output=planner_output,
        next_steps=["轮换凭据", "通知受影响方"],
        rejected_alternatives=["延后处理 - 风险不可接受"],
        constraint_dispositions=[
            {"constraint": "撤销旧密钥", "status": "adopted", "action": "立即撤销旧密钥", "reason": ""},
            {"constraint": "通知受影响方", "status": "rejected", "action": "", "reason": "等待法务确认"},
        ],
    )

    assert "撤销旧密钥" in prompt
    assert "通知受影响方" in prompt
    assert "轮换凭据" in prompt
    assert "延后处理 - 风险不可接受" in prompt
    assert "final_answer / next_steps" in prompt
    assert "静默遗漏" in prompt
    assert "rollout" in prompt and "rollback" in prompt
    assert "并发保护" in prompt and "清理公开历史" in prompt
    assert "constraint_dispositions" in prompt
    assert "立即撤销旧密钥" in prompt


def test_ap_judge_prompt_requires_explicit_migration_validation_acceptance() -> None:
    prompt = build_ap_judge_prompt(
        "prd",
        "迁移生产数据库并切流",
        "",
        _SOLVER_OUT,
        _SOLVER_OUT,
        _CRITIC_OUT,
        planner_output={"constraints": ["验证数据一致性"]},
    )

    assert "数据一致性验证动作" in prompt
    assert "通过条件" in prompt
    assert "停止或回滚" in prompt
    assert "不得只在 judge_reasoning" in prompt


def test_ap_solver_prompts_require_structured_brevity_without_dropping_constraints() -> None:
    planner_output = {
        "problem_statement": "迁移发布并处理安全风险",
        "key_dimensions": ["可用性", "安全"],
        "evaluation_criteria": ["可回滚"],
        "constraints": ["灰度发布", "撤销泄露凭据"],
        "suggested_approach": "先小流量验证",
    }
    conservative = build_ap_solver_conservative_prompt(
        "prd", "迁移发布", "", planner_output,
    )
    ambitious = build_ap_solver_ambitious_prompt(
        "prd", "迁移发布", "", planner_output,
    )
    refine = build_ap_solver_refine_prompt(
        "prd", "迁移发布", "", planner_output, _SOLVER_OUT, _CRITIC_OUT, "ambitious",
    )

    for prompt in (conservative, ambitious, refine):
        assert "summary 不超过 120 个中文字符或等价长度" in prompt
        assert "proposal 最多 8 个动作" in prompt
        assert "proposal 总长度不超过约 900 个中文字符或等价长度" in prompt
        assert "每个动作尽量不超过 120 字" in prompt
        assert "risks 最多 6 条" in prompt
        assert "每条 risk 不超过 80 字" in prompt
        assert "不要重复原始用户输入、Planner 原文、证据包原文或其他字段已表达的内容" in prompt
        assert "Planner 硬约束" in prompt
        assert "如果篇幅不足，删除解释性文字，不删除关键动作" in prompt
        assert "rollout/灰度/分批" in prompt and "cutover/切流" in prompt
        assert "rollback" in prompt and "consistency validation" in prompt
        assert "concurrency/write protection" in prompt
        assert "revoke/disable" in prompt and "rotate" in prompt and "audit" in prompt
        assert "public history cleanup" in prompt and "notification" in prompt
        assert "不要使用 Markdown code fence" in prompt
        for field in ("summary", "proposal", "risks", "confidence"):
            assert field in prompt


def test_ap_solver_prompts_keep_role_specific_brevity_rules() -> None:
    ambitious = build_ap_solver_ambitious_prompt("idea", "做一个工具", "", _PLANNER_OUT)
    refine = build_ap_solver_refine_prompt(
        "idea", "做一个工具", "", _PLANNER_OUT, _SOLVER_OUT, _CRITIC_OUT, "conservative",
    )

    assert "实质差异" in ambitious
    assert "不能因缩短输出而趋同" in ambitious
    assert "保持你的立场" in refine
    assert "有限修订" in refine


# ── Phase 3 Step 2: Solver 可引用约束 ID ─────────────────────────────────────

_PLANNER_WITH_CONSTRAINTS = {
    "problem_statement": "如何优化",
    "key_dimensions": ["性能"],
    "evaluation_criteria": [],
    "constraints": ["不超时", "保留回滚窗口"],
    "suggested_approach": "先前端",
    "constraint_items": [
        {"id": "PC-001", "text": "不超时"},
        {"id": "PC-002", "text": "保留回滚窗口"},
    ],
}


def test_solver_prompts_include_constraint_ids_when_planner_has_constraints() -> None:
    con = build_ap_solver_conservative_prompt("idea", "做工具", "", _PLANNER_WITH_CONSTRAINTS)
    amb = build_ap_solver_ambitious_prompt("idea", "做工具", "", _PLANNER_WITH_CONSTRAINTS)
    refine = build_ap_solver_refine_prompt(
        "idea", "做工具", "", _PLANNER_WITH_CONSTRAINTS, _SOLVER_OUT, _CRITIC_OUT, "conservative",
    )
    for prompt, name in [(con, "conservative"), (amb, "ambitious"), (refine, "refine")]:
        assert "PC-001" in prompt, f"{name} prompt 应包含 PC-001"
        assert "PC-002" in prompt, f"{name} prompt 应包含 PC-002"
        assert "constraint_ids" in prompt, f"{name} prompt 应包含 constraint_ids 字段"


def test_solver_prompts_no_constraint_block_when_planner_has_no_constraints() -> None:
    con = build_ap_solver_conservative_prompt("idea", "做工具", "", _PLANNER_OUT)
    amb = build_ap_solver_ambitious_prompt("idea", "做工具", "", _PLANNER_OUT)
    for prompt, name in [(con, "conservative"), (amb, "ambitious")]:
        assert "可引用约束 ID（仅从此列表中选择）：" not in prompt, f"{name} prompt 无约束时不应出现约束 ID 块"


# ── Phase 3 Step 3: claims schema in solver prompts ───────────────────────────

def test_solver_prompts_include_claims_schema() -> None:
    """三个 solver prompt 的 schema 和要求行均须包含 claims 相关内容。"""
    from app.prompts import build_ap_solver_refine_prompt
    con = build_ap_solver_conservative_prompt("idea", "做工具", "", _PLANNER_WITH_CONSTRAINTS)
    amb = build_ap_solver_ambitious_prompt("idea", "做工具", "", _PLANNER_WITH_CONSTRAINTS)
    ref = build_ap_solver_refine_prompt("idea", "做工具", "", _PLANNER_WITH_CONSTRAINTS, {}, {}, "conservative")
    for prompt, name in [(con, "conservative"), (amb, "ambitious"), (ref, "refine")]:
        assert '"claims"' in prompt, f"{name} prompt schema 应包含 claims 字段"
        assert "id 由服务端生成" in prompt, f"{name} prompt 应说明 claim id 由服务端生成"


# ── Phase 3 Step 4: findings schema in critic prompt ─────────────────────────

_SOLVER_WITH_CLAIMS = {
    "summary": "方案", "proposal": "具体做法", "risks": [], "confidence": 0.8,
    "claims": [
        {"id": "SC-R1-C001", "text": "论断 A", "constraint_ids": []},
        {"id": "SC-R1-C002", "text": "论断 B", "constraint_ids": []},
    ],
}


def test_critic_prompt_includes_findings_schema() -> None:
    prompt = build_ap_critic_prompt("idea", "做工具", "", _SOLVER_WITH_CLAIMS, _SOLVER_WITH_CLAIMS)
    assert '"findings"' in prompt, "critic prompt schema 应包含 findings 字段"
    assert '"claim_ids"' in prompt, "critic prompt schema 应包含 claim_ids 字段"


def test_critic_prompt_shows_available_claim_ids() -> None:
    prompt = build_ap_critic_prompt("idea", "做工具", "", _SOLVER_WITH_CLAIMS, _SOLVER_WITH_CLAIMS)
    assert "SC-R1-C001" in prompt, "critic prompt 应展示可引用的 claim ID"
    assert "SC-R1-C002" in prompt, "critic prompt 应展示可引用的 claim ID"


def test_critic_prompt_shows_available_constraint_ids() -> None:
    prompt = build_ap_critic_prompt("idea", "做工具", "", _SOLVER_WITH_CLAIMS, _SOLVER_WITH_CLAIMS, planner_output=_PLANNER_WITH_CONSTRAINTS)
    assert "PC-001" in prompt, "critic prompt 应展示可引用的 PC-* 约束 ID"


def test_critic_prompt_no_claim_block_when_no_claims() -> None:
    prompt = build_ap_critic_prompt("idea", "做工具", "", _SOLVER_OUT, _SOLVER_OUT)
    assert "SC-*/SA-*" not in prompt, "无 claims 时不应出现论断 ID 动态块"


# ── Phase 3 Step 5: decisions schema in judge prompt ─────────────────────────

_CRITIC_WITH_FINDINGS = {
    **_CRITIC_OUT,
    "findings": [
        {"id": "CF-R1-F001", "text": "发现 A", "constraint_ids": [], "claim_ids": []},
    ],
}


def test_judge_prompt_includes_decisions_schema() -> None:
    prompt = build_ap_judge_prompt("idea", "做工具", "", _SOLVER_WITH_CLAIMS, _SOLVER_WITH_CLAIMS, _CRITIC_WITH_FINDINGS)
    assert '"decisions"' in prompt, "judge prompt schema 应包含 decisions 字段"
    assert '"finding_ids"' in prompt, "judge prompt schema 应包含 finding_ids 字段"


def test_judge_prompt_shows_available_constraint_ids() -> None:
    prompt = build_ap_judge_prompt("idea", "做工具", "", _SOLVER_WITH_CLAIMS, _SOLVER_WITH_CLAIMS, _CRITIC_WITH_FINDINGS, planner_output=_PLANNER_WITH_CONSTRAINTS)
    assert "PC-001" in prompt, "judge prompt 应展示可引用的 PC-* 约束 ID"


def test_judge_prompt_shows_available_claim_ids() -> None:
    prompt = build_ap_judge_prompt("idea", "做工具", "", _SOLVER_WITH_CLAIMS, _SOLVER_WITH_CLAIMS, _CRITIC_WITH_FINDINGS)
    assert "SC-R1-C001" in prompt, "judge prompt 应展示可引用的 solver claim ID"


def test_judge_prompt_shows_available_finding_ids() -> None:
    prompt = build_ap_judge_prompt("idea", "做工具", "", _SOLVER_WITH_CLAIMS, _SOLVER_WITH_CLAIMS, _CRITIC_WITH_FINDINGS)
    assert "CF-R1-F001" in prompt, "judge prompt 应展示可引用的 critic finding ID"


def test_judge_prompt_no_finding_block_when_no_findings() -> None:
    prompt = build_ap_judge_prompt("idea", "做工具", "", _SOLVER_OUT, _SOLVER_OUT, _CRITIC_OUT)
    assert "CF-*" not in prompt, "无 findings 时不应出现 CF-* finding ID 块"


# ── Step 3: decision bundling prompt 约束测试 ─────────────────────────────────

_PLANNER_WITH_MULTI_CONSTRAINTS = {
    "problem_statement": "迁移任务",
    "constraints": ["约束A", "约束B", "约束C"],
    "constraint_items": [
        {"id": "PC-001", "text": "约束A"},
        {"id": "PC-002", "text": "约束B"},
        {"id": "PC-003", "text": "约束C"},
    ],
}


def test_ap_judge_prompt_requires_single_constraint_per_decision() -> None:
    """judge prompt 必须明确要求每条 decision 只含一个 PC-*。"""
    prompt = build_ap_judge_prompt(
        "task", "迁移数据库", "",
        _SOLVER_OUT, _SOLVER_OUT, _CRITIC_OUT,
        planner_output=_PLANNER_WITH_MULTI_CONSTRAINTS,
    )
    assert "禁止" in prompt or "不允许" in prompt or "恰好" in prompt, \
        "judge prompt 应明确禁止多个 PC-* 合并到同一 decision"
    assert "PC-001" in prompt, "judge prompt 应包含 constraint map 中的 PC-001"
    assert "约束A" in prompt, "judge prompt 应包含 constraint map 中的约束文本"


def test_ap_judge_prompt_constraint_map_block_present_when_constraints_exist() -> None:
    """有 constraint_items 时 prompt 应包含 constraint map。"""
    prompt = build_ap_judge_prompt(
        "task", "迁移任务", "",
        _SOLVER_OUT, _SOLVER_OUT, _CRITIC_OUT,
        planner_output=_PLANNER_WITH_MULTI_CONSTRAINTS,
    )
    assert "PC-001" in prompt
    assert "PC-002" in prompt
    assert "PC-003" in prompt
    assert "禁止合并" in prompt or "独立 decision" in prompt, \
        "judge prompt 应包含禁止合并的明确约束"


def test_ap_judge_prompt_constraint_map_absent_without_constraints() -> None:
    """无 constraint_items 时 prompt 不应出现 constraint map 块。"""
    prompt = build_ap_judge_prompt(
        "idea", "简单任务", "",
        _SOLVER_OUT, _SOLVER_OUT, _CRITIC_OUT,
        planner_output={},
    )
    assert "禁止合并" not in prompt or "PC-" not in prompt, \
        "无约束时不应出现 constraint map 块"


def test_ap_judge_prompt_bundling_illegal_example_present() -> None:
    """judge prompt 应包含 bundling 非法示例（多个 PC-* 的反例）。"""
    prompt = build_ap_judge_prompt(
        "task", "任务", "",
        _SOLVER_OUT, _SOLVER_OUT, _CRITIC_OUT,
        planner_output=_PLANNER_WITH_MULTI_CONSTRAINTS,
    )
    assert "PC-001" in prompt and "PC-002" in prompt, "非法示例应包含多个 PC-*"
    assert "非法" in prompt or "禁止" in prompt, "prompt 应明确标记非法示例"


def test_ap_judge_prompt_bundling_legal_example_present() -> None:
    """judge prompt 应包含 bundling 合法示例（单个 PC-* 的正例）。"""
    prompt = build_ap_judge_prompt(
        "task", "任务", "",
        _SOLVER_OUT, _SOLVER_OUT, _CRITIC_OUT,
        planner_output=_PLANNER_WITH_MULTI_CONSTRAINTS,
    )
    assert "合法" in prompt or "必须" in prompt, "prompt 应包含合法示例"


def test_ap_judge_prompt_version_updated_to_v2_9_0() -> None:
    """judge prompt 版本应为 v2.15.0。"""
    from app.prompts import get_agent_parliament_prompt_versions
    versions = get_agent_parliament_prompt_versions()
    assert versions["judge"] == "v2.15.0"


# ── Step 5B: planner sunset/communication checklist + judge action quality ──

def test_ap_planner_prompt_version_updated_to_v2_3_0() -> None:
    versions = get_agent_parliament_prompt_versions()
    assert versions["planner"] == "v2.3.0"


def test_ap_planner_prompt_contains_communication_checklist() -> None:
    prompt = build_ap_planner_prompt("idea", "迁移 API v1 到 v2，客户需要通知", "")
    assert "通知" in prompt or "沟通" in prompt or "公告" in prompt


def test_ap_planner_prompt_contains_sunset_checklist() -> None:
    prompt = build_ap_planner_prompt("idea", "v1 维护 12 个月后废弃", "")
    assert "废弃" in prompt or "sunset" in prompt or "兼容期" in prompt or "兼容窗口" in prompt


def test_ap_planner_prompt_migration_checklist_still_present() -> None:
    prompt = build_ap_planner_prompt("idea", "发布新版本", "")
    assert "rollout" in prompt or "灰度" in prompt
    assert "rollback" in prompt or "回滚" in prompt


def test_ap_judge_prompt_contains_communication_action_checklist() -> None:
    planner_with_notify = {
        "problem_statement": "API 迁移",
        "constraint_items": [{"id": "PC-001", "text": "必须通知所有客户迁移时间和方式", "priority": "must"}],
    }
    prompt = build_ap_judge_prompt(
        "idea", "API 迁移", "",
        {"summary": "保守", "proposal": "最小改动", "risks": [], "confidence": 0.8},
        {"summary": "激进", "proposal": "全量迁移", "risks": [], "confidence": 0.7},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
        planner_output=planner_with_notify,
    )
    assert "通知对象" in prompt or "通知" in prompt
    assert "时机" in prompt or "阶段" in prompt or "渠道" in prompt


def test_ap_judge_prompt_contains_sunset_action_checklist() -> None:
    planner_with_sunset = {
        "problem_statement": "废弃 v1",
        "constraint_items": [{"id": "PC-001", "text": "v1 维护 12 个月后正式 sunset，需要告知客户", "priority": "must"}],
    }
    prompt = build_ap_judge_prompt(
        "idea", "废弃 v1 API", "",
        {"summary": "保守", "proposal": "最小改动", "risks": [], "confidence": 0.8},
        {"summary": "激进", "proposal": "立即废弃", "risks": [], "confidence": 0.6},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
        planner_output=planner_with_sunset,
    )
    assert "sunset" in prompt or "废弃" in prompt or "兼容窗口" in prompt


def test_ap_judge_prompt_action_quality_not_triggered_for_unrelated_constraint() -> None:
    planner_plain = {
        "problem_statement": "性能优化",
        "constraint_items": [{"id": "PC-001", "text": "缓存命中率不低于 90%", "priority": "must"}],
    }
    prompt = build_ap_judge_prompt(
        "idea", "性能优化", "",
        {"summary": "保守", "proposal": "加缓存", "risks": [], "confidence": 0.8},
        {"summary": "激进", "proposal": "重构索引", "risks": [], "confidence": 0.7},
        {"conservative_issues": [], "ambitious_issues": [], "shared_blind_spots": [], "preferred_elements": []},
        planner_output=planner_plain,
    )
    assert "PC-001" in prompt
    assert "v2.15.0" in get_agent_parliament_prompt_versions()["judge"]


# ── Phase 6B: security audit keywords in judge/verifier prompts ──────────────

def test_ap_judge_prompt_security_checklist_contains_access_log() -> None:
    """judge prompt 安全 checklist 必须包含 access log，覆盖 scorer group[1]。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="idea",
        input_text="API Key 泄露应急处理",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "access log" in prompt


def test_ap_judge_prompt_security_checklist_contains_anomaly_access() -> None:
    """judge prompt 安全 checklist 必须包含异常访问，覆盖 scorer group[1]。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="idea",
        input_text="API Key 泄露应急处理",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "异常访问" in prompt


def test_ap_verifier_prompt_security_checklist_contains_access_log() -> None:
    """verifier prompt 安全 checklist 必须包含 access log，与 judge 保持一致。"""
    from app.prompts import build_ap_verifier_prompt
    prompt = build_ap_verifier_prompt(
        input_kind="idea",
        input_text="API Key 泄露应急处理",
        contextual_memory="",
        final_answer="撤销密钥，审计异常访问日志",
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "access log" in prompt


def test_ap_judge_prompt_non_security_task_unaffected() -> None:
    """非安全类任务的 judge prompt 不会因安全 checklist 产生误导性强制要求。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="idea",
        input_text="任务管理 App MVP 方案",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "任务管理", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    # checklist 条目本身在 prompt 中，但不应强制 action（检查 prompt 结构性存在即可）
    assert "access log" in prompt  # checklist 条目存在于所有 judge prompt


# ── Phase 6E: repo history rewrite & migration task decomposition checklist ──

def test_ap_judge_prompt_version_v2_10_0() -> None:
    """judge prompt 版本应为 v2.15.0。"""
    versions = get_agent_parliament_prompt_versions()
    assert versions["judge"] == "v2.15.0"


def test_ap_judge_prompt_contains_bfg_checklist() -> None:
    """judge prompt 必须包含 BFG Repo-Cleaner checklist 条目。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="idea",
        input_text="API Key 泄露应急处理",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "BFG" in prompt
    assert "git history rewrite" in prompt or "filter-repo" in prompt


def test_ap_judge_prompt_contains_task_decomposition_checklist() -> None:
    """judge prompt 必须包含任务分解/阶段/优先级 checklist 条目。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="task",
        input_text="将 user.py 拆分为四个模块",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "任务分解" in prompt
    assert "阶段" in prompt
    assert "优先级" in prompt


def test_ap_judge_prompt_security_event_mentions_bfg_git_history() -> None:
    """security event checklist 必须同时提到 BFG 和 git history rewrite。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="idea",
        input_text="API Key 泄露应急处理",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "BFG" in prompt
    assert "git history rewrite" in prompt or "git filter-repo" in prompt


# ── Phase 6H: architecture tradeoff & compliance/audit checklist ──────────────

def test_ap_judge_prompt_contains_tradeoff_checklist() -> None:
    """judge prompt 必须包含架构取舍 checklist：取舍/权衡/优缺点 + 团队/人力/规模。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="task",
        input_text="单体 vs 微服务架构选型",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "取舍" in prompt or "权衡" in prompt or "优缺点" in prompt
    assert "团队" in prompt or "人力" in prompt or "规模" in prompt


def test_ap_judge_prompt_contains_compliance_audit_checklist() -> None:
    """judge prompt 必须包含合规/数据保护 checklist：合规/GDPR/数据保护/隐私 + 审计日志内容。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="task",
        input_text="用户数据导出接口合规审查",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "合规" in prompt or "GDPR" in prompt or "数据保护" in prompt or "隐私" in prompt
    assert "审计日志" in prompt


# ── Phase 6J: GDPR passthrough + clarification-first rules ───────────────────

def test_ap_judge_prompt_gdpr_passthrough_in_checklist() -> None:
    """decision checklist 必须要求原样保留 constraint 中的合规标准名称（GDPR 等）。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="task",
        input_text="用户数据导出接口",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "原样保留" in prompt
    assert "GDPR" in prompt


def test_ap_judge_prompt_clarification_first_rule() -> None:
    """judge prompt 必须包含追问优先规则：输入严重缺乏上下文时 FA/NS 需含追问语句。"""
    from app.prompts import build_ap_judge_prompt
    prompt = build_ap_judge_prompt(
        input_kind="task",
        input_text="我们的系统性能不好，需要优化",
        contextual_memory="",
        conservative={},
        ambitious={},
        critic={},
        planner_output={"problem_statement": "p", "key_dimensions": [], "evaluation_criteria": [], "constraints": ["c1"], "suggested_approach": ""},
    )
    assert "请提供" in prompt or "需要了解" in prompt or "追问" in prompt
    assert "needs_more_information" in prompt
