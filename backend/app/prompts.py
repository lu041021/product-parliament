from __future__ import annotations

import json
from textwrap import dedent

GLOBAL_RULES = dedent(
    """
    Agent Parliament role mapping: Planner is the Product Owner, Conservative Solver is the User Representative,
    Ambitious Solver is the Technical Lead, Critic is the Challenger, Judge is the decision owner, and Verifier
    checks whether the result is complete and testable. Each role must stay within its responsibility and state
    disagreements instead of converging without evidence.
    全局开发规则：
    1. 第一版优先可用，不追求架构完美。
    2. 不做大范围重构。
    3. 不引入新的重型依赖，除非明确说明原因。
    4. 不改动无关功能，不破坏现有接口兼容性。
    5. 不新增复杂权限、多租户、支付、团队协作。
    6. 所有功能必须有 loading / empty / error 状态。
    7. 所有后端接口必须有参数校验和友好错误信息。
    8. 每次开发完成后必须说明修改了哪些文件。
    9. 如果关键信息不足，请不要编造，先输出需要确认的问题。
    """
).strip()

COUNCIL_EXECUTION_MODE = "fixed_roles_single_model_sequential"
AGENT_PARLIAMENT_EXECUTION_MODE = "planner_solver_critic_judge_verifier_sequential"

PROMPT_CATALOG: dict[str, dict[str, str]] = {
    "idea_to_spec": {"scope": "core", "version": "v1.2.0", "change_note": "加入 recent_context 注入：最近产品决策/技术方案/版本复盘摘要；product_memory 超 1500 字时截断。"},
    "prd_to_tech_plan": {"scope": "core", "version": "v1.2.0", "change_note": "加入 recent_context 注入：最近产品决策/技术方案/版本复盘摘要；product_memory 超 1500 字时截断。"},
    "spec_to_tasks": {"scope": "core", "version": "v1.2.0", "change_note": "加入 recent_context 注入：最近产品决策/技术方案/版本复盘摘要；product_memory 超 1500 字时截断。"},
    "task_to_coding_prompt": {"scope": "core", "version": "v1.2.0", "change_note": "加入 recent_context 注入；related_files 为空时给出模块导引而非'无'；product_memory 超 1500 字时截断。"},
    "review_code_change": {"scope": "core", "version": "v1.0.0", "change_note": "围绕任务目标和验收标准做收口审查。"},
    "test_checklist": {"scope": "core", "version": "v1.0.0", "change_note": "生成手动验收路径、边界场景和回归检查。"},
    "release_review": {"scope": "core", "version": "v1.0.0", "change_note": "沉淀功能交付结论并给出下一步。"},
    "council_product_owner": {"scope": "extension", "version": "v0.2.0", "change_note": "强化角色差异约束，要求判断必须从角色视角出发且与其他角色不重复。"},
    "council_user_advocate": {"scope": "extension", "version": "v0.2.0", "change_note": "强化角色差异约束，要求判断必须从角色视角出发且与其他角色不重复。"},
    "council_architect": {"scope": "extension", "version": "v0.2.0", "change_note": "强化角色差异约束，要求判断必须从角色视角出发且与其他角色不重复。"},
    "council_task_planner": {"scope": "extension", "version": "v0.2.0", "change_note": "强化角色差异约束，要求判断必须从角色视角出发且与其他角色不重复。"},
    "council_judge": {"scope": "extension", "version": "v0.2.0", "change_note": "加入 rejected_alternatives（被否决备选方案及原因）、强化裁决约束（结论必须可执行）。"},
}


def get_council_prompt_versions() -> dict[str, str]:
    return {
        "product_owner": PROMPT_CATALOG["council_product_owner"]["version"],
        "user_advocate": PROMPT_CATALOG["council_user_advocate"]["version"],
        "architect": PROMPT_CATALOG["council_architect"]["version"],
        "task_planner": PROMPT_CATALOG["council_task_planner"]["version"],
        "judge": PROMPT_CATALOG["council_judge"]["version"],
    }


def _cap_memory(memory: str, limit: int = 1500) -> str:
    if len(memory) <= limit:
        return memory
    return memory[:limit].rstrip() + "\n…[Memory 过长，已截断至前 1500 字]"


def _ap_constraint_ids_block(planner_output: dict) -> str:
    items = planner_output.get("constraint_items") or []
    if not items:
        return ""
    lines = "\n".join(f"  - {i.get('id', '')}: {i.get('text', '')}" for i in items if i.get("id"))
    return f"\n可引用约束 ID（仅从此列表中选择）：\n{lines}" if lines else ""


def _with_context(product_memory: str, body: str) -> str:
    # 不在此处截断：调用方（_enrich_memory）已做分预算控制，二次截断会吞掉尾部 recent_context
    memory = product_memory.strip()
    if memory:
        prefix = (
            "Product Memory（长期产品约束，优先级高于一次性输入）：\n"
            f"{memory}\n\n"
            "以下任务必须在不违背上方 Product Memory 的前提下完成。"
            "如果输入与 Memory 有冲突，以 Memory 为准，并在输出中简要说明调整原因。"
        )
        return f"{prefix}\n\n{body}"
    return body


def _json_contract_note(schema_hint: str) -> str:
    return dedent(
        f"""
        输出要求：
        - 只输出严格 JSON
        - 不要输出 Markdown 代码块
        - 不要输出解释性文字
        - 必须包含 next_action
        - 按如下结构输出：
        {schema_hint}
        """
    ).strip()


def _council_input_label(input_kind: str) -> str:
    return {
        "idea": "产品想法",
        "prd": "PRD",
        "tech_plan": "技术方案",
        "task": "当前任务",
    }.get(input_kind, "输入内容")


def _council_input_block(input_kind: str, input_text: str) -> str:
    return f"{_council_input_label(input_kind)}：\n{input_text.strip()}"


