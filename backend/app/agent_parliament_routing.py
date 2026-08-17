from __future__ import annotations

from .agent_parliament_common import BudgetConstraintError
from .routing_config import (
    CRITICAL_DOMAIN_KEYWORDS,
    HIGH_RISK_KEYWORDS,
    MODE_MIN_ROLES,
    MULTI_PHASE_KEYWORDS,
)


def _select_strategy(
    input_text: str,
    contextual_memory: str,
    input_kind: str,
    mode: str = "auto",
    *,
    lite: bool = False,
) -> tuple[str, str]:
    """Return (selected_mode, route_reason). Pure heuristic, no ML."""
    if mode != "auto":
        return mode, f"用户显式指定 mode={mode}"

    text_lower = (input_text + " " + contextual_memory).lower()
    input_len = len(input_text)
    memory_len = len(contextual_memory)
    memory_lines = contextual_memory.count("\n") + 1 if contextual_memory.strip() else 0
    bullet_count = text_lower.count("\n-") + text_lower.count("\n*") + text_lower.count("\n•")

    risk_hits = sum(1 for kw in HIGH_RISK_KEYWORDS if kw in text_lower)
    phase_hits = sum(1 for kw in MULTI_PHASE_KEYWORDS if kw in text_lower)
    critical_hits = sum(1 for kw in CRITICAL_DOMAIN_KEYWORDS if kw in text_lower)

    # Score: high = risk, mid = standard, low = fast.
    score = 0
    reasons: list[str] = []

    if input_len > 800:
        score += 2
        reasons.append(f"输入较长({input_len}字)")
    elif input_len > 300:
        score += 1
        reasons.append(f"输入中等({input_len}字)")

    if memory_len > 400 or memory_lines > 10:
        score += 2
        reasons.append(f"memory较长({memory_lines}行)")
    elif memory_len > 100:
        score += 1

    if risk_hits >= 2:
        score += 3
        reasons.append(f"高风险关键词命中{risk_hits}个")
    elif risk_hits == 1:
        score += 2
        reasons.append(f"风险关键词命中1个")

    if critical_hits >= 1:
        if lite:
            score += 4
            reasons.append(f"支付/资金安全关键词命中{critical_hits}个")
        elif input_kind == "prd":
            score += 5
            reasons.append(f"支付/资金安全关键词命中{critical_hits}个且临近上线")
        else:
            score += 2
            reasons.append(f"支付/资金安全关键词命中{critical_hits}个")

    if bullet_count >= 5:
        score += 1
        reasons.append(f"约束条目较多({bullet_count}条)")

    if phase_hits >= 2:
        score += 1
        reasons.append(f"跨阶段/多模块({phase_hits}个维度)")

    reason_str = "；".join(reasons) if reasons else "输入简短无高风险词"

    if lite:
        if score >= 5 or risk_hits >= 2 or critical_hits >= 1:
            return "risk", f"高复杂度/高风险：{reason_str}"
        if score >= 2:
            return "standard", f"中等复杂度：{reason_str}"
        return "fast", f"低复杂度：{reason_str}"
    if score >= 5:
        return "parliament", f"高复杂度/高风险：{reason_str}"
    if score >= 2:
        return "compare", f"中等复杂度：{reason_str}"
    return "simple", f"低复杂度：{reason_str}"


def _apply_budget(
    selected_mode: str,
    max_roles: int | None,
    max_rounds: int | None,
) -> tuple[str, int, str]:
    """Return (effective_mode, effective_rounds, downgrade_reason).

    Raises BudgetConstraintError if max_roles < 3 (minimum for simple mode).
    """
    downgrade_reasons: list[str] = []
    effective_mode = selected_mode

    # Lite budgets are 1/4/5 calls; legacy budgets remain compatible.
    if max_roles is not None:
        downgrade_chain = {
            "risk": ("standard", 5),
            "standard": ("fast", 4),
            "parliament": ("compare", 6),
            "compare": ("simple", 4),
        }
        while effective_mode in downgrade_chain and max_roles < MODE_MIN_ROLES[effective_mode]:
            next_mode, required = downgrade_chain[effective_mode]
            effective_mode = next_mode
            downgrade_reasons.append(f"max_roles={max_roles}<{required}，降为{effective_mode}")
        if max_roles < MODE_MIN_ROLES[effective_mode]:
            minimum_roles = MODE_MIN_ROLES[effective_mode]
            raise BudgetConstraintError(
                f"max_roles={max_roles} 不足以运行当前模式（最少需要 {minimum_roles} 个角色）。"
                f"请将 max_roles 提高到至少 {minimum_roles}，或不传该参数取消限制。"
            )

    # Rounds budget
    effective_rounds = 2 if effective_mode == "parliament" else 1
    if max_rounds is not None:
        effective_rounds = min(effective_rounds, max(1, max_rounds))
        if max_rounds < 1:
            downgrade_reasons.append(f"max_rounds={max_rounds}<1，强制1轮")

    return effective_mode, effective_rounds, "；".join(downgrade_reasons)
