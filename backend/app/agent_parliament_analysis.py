from __future__ import annotations

from .agent_parliament_common import _APCriticResult, _APSolverResult
from .schemas import APDebateSolver, APStanceShift


class AgentParliamentAnalysisMixin:
    @staticmethod
    def _normalize_text(text: str) -> str:
        return " ".join(text.strip().split())

    @staticmethod
    def _diff_solver_stance(previous: "APDebateSolver", current: "APDebateSolver") -> APStanceShift:
        prev_proposal = AgentParliamentAnalysisMixin._normalize_text(previous.proposal)
        curr_proposal = AgentParliamentAnalysisMixin._normalize_text(current.proposal)
        proposal_changed = prev_proposal != curr_proposal

        prev_risks = set(AgentParliamentAnalysisMixin._normalize_text(r) for r in previous.risks)
        curr_risks = set(AgentParliamentAnalysisMixin._normalize_text(r) for r in current.risks)
        risks_changed = prev_risks != curr_risks

        confidence_delta = round(current.confidence - previous.confidence, 4)

        if not proposal_changed and not risks_changed:
            return APStanceShift(
                changed=False,
                change_level="none",
                summary="proposal 和 risks 均无变化，立场未改变。",
                proposal_changed=False,
                risks_changed=False,
                confidence_delta=confidence_delta,
            )

        # 判断变化幅度：proposal 有变化时看程度
        prev_tokens = set(prev_proposal.split())
        curr_tokens = set(curr_proposal.split())
        union = prev_tokens | curr_tokens
        overlap_ratio = len(prev_tokens & curr_tokens) / len(union) if union else 1.0
        len_ratio = abs(len(curr_proposal) - len(prev_proposal)) / max(len(prev_proposal), 1)
        is_extension = curr_proposal.startswith(prev_proposal)

        if risks_changed or (not is_extension and (overlap_ratio < 0.6 or len_ratio > 0.4)):
            level = "substantive"
            reasons = []
            if risks_changed:
                added = curr_risks - prev_risks
                removed = prev_risks - curr_risks
                reasons.append(f"risks 变化：新增 {len(added)} 项，删除 {len(removed)} 项")
            if overlap_ratio < 0.6:
                reasons.append(f"proposal 词汇重叠率仅 {overlap_ratio:.0%}")
            if len_ratio > 0.4:
                reasons.append(f"proposal 长度变化 {len_ratio:.0%}")
            summary = "实质变化：" + "；".join(reasons) + "。"
        else:
            level = "minor"
            summary = f"轻微调整：proposal 有改动但方向一致（词汇重叠率 {overlap_ratio:.0%}），risks 未变。"

        return APStanceShift(
            changed=True,
            change_level=level,
            summary=summary,
            proposal_changed=proposal_changed,
            risks_changed=risks_changed,
            confidence_delta=confidence_delta,
        )

    @staticmethod
    def _describe_refinement_effect(stance_conservative: APStanceShift, stance_ambitious: APStanceShift) -> str:
        levels = {stance_conservative.change_level, stance_ambitious.change_level}
        if "substantive" in levels or "none" not in levels:
            return "第二轮已执行，至少一方产生实质变化，refine 有效。"
        return "第二轮已执行，但两方立场均无明显变化，refine 收益有限。"

    @staticmethod
    def _estimate_solver_similarity(
        effective_mode: str,
        conservative: "_APSolverResult",
        ambitious: "_APSolverResult",
        critic: "_APCriticResult",
    ) -> tuple[str, str]:
        """PR5 埋点：纯规则判断 conservative / ambitious 两方案的接近程度，不发起新的 LLM 调用，不影响执行路径。"""
        if effective_mode == "simple":
            return "distinct", "simple 模式未启用第二 solver，无法评估两方案相似度。"

        prev_proposal = AgentParliamentAnalysisMixin._normalize_text(conservative.proposal)
        curr_proposal = AgentParliamentAnalysisMixin._normalize_text(ambitious.proposal)
        prev_tokens = set(prev_proposal.split())
        curr_tokens = set(curr_proposal.split())
        proposal_union = prev_tokens | curr_tokens
        overlap_ratio = len(prev_tokens & curr_tokens) / len(proposal_union) if proposal_union else 1.0

        prev_risks = set(AgentParliamentAnalysisMixin._normalize_text(r) for r in conservative.risks)
        curr_risks = set(AgentParliamentAnalysisMixin._normalize_text(r) for r in ambitious.risks)
        risks_union = prev_risks | curr_risks
        risks_overlap_ratio = len(prev_risks & curr_risks) / len(risks_union) if risks_union else 1.0

        sycophancy_hint = critic.sycophancy_flag in ("mild", "strong") and not critic.substantive_disagreement

        if overlap_ratio >= 0.85 and risks_overlap_ratio >= 0.7:
            return (
                "near_duplicate",
                f"proposal 词汇重叠率 {overlap_ratio:.0%}，risks 重叠率 {risks_overlap_ratio:.0%}，基本是同一路径改写。",
            )
        if overlap_ratio >= 0.6 or sycophancy_hint:
            reasons = [f"proposal 词汇重叠率 {overlap_ratio:.0%}"]
            if sycophancy_hint:
                reasons.append(f"critic 未判定实质分歧且 sycophancy_flag={critic.sycophancy_flag}")
            return "close", "；".join(reasons) + "，两方案高度接近。"
        return (
            "distinct",
            f"proposal 词汇重叠率仅 {overlap_ratio:.0%}，risks 取舍差异明显，两方案路径不同。",
        )

    @staticmethod
    def _estimate_persona_diversity_candidate(
        effective_mode: str,
        solver_similarity_signal: str,
        critic: "_APCriticResult",
    ) -> tuple[bool, str]:
        """PR5 埋点：纯规则判断该 case 是否值得未来尝试第三视角，不改变路由/策略/最终裁决。"""
        if effective_mode == "simple":
            return False, "simple 模式未启用第二 solver，暂不构成引入第三视角的判断依据。"

        if solver_similarity_signal in ("close", "near_duplicate") and not critic.substantive_disagreement:
            return (
                True,
                f"similarity={solver_similarity_signal} 且 critic 未判定实质分歧，两极观点趋同，值得未来尝试第三视角。",
            )
        return False, f"similarity={solver_similarity_signal}，当前两极已能覆盖分歧，暂不需要第三视角。"