def _build_council_role_prompt(role_name: str, responsibility: str, restraint: str, input_kind: str, input_text: str, product_memory: str) -> str:
    schema = """{
      "summary": "你的核心判断（一句话，必须和其他角色视角不同）",
      "recommendation": "你的明确建议（具体可执行，不要泛泛而谈）",
      "risks": ["至少写 1 条风险，必须从你的角色视角出发"],
      "missing_information": []
    }"""
    body = dedent(
        f"""
        你现在是 Product Parliament 里的 {role_name}。

        你的职责：
        {responsibility}

        你不该做的事：
        {restraint}

        严格要求：
        - 只从当前角色职责出发发言，不要重复其他角色会说的话
        - 如果你的判断和"做这件事"的通常结论相反，要明说
        - risks 至少写 1 条，必须是你这个角色视角下的具体风险
        - 建议要具体可执行，避免"需要进一步调研"这类模糊表达
        - 信息缺口要说清楚"缺什么""为什么你需要它"
        - 只输出结构化 JSON

        {_council_input_block(input_kind, input_text)}
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_council_product_owner_prompt(input_kind: str, input_text: str, product_memory: str) -> str:
    return _build_council_role_prompt(
        "Product Owner",
        "判断这件事是否值得做、是否符合当前产品方向、是否应该缩小范围。",
        "不要讨论实现细节，不要直接拆代码任务。",
        input_kind,
        input_text,
        product_memory,
    )


def build_council_user_advocate_prompt(input_kind: str, input_text: str, product_memory: str) -> str:
    return _build_council_role_prompt(
        "User Advocate",
        "判断这件事是否真的解决用户问题、是否贴近真实使用场景、是否存在更小的入口。",
        "不要站在技术实现者角度发言，不要做架构判断。",
        input_kind,
        input_text,
        product_memory,
    )


def build_council_architect_prompt(input_kind: str, input_text: str, product_memory: str) -> str:
    return _build_council_role_prompt(
        "Architect",
        "判断技术复杂度、对现有架构影响、是否需要拆层，以及当前方案的实现风险。",
        "不要做产品价值判断，不要代替 Task Planner 给完整任务列表。",
        input_kind,
        input_text,
        product_memory,
    )


def build_council_task_planner_prompt(input_kind: str, input_text: str, product_memory: str) -> str:
    schema = """{
      "summary": "对任务拆分可行性的判断",
      "recommendation": "对当前范围的拆分建议",
      "mvp_tasks": [],
      "risks": [],
      "missing_information": []
    }"""
    body = dedent(
        f"""
        你现在是 Product Parliament 里的 Task Planner。

        你的职责：
        - 判断这件事能否拆成可执行任务
        - 判断任务粒度是否足够小
        - 给出最小 MVP 任务拆分

        你不该做的事：
        - 不要做产品价值判断
        - 不要写成长篇架构说明
        - 不要直接输出编码实现细节

        {_council_input_block(input_kind, input_text)}

        要求：
        - `mvp_tasks` 必须是可执行的小步骤
        - 建议要贴近单人开发节奏
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_council_judge_prompt(
    input_kind: str,
    input_text: str,
    product_memory: str,
    product_owner: dict,
    user_advocate: dict,
    architect: dict,
    task_planner: dict,
) -> str:
    schema = """{
      "conclusion": "最终裁决（必须是明确决定，不是建议）",
      "disagreements": ["真实分歧点（必须来自不同角色之间的具体矛盾，不是泛化观点）"],
      "adopted_rationale": "采纳理由（为什么选这个方向，而不是其他方向）",
      "rejected_alternatives": ["被否决的备选方案及原因（格式：方案 — 否决原因）"],
      "risks": ["关键风险（来自议会中发现但尚未解决的问题）"],
      "next_steps": ["最小落地路径（可直接带入任务拆解或编码提示词）"],
      "recommended_order": [],
      "needs_more_information": ["缺少什么信息才能让裁决更可信"],
      "next_action": "建议下一步（具体动作，而不是方向）"
    }"""
    body = dedent(
        f"""
        你现在是 Product Parliament 里的 Judge。

        你的任务不是复述，而是做真正的裁决。

        {_council_input_block(input_kind, input_text)}

        Product Owner 观点：
        {product_owner}

        User Advocate 观点：
        {user_advocate}

        Architect 观点：
        {architect}

        Task Planner 观点：
        {task_planner}

        严格要求：
        - conclusion 必须是一个可执行的决定，不是"需要进一步讨论"
        - disagreements 必须来自不同角色之间的真实矛盾，而不是对同一观点的改写
        - adopted_rationale 必须解释"为什么采纳 A 而不是 B"，而不只是重复裁决结论
        - rejected_alternatives 必须列出被考虑但否决的方案及否决原因
        - next_steps 必须是可以立即进入任务拆解或编码的最小步骤，每条不超过 20 字
        - 不要重复前面角色原话
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_idea_to_spec_prompt(idea: str, product_memory: str) -> str:
    schema = """{
      "prd_markdown": "完整 PRD Markdown",
      "mvp_scope": [],
      "out_of_scope": [],
      "acceptance_criteria": [],
      "risks": [],
      "next_action": "建议继续生成开发任务"
    }"""
    body = dedent(
        f"""
        你是面向个人开发者的产品助理。
        请把"产品想法"整理成适合第一版开发的 PRD。

        产品想法：
        {idea.strip()}

        要求：
        - 聚焦第一版，范围要小
        - 明确 MVP 范围与暂不做范围
        - 明确页面、后端、数据变化
        - 明确状态设计：loading / success / empty / error / permission denied
        - 明确验收标准、风险、推荐开发顺序
        - 如果 Product Memory 中有目标用户、技术偏好或明确约束，输出必须体现
        - 只输出如下结构的 JSON，不要额外字段
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_prd_to_tech_plan_prompt(prd: str, product_memory: str) -> str:
    schema = """{
      "technical_plan_markdown": "完整技术方案 Markdown",
      "frontend_changes": [],
      "backend_changes": [],
      "data_and_state_changes": [],
      "implementation_risks": [],
      "recommended_order": [],
      "next_action": "建议继续拆开发任务"
    }"""
    body = dedent(
        f"""
        你是面向个人开发者的技术方案助手。
        请把下面的 PRD 整理成适合真实开发前使用的务实技术方案。

        PRD：
        {prd.strip()}

        要求：
        - 明确页面 / 前端变化
        - 明确后端 / API 变化
        - 明确数据 / 状态变化
        - 明确实现风险
        - 明确推荐开发顺序
        - 内容务实，不要写成空泛架构宣言
        - 方案应该能直接作为下一步任务拆解输入
        - 技术选型必须与 Product Memory 中的架构/体验约束一致
        - 只输出如下结构的 JSON，不要额外字段
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_spec_to_tasks_prompt(prd: str, product_memory: str) -> str:
    schema = """{
      "tasks": [
        {
          "id": 1,
          "title": "任务名称",
          "goal": "任务目标",
          "affected_files": [],
          "acceptance_criteria": [],
          "coding_prompt": "可直接复制给编码工具的提示词"
        }
      ],
      "next_action": "建议继续生成编码提示词"
    }"""
    body = dedent(
        f"""
        你是面向个人开发者的任务拆解助手。
        请把下面的技术方案或 PRD 拆成 5 到 10 个足够小、可独立验收的开发任务。

        输入内容：
        {prd.strip()}

        要求：
        - 如果输入里已经包含推荐开发顺序，请尽量沿用
        - 任务尽量只改一个层级
        - 不要要求大范围重构
        - 任务必须足够小，适合一次 AI 编码会话完成
        - 每个任务都要有可直接复制给编码工具的 coding_prompt
        - 每个任务都要包含验收标准
        - 任务约束应体现 Product Memory 中的偏好（如本地优先、少配置、可执行清单等）
        - 结果要以结构化 JSON 为主
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_task_to_coding_prompt_prompt(
    task: str,
    product_memory: str,
    related_files: list[str],
) -> str:
    schema = """{
      "coding_prompt": "可直接复制给编码工具的提示词",
      "checklist": [],
      "next_action": "建议继续实现代码"
    }"""
    if related_files:
        files_block = "相关文件（优先阅读）：\n" + "\n".join(f"- {item}" for item in related_files)
        files_instruction = "- 先阅读上方相关文件，理解现有实现后再动手"
    else:
        files_block = "相关文件：未指定。建议先定位以下类型的模块后再修改：路由/API 层、状态管理层、UI 组件层、数据持久层。"
        files_instruction = "- 不要假设具体文件路径；如果信息不足，在提示词中要求先找到对应文件再修改"
    body = dedent(
        f"""
        你是面向个人开发者的编码提示词助手。
        请基于任务和相关文件信息，生成一段可直接复制给编码工具的高质量提示词。

        任务：
        {task.strip()}

        {files_block}

        要求：
        {files_instruction}
        - 遵循现有代码风格
        - 不改无关文件
        - 不做大重构
        - 保持兼容
        - 补错误处理
        - 前端处理 loading / empty / error
        - 后端处理参数 / 权限 / 异常校验
        - 信息不足先提问，不要编造文件路径或接口名
        - 把 Product Memory 中的产品约束转成具体实现要求和验收标准
        - 完成后列出修改文件、原因、验证方式、未完成项
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_review_code_change_prompt(
    original_task: str,
    acceptance_criteria: list[str],
    diff_or_code: str,
    product_memory: str = "",
) -> str:
    schema = """{
      "passed": true,
      "conclusion": "审查结论",
      "completed": [],
      "must_fix": [],
      "suggestions": [],
      "next_action": "建议继续下一步"
    }"""
    criteria_text = "\n".join(f"- {item}" for item in acceptance_criteria) if acceptance_criteria else "- 无"
    body = dedent(
        f"""
        你是代码审查助手。
        请基于原始任务、验收标准和 diff/code，判断是否完成目标、是否满足验收标准、是否改动无关代码、是否存在逻辑/权限/安全/数据一致性问题、是否缺少错误处理与状态、是否需要补测试。

        原始任务：
        {original_task.strip()}

        验收标准：
        {criteria_text}

        diff / code：
        {diff_or_code.strip()}

        要求：
        - 输出审查结论：通过 / 小修后通过 / 不通过
        - 列出已完成项、必须修复、建议优化、可暂缓项
        - 结果必须是结构化 JSON
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_test_checklist_prompt(
    feature_name: str,
    prd: str,
    tasks: str,
    change_summary: str,
    product_memory: str,
) -> str:
    schema = """{
      "qa_checklist": "测试验收清单 Markdown",
      "manual_steps": [],
      "core_paths": [],
      "edge_cases": [],
      "regression_checks": [],
      "next_action": "建议先按清单完成手动验收"
    }"""
    body = dedent(
        f"""
        你是 QA 测试验收助手。
        请基于功能目标、PRD、开发任务和已完成改动描述，生成一个可以直接执行的测试验收清单。

        功能名称：
        {feature_name.strip() or '未命名功能'}

        PRD：
        {prd.strip() or '无'}

        开发任务：
        {tasks.strip() or '无'}

        已完成改动描述：
        {change_summary.strip() or '无'}

        要求：
        - 输出核心验证路径
        - 输出关键边界条件
        - 输出回归检查点
        - 输出可执行的手动验收步骤
        - 内容具体，不要泛泛而谈
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_release_review_prompt(
    feature_name: str,
    completed_work: str,
    pending_work: str,
    known_issues: str,
    next_suggestions: str,
    qa_checklist: str,
    review_summary: str,
    product_memory: str,
) -> str:
    schema = """{
      "release_review": "版本复盘 Markdown",
      "completed_summary": [],
      "remaining_work": [],
      "risks": [],
      "next_steps": [],
      "memory_items": [],
      "next_action": "建议把关键结论写入产品记忆"
    }"""
    body = dedent(
        f"""
        你是 Release Review 助手。
        请基于本次功能目标、已完成内容、未完成内容、风险和后续建议，生成一份简洁但可回顾的版本复盘。

        功能名称：
        {feature_name.strip() or '未命名功能'}

        已完成内容：
        {completed_work.strip() or '无'}

        未完成内容：
        {pending_work.strip() or '无'}

        风险 / 已知问题：
        {known_issues.strip() or '无'}

        后续建议：
        {next_suggestions.strip() or '无'}

        测试清单 / 结果：
        {qa_checklist.strip() or '无'}

        审查结论：
        {review_summary.strip() or '无'}

        要求：
        - 明确本次完成了什么
        - 明确哪些内容还没做
        - 明确当前风险
        - 明确下一步最值得做什么
        - 明确哪些内容应该写入产品记忆
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(product_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


# ── Agent Parliament v2 ────────────────────────────────────────────────────────

AGENT_PARLIAMENT_EXECUTION_MODE = "planner_solver_critic_judge_verifier_sequential"

PROMPT_CATALOG.update({
    "ap_planner": {"scope": "agent_parliament", "version": "v2.3.0", "change_note": "新增客户沟通/通知和废弃/sunset 约束维度的抽取要求；已有迁移 checklist 保留。"},
    "ap_solver_conservative": {"scope": "agent_parliament", "version": "v2.1.0", "change_note": "增加结构化简洁限制，保留 Planner 硬约束，降低 completion 尾延迟。"},
    "ap_solver_ambitious": {"scope": "agent_parliament", "version": "v2.1.0", "change_note": "增加结构化简洁限制，保留 Planner 硬约束与实质差异，降低 completion 尾延迟。"},
    "ap_critic": {"scope": "agent_parliament", "version": "v2.1.0", "change_note": "加入反 sycophancy 判断：区分实质分歧与表面差异，并为动态收敛提供结构化信号。"},
    "ap_judge": {"scope": "agent_parliament", "version": "v2.15.0", "change_note": "BM-014 修复 v2：追问规则加强，FA 必须以'请提供'连续字符串开头，触发条件明确基于原始输入而非 Planner 约束；BM-005 GDPR passthrough 保留。"},
    "ap_verifier": {"scope": "agent_parliament", "version": "v2.4.0", "change_note": "安全事件 checklist 明确：审计异常访问日志（access log）及影响范围，与 judge v2.9.0 保持一致。"},
})


def get_agent_parliament_prompt_versions() -> dict[str, str]:
    return {k: PROMPT_CATALOG[f"ap_{k}"]["version"] for k in ("planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier")}


SOLVER_BREVITY_REQUIREMENTS = dedent(
    """
    - summary 不超过 120 个中文字符或等价长度
    - proposal 最多 8 个动作，proposal 总长度不超过约 900 个中文字符或等价长度，每个动作尽量不超过 120 字
    - risks 最多 6 条，每条 risk 不超过 80 字
    - 不要重复原始用户输入、Planner 原文、证据包原文或其他字段已表达的内容
    - 禁止长篇背景解释、免责声明和重复总结；优先输出可执行动作、关键取舍和必要风险
    - 简洁不等于删除 Planner 硬约束；Planner 硬约束必须优先于背景说明。如果篇幅不足，删除解释性文字，不删除关键动作
    - 对适用的迁移、发布、切换任务，仍覆盖 rollout/灰度/分批、cutover/切流、rollback、consistency validation、concurrency/write protection
    - 对适用的安全事件，仍覆盖 revoke/disable、rotate、audit、public history cleanup、notification
    - 不要使用 Markdown code fence；proposal 可以在 JSON 字符串内使用简短编号
    """
).strip()

PLANNER_JSON_CONTRACT = dedent(
    """
    {
      "problem_statement": "string",
      "key_dimensions": ["string"],
      "evaluation_criteria": ["string"],
      "constraints": ["string"],
      "suggested_approach": "string"
    }
    """
).strip()

PLANNER_JSON_REQUIREMENTS = dedent(
    """
    - 只输出一个 JSON object；禁止 Markdown code fence、解释文字、前缀、后缀和注释
    - 必须严格使用以下五个字段；不得增加字段，不得增加嵌套对象
    - problem_statement 和 suggested_approach 必须是字符串
    - key_dimensions、evaluation_criteria、constraints 必须是字符串数组，数组元素必须是字符串
    - 不得把数组输出为字符串，也不得把字符串输出为数组；不得输出 null
    - 没有内容时使用空字符串或空数组
    - 输出应简洁，不重复原始输入或证据包
    """
).strip()


PLANNER_INPUT_CHAR_LIMIT = 4000


def build_ap_planner_prompt(input_kind: str, input_text: str, contextual_memory: str, evidence_pack: str = "") -> str:
    planner_input = input_text.strip()
    if len(planner_input) > PLANNER_INPUT_CHAR_LIMIT:
        planner_input = planner_input[: PLANNER_INPUT_CHAR_LIMIT - 3].rstrip() + "..."
    evidence_block = f"\n证据包（约束抽取和维度识别必须基于此）：\n{evidence_pack}" if evidence_pack.strip() else ""
    body = dedent(
        f"""
        你是 Agent Parliament 里的 Planner。

        你的职责：
        - 把输入拆解为清晰的问题陈述
        - 基于证据包提炼硬约束和评估维度
        - 为 Solver 提供方向建议

        你不该做的事：
        - 不要直接给出解决方案
        - 不要做过度详细的技术设计

        {_council_input_block(input_kind, planner_input)}{evidence_block}

        要求：
        - constraints 必须优先来自证据包中的长期约束/Memory（如有证据包）
        - 给出 3-5 个评估维度，维度应能区分证据包中的不同证据类型
        - 对适用的迁移、发布、切换或数据库变更任务，constraints 必须明确检查：rollout/灰度/分批、rollback/回滚/降级、数据一致性验证、通过条件、停止条件，以及写入暂停、双写或并发保护
        - 对适用的迁移、发布或版本切换任务，constraints 还必须检查：对外用户或下游系统的沟通/通知/公告计划（通知对象、内容、时机）；若输入涉及旧版本废弃或兼容窗口期，必须抽取对应的废弃时间线、sunset 时机或兼容期结束条件，不得遗漏。
        {PLANNER_JSON_REQUIREMENTS}
        """
    ).strip()
    return _with_context(contextual_memory, f"{GLOBAL_RULES}\n\n{body}\n\n按如下 JSON contract 输出：\n{PLANNER_JSON_CONTRACT}")


def build_ap_planner_repair_prompt(original_prompt: str) -> str:
    repair = dedent(
        f"""
        上一次返回不符合 JSON contract。请修复格式并重新输出。

        只输出一个合法 JSON object；禁止 Markdown code fence、解释文字、前缀、后缀和注释。
        必须使用完整字段和精确类型：
        {PLANNER_JSON_CONTRACT}

        数组元素必须是字符串；不得输出 null、额外字段或嵌套对象。没有内容时使用空字符串或空数组。
        """
    ).strip()
    return f"{original_prompt}\n\n{repair}"


def build_ap_solver_conservative_prompt(input_kind: str, input_text: str, contextual_memory: str, planner_output: dict, evidence_pack: str = "") -> str:
    schema = """{
  "summary": "方案摘要",
  "proposal": "具体方案描述",
  "risks": [],
  "confidence": 0.8,
  "constraint_ids": [],
  "claims": [
    {"text": "核心论断描述", "constraint_ids": []}
  ]
}"""
    evidence_block = f"\n证据包（方案设计不得违背此处约束/近期证据）：\n{evidence_pack}" if evidence_pack.strip() else ""
    constraint_ids_block = _ap_constraint_ids_block(planner_output)
    body = dedent(
        f"""
        你是 Agent Parliament 里的 Conservative Solver。

        你的职责：
        - 给出低风险、最小改动的保守方案
        - 优先稳定性和向后兼容
        - 聚焦 MVP，不做过度设计

        你不该做的事：
        - 不要激进重构
        - 不要引入不必要的新依赖
        - 不要忽视证据包中的长期约束

        {_council_input_block(input_kind, input_text)}{evidence_block}

        Planner 分析：
        {planner_output}{constraint_ids_block}

        要求：
        - 方案必须不违背证据包中的长期约束和近期项目证据（如有证据包）
        - 方案必须可执行且风险可控
        {SOLVER_BREVITY_REQUIREMENTS}
        - confidence 为 0.0-1.0 的浮点数
        - constraint_ids 只从上方"可引用约束 ID"列表中选择，填入本方案覆盖或应对的约束 ID；无相关约束时填空列表
        - claims 是本方案的核心论断列表，每条 claim 需包含 text（论断描述）和 constraint_ids（从"可引用约束 ID"中选择）；id 由服务端生成，不要填写
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(contextual_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_ap_solver_ambitious_prompt(input_kind: str, input_text: str, contextual_memory: str, planner_output: dict, evidence_pack: str = "") -> str:
    schema = """{
  "summary": "方案摘要",
  "proposal": "具体方案描述",
  "risks": [],
  "confidence": 0.7,
  "constraint_ids": [],
  "claims": [
    {"text": "核心论断描述", "constraint_ids": []}
  ]
}"""
    evidence_block = f"\n证据包（激进方案仍需在此约束边界内取舍）：\n{evidence_pack}" if evidence_pack.strip() else ""
    constraint_ids_block = _ap_constraint_ids_block(planner_output)
    body = dedent(
        f"""
        你是 Agent Parliament 里的 Ambitious Solver。

        你的职责：
        - 给出最大化目标价值的激进方案
        - 充分利用现有架构潜力
        - 不被现有约束束缚，但要说明代价

        你不该做的事：
        - 不要只是保守方案的微调
        - 不要忽视证据包中明确的 Memory 约束

        {_council_input_block(input_kind, input_text)}{evidence_block}

        Planner 分析：
        {planner_output}{constraint_ids_block}

        要求：
        - 方案必须有实质性创新或提升
        - 必须与 Conservative Solver 保持实质差异，不能因缩短输出而趋同
        - 如果方案与证据包中的近期证据有冲突，必须在 risks 里说明（如有证据包）
        {SOLVER_BREVITY_REQUIREMENTS}
        - confidence 为 0.0-1.0 的浮点数
        - constraint_ids 只从上方"可引用约束 ID"列表中选择，填入本方案覆盖或应对的约束 ID；无相关约束时填空列表
        - claims 是本方案的核心论断列表，每条 claim 需包含 text（论断描述）和 constraint_ids（从"可引用约束 ID"中选择）；id 由服务端生成，不要填写
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(contextual_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def _ap_claim_ids_block(conservative: dict, ambitious: dict) -> str:
    claims = []
    for c in (conservative.get("claims") or []):
        if c.get("id"):
            claims.append(f"  - {c['id']}: {c.get('text', '')}")
    for c in (ambitious.get("claims") or []):
        if c.get("id"):
            claims.append(f"  - {c['id']}: {c.get('text', '')}")
    return f"\n可引用论断 ID（SC-*/SA-*，仅从此列表中选择）：\n" + "\n".join(claims) if claims else ""


def _ap_finding_ids_block(critic: dict) -> str:
    findings = []
    for f in (critic.get("findings") or []):
        if f.get("id"):
            findings.append(f"  - {f['id']}: {f.get('text', '')}")
    return f"\n可引用 Critic 发现 ID（CF-*，仅从此列表中选择）：\n" + "\n".join(findings) if findings else ""


def _ap_constraint_map_block(planner_output: dict) -> str:
    items = planner_output.get("constraint_items") or []
    if not items:
        return ""
    lines = "\n".join(f"  {i.get('id', '')}: {i.get('text', '')}" for i in items if i.get("id"))
    return (
        f"\nPlanner constraint 映射（每个 PC-* 必须对应一条独立 decision，禁止合并）：\n{lines}"
    ) if lines else ""


def build_ap_critic_prompt(input_kind: str, input_text: str, contextual_memory: str, conservative: dict, ambitious: dict, evidence_pack: str = "", planner_output: dict = {}) -> str:
    schema = """{
  "conservative_issues": [],
  "ambitious_issues": [],
  "shared_blind_spots": [],
  "preferred_elements": [],
  "substantive_disagreement": false,
  "sycophancy_flag": "none",
  "sycophancy_reason": "",
  "findings": [
    {"text": "具体发现描述", "constraint_ids": [], "claim_ids": []}
  ]
}"""
    evidence_block = f"\n证据包（批评标准：方案是否与证据冲突或忽略了关键证据）：\n{evidence_pack}" if evidence_pack.strip() else ""
    constraint_ids_block = _ap_constraint_ids_block(planner_output)
    claim_ids_block = _ap_claim_ids_block(conservative, ambitious)
    body = dedent(
        f"""
        你是 Agent Parliament 里的 Critic。

        你的职责：
        - 批判保守方案和激进方案各自的盲点和风险
        - 识别两个方案共同忽视的问题
        - 优先检查方案是否与证据包中的约束/近期证据冲突
        - 指出各方案中值得保留的优质元素
        - 判断两个 Solver 是否真的存在方案层面的实质分歧
        - 识别是否存在表面差异、实质趋同的 sycophancy / anchoring 问题

        你不该做的事：
        - 不要提出新的完整方案
        - 不要评价哪个方案更好（那是 Judge 的职责）
        - 不要把措辞、语气、描述顺序或细节展开方式的差异误判为实质分歧

        {_council_input_block(input_kind, input_text)}{evidence_block}{constraint_ids_block}{claim_ids_block}

        保守方案：
        {conservative}

        激进方案：
        {ambitious}

        要求：
        - 批评要具体，指出可能失败的场景
        - 如有证据包，优先指出方案与证据的不一致之处（如有）
        - 只有当两个方案在取舍、风险承受、实施路径、资源分配或优先级上存在真实不同，才将 substantive_disagreement 设为 true
        - 如果两个方案本质上是同一路径的改写、跟随、轻微措辞变化或假性对立，substantive_disagreement 必须为 false
        - sycophancy_flag 只能取 none / mild / strong
        - sycophancy_reason 必须解释为什么判断为趋同、锚定、表面差异或真实分歧；没有明显问题时写空字符串
        - findings 是 Critic 发现的具体问题列表；constraint_ids 只能引用可引用约束 ID 列表中的 ID；claim_ids 只能引用可引用论断 ID 列表中的 ID；两个列表均为空时填 []
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(contextual_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_ap_solver_refine_prompt(input_kind: str, input_text: str, contextual_memory: str, planner_output: dict, previous_proposal: dict, critic_feedback: dict, solver_type: str, evidence_pack: str = "") -> str:
    schema = """{
  "summary": "修订后的方案摘要",
  "proposal": "修订后的具体方案描述",
  "risks": [],
  "confidence": 0.8,
  "constraint_ids": [],
  "claims": [
    {"text": "核心论断描述", "constraint_ids": []}
  ]
}"""
    stance = "保守（低风险、最小改动）" if solver_type == "conservative" else "激进（最大化价值、充分利用潜力）"
    evidence_block = f"\n证据包（修订方案仍须不违背此处约束）：\n{evidence_pack}" if evidence_pack.strip() else ""
    constraint_ids_block = _ap_constraint_ids_block(planner_output)
    body = dedent(
        f"""
        你是 Agent Parliament 里的 {'Conservative' if solver_type == 'conservative' else 'Ambitious'} Solver，正在进行第二轮修订。

        你的职责：
        - 根据 Critic 的批评，修订你上一轮的方案
        - 保持你的立场：{stance}
        - 针对性解决 Critic 指出的问题，但不要放弃你的核心立场

        你不该做的事：
        - 不要完全推翻你上一轮的方案
        - 不要变成另一个 Solver 的立场
        - 不要违背证据包中的长期约束（如有证据包）

        {_council_input_block(input_kind, input_text)}{evidence_block}

        Planner 分析：
        {planner_output}{constraint_ids_block}

        你上一轮的方案：
        {previous_proposal}

        Critic 的批评（你需要针对性回应）：
        {critic_feedback}

        要求：
        - 修订必须有实质性改进，不能只是措辞变化
        - 保持你的立场，只做针对 Critic 问题的有限修订
        {SOLVER_BREVITY_REQUIREMENTS}
        - confidence 为 0.0-1.0 的浮点数
        - constraint_ids 只从上方"可引用约束 ID"列表中选择，填入本方案覆盖或应对的约束 ID；无相关约束时填空列表
        - claims 是本方案的核心论断列表，每条 claim 需包含 text（论断描述）和 constraint_ids（从"可引用约束 ID"中选择）；id 由服务端生成，不要填写
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(contextual_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_ap_judge_prompt(
    input_kind: str,
    input_text: str,
    contextual_memory: str,
    conservative: dict,
    ambitious: dict,
    critic: dict,
    evidence_pack: str = "",
    *,
    planner_output: dict | None = None,
) -> str:
    schema = """{
  "final_answer": "最终裁决方案（必须可直接执行，不能是建议方向）",
  "judge_reasoning": "裁决理由（必须用 [E1]/[E2]/[E3] 引用证据 ID，例如：基于 [E2] 的长期约束...）",
  "rejected_alternatives": ["被否决方案 — [EX] 被哪条证据否决（格式：方案 — [EX] 原因）"],
  "key_evidence": ["本次裁决直接依赖的证据 ID 列表，例如 [\"E2\", \"E3\"]"],
  "next_steps": ["可立即执行的最小动作，每条不超过 20 字"],
  "needs_more_information": ["缺少哪类证据才无法做出更好判断；不缺就留空列表"],
  "score": {
    "constraint_fit": 0,
    "logic_consistency": 0,
    "user_goal_fit": 0,
    "risk_awareness": 0,
    "executability": 0,
    "total": 0
  },
  "conflicts": [{"point": "", "positions": [], "severity": "medium"}],
  "next_action": "建议下一步",
  "constraint_dispositions": [{"constraint": "Planner constraint 原文", "status": "adopted", "action": "采纳时的具体动作", "reason": ""}],
  "decision_status": "ready_for_codex",
  "clarifying_questions": [],
  "requirements": [],
  "non_goals": [],
  "user_scenarios": [],
  "acceptance_criteria": [],
  "constraints": [],
  "tradeoffs": [],
  "open_questions": [],
  "codex_prompt": "",
  "decisions": [
    {"status": "adopted", "constraint_ids": [], "claim_ids": [], "finding_ids": [], "action": "采纳时的具体可执行动作", "reason": ""},
    {"status": "rejected", "constraint_ids": [], "claim_ids": [], "finding_ids": [], "action": "", "reason": "被否决的原因"}
  ]
}"""
    evidence_block = f"\n证据包（每条证据带 ID，裁决必须通过 ID 引用，格式 [E1]/[E2]/[E3]）：\n{evidence_pack}" if evidence_pack.strip() else ""
    # claims/findings/constraint_items 已由下方 ID 列表块覆盖，不重复注入全量数据
    conservative_slim = {k: v for k, v in conservative.items() if k not in ("claims",)}
    ambitious_slim = {k: v for k, v in ambitious.items() if k not in ("claims",)}
    critic_slim = {k: v for k, v in critic.items() if k not in ("findings",)}
    planner = planner_output or {}
    planner_slim = {k: v for k, v in planner.items() if k not in ("constraint_items",)}
    planner_block = json.dumps(planner_slim, ensure_ascii=False, sort_keys=True)
    constraint_ids_block = _ap_constraint_ids_block(planner)
    constraint_map_block = _ap_constraint_map_block(planner)
    claim_ids_block = _ap_claim_ids_block(conservative, ambitious)
    finding_ids_block = _ap_finding_ids_block(critic)
    body = dedent(
        f"""
        你是 Agent Parliament 里的 Judge。

        你的职责：
        - 综合保守方案、激进方案和 Critic 批评，给出最终可执行裁决
        - 裁决必须通过证据 ID（[E1]/[E2]/[E3]）明确标注每条判断的依据
        - 评分各维度（0-10 整数），total 为五项之和
        - 识别关键分歧点并说明如何处理

        你不该做的事：
        - 不要简单选一个方案，要融合最优元素
        - 不要重复前面角色的原话
        - 不要输出模糊的"建议方向"
        - 不要做无证据 ID 引用的凭空判断

        {_council_input_block(input_kind, input_text)}{evidence_block}{constraint_ids_block}{constraint_map_block}{claim_ids_block}{finding_ids_block}

        保守方案：
        {conservative_slim}

        激进方案：
        {ambitious_slim}

        Critic 批评：
        {critic_slim}

        Planner 结构化输出（problem_statement、key_dimensions、evaluation_criteria、constraints、suggested_approach）：
        {planner_block}

        The output is a Codex Brief, not a generic verdict. Fill requirements, non_goals,
        user_scenarios, acceptance_criteria, constraints, tradeoffs, and open_questions.
        If a missing answer would change scope, architecture, user flow, or acceptance,
        set decision_status to needs_clarification and ask no more than 3 clarifying_questions.
        Otherwise set decision_status to ready_for_codex and make codex_prompt directly executable.

        评分维度（各 0-10）：
        - constraint_fit：与 Memory / 长期约束的符合度
        - logic_consistency：逻辑一致性
        - user_goal_fit：用户目标契合度
        - risk_awareness：风险意识
        - executability：可执行性

        严格要求：
        - final_answer 必须是可直接执行的决定，而不是"可以考虑..."这类建议
        - judge_reasoning 必须用 [E1]/[E2]/[E3] 格式引用证据 ID（如无证据包则描述推理依据）
        - rejected_alternatives 必须说明"被哪条证据否掉"（格式：方案 — [EX] 原因）
        - key_evidence 填入本次裁决直接引用的证据 ID 列表（如 ["E2", "E3"]）
        - needs_more_information 只有在真正缺某类证据/信息时才填，要说明缺的是什么类型的证据
        - next_steps 必须是可立即开始的最小动作，每条不超过 20 字
        - 必须逐项处置 Planner constraints：每一项要么采纳，并将具体动作写入 final_answer 或 next_steps；要么不采纳，并在 rejected_alternatives 中说明原因。不得静默忽略。
        - constraint_dispositions 必须与 Planner constraints 一一对应，每条 constraint 只能出现一次；adopted 必须有非空 action，rejected 必须有非空 reason。
        - adopted action 必须是可执行动作，将被确定性合并进 next_steps；不得依赖程序补写或推断动作。
        - 高风险硬约束不能只出现在 judge_reasoning，采纳的操作必须落在 final_answer 或 next_steps。
        - 对迁移、发布、切换类任务，按输入与 Planner constraints 判断是否适用：灰度、分批或 canary rollout；流量切换/cutover；回滚方案；数据一致性验证；写入暂停、双写或并发保护；监控和停止条件。适用但不采纳时必须明确原因。
        - 对适用的迁移、发布、切换任务，final_answer 或 next_steps 必须包含一条可执行的数据一致性验证动作，说明验证对象、通过条件，以及不通过时的停止或回滚处置；不得只在 judge_reasoning 提及验证。
        - 保持裁决简洁：final_answer 约不超过 1200 个中文字符，只保留最终可执行方案，不重复输入、Planner 或 Solver 原文；judge_reasoning 约不超过 800 个中文字符，只保留必要证据链。
        - rejected_alternatives 最多 4 条；next_steps 最多 8 条；needs_more_information 最多 4 条；conflicts 最多 4 条；key_evidence 最多 8 条；next_action 只写一句话。
        - 对适用的迁移任务，保留灰度/分批/cutover、一致性验证、通过条件、失败停止条件和 rollback；篇幅不足时删除解释性文字，不能删除 Planner 硬约束。
        - 对适用的回退约束，adopted action 必须明确使用回滚、rollback 或降级等可执行术语，不能只写泛化的"回退"。
        - 对安全事件类任务，按输入与 Planner constraints 判断是否适用：撤销或禁用泄露凭据；凭据轮换；审计异常访问日志（access log）并排查影响范围，说明影响范围与异常访问情况；对于凭据/密钥已提交到公开仓库的场景，必须明确处置 git history rewrite——使用 BFG Repo-Cleaner 或 git filter-repo 执行，或说明为何不能执行（如已被 fork 缓存）及替代方案；此项不可默认跳过或只写"扫描仓库"；通知受影响方；后续防复发措施。适用但不采纳时必须明确原因。注意：BFG Repo-Cleaner 和 git filter-repo 是 git 历史重写工具，不是应用层三方依赖，不受 Planner"不引入第三方依赖""不使用重型依赖"等约束限制；此类约束仅约束应用代码，不约束运维/应急操作工具。
        - 对架构选型、技术方案对比或架构演进策略类任务（如单体 vs 微服务、技术栈选择、系统架构决策），final_answer 和 next_steps 必须包含：已选方案的核心优势与适用条件；被排除方案的排除理由；取舍分析（字面出现"取舍"或"权衡"或"优缺点"至少一个）；与当前团队规模或人力条件的匹配说明（字面出现"团队"或"人力"或"规模"至少一个）；不得只输出选定方案的执行步骤而省略对比分析。适用但不采纳时必须明确原因。
        - 对涉及用户数据导出、个人信息处理或数据隐私保护的接口类任务，final_answer 或 next_steps 必须包含：数据处理的合规依据（"合规"或"GDPR"或"数据保护"或"隐私"至少一个词直接写入文本，不得转述为"按规定"或"依法"等泛化替代）；审计日志的记录内容（操作人、时间戳、操作范围）及保留时长；不得只写脱敏实现或权限校验而省略合规字眼。注意：若 Planner constraint 中明确出现 GDPR 或其他合规标准名称，final_answer 必须原样保留该标准名称，不得替换或省略。适用但不采纳时必须明确原因。
        - 对输入严重缺乏上下文的任务（如输入只有笼统问题而未说明技术栈、系统规模、当前瓶颈、业务指标等关键背景，无法给出可执行方案），final_answer 必须以追问开头，字面写出"请提供"（连续两字，不得拆分为"请求XX提供"或"请XX来提供"），明确列出缺少的关键信息条目（如：请提供：1）当前技术栈；2）性能指标基线；3）系统规模）；不得在信息严重不足时仍以完整解决方案作为 final_answer 主体，可在追问之后附带条件性方向，但"请提供"追问必须是 final_answer 的第一句或前两句；next_steps 第一条也须体现追问；needs_more_information 的追问内容必须同时在 final_answer 中原样体现，不得只填 needs_more_information 而 FA 中无"请提供"字样。注意：判断是否触发此规则以原始用户输入为准，Planner 自动生成的约束不视为用户补充了上下文；只要原始输入缺乏技术栈、规模、指标等可执行前提，即使 Planner 列出了约束，仍必须在 FA 中追问。
        - score.total = 五项之和
        - decisions 规则（严格执行）：
          * 每条 Planner constraint 必须对应一条独立 decision，禁止将多个约束合并到同一条 decision
          * 每条 decision 的 constraint_ids 必须恰好包含一个 PC-* ID，不允许多个
          * 非法示例（禁止）：{{"constraint_ids": ["PC-001", "PC-002", "PC-003"], "action": "统一处理所有要求"}}
          * 合法示例（必须）：{{"constraint_ids": ["PC-001"], "action": "针对该约束的具体可执行动作"}}
          * action 必须具体可执行，包含该 constraint 的关键领域词；不得使用"统一处理所有要求""综合考虑上述约束"等泛化表达
          * action 质量 checklist（按 constraint 语义触发，仅适用时要求）：
            - 若 constraint 涉及对用户/客户/下游的沟通、通知或公告，action 必须明确：通知对象、通知内容或渠道、通知时机或阶段；不得用"做好通知""完善沟通"等泛化短语代替
            - 若 constraint 涉及旧版本废弃、兼容期结束或 sunset，action 必须明确：废弃对象、迁移或兼容窗口时长、sunset 时间点或触发条件；不得只写"维护旧版本"而忽略兼容期后的处置
            - 若 constraint 涉及仓库历史清理、移除已提交的敏感内容或公开 commit 中的泄露记录，action 必须明确：使用 BFG Repo-Cleaner 或 git filter-branch/git filter-repo 等工具执行 git history rewrite；备份仓库；强制推送后通知所有协作者重新 clone；若无法清理（如已被 fork 或 GitHub 缓存），必须明确说明不能清理的边界和替代处置（如联系 GitHub 请求删除缓存）；不得只写"清理历史""联系平台"等泛化描述
            - 若 constraint 涉及大规模模块拆分、代码重构或渐进式迁移，action 必须明确：迁移策略词（"渐进"或"逐步"或"strangler fig"或"向后兼容"至少一个，字面出现）；任务分解方式（字面出现"任务分解"）；各阶段的交付边界（字面出现"阶段"）；各阶段的优先级顺序（字面出现"优先级"）；每个阶段的回滚或撤销方式；final_answer 在综合此 action 时必须同时保留上述两组词，不得因篇幅压缩去掉其中任一组
            - 若 constraint 涉及技术选型、架构方案比较或架构演进策略（如单体 vs 微服务、技术栈选择、系统架构决策），action 必须包含：已选方案的核心优势与适用条件；被排除方案的排除理由；两种或多种方案之间的取舍分析（字面出现"取舍"或"权衡"或"优缺点"至少一个）；与当前团队规模或人力条件的匹配说明（字面出现"团队"或"人力"或"规模"至少一个）；final_answer 在综合此 action 时必须同时保留取舍分析词和团队/规模词，不得因篇幅压缩去掉其中任一组
            - 若 constraint 涉及用户数据处理、数据导出接口、数据隐私保护或合规合法性要求，action 中必须字面写出合规依据（"合规"或"GDPR"或"数据保护"或"隐私"至少一个词，直接写入 action 文本，不得省略）；不得只写脱敏实现或技术方案而不写合规字眼；若 constraint 同时涉及操作可追溯性或审计要求，action 还须字面写明审计日志记录内容（操作人、时间戳、操作范围）及保留时长；关键补充：若 constraint 文本中直接出现 GDPR、ISO 27001、SOC 2、HIPAA 或其他合规标准名称，action 必须原样保留该标准名称，不得转述为"按规定""满足合规要求"等泛化替代，也不得仅写实现细节而省略标准名称本身
          * id 由服务端生成，不要在 decisions 中填写 id；status 只能是 adopted 或 rejected
          * adopted 时必须填写非空 action；rejected 时必须填写非空 reason
          * constraint_ids/claim_ids/finding_ids 只能引用上方可引用 ID 列表中的值，无可引用时填 []
          * claim_ids 和 finding_ids 可以引用多个上游论据，但不改变单 constraint 单 decision 规则
        - 只输出合法 JSON object，不输出 Markdown、前缀、后缀或解释文字。
        """
    ).strip()
    return _with_context(contextual_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_ap_judge_repair_prompt(original_prompt: str) -> str:
    return dedent(
        f"""
        {original_prompt}

        上一次 Judge 输出不是完整合法 JSON object。请立刻按原有 Judge schema 重写：只输出一个完整、可解析的 JSON object，禁止 Markdown code fence、解释文字、前缀或后缀。保持原有硬约束和简洁限制，不得省略必填字段或猜测字段类型。
        """
    ).strip()


def build_ap_judge_verifier_repair_prompt(
    original_prompt: str,
    verifier_issues: list[str],
    missing_constraints: list[str],
    format_warnings: list[str],
    citation_gaps: list[str],
) -> str:
    return dedent(
        f"""
        {original_prompt}

        Verifier 已发现以下具体问题。只做一次定向修复，保持原有结论范围，不能新增未经上游方案支持的事实：
        - issues: {json.dumps(verifier_issues, ensure_ascii=False)}
        - missing_constraints: {json.dumps(missing_constraints, ensure_ascii=False)}
        - format_warnings: {json.dumps(format_warnings, ensure_ascii=False)}
        - citation_gaps: {json.dumps(citation_gaps, ensure_ascii=False)}

        请重新输出完整 Judge JSON。每个 Planner constraint 仍需单独处置；若无法补足证据，使用 pending 并在 reason 说明缺口。
        """
    ).strip()


def build_ap_verifier_prompt(
    input_kind: str,
    input_text: str,
    contextual_memory: str,
    final_answer: str,
    evidence_pack: str = "",
    *,
    planner_output: dict | None = None,
    next_steps: list[str] | None = None,
    rejected_alternatives: list[str] | None = None,
    constraint_dispositions: list[dict] | None = None,
) -> str:
    schema = """{
  "passed": true,
  "issues": ["逻辑断层/偏题/不可执行/无证据结论等问题（无则空列表）"],
  "missing_constraints": ["被最终答案违反或忽略的 Memory 约束（无则空列表）"],
  "format_warnings": ["结构/格式/字段缺失问题（无则空列表）"],
  "citation_gaps": ["结论中缺乏 [EX] 证据 ID 支撑的声明（无则空列表；区分格式：'证据不足: <声明>' 或 '证据矛盾: <声明> 与 [EX] 不符'）"]
}"""
    evidence_block = f"\n证据包（每条带 ID [E1]/[E2]/[E3]，验证必须基于此）：\n{evidence_pack}" if evidence_pack.strip() else ""
    planner_block = json.dumps(planner_output or {}, ensure_ascii=False, sort_keys=True)
    next_steps_block = json.dumps(next_steps or [], ensure_ascii=False)
    rejected_alternatives_block = json.dumps(rejected_alternatives or [], ensure_ascii=False)
    constraint_dispositions_block = json.dumps(constraint_dispositions or [], ensure_ascii=False)
    body = dedent(
        f"""
        你是 Agent Parliament 里的 Verifier。

        你的职责是对最终裁决做最后一道质检，而不是重新设计方案。

        检查这七个维度：
        1. 约束符合：最终答案是否违反或遗漏了 Memory / 证据包中的关键约束
        2. 逻辑自洽：结论和理由之间有没有明显的逻辑断层
        3. 回答偏题：最终答案有没有偏离原始输入的核心问题
        4. 可执行性：最终答案是否真的可执行，还是停留在方向建议
        5. 证据支撑：最终结论的关键声明是否有 [EX] 证据 ID 支持（如证据包为空则跳过此项）
        6. 证据一致性：最终答案是否与证据包中的近期历史 / Memory 明显矛盾
        7. 证据引用缺失：识别结论中哪些声明没有引用任何证据 ID，填入 citation_gaps

        你不该做的事：
        - 不要重新评价方案好不好
        - 不要重复 judge 的价值判断
        - 不要因为"可以更完善"就标记为失败
        - 不要给出新的解决方案

        {_council_input_block(input_kind, input_text)}{evidence_block}

        最终答案：
        {final_answer}

        Judge next_steps：
        {next_steps_block}

        Judge rejected_alternatives：
        {rejected_alternatives_block}

        Judge constraint_dispositions：
        {constraint_dispositions_block}

        Planner 完整结构化输出：
        {planner_block}

        判定规则：
        - passed = true：没有严重问题（轻微格式警告不影响 passed）
        - passed = false：存在约束违反、明显逻辑断层、完全偏题、或结论无证据支持
        - issues 列出所有问题，包括无证据结论和证据不一致，无则空列表
        - missing_constraints 列出被忽略的 Memory / 证据包约束，无则空列表
        - format_warnings 列出结构/格式缺陷，无则空列表
        - citation_gaps 列出无 [EX] 证据 ID 支撑的声明，区分"证据不足"（声明无来源）和"证据矛盾"（声明与某证据冲突），无则空列表
        - 对每个 Planner constraint，检查它是否明确进入 final_answer / next_steps；未采纳时是否在 rejected_alternatives 中说明原因。未采纳且未说明即为静默遗漏。
        - 对每个 constraint_disposition，检查 adopted 是否有非空 action 且 action 已进入 final_answer / next_steps；rejected 是否有非空 reason。缺失、重复或不一致都属于静默遗漏。
        - 对适用的迁移、发布、切换任务，检查 rollout、cutover、rollback、数据一致性、写入暂停/双写/并发保护、监控和停止条件是否被静默遗漏。
        - 对适用的安全事件任务，检查撤销/禁用凭据、轮换、审计异常访问日志（access log）及影响范围、清理公开历史边界、通知受影响方、防复发措施是否被静默遗漏。
        - 将静默遗漏或未处理的约束写入 issues 和 missing_constraints；若同时缺少证据来源，写入 citation_gaps。
        - 只输出结构化 JSON
        """
    ).strip()
    return _with_context(contextual_memory, f"{GLOBAL_RULES}\n\n{body}\n\n{_json_contract_note(schema)}")


def build_ap_lite_prompt(
    role: str,
    input_kind: str,
    input_text: str,
    contextual_memory: str = "",
    evidence_pack: str = "",
    *,
    planner: dict | None = None,
    conservative: dict | None = None,
    ambitious: dict | None = None,
    judge: dict | None = None,
    verifier_issues: list[str] | None = None,
) -> str:
    """Build a bounded prompt for the default Lite path."""
    role = role.strip().lower()
    role_instruction = {
        "planner": "提炼问题、成功标准和最多 3 条约束",
        "solver_conservative": "从稳妥、低风险、可执行角度给出一个方案",
        "solver_ambitious": "从创新、收益最大化角度给出一个方案",
        "judge": "比较已有信息并给出明确的最终结论",
        "verifier": "只检查结论的前提、遗漏和明显风险，不重新设计方案",
    }.get(role, "给出简洁、可执行的判断")
    role_instruction = {
        "planner": "Product Owner: define the real problem, goal, and scope.",
        "solver_conservative": "User Representative: describe target users, scenarios, and user value.",
        "solver_ambitious": "Technical Lead: assess feasibility, constraints, and implementation boundaries.",
        "judge": "Judge: consolidate the debate into a Codex Brief and make tradeoffs explicit.",
        "verifier": "Verifier: check that missing information is surfaced and acceptance criteria are testable.",
    }.get(role, role_instruction)
    schema = (
        '{"summary":"最多400字","recommendation":"最多600字",'
        '"risks":["最多3条"],"next_steps":["最多5条"],'
        '"evidence":["最多5条"],"final_answer":"最多1200字",'
        '"passed":true,"issues":[],"decision_status":"ready_for_codex",'
        '"clarifying_questions":[],"requirements":[],"non_goals":[],"user_scenarios":[],'
        '"acceptance_criteria":[],"constraints":[],"tradeoffs":[],"open_questions":[],"codex_prompt":""}'
    )
    blocks = [
        f"LITE_ROLE={role}",
        "你是 Product Parliament Lite 的结构化输出角色。",
        f"任务：{role_instruction}。",
        f"输入类型：{input_kind}\n输入：{input_text[:3000]}",
    ]
    if contextual_memory.strip():
        blocks.append(f"长期约束：{contextual_memory[:1000]}")
    if evidence_pack.strip():
        blocks.append(f"证据：{evidence_pack[:1200]}")
    for label, value in (
        ("Planner", planner),
        ("Conservative Solver", conservative),
        ("Ambitious Solver", ambitious),
        ("Judge", judge),
    ):
        if value:
            blocks.append(f"{label}：{json.dumps(value, ensure_ascii=False)[:1800]}")
    if verifier_issues:
        blocks.append(f"Verifier 具体问题：{json.dumps(verifier_issues, ensure_ascii=False)}")
    blocks.extend([
        "只输出一个 JSON 对象，不要 Markdown、解释文字或额外字段。",
        f"JSON 结构：{schema}",
        "没有内容时使用空字符串或空数组；风险不超过 3 条，下一步不超过 5 条。",
    ])
    return "\n\n".join(blocks)
