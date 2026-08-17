from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .agent_parliament_common import (
    _APCriticResult,
    _APJudgeResult,
    _APLiteResult,
    _APPlannerResult,
    _APSolverResult,
    _APVerifierResult,
)
from .prompts import get_agent_parliament_prompt_versions
from .agent_parliament_protocol import DEFAULT_ROLE_PRESET_NAME, LITE_ROLE_MAX_TOKENS, role_preset_models
from .schemas import (
    APDebateCritic,
    APDebateJudge,
    APDebatePlanner,
    APDebateSolver,
    APDebateVerifier,
    APDecisionItem,
    APRoundTrace,
    AgentParliamentConflict,
    AgentParliamentData,
    AgentParliamentDebateTrace,
    AgentParliamentPosition,
    AgentParliamentScore,
    AgentParliamentTrace,
    AgentParliamentVerification,
)
from .service_common import _truncate
from .routing_config import LITE_REQUEST_BUDGET_SECONDS


class AgentParliamentResultMixin:
    @staticmethod
    def _brief_values(value: Any, limit: int = 8) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(item).strip() for item in value[:limit] if str(item).strip()]

    @classmethod
    def _build_codex_artifacts(
        cls,
        input_text: str,
        planner: Any,
        judge: Any,
        *,
        conservative: Any | None = None,
        ambitious: Any | None = None,
    ) -> dict[str, Any]:
        def value(source: Any, name: str, default: Any = None) -> Any:
            return getattr(source, name, default) if source is not None else default

        problem = str(value(planner, "problem_statement", "") or value(planner, "summary", "") or input_text).strip()
        requirements = cls._brief_values(value(judge, "requirements"))
        if not requirements:
            requirements = cls._brief_values(value(judge, "next_steps"))
        if not requirements:
            requirements = cls._brief_values([value(conservative, "proposal", ""), value(ambitious, "proposal", "")], 4)
        non_goals = cls._brief_values(value(judge, "non_goals")) or cls._brief_values(value(judge, "rejected_alternatives"))
        user_scenarios = cls._brief_values(value(judge, "user_scenarios"))
        acceptance_criteria = cls._brief_values(value(judge, "acceptance_criteria")) or cls._brief_values(value(planner, "evaluation_criteria"))
        constraints = cls._brief_values(value(judge, "constraints")) or cls._brief_values(value(planner, "constraints"))
        tradeoffs = cls._brief_values(value(judge, "tradeoffs")) or cls._brief_values(value(judge, "rejected_alternatives"))
        clarifying_questions = cls._brief_values(value(judge, "clarifying_questions"), 3)
        open_questions = cls._brief_values(value(judge, "open_questions"))
        if not clarifying_questions:
            clarifying_questions = cls._brief_values(value(judge, "needs_more_information"), 3)
        if not open_questions:
            open_questions = list(clarifying_questions)
        risks = list(dict.fromkeys(
            cls._brief_values(value(conservative, "risks"), 4) + cls._brief_values(value(ambitious, "risks"), 4)
        ))[:8]
        decision_status = "needs_clarification" if clarifying_questions else "ready_for_codex"
        if str(value(judge, "decision_status", "ready_for_codex")) == "needs_clarification":
            decision_status = "needs_clarification"

        codex_prompt = str(value(judge, "codex_prompt", "") or "").strip()
        if decision_status == "ready_for_codex" and not codex_prompt:
            def bullets(items: list[str]) -> str:
                return "\n".join(f"- {item}" for item in items) if items else "- 未明确"

            codex_prompt = "\n".join([
                "请在当前代码库中实现下面的需求。开始编码前先阅读相关文件并复用现有模式；不要扩大范围。",
                "",
                f"要解决的问题：{problem}",
                "",
                "核心需求：",
                bullets(requirements),
                "",
                "用户流程：",
                bullets(cls._brief_values(value(judge, "next_steps"))),
                "",
                "验收标准：",
                bullets(acceptance_criteria),
                "",
                "技术约束：",
                bullets(constraints),
                "",
                "明确不做：",
                bullets(non_goals),
                "",
                "完成后运行相关测试或构建，并报告验证结果。",
            ]).strip()

        if decision_status == "needs_clarification":
            codex_prompt = ""
            codex_brief = "当前状态：需要补充信息\n\n请回答：\n" + "\n".join(
                f"{index}. {question}" for index, question in enumerate(clarifying_questions[:3], 1)
            )
        else:
            def section(title: str, items: list[str]) -> str:
                body = "\n".join(f"- {item}" for item in items) if items else "- 未明确"
                return f"{title}\n{body}"

            codex_brief = "\n\n".join([
                "# Codex Brief",
                f"## 一、要解决的问题\n{problem}",
                section("## 二、目标用户和使用场景", user_scenarios),
                f"## 三、目标结果\n{str(value(judge, 'final_answer', '') or '完成核心需求并通过验收标准。').strip()}",
                section("## 四、核心需求", requirements),
                section("## 五、明确不做的事情", non_goals),
                section("## 六、用户流程", cls._brief_values(value(judge, "next_steps"))),
                section("## 七、验收标准", acceptance_criteria),
                section("## 八、技术约束", constraints),
                section("## 九、方案取舍", tradeoffs),
                section("## 十、风险和假设", risks + open_questions),
                f"## 十一、给 Codex 的最终提示词\n{codex_prompt}",
            ])

        return {
            "codex_brief": codex_brief,
            "codex_prompt": codex_prompt,
            "clarifying_questions": clarifying_questions,
            "decision_status": decision_status,
            "requirements": requirements,
            "non_goals": non_goals,
            "user_scenarios": user_scenarios,
            "acceptance_criteria": acceptance_criteria,
            "constraints": constraints,
            "tradeoffs": tradeoffs,
            "open_questions": open_questions,
            "risks": risks,
        }

    @staticmethod
    def _build_debate_trace(
        planner: "_APPlannerResult",
        conservative: "_APSolverResult",
        ambitious: "_APSolverResult",
        critic: "_APCriticResult",
        judge: "_APJudgeResult",
        verifier: "_APVerifierResult",
        round_traces: "list[APRoundTrace]",
    ) -> AgentParliamentDebateTrace:
        return AgentParliamentDebateTrace(
            planner=APDebatePlanner(**planner.model_dump()),
            solver_conservative=APDebateSolver(**conservative.model_dump()),
            solver_ambitious=APDebateSolver(**ambitious.model_dump()),
            critic=APDebateCritic(**critic.model_dump()),
            judge=APDebateJudge(
                final_answer=judge.final_answer,
                judge_reasoning=judge.judge_reasoning,
                rejected_alternatives=judge.rejected_alternatives,
                next_steps=judge.next_steps,
                needs_more_information=judge.needs_more_information,
                key_evidence=judge.key_evidence,
                decisions=[
                    APDecisionItem(
                        id=d.id, status=d.status,
                        constraint_ids=d.constraint_ids, claim_ids=d.claim_ids,
                        finding_ids=d.finding_ids, action=d.action, reason=d.reason,
                    )
                    for d in judge.decisions
                ],
                clarifying_questions=judge.clarifying_questions,
                decision_status=judge.decision_status,
                requirements=judge.requirements,
                non_goals=judge.non_goals,
                user_scenarios=judge.user_scenarios,
                acceptance_criteria=judge.acceptance_criteria,
                constraints=judge.constraints,
                tradeoffs=judge.tradeoffs,
                open_questions=judge.open_questions,
                codex_prompt=judge.codex_prompt,
            ),
            verifier=APDebateVerifier(**verifier.model_dump()),
            rounds=round_traces,
        )

    @staticmethod
    def _build_trace(
        effective_mode: str,
        requested_mode: str,
        route_reason: str,
        budget_applied: "dict[str, int]",
        downgrade_reason: str,
        latency_ms: int,
        model_names: "list[str]",
        resolved_role_models: "dict[str, str]",
        resolved_role_providers: "dict[str, str]",
        per_role_latency: "dict[str, int]",
        role_max_tokens: "dict[str, int]",
        usage_total: "dict[str, int]",
        per_role_usage: "dict[str, dict[str, int]]",
        actual_rounds: int,
        convergence_reason: str,
        solver_similarity_signal: str,
        solver_similarity_reason: str,
        persona_diversity_candidate: bool,
        persona_diversity_reason: str,
        role_preset: str,
        transcript_path: str,
        repair_attempted: bool,
    ) -> AgentParliamentTrace:
        _mode_execution_mode = {
            "simple": "simple_planner_solver_judge",
            "compare": "compare_planner_dual_solver_parallel_judge",
            "parliament": "planner_dual_solver_parallel_critic_judge_verifier",
        }
        _mode_role_order = {
            "simple": ["planner", "solver_conservative", "judge"],
            "compare": ["planner", "solver_conservative", "solver_ambitious", "judge"],
            "parliament": ["planner", "solver_conservative", "solver_ambitious", "critic", "judge", "verifier"],
        }
        return AgentParliamentTrace(
            execution_mode=_mode_execution_mode[effective_mode],
            role_order=_mode_role_order[effective_mode],
            models=model_names,
            role_models=resolved_role_models,
            role_providers=resolved_role_providers,
            per_role_latency=per_role_latency,
            role_max_tokens=role_max_tokens,
            usage_total=usage_total,
            per_role_usage=per_role_usage,
            prompt_versions=get_agent_parliament_prompt_versions(),
            debate_rounds=actual_rounds,
            latency_ms=latency_ms,
            generated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            selected_mode=effective_mode,
            requested_mode=requested_mode,
            route_reason=route_reason,
            budget_applied=budget_applied,
            downgrade_reason=downgrade_reason,
            convergence_reason=convergence_reason,
            solver_similarity_signal=solver_similarity_signal,
            solver_similarity_reason=solver_similarity_reason,
            persona_diversity_candidate=persona_diversity_candidate,
            persona_diversity_reason=persona_diversity_reason,
            role_preset=role_preset,
            role_preset_models=role_preset_models() if role_preset == DEFAULT_ROLE_PRESET_NAME else {},
            transcript_path=transcript_path,
            repair_attempted=repair_attempted,
        )

    @staticmethod
    def _calculate_usage_total(per_role_usage: "dict[str, dict[str, int]]") -> "dict[str, int]":
        required_keys = ("prompt_tokens", "completion_tokens", "total_tokens")
        if any(any(key not in usage for key in required_keys) for usage in per_role_usage.values()):
            return {}
        return {
            "prompt_tokens": sum(u["prompt_tokens"] for u in per_role_usage.values()),
            "completion_tokens": sum(u["completion_tokens"] for u in per_role_usage.values()),
            "total_tokens": sum(u["total_tokens"] for u in per_role_usage.values()),
        }

    def _assemble_lite_result(
        self,
        input_kind: str,
        input_text: str,
        evidence_pack: str,
        models: list[str],
        effective_mode: str,
        requested_mode: str,
        route_reason: str,
        budget_applied: dict[str, int],
        downgrade_reason: str,
        latency_ms: int,
        roles: dict[str, Any],
    ) -> AgentParliamentData:
        def _clip(value: str, limit: int) -> str:
            value = str(value or "").strip()
            return value if len(value) <= limit else f"{value[:limit - 1].rstrip()}..."

        def _items(values: list[str], limit: int, item_limit: int = 240) -> list[str]:
            return [_clip(item, item_limit) for item in values[:limit] if str(item).strip()]

        planner: _APLiteResult = roles["planner"]
        conservative: _APLiteResult = roles["conservative"]
        ambitious: _APLiteResult = roles["ambitious"]
        judge: _APLiteResult = roles["judge"]
        verifier: _APLiteResult = roles["verifier"]
        status = str(roles.get("status", "needs_review"))
        issues = _items(list(roles.get("verification_issues", [])), 8)
        verification_passed = status == "ok" and verifier.passed
        if not verification_passed and not issues:
            issues = ["结果需要人工确认。"]
        final_answer = _clip(judge.final_answer or judge.recommendation or input_text, 1200)
        next_steps = _items(judge.next_steps or conservative.next_steps or ambitious.next_steps, 5)
        risks = _items(judge.risks or conservative.risks or ambitious.risks, 3)
        evidence = _items(judge.evidence or evidence_pack.splitlines(), 5, 280)
        role_priority = ["planner", "solver_conservative", "solver_ambitious", "judge", "verifier"]
        used_set = set(roles.get("roles_used", []))
        roles_used = [role for role in role_priority if role in used_set]
        resolved_models = dict(roles.get("resolved_role_models", {}))
        resolved_providers = dict(roles.get("resolved_role_providers", {}))
        per_role_latency = dict(roles.get("per_role_latency", {}))
        per_role_usage = dict(roles.get("per_role_usage", {}))
        mode_label = {
            "fast": "lite_fast_judge",
            "standard": "lite_standard_planner_dual_solver_judge",
            "risk": "lite_risk_planner_dual_solver_judge_verifier",
        }[effective_mode]
        role_order = roles_used or (["judge"] if effective_mode == "fast" else [])
        position_values = []
        for role, result in (
            ("solver_conservative", conservative),
            ("solver_ambitious", ambitious),
        ):
            if role in roles_used:
                position_values.append(
                    AgentParliamentPosition(
                        role=role,
                        model=resolved_models.get(role, self.client.model),
                        summary=_clip(result.summary, 400),
                        proposal=_clip(result.recommendation, 600),
                        risks=_items(result.risks, 3),
                        confidence=0.5,
                    )
                )
        trace = AgentParliamentTrace(
            execution_mode=mode_label,
            role_order=role_order,
            models=list(dict.fromkeys(models or list(resolved_models.values()) or [self.client.model])),
            role_models=resolved_models,
            role_providers=resolved_providers,
            per_role_latency=per_role_latency,
            role_max_tokens=dict(roles.get("role_max_tokens", LITE_ROLE_MAX_TOKENS)),
            prompt_versions={"lite": "v1"},
            debate_rounds=1,
            latency_ms=latency_ms,
            generated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            selected_mode=effective_mode,
            requested_mode=requested_mode,
            route_reason=route_reason,
            budget_applied=budget_applied,
            downgrade_reason=downgrade_reason,
            convergence_reason="lite_single_pass",
            usage_total=self._calculate_usage_total(per_role_usage),
            per_role_usage=per_role_usage,
            role_preset="parliament-lite-v1",
            role_preset_models=resolved_models,
            transcript_path=roles.get("transcript_path", ""),
            repair_attempted=bool(roles.get("repair_attempted", False)),
        )
        judge_reasoning = _clip(judge.summary or judge.recommendation, 600)
        artifacts = self._build_codex_artifacts(
            input_text,
            planner,
            judge,
            conservative=conservative,
            ambitious=ambitious,
        )
        verification = AgentParliamentVerification(
            passed=verification_passed,
            issues=issues,
            verification_status="passed" if verification_passed else "needs_review",
        )
        lite_judge = APDebateJudge(
            final_answer=final_answer,
            judge_reasoning=judge_reasoning,
            next_steps=next_steps,
            key_evidence=evidence,
        )
        debate_trace = AgentParliamentDebateTrace(
            planner=APDebatePlanner(
                problem_statement=_clip(planner.summary, 400),
                suggested_approach=_clip(planner.recommendation, 600),
            ),
            solver_conservative=APDebateSolver(
                summary=_clip(conservative.summary, 400),
                proposal=_clip(conservative.recommendation, 600),
                risks=_items(conservative.risks, 3),
            ),
            solver_ambitious=APDebateSolver(
                summary=_clip(ambitious.summary, 400),
                proposal=_clip(ambitious.recommendation, 600),
                risks=_items(ambitious.risks, 3),
            ),
            judge=lite_judge,
            verifier=APDebateVerifier(passed=verification_passed, issues=issues),
        )
        markdown = "\n\n".join(
            block for block in (
                "# Parliament Lite 结果",
                f"## 最终结论\n{final_answer}",
                f"## 关键理由\n{judge_reasoning or '未提供额外理由'}",
                f"## 下一步\n" + "\n".join(f"- {item}" for item in next_steps),
                f"## 风险\n" + "\n".join(f"- {item}" for item in risks),
            ) if block.strip()
        )
        meta = {
            "mode": effective_mode,
            "roles_used": roles_used,
            "latency_ms": latency_ms,
            "estimated_cost": None,
            "cost_measurement": "blocked" if not any(per_role_usage.values()) else "available",
            "failure_details": roles.get("failure_details", []),
        }
        return AgentParliamentData(
            input_kind=input_kind,
            input_summary=_clip(input_text, 400),
            final_answer=final_answer,
            final_score=AgentParliamentScore(),
            positions=position_values,
            conflicts=[],
            judge_reasoning=judge_reasoning,
            next_steps=next_steps,
            needs_more_information=[],
            verification=verification,
            trace=trace,
            parliament_markdown=artifacts["codex_brief"],
            next_action=next_steps[0] if next_steps else "人工确认结论后继续",
            debate_trace=debate_trace,
            evidence_summary="\n".join(evidence),
            result_status="ok" if status == "ok" else "needs_review",
            status="ok" if status == "ok" else "needs_review",
            risks=artifacts["risks"],
            meta=meta,
            codex_brief=artifacts["codex_brief"],
            codex_prompt=artifacts["codex_prompt"],
            clarifying_questions=artifacts["clarifying_questions"],
            decision_status=artifacts["decision_status"],
            requirements=artifacts["requirements"],
            non_goals=artifacts["non_goals"],
            user_scenarios=artifacts["user_scenarios"],
            acceptance_criteria=artifacts["acceptance_criteria"],
            constraints=artifacts["constraints"],
            tradeoffs=artifacts["tradeoffs"],
            open_questions=artifacts["open_questions"],
        )

    def _assemble_result(
        self,
        input_kind: str,
        input_text: str,
        evidence_pack: str,
        models: list[str],
        effective_mode: str,
        requested_mode: str,
        route_reason: str,
        effective_rounds: int,
        budget_applied: dict[str, int],
        downgrade_reason: str,
        latency_ms: int,
        roles: dict[str, Any],
    ) -> AgentParliamentData:
        """把角色调用结果 + 路由/预算决策组装成最终 AgentParliamentData。"""
        planner = roles["planner"]
        conservative = roles["conservative"]
        ambitious = roles["ambitious"]
        critic = roles["critic"]
        judge = roles["judge"]
        verifier = roles["verifier"]
        resolved_role_models = roles["resolved_role_models"]
        resolved_role_providers = roles["resolved_role_providers"]
        per_role_latency = roles["per_role_latency"]
        role_max_tokens = roles["role_max_tokens"]
        per_role_usage = roles["per_role_usage"]
        round_traces = roles["round_traces"]
        actual_rounds = roles["actual_rounds"]
        convergence_reason = roles["convergence_reason"]
        transcript_path = roles.get("transcript_path", "")
        repair_attempted = bool(roles.get("repair_attempted", False))

        usage_total = self._calculate_usage_total(per_role_usage)

        model_names = models if models else [self.client.model]

        positions = [
            AgentParliamentPosition(role="solver_conservative", model=resolved_role_models["solver_conservative"], summary=conservative.summary, proposal=conservative.proposal, risks=conservative.risks, confidence=conservative.confidence),
            AgentParliamentPosition(role="solver_ambitious", model=resolved_role_models["solver_ambitious"], summary=ambitious.summary, proposal=ambitious.proposal, risks=ambitious.risks, confidence=ambitious.confidence),
        ]

        conflicts = [
            AgentParliamentConflict(point=c.point, positions=c.positions, severity=c.severity)
            for c in judge.conflicts
        ]

        score = AgentParliamentScore(**judge.score.model_dump())
        parliament_markdown = self._render_markdown(input_text, conservative, ambitious, critic, judge, verifier)

        solver_similarity_signal, solver_similarity_reason = self._estimate_solver_similarity(
            effective_mode, conservative, ambitious, critic
        )
        persona_diversity_candidate, persona_diversity_reason = self._estimate_persona_diversity_candidate(
            effective_mode, solver_similarity_signal, critic
        )
        artifacts = self._build_codex_artifacts(
            input_text,
            planner,
            judge,
            conservative=conservative,
            ambitious=ambitious,
        )

        return AgentParliamentData(
            input_kind=input_kind,
            input_summary=_truncate(input_text),
            final_answer=judge.final_answer,
            final_score=score,
            positions=positions,
            conflicts=conflicts,
            judge_reasoning=judge.judge_reasoning,
            rejected_alternatives=judge.rejected_alternatives,
            next_steps=judge.next_steps,
            needs_more_information=judge.needs_more_information,
            verification=AgentParliamentVerification(
                passed=verifier.passed,
                issues=verifier.issues,
                missing_constraints=verifier.missing_constraints,
                format_warnings=verifier.format_warnings,
                citation_gaps=verifier.citation_gaps,
                verification_status=verifier.verification_status,
            ),
            trace=self._build_trace(
                effective_mode=effective_mode,
                requested_mode=requested_mode,
                route_reason=route_reason,
                budget_applied=budget_applied,
                downgrade_reason=downgrade_reason,
                latency_ms=latency_ms,
                model_names=model_names,
                resolved_role_models=resolved_role_models,
                resolved_role_providers=resolved_role_providers,
                per_role_latency=per_role_latency,
                role_max_tokens=role_max_tokens,
                usage_total=usage_total,
                per_role_usage=per_role_usage,
                actual_rounds=actual_rounds,
                convergence_reason=convergence_reason,
                solver_similarity_signal=solver_similarity_signal,
                solver_similarity_reason=solver_similarity_reason,
                persona_diversity_candidate=persona_diversity_candidate,
                persona_diversity_reason=persona_diversity_reason,
                role_preset=self.role_preset or "legacy",
                transcript_path=transcript_path,
                repair_attempted=repair_attempted,
            ),
            parliament_markdown=artifacts["codex_brief"],
            next_action=judge.next_action,
            evidence_summary=evidence_pack,
            debate_trace=self._build_debate_trace(
                planner, conservative, ambitious, critic, judge, verifier, round_traces,
            ),
            result_status="ok" if verifier.passed else "needs_review",
            status="ok" if verifier.passed else "needs_review",
            risks=artifacts["risks"],
            meta={
                "mode": effective_mode,
                "roles_used": self._build_trace(
                    effective_mode=effective_mode,
                    requested_mode=requested_mode,
                    route_reason=route_reason,
                    budget_applied=budget_applied,
                    downgrade_reason=downgrade_reason,
                    latency_ms=latency_ms,
                    model_names=model_names,
                    resolved_role_models=resolved_role_models,
                    resolved_role_providers=resolved_role_providers,
                    per_role_latency=per_role_latency,
                    role_max_tokens=role_max_tokens,
                    usage_total=usage_total,
                    per_role_usage=per_role_usage,
                    actual_rounds=actual_rounds,
                    convergence_reason=convergence_reason,
                    solver_similarity_signal=solver_similarity_signal,
                    solver_similarity_reason=solver_similarity_reason,
                    persona_diversity_candidate=persona_diversity_candidate,
                    persona_diversity_reason=persona_diversity_reason,
                    role_preset=self.role_preset or "legacy",
                    transcript_path=transcript_path,
                    repair_attempted=repair_attempted,
                ).role_order,
                "latency_ms": latency_ms,
                "estimated_cost": None,
            },
            codex_brief=artifacts["codex_brief"],
            codex_prompt=artifacts["codex_prompt"],
            clarifying_questions=artifacts["clarifying_questions"],
            decision_status=artifacts["decision_status"],
            requirements=artifacts["requirements"],
            non_goals=artifacts["non_goals"],
            user_scenarios=artifacts["user_scenarios"],
            acceptance_criteria=artifacts["acceptance_criteria"],
            constraints=artifacts["constraints"],
            tradeoffs=artifacts["tradeoffs"],
            open_questions=artifacts["open_questions"],
        )

    @staticmethod
    def _render_markdown(input_text: str, conservative: _APSolverResult, ambitious: _APSolverResult, critic: _APCriticResult, judge: _APJudgeResult, verifier: _APVerifierResult) -> str:
        def _list(items: list[str]) -> str:
            return "\n".join(f"- {i}" for i in items) if items else "- 无"

        score = judge.score
        blocks = [
            "# Agent Parliament 结果",
            f"## 输入摘要\n{_truncate(input_text)}",
            f"## 保守方案\n{conservative.summary}\n\n{conservative.proposal}",
            f"### 保守方案风险\n{_list(conservative.risks)}",
            f"## 激进方案\n{ambitious.summary}\n\n{ambitious.proposal}",
            f"### 激进方案风险\n{_list(ambitious.risks)}",
            f"## Critic 批评\n### 保守方案问题\n{_list(critic.conservative_issues)}\n\n### 激进方案问题\n{_list(critic.ambitious_issues)}\n\n### 共同盲点\n{_list(critic.shared_blind_spots)}",
            f"## Judge 裁决\n{judge.final_answer}\n\n{judge.judge_reasoning}",
            f"## 评分\n- 约束符合：{score.constraint_fit}/10\n- 逻辑一致：{score.logic_consistency}/10\n- 目标契合：{score.user_goal_fit}/10\n- 风险意识：{score.risk_awareness}/10\n- 可执行性：{score.executability}/10\n- **总分：{score.total}/50**",
            f"## 验证\n{'通过' if verifier.passed else '未通过'}\n{_list(verifier.issues) if not verifier.passed else ''}",
        ]
        return "\n\n".join(b for b in blocks if b.strip())
