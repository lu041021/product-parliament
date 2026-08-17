from __future__ import annotations

import json
import re
import time
from concurrent.futures import CancelledError, FIRST_EXCEPTION, ThreadPoolExecutor, wait
from typing import Any, Iterator
from urllib.parse import urlparse

from pydantic import ValidationError

from .agent_parliament_common import (
    InvalidProviderSelectionError,
    LiteStructuredOutputError,
    RequestBudgetExceededError,
    VerifierBudgetUnavailableError,
    _APConstraintItem,
    _APCriticResult,
    _APDecisionItem,
    _APJudgeResult,
    _APLiteResult,
    _APPlannerResult,
    _APSolverResult,
    _APVerifierResult,
)
from .agent_parliament_routing import _apply_budget, _select_strategy
from .agent_parliament_protocol import (
    DEFAULT_ROLE_PRESET_NAME,
    DebateStateMachine,
    LITE_ROLE_MAX_TOKENS,
    ProviderAdapter,
    ROLE_PRESET_BY_NAME,
    TranscriptWriter,
    quality_gate_errors,
    role_preset_limits,
    transcript_round,
)
from .llm_client import (
    ChatMessage,
    LLMClient,
    LLMUpstreamError,
    LLMUpstreamTimeoutError,
    extract_json_candidate,
)
from .prompts import (
    build_ap_critic_prompt,
    build_ap_judge_prompt,
    build_ap_judge_repair_prompt,
    build_ap_judge_verifier_repair_prompt,
    build_ap_lite_prompt,
    build_ap_planner_prompt,
    build_ap_planner_repair_prompt,
    build_ap_solver_ambitious_prompt,
    build_ap_solver_conservative_prompt,
    build_ap_solver_refine_prompt,
    build_ap_verifier_prompt,
)
from .routing_config import MODE_MIN_ROLES
from .schemas import APDebateCritic, APDebateSolver, APRoundTrace
from .service_common import ParliamentServiceError, T, logger


_AP_LLM_TIMEOUT_CAP_SECONDS = 60.0
_AP_ROLE_MAX_TOKENS = {"judge": 6144}
_AP_STAGE_LABELS = {
    "problem_framing": "拆题",
    "independent_analysis": "独立分析",
    "cross_examination": "交叉质询",
    "decision": "裁决",
    "verification": "验证",
}


def _validation_failure_detail(exc: ValidationError) -> dict[str, Any]:
    errors = []
    for error in exc.errors()[:3]:
        errors.append({
            "location": ".".join(str(part) for part in error.get("loc", ())),
            "type": str(error.get("type", "validation_error")),
            "message": str(error.get("msg", "validation failed")),
        })
    return {"kind": "model_validation", "errors": errors}


def _planner_contract_failure_detail(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, dict):
        return {"kind": "planner_contract_validation", "errors": [{"message": "Planner output must be an object"}]}

    string_fields = ("problem_statement", "suggested_approach")
    list_fields = ("key_dimensions", "evaluation_criteria", "constraints")
    expected_fields = set(string_fields + list_fields)
    errors: list[dict[str, str]] = []

    for field in sorted(expected_fields - payload.keys()):
        errors.append({"location": field, "type": "missing", "message": "required field is missing"})
    for field in sorted(payload.keys() - expected_fields):
        errors.append({"location": field, "type": "extra", "message": "field is not allowed"})
    for field in string_fields:
        if field in payload and not isinstance(payload[field], str):
            errors.append({"location": field, "type": "string_type", "message": "must be a string"})
    for field in list_fields:
        value = payload.get(field)
        if field in payload and (
            not isinstance(value, list) or any(not isinstance(item, str) for item in value)
        ):
            errors.append({"location": field, "type": "list_string_type", "message": "must be a list of strings"})

    if not errors:
        return None
    return {"kind": "planner_contract_validation", "errors": errors[:5]}


def _assign_planner_constraint_ids(constraints: list[str]) -> list[_APConstraintItem]:
    """按 Planner constraints 的稳定顺序分配服务端生成的 ID（PC-001, PC-002, ...）。

    ID 完全由服务端按位置分配，不依赖、也不会被模型输出覆盖：任何模型对
    constraint_items/id 的输出都会被这里重新计算的结果整体替换。
    """
    return [_APConstraintItem(id=f"PC-{index:03d}", text=text) for index, text in enumerate(constraints, start=1)]


def _clean_ids(ids: list[str], valid_ids: set[str]) -> list[str]:
    """过滤 ID 列表：去掉不在 valid_ids 中的、以及重复的条目（无格式正则约束）。"""
    seen: set[str] = set()
    out: list[str] = []
    for cid in ids:
        if cid not in valid_ids:
            continue
        if cid in seen:
            continue
        seen.add(cid)
        out.append(cid)
    return out


def _clean_pc_ids(ids: list[str], valid_ids: set[str]) -> list[str]:
    """过滤 PC-xxx ID 列表：去掉格式错误、未知、重复的条目。"""
    seen: set[str] = set()
    out: list[str] = []
    for cid in ids:
        if not re.fullmatch(r"PC-\d{3}", cid):
            continue
        if cid not in valid_ids:
            continue
        if cid in seen:
            continue
        seen.add(cid)
        out.append(cid)
    return out


def _filter_solver_constraint_ids(solver: "_APSolverResult", valid_ids: set[str]) -> None:
    """就地过滤 solver.constraint_ids：去掉格式错误、不在 valid_ids 中的、以及重复的 ID。"""
    solver.constraint_ids = _clean_pc_ids(solver.constraint_ids, valid_ids)


def _assign_solver_claim_ids(solver: "_APSolverResult", role: str, round_num: int, valid_ids: set[str]) -> None:
    """就地为 solver.claims 分配服务端稳定 ID，并过滤每条 claim 的 constraint_ids。"""
    prefix = "SC" if "conservative" in role else "SA"
    for idx, claim in enumerate(solver.claims, start=1):
        claim.id = f"{prefix}-R{round_num}-C{idx:03d}"
        claim.constraint_ids = _clean_pc_ids(claim.constraint_ids, valid_ids)


def _assign_critic_finding_ids(critic: "_APCriticResult", round_num: int, valid_pc_ids: set[str], valid_claim_ids: set[str]) -> None:
    """就地为 critic.findings 分配服务端稳定 ID，过滤 constraint_ids 和 claim_ids。"""
    for idx, finding in enumerate(critic.findings, start=1):
        finding.id = f"CF-R{round_num}-F{idx:03d}"
        finding.constraint_ids = _clean_pc_ids(finding.constraint_ids, valid_pc_ids)
        finding.claim_ids = _clean_ids(finding.claim_ids, valid_claim_ids)


def _assign_judge_decision_ids(
    judge: "_APJudgeResult",
    round_num: int,
    valid_pc_ids: set[str],
    valid_claim_ids: set[str],
    valid_finding_ids: set[str],
) -> None:
    """就地为 judge.decisions 分配服务端稳定 ID，过滤三类引用 ID。"""
    for idx, decision in enumerate(judge.decisions, start=1):
        decision.id = f"JD-R{round_num}-D{idx:03d}"
        decision.constraint_ids = _clean_pc_ids(decision.constraint_ids, valid_pc_ids)
        decision.claim_ids = _clean_ids(decision.claim_ids, valid_claim_ids)
        decision.finding_ids = _clean_ids(decision.finding_ids, valid_finding_ids)


def _check_id_integrity(
    planner: "_APPlannerResult",
    conservative: "_APSolverResult",
    ambitious: "_APSolverResult",
    critic: "_APCriticResult",
    judge: "_APJudgeResult",
) -> list[dict]:
    """确定性 ID 引用完整性校验。无 LLM 调用，不抛异常，返回错误列表。"""
    errors: list[dict] = []

    # 收集各类型 ID 注册表
    pc_ids: dict[str, str] = {}       # id -> kind
    claim_ids: dict[str, str] = {}
    finding_ids: dict[str, str] = {}
    decision_ids: dict[str, str] = {}

    def _reg(registry: dict[str, str], item_id: str, kind: str, path: str) -> bool:
        if not item_id:
            return True
        if item_id in pc_ids or item_id in claim_ids or item_id in finding_ids or item_id in decision_ids:
            existing_kind = (pc_ids | claim_ids | finding_ids | decision_ids).get(item_id, "unknown")
            if existing_kind != kind:
                errors.append({"code": "duplicate_id", "path": path, "id": item_id,
                                "kind": kind, "existing_kind": existing_kind})
                return False
        if item_id in registry:
            errors.append({"code": "duplicate_id", "path": path, "id": item_id, "kind": kind})
            return False
        registry[item_id] = kind
        return True

    # 注册 planner constraint IDs
    for i, c in enumerate(planner.constraint_items or []):
        _reg(pc_ids, c.id, "planner_constraint", f"planner.constraint_items[{i}].id")

    # 注册 solver claim IDs
    for role, solver in (("solver_conservative", conservative), ("solver_ambitious", ambitious)):
        for i, claim in enumerate(solver.claims or []):
            _reg(claim_ids, claim.id, "solver_claim", f"{role}.claims[{i}].id")

    # 注册 critic finding IDs
    for i, finding in enumerate(critic.findings or []):
        _reg(finding_ids, finding.id, "critic_finding", f"critic.findings[{i}].id")

    # 注册 judge decision IDs
    for i, decision in enumerate(judge.decisions or []):
        _reg(decision_ids, decision.id, "judge_decision", f"judge.decisions[{i}].id")

    def _check_refs(refs: list[str], valid: dict[str, str], expected_kind: str, path: str) -> None:
        seen: set[str] = set()
        for ref_id in refs:
            if ref_id in seen:
                errors.append({"code": "duplicate_reference", "path": path, "id": ref_id})
                continue
            seen.add(ref_id)
            all_known = pc_ids | claim_ids | finding_ids | decision_ids
            if ref_id not in all_known:
                errors.append({"code": "unknown_reference", "path": path, "id": ref_id,
                                "expected_kind": expected_kind})
            elif ref_id not in valid:
                actual_kind = all_known[ref_id]
                errors.append({"code": "wrong_reference_kind", "path": path, "id": ref_id,
                                "expected_kind": expected_kind, "actual_kind": actual_kind})

    # 校验引用关系
    for role, solver in (("solver_conservative", conservative), ("solver_ambitious", ambitious)):
        for i, claim in enumerate(solver.claims or []):
            _check_refs(claim.constraint_ids or [], pc_ids, "planner_constraint",
                        f"{role}.claims[{i}].constraint_ids")

    for i, finding in enumerate(critic.findings or []):
        _check_refs(finding.constraint_ids or [], pc_ids, "planner_constraint",
                    f"critic.findings[{i}].constraint_ids")
        _check_refs(finding.claim_ids or [], claim_ids, "solver_claim",
                    f"critic.findings[{i}].claim_ids")

    for i, decision in enumerate(judge.decisions or []):
        _check_refs(decision.constraint_ids or [], pc_ids, "planner_constraint",
                    f"judge.decisions[{i}].constraint_ids")
        _check_refs(decision.claim_ids or [], claim_ids, "solver_claim",
                    f"judge.decisions[{i}].claim_ids")
        _check_refs(decision.finding_ids or [], finding_ids, "critic_finding",
                    f"judge.decisions[{i}].finding_ids")

    return errors


def _check_constraint_coverage(
    planner: "_APPlannerResult",
    judge: "_APJudgeResult",
) -> list[dict]:
    """确定性 Planner constraint 覆盖校验：每条 constraint 应在最终 Judge decisions 中恰好出现一次。"""
    pc_items = planner.constraint_items or []
    decisions = judge.decisions or []

    if not pc_items or not (pc_items or decisions):
        return []

    # 统计每条 PC-* id 在 decisions[].constraint_ids 中出现的次数
    # 同一 decision 内的重复引用由 duplicate_reference 处理，此处每个 decision 只计一次
    counts: dict[str, int] = {item.id: 0 for item in pc_items if item.id}
    valid_pc_ids = set(counts.keys())

    for decision in decisions:
        seen_in_decision: set[str] = set()
        for ref_id in (decision.constraint_ids or []):
            if ref_id in valid_pc_ids and ref_id not in seen_in_decision:
                counts[ref_id] += 1
                seen_in_decision.add(ref_id)

    errors: list[dict] = []
    for i, item in enumerate(pc_items):
        if not item.id:
            continue
        count = counts.get(item.id, 0)
        if count == 0:
            errors.append({
                "code": "constraint_not_handled",
                "path": f"judge.decisions[*].constraint_ids",
                "id": item.id,
                "expected_count": 1,
                "actual_count": 0,
            })
        elif count > 1:
            errors.append({
                "code": "constraint_handled_multiple_times",
                "path": f"judge.decisions[*].constraint_ids",
                "id": item.id,
                "expected_count": 1,
                "actual_count": count,
            })
    return errors


def _check_decision_fields(judge: "_APJudgeResult") -> list[dict]:
    """检查 adopted 必须有 action、rejected 必须有 reason。"""
    errors: list[dict] = []
    for i, decision in enumerate(judge.decisions or []):
        if decision.status == "adopted" and not (decision.action or "").strip():
            errors.append({
                "code": "adopted_missing_action",
                "path": f"judge.decisions[{i}].action",
                "id": decision.id,
                "status": "adopted",
            })
        elif decision.status == "rejected" and not (decision.reason or "").strip():
            errors.append({
                "code": "rejected_missing_reason",
                "path": f"judge.decisions[{i}].reason",
                "id": decision.id,
                "status": "rejected",
            })
    return errors


def _check_decision_bundling(judge: "_APJudgeResult") -> list[dict]:
    """检查每条 decision 的 constraint_ids 是否超过一个 PC-*（bundling）。"""
    errors: list[dict] = []
    for i, decision in enumerate(judge.decisions or []):
        pc_ids = [cid for cid in (decision.constraint_ids or []) if re.fullmatch(r"PC-\d{3}", cid)]
        if len(pc_ids) > 1:
            errors.append({
                "code": "decision_constraint_bundle",
                "path": f"judge.decisions[{i}].constraint_ids",
                "id": decision.id,
                "constraint_ids": pc_ids,
                "count": len(pc_ids),
            })
    return errors


def _json_parse_failure_detail(
    completion: Any,
    candidate: str,
    *,
    kind: str,
    summary: str,
    max_tokens: int | None,
    position: int | None = None,
) -> dict[str, Any]:
    completion_tokens = (completion.usage or {}).get("completion_tokens") if completion.usage else None
    near_token_limit = (
        isinstance(completion_tokens, int)
        and max_tokens is not None
        and completion_tokens >= max_tokens - 1
    )
    near_content_end = position is None or position >= max(0, len(candidate) - 32)
    incomplete_object = not candidate.endswith("}")
    if near_token_limit and (incomplete_object or near_content_end):
        return {
            "kind": "truncated_json",
            "summary": "JSON parse failed near the role token limit",
            "max_tokens": max_tokens,
            "completion_tokens": completion_tokens,
        }

    detail: dict[str, Any] = {"kind": kind, "summary": summary}
    if position is not None:
        detail["position"] = position
    return detail


def _judge_disposition_failure_detail(
    judge: _APJudgeResult,
    planner_constraints: list[str],
) -> dict[str, Any] | None:
    # Current format uses decisions[]; old constraint_dispositions validation does not apply.
    if judge.decisions:
        return None

    expected = [constraint.strip() for constraint in planner_constraints]
    dispositions = judge.constraint_dispositions
    errors: list[dict[str, str]] = []

    if len(dispositions) != len(expected):
        errors.append({"type": "count", "message": "each Planner constraint needs one disposition"})

    seen: set[str] = set()
    for disposition in dispositions:
        constraint = disposition.constraint.strip()
        if not constraint:
            errors.append({"type": "constraint", "message": "constraint must be non-empty"})
            continue
        if constraint in seen:
            errors.append({"type": "duplicate", "message": "constraint appears more than once"})
        seen.add(constraint)
        if disposition.status == "adopted" and not disposition.action.strip():
            errors.append({"type": "adopted_action", "message": "adopted constraint needs an action"})
        if disposition.status == "rejected" and not disposition.reason.strip():
            errors.append({"type": "rejected_reason", "message": "rejected constraint needs a reason"})

    if set(expected) != seen:
        errors.append({"type": "coverage", "message": "dispositions must exactly cover Planner constraints"})
    if not errors:
        return None
    return {"kind": "judge_constraint_disposition", "errors": errors[:5]}


def _merge_adopted_constraint_actions(
    next_steps: list[str],
    judge: _APJudgeResult,
) -> list[str]:
    merged: list[str] = []
    seen: set[str] = set()
    for step in [*next_steps, *(d.action for d in judge.constraint_dispositions if d.status == "adopted")]:
        normalized = step.strip()
        if normalized and normalized not in seen:
            merged.append(step)
            seen.add(normalized)
    return merged


def _derive_next_steps_from_decisions(judge: _APJudgeResult) -> list[str]:
    """从 adopted decisions 的 action 确定性派生 next_steps，沿用现有去重规则。"""
    result: list[str] = []
    seen: set[str] = set()
    for decision in (judge.decisions or []):
        if decision.status != "adopted":
            continue
        action = (decision.action or "").strip()
        if not action:
            continue
        if action not in seen:
            result.append(decision.action)
            seen.add(action)
    return result


class AgentParliamentExecutionMixin:
    def __init__(
        self,
        client: "LLMClient",
        provider_clients: dict[str, "LLMClient"] | None = None,
        *,
        role_preset: str | None = None,
        transcript_root=None,
    ) -> None:
        self.client = client
        self.provider_clients = provider_clients or {}
        self.provider_adapters = {
            "default": ProviderAdapter("default", client),
            **{
                name: ProviderAdapter(name, provider)
                for name, provider in self.provider_clients.items()
            },
        }
        self.role_preset = role_preset
        self.transcript_root = transcript_root

    def _resolve_client(
        self,
        role: str,
        role_providers: dict[str, str] | None,
        role_models: dict[str, str] | None,
    ) -> tuple[str, "LLMClient"]:
        role_providers = role_providers or {}
        explicit_provider = role_providers.get(role)
        provider_name = explicit_provider
        if not provider_name and self.role_preset == DEFAULT_ROLE_PRESET_NAME:
            model_name = self._resolve_model([], role, role_models)
            normalized_model = (model_name or "").lower()
            expected_provider = (
                "openai" if normalized_model.startswith("gpt-") or "gpt" in normalized_model
                else "deepseek" if "deepseek" in normalized_model
                else ""
            )
            if expected_provider and expected_provider in self.provider_adapters:
                provider_name = expected_provider
            elif expected_provider:
                default_host = (urlparse(str(getattr(self.client, "base_url", ""))).hostname or "").lower()
                default_matches = (
                    expected_provider == "deepseek" and "deepseek" in default_host
                ) or (
                    expected_provider == "openai" and ("openai.com" in default_host or "azure" in default_host)
                )
                if not default_matches and default_host not in {"", "example.test"}:
                    raise InvalidProviderSelectionError(
                        f"角色 '{role}' 的模型 '{model_name}' 需要 provider '{expected_provider}'，"
                        "但未配置匹配的 provider"
                    )
        if not provider_name:
            return "default", self.client
        provider_name = provider_name.strip().lower()
        if explicit_provider and not (role_models or {}).get(role):
            raise InvalidProviderSelectionError(
                f"角色 '{role}' 指定了 provider '{provider_name}'，但未提供对应的 model"
            )
        client = self.provider_adapters.get(provider_name).client if provider_name in self.provider_adapters else None
        if client is None:
            raise InvalidProviderSelectionError(f"未配置的 provider '{provider_name}'")
        return provider_name, client

    def _resolve_model(self, models: list[str], role: str, role_models: dict[str, str] | None = None) -> str | None:
        if role_models and role in role_models:
            return role_models[role]
        if not models:
            if self.role_preset == DEFAULT_ROLE_PRESET_NAME:
                preset = ROLE_PRESET_BY_NAME.get(role)
                if preset is not None:
                    return preset.default_model
            return None
        if len(models) == 1:
            return models[0]
        if len(models) == 2:
            return models[1] if role == "solver_ambitious" else models[0]
        # 3+ models: planner/judge/verifier → 0, conservative → 1, ambitious → 2
        if role == "solver_conservative":
            return models[1]
        if role == "solver_ambitious":
            return models[2]
        return models[0]

    def _call(
        self,
        client: "LLMClient",
        prompt: str,
        model: type[T],
        model_override: str | None = None,
        deadline: float | None = None,
        attempt_context: dict[str, str] | None = None,
        max_tokens: int | None = None,
        judge_constraints: list[str] | None = None,
        transcript: TranscriptWriter | None = None,
    ) -> tuple[T, int, dict[str, int] | None]:
        def _remaining_timeout() -> float | None:
            if deadline is None:
                return None
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RequestBudgetExceededError("Agent Parliament 整体请求预算已耗尽，请稍后重试。")
            return remaining

        t0 = time.monotonic()
        last_error: Exception | None = None
        retry_prompt: str | None = None
        is_planner = attempt_context is not None and attempt_context.get("role") == "planner"
        is_judge = attempt_context is not None and attempt_context.get("role") == "judge"
        for attempt_number in range(2):
            remaining = _remaining_timeout()
            attempt_started_at = time.monotonic() if transcript is not None else t0
            logical_call = (attempt_context or {}).get("logical_call", "")
            role_name = (attempt_context or {}).get("role", model.__name__.lower())
            model_name = (attempt_context or {}).get("model") or model_override or client.model
            messages = [
                ChatMessage(role="system", content="你是 Product Parliament 的结构化输出引擎，只输出合法 JSON。"),
                ChatMessage(role="user", content=retry_prompt or prompt),
            ]
            try:
                if remaining is None:
                    if attempt_context is not None and hasattr(client, "begin_benchmark_attempt"):
                        client.begin_benchmark_attempt(attempt_context)
                    completion_kwargs: dict[str, Any] = {"model_override": model_override}
                    if max_tokens is not None:
                        completion_kwargs["max_tokens"] = max_tokens
                    completion = client.complete_text(messages, **completion_kwargs)
                else:
                    timeout_override = min(_AP_LLM_TIMEOUT_CAP_SECONDS, client.timeout_seconds, remaining)
                    if timeout_override <= 0:
                        if attempt_context is not None and attempt_context.get("role") == "verifier":
                            raise VerifierBudgetUnavailableError(
                                "verifier budget guard: no positive HTTP timeout remains"
                            )
                        raise RequestBudgetExceededError("Agent Parliament 整体请求预算已耗尽，请稍后重试。")
                    if attempt_context is not None and hasattr(client, "begin_benchmark_attempt"):
                        client.begin_benchmark_attempt(attempt_context)
                    completion_kwargs = {
                        "model_override": model_override,
                        "timeout_override": timeout_override,
                    }
                    if max_tokens is not None:
                        completion_kwargs["max_tokens"] = max_tokens
                    completion = client.complete_text(messages, **completion_kwargs)
            except LLMUpstreamTimeoutError:
                if transcript is not None:
                    transcript.append(
                        round_number=transcript_round(logical_call), role=role_name, model=model_name,
                        prompt=messages[-1].content, latency_ms=int((time.monotonic() - attempt_started_at) * 1000),
                        status="error", error="upstream_timeout", logical_call=logical_call,
                    )
                if self.role_preset == DEFAULT_ROLE_PRESET_NAME and attempt_number == 0:
                    last_error = LLMUpstreamTimeoutError("Upstream response read timed out", stage="read_timeout")
                    continue
                raise
            except LLMUpstreamError:
                if transcript is not None:
                    transcript.append(
                        round_number=transcript_round(logical_call), role=role_name, model=model_name,
                        prompt=messages[-1].content, latency_ms=int((time.monotonic() - attempt_started_at) * 1000),
                        status="error", error="upstream_error", logical_call=logical_call,
                    )
                if self.role_preset == DEFAULT_ROLE_PRESET_NAME and attempt_number == 0:
                    last_error = LLMUpstreamError("Upstream request failed")
                    continue
                raise
            except TimeoutError as exc:
                if transcript is not None:
                    transcript.append(
                        round_number=transcript_round(logical_call), role=role_name, model=model_name,
                        prompt=messages[-1].content, latency_ms=int((time.monotonic() - attempt_started_at) * 1000),
                        status="error", error=str(exc), logical_call=logical_call,
                    )
                raise LLMUpstreamTimeoutError(
                    "Upstream response read timed out", stage="read_timeout"
                ) from exc
            candidate = extract_json_candidate(completion.content).strip()
            if not (candidate.startswith("{") and candidate.endswith("}")):
                last_error = ValueError("JSON object candidate extraction failed")
                if transcript is not None:
                    transcript.append(
                        round_number=transcript_round(logical_call), role=role_name, model=model_name,
                        prompt=messages[-1].content, response=completion.content, usage=completion.usage,
                        latency_ms=int((time.monotonic() - attempt_started_at) * 1000), status="error",
                        error="json_candidate_extraction", logical_call=logical_call,
                    )
                if hasattr(client, "finalize_benchmark_attempt"):
                    client.finalize_benchmark_attempt(
                        completion,
                        success=False,
                        failure_stage="json_parse",
                        failure_detail=_json_parse_failure_detail(
                            completion,
                            candidate,
                            kind="json_candidate_extraction",
                            summary="no JSON object candidate",
                            max_tokens=max_tokens,
                        ),
                    )
                if is_planner and attempt_number == 0:
                    retry_prompt = build_ap_planner_repair_prompt(prompt)
                elif is_judge and attempt_number == 0:
                    retry_prompt = build_ap_judge_repair_prompt(prompt)
                continue
            try:
                payload = json.loads(candidate)
            except json.JSONDecodeError as exc:
                last_error = exc
                if transcript is not None:
                    transcript.append(
                        round_number=transcript_round(logical_call), role=role_name, model=model_name,
                        prompt=messages[-1].content, response=completion.content, usage=completion.usage,
                        latency_ms=int((time.monotonic() - attempt_started_at) * 1000), status="error",
                        error=f"json_decode: {exc.msg}", logical_call=logical_call,
                    )
                if hasattr(client, "finalize_benchmark_attempt"):
                    client.finalize_benchmark_attempt(
                        completion,
                        success=False,
                        failure_stage="json_parse",
                        failure_detail=_json_parse_failure_detail(
                            completion,
                            candidate,
                            kind="json_decode",
                            summary=exc.msg,
                            position=exc.pos,
                            max_tokens=max_tokens,
                        ),
                    )
                if is_planner and attempt_number == 0:
                    retry_prompt = build_ap_planner_repair_prompt(prompt)
                elif is_judge and attempt_number == 0:
                    retry_prompt = build_ap_judge_repair_prompt(prompt)
                continue
            planner_contract_error = _planner_contract_failure_detail(payload) if is_planner else None
            if planner_contract_error is not None:
                last_error = ValueError("Planner JSON contract validation failed")
                if transcript is not None:
                    transcript.append(
                        round_number=transcript_round(logical_call), role=role_name, model=model_name,
                        prompt=messages[-1].content, response=completion.content, usage=completion.usage,
                        latency_ms=int((time.monotonic() - attempt_started_at) * 1000), status="error",
                        error="planner_contract_validation", logical_call=logical_call,
                    )
                if hasattr(client, "finalize_benchmark_attempt"):
                    client.finalize_benchmark_attempt(
                        completion,
                        success=False,
                        failure_stage="model_validation",
                        failure_detail=planner_contract_error,
                    )
                if attempt_number == 0:
                    retry_prompt = build_ap_planner_repair_prompt(prompt)
                continue
            try:
                result = model.model_validate(payload)
            except ValidationError as exc:
                last_error = exc
                if transcript is not None:
                    transcript.append(
                        round_number=transcript_round(logical_call), role=role_name, model=model_name,
                        prompt=messages[-1].content, response=completion.content, usage=completion.usage,
                        latency_ms=int((time.monotonic() - attempt_started_at) * 1000), status="error",
                        error="model_validation", logical_call=logical_call,
                    )
                if hasattr(client, "finalize_benchmark_attempt"):
                    client.finalize_benchmark_attempt(
                        completion,
                        success=False,
                        failure_stage="model_validation",
                        failure_detail=_validation_failure_detail(exc),
                    )
                if is_planner and attempt_number == 0:
                    retry_prompt = build_ap_planner_repair_prompt(prompt)
                elif is_judge and attempt_number == 0:
                    retry_prompt = build_ap_judge_repair_prompt(prompt)
                continue
            if is_judge and judge_constraints is not None:
                disposition_error = _judge_disposition_failure_detail(result, judge_constraints)
                if disposition_error is not None:
                    last_error = ValueError("Judge constraint disposition validation failed")
                    if transcript is not None:
                        transcript.append(
                            round_number=transcript_round(logical_call), role=role_name, model=model_name,
                            prompt=messages[-1].content, response=completion.content, usage=completion.usage,
                            latency_ms=int((time.monotonic() - attempt_started_at) * 1000), status="error",
                            error="judge_constraint_disposition", logical_call=logical_call,
                        )
                    if hasattr(client, "finalize_benchmark_attempt"):
                        client.finalize_benchmark_attempt(
                            completion,
                            success=False,
                            failure_stage="model_validation",
                            failure_detail=disposition_error,
                        )
                    if attempt_number == 0:
                        retry_prompt = build_ap_judge_repair_prompt(prompt)
                    continue
            if hasattr(client, "finalize_benchmark_attempt"):
                client.finalize_benchmark_attempt(completion, success=True, failure_stage=None)
            if transcript is not None:
                transcript.append(
                    round_number=transcript_round(logical_call), role=role_name, model=model_name,
                    prompt=messages[-1].content, response=completion.content, usage=completion.usage,
                    latency_ms=int((time.monotonic() - attempt_started_at) * 1000), status="ok",
                    logical_call=logical_call,
                )
            latency = int((time.monotonic() - t0) * 1000)
            return result, latency, completion.usage
        logger.warning("角色调用失败：AI 返回内容两次重试后仍不是可解析的 JSON（model=%s）", model.__name__)
        raise ParliamentServiceError("AI 返回内容不是可解析的 JSON") from last_error

    def _decide_execution_plan(
        self,
        input_kind: str,
        input_text: str,
        contextual_memory: str,
        mode: str,
        debate_rounds: int,
        max_roles: int | None,
        max_rounds: int | None,
    ) -> tuple[str, str, str, int, dict[str, int], str]:
        """路由 + 预算决策。返回 (effective_mode, requested_mode, route_reason, effective_rounds, budget_applied, downgrade_reason)。"""
        requested_mode = mode
        selected_mode, route_reason = _select_strategy(
            input_text,
            contextual_memory,
            input_kind,
            mode,
            lite=True,
        )
        effective_mode, budget_rounds, downgrade_reason = _apply_budget(selected_mode, max_roles, max_rounds)
        if downgrade_reason:
            logger.info("budget 降级触发：%s（selected_mode=%s）", downgrade_reason, selected_mode)

        # Honour explicit debate_rounds param too (take the stricter of the two)
        if effective_mode == "parliament":
            effective_rounds = min(budget_rounds, max(1, min(debate_rounds, 2)))
        else:
            effective_rounds = 1

        budget_applied = {
            "max_roles": max_roles if max_roles is not None else MODE_MIN_ROLES[effective_mode],
            "max_rounds": effective_rounds,
        }
        lite_call_roles = {
            "fast": ["judge"],
            "standard": ["planner", "solver_conservative", "solver_ambitious", "judge"],
            "risk": ["planner", "solver_conservative", "solver_ambitious", "judge", "verifier"],
        }
        if effective_mode in lite_call_roles:
            budget_applied["max_calls"] = len(lite_call_roles[effective_mode])
            budget_applied["max_tokens"] = sum(
                LITE_ROLE_MAX_TOKENS.get(role, 0) for role in lite_call_roles[effective_mode]
            )
        else:
            budget_applied["max_calls"] = MODE_MIN_ROLES[effective_mode]
        return effective_mode, requested_mode, route_reason, effective_rounds, budget_applied, downgrade_reason

    def _resolve_lite_model(
        self,
        role: str,
        models: list[str],
        role_models: dict[str, str],
    ) -> str:
        explicit = (role_models.get(role) or "").strip()
        if explicit:
            return explicit
        if len(models) > 1 and role == "solver_ambitious":
            return models[1]
        if models:
            return models[0]
        return str(getattr(self.client, "model", ""))

    def _resolve_lite_client(
        self,
        role: str,
        role_providers: dict[str, str],
    ) -> tuple[str, "LLMClient"]:
        provider_name = (role_providers.get(role) or "default").strip().lower()
        adapter = self.provider_adapters.get(provider_name)
        if adapter is None:
            raise InvalidProviderSelectionError(
                f"角色 '{role}' 指定了未配置的 provider '{provider_name}'"
            )
        return provider_name, adapter.client

    def _call_lite(
        self,
        client: "LLMClient",
        prompt: str,
        role: str,
        model_override: str,
        deadline: float,
        transcript: TranscriptWriter | None,
        logical_call: str,
    ) -> tuple[_APLiteResult, int, dict[str, int] | None]:
        max_tokens = LITE_ROLE_MAX_TOKENS[role]
        last_detail = ""
        raw_text = ""
        started_at = time.monotonic()
        for _attempt in range(1):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise RequestBudgetExceededError("Parliament Lite 请求预算已耗尽，请稍后重试。")
            messages = [
                ChatMessage(role="system", content="你是稳定的 JSON 输出引擎。"),
                ChatMessage(role="user", content=prompt),
            ]
            timeout_override = min(_AP_LLM_TIMEOUT_CAP_SECONDS, client.timeout_seconds, remaining)
            if timeout_override <= 0:
                raise RequestBudgetExceededError("Parliament Lite 请求预算已耗尽，请稍后重试。")
            kwargs: dict[str, Any] = {
                "model_override": model_override or None,
                "timeout_override": timeout_override,
                "max_tokens": max_tokens,
                "response_format": {"type": "json_object"},
            }
            attempt_context = {"logical_call": logical_call, "role": role, "model": model_override or client.model}
            try:
                if hasattr(client, "begin_benchmark_attempt"):
                    client.begin_benchmark_attempt(attempt_context)
                completion = client.complete_text(messages, **kwargs)
            except TypeError as exc:
                # Keep lightweight test doubles and older provider adapters compatible.
                if "response_format" not in str(exc):
                    raise
                kwargs.pop("response_format", None)
                if hasattr(client, "begin_benchmark_attempt"):
                    client.begin_benchmark_attempt(attempt_context)
                completion = client.complete_text(messages, **kwargs)
            raw_text = str(completion.content or "")
            candidate = extract_json_candidate(raw_text).strip()
            try:
                if not (candidate.startswith("{") and candidate.endswith("}")):
                    raise ValueError("未找到完整 JSON 对象")
                payload = json.loads(candidate)
                result = _APLiteResult.model_validate(payload)
            except (json.JSONDecodeError, TypeError, ValueError, ValidationError) as exc:
                if isinstance(exc, ValidationError):
                    detail = "; ".join(
                        f"{'.'.join(str(part) for part in item.get('loc', ())) or '<root>'}: {item.get('msg', '校验失败')}"
                        for item in exc.errors()[:3]
                    )
                else:
                    detail = str(exc)
                last_detail = detail
                if transcript is not None:
                    transcript.append(
                        round_number=transcript_round(logical_call),
                        role=role,
                        model=model_override or client.model,
                        prompt=messages[-1].content,
                        usage=completion.usage,
                        latency_ms=int((time.monotonic() - started_at) * 1000),
                        status="error",
                        error=f"json_validation: {detail}",
                        logical_call=logical_call,
                    )
                if hasattr(client, "finalize_benchmark_attempt"):
                    client.finalize_benchmark_attempt(completion, success=False, failure_stage="json_parse")
                raise LiteStructuredOutputError(
                    f"{role} JSON 校验失败：{last_detail}", raw_text=raw_text
                ) from exc
            if hasattr(client, "finalize_benchmark_attempt"):
                client.finalize_benchmark_attempt(completion, success=True, failure_stage=None)
            if transcript is not None:
                transcript.append(
                    round_number=transcript_round(logical_call),
                    role=role,
                    model=model_override or client.model,
                    prompt=messages[-1].content,
                    usage=completion.usage,
                    latency_ms=int((time.monotonic() - started_at) * 1000),
                    status="ok",
                    logical_call=logical_call,
                )
            return result, int((time.monotonic() - started_at) * 1000), completion.usage
        raise LiteStructuredOutputError(
            f"{role} JSON 校验失败：{last_detail}", raw_text=raw_text
        )

    def _run_lite(
        self,
        input_kind: str,
        input_text: str,
        contextual_memory: str,
        models: list[str],
        effective_mode: str,
        role_models: dict[str, str],
        role_providers: dict[str, str],
        evidence_pack: str,
        deadline: float | None = None,
        transcript: TranscriptWriter | None = None,
    ) -> dict[str, Any]:
        from .routing_config import LITE_REQUEST_BUDGET_SECONDS

        request_deadline = time.monotonic() + LITE_REQUEST_BUDGET_SECONDS[effective_mode]
        if deadline is not None:
            request_deadline = min(request_deadline, deadline)
        resolved_role_models: dict[str, str] = {}
        resolved_role_providers: dict[str, str] = {}
        per_role_latency: dict[str, int] = {}
        per_role_usage: dict[str, dict[str, int]] = {}
        failures: list[str] = []
        failure_details: list[dict[str, str]] = []
        raw_outputs: dict[str, str] = {}
        roles_used: list[str] = []

        def _fallback_client() -> tuple[str, "LLMClient", str]:
            return "default", self.client, self._resolve_lite_model("judge", models, {})

        def _call_role(
            role: str,
            prompt: str,
            logical_call: str,
            *,
            allow_judge_fallback: bool = False,
        ) -> _APLiteResult | None:
            if role not in roles_used:
                roles_used.append(role)
            try:
                provider_name, client = self._resolve_lite_client(role, role_providers)
            except InvalidProviderSelectionError:
                if not allow_judge_fallback:
                    raise
                provider_name, client, fallback_model = _fallback_client()
                model_name = fallback_model
            else:
                model_name = self._resolve_lite_model(role, models, role_models)
            resolved_role_models[role] = model_name or str(getattr(client, "model", ""))
            resolved_role_providers[role] = provider_name
            try:
                result, latency, usage = self._call_lite(
                    client,
                    prompt,
                    role,
                    model_name,
                    request_deadline,
                    transcript,
                    logical_call,
                )
            except (LiteStructuredOutputError, RequestBudgetExceededError) as exc:
                raw_outputs[role] = getattr(exc, "raw_text", "")
                stage = (
                    "verifier_budget_exhausted"
                    if role == "verifier" and isinstance(exc, RequestBudgetExceededError)
                    else "budget_exhausted"
                    if isinstance(exc, RequestBudgetExceededError)
                    else "verifier_json_parse"
                    if role == "verifier"
                    else "json_parse"
                )
                failures.append(f"{role}: {stage}: {exc}")
                failure_details.append({"role": role, "failure_stage": stage, "message": str(exc)})
                return None
            except LLMUpstreamError as exc:
                if allow_judge_fallback and (
                    provider_name != "default"
                    or model_name != self._resolve_lite_model("judge", models, {})
                ):
                    fallback_provider, fallback_client, fallback_model = _fallback_client()
                    try:
                        result, latency, usage = self._call_lite(
                            fallback_client,
                            prompt,
                            role,
                            fallback_model,
                            request_deadline,
                            transcript,
                            f"{logical_call}_fallback",
                        )
                        resolved_role_models[role] = fallback_model
                        resolved_role_providers[role] = fallback_provider
                    except Exception as fallback_exc:
                        failures.append(f"{role}: {exc}; fallback: {fallback_exc}")
                        failure_details.append({"role": role, "failure_stage": "fallback_failed", "message": str(fallback_exc)})
                        return None
                else:
                    stage = "verifier_timeout" if role == "verifier" and isinstance(exc, LLMUpstreamTimeoutError) else "role_timeout" if isinstance(exc, LLMUpstreamTimeoutError) else "upstream_error"
                    failures.append(f"{role}: {stage}: {exc}")
                    failure_details.append({"role": role, "failure_stage": stage, "message": str(exc)})
                    return None
            per_role_latency[role] = latency
            per_role_usage[role] = usage or {}
            return result

        if effective_mode == "fast":
            planner = _APLiteResult(summary=input_text[:400])
        else:
            planner = _call_role(
                "planner",
                build_ap_lite_prompt("planner", input_kind, input_text, contextual_memory, evidence_pack),
                "planner",
            )
            if planner is None:
                planner = _APLiteResult(
                    summary=input_text[:400],
                    recommendation="基于原始输入继续评估，但 Planner 没有返回结构化结果。",
                )

        conservative: _APLiteResult | None = None
        ambitious: _APLiteResult | None = None
        if effective_mode in {"standard", "risk"}:
            solver_prompts = {
                "solver_conservative": build_ap_lite_prompt(
                    "solver_conservative", input_kind, input_text, contextual_memory, evidence_pack,
                    planner=planner.model_dump(),
                ),
                "solver_ambitious": build_ap_lite_prompt(
                    "solver_ambitious", input_kind, input_text, contextual_memory, evidence_pack,
                    planner=planner.model_dump(),
                ),
            }
            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = {
                    role: executor.submit(_call_role, role, prompt, f"{role}_r1")
                    for role, prompt in solver_prompts.items()
                }
                conservative = futures["solver_conservative"].result()
                ambitious = futures["solver_ambitious"].result()
        if conservative is None:
            conservative = _APLiteResult(recommendation="保守方案未能完成结构化输出。")
        if ambitious is None:
            ambitious = _APLiteResult(recommendation="进取方案未能完成结构化输出。")

        judge_prompt = build_ap_lite_prompt(
            "judge",
            input_kind,
            input_text,
            contextual_memory,
            evidence_pack,
            planner=planner.model_dump(),
            conservative=conservative.model_dump(),
            ambitious=ambitious.model_dump(),
        )
        judge = _call_role("judge", judge_prompt, "judge", allow_judge_fallback=True)
        if judge is None:
            source = conservative if conservative.recommendation else ambitious
            raw_judge = raw_outputs.get("judge", "").strip()
            judge = _APLiteResult(
                final_answer=raw_judge[:1200] or source.recommendation or source.summary or input_text[:1200],
                recommendation=source.recommendation or source.summary,
                risks=source.risks,
                next_steps=source.next_steps,
                evidence=source.evidence,
            )

        verifier = _APLiteResult(passed=True)
        if effective_mode == "risk":
            verifier_prompt = build_ap_lite_prompt(
                "verifier", input_kind, input_text, contextual_memory, evidence_pack,
                planner=planner.model_dump(), judge=judge.model_dump(),
            )
            verifier_result = _call_role("verifier", verifier_prompt, "verifier_r1")
            verifier = verifier_result or _APLiteResult(passed=False, issues=["verifier 未能返回结构化结果"])

        status = "ok"
        if failures or (effective_mode == "risk" and not verifier.passed):
            status = "needs_review"
        if not judge.final_answer:
            judge.final_answer = judge.recommendation or conservative.recommendation or input_text[:1200]
        verification_issues = list(verifier.issues)
        verification_issues.extend(failures)
        return {
            "planner": planner,
            "conservative": conservative,
            "ambitious": ambitious,
            "judge": judge,
            "verifier": verifier,
            "status": status,
            "failures": failures,
            "raw_outputs": raw_outputs,
            "verification_issues": verification_issues,
            "failure_details": failure_details,
            "roles_used": roles_used,
            "resolved_role_models": resolved_role_models,
            "resolved_role_providers": resolved_role_providers,
            "per_role_latency": per_role_latency,
            "role_max_tokens": dict(LITE_ROLE_MAX_TOKENS),
            "per_role_usage": per_role_usage,
            "transcript_path": transcript.path_string if transcript is not None else "",
            "repair_attempted": any("repair" in role for role in roles_used),
        }

    def _run_roles(
        self,
        input_kind: str,
        input_text: str,
        contextual_memory: str,
        models: list[str],
        effective_mode: str,
        effective_rounds: int,
        role_models: dict[str, str],
        role_providers: dict[str, str],
        evidence_pack: str,
        deadline: float | None = None,
        transcript: TranscriptWriter | None = None,
    ) -> dict[str, Any]:
        """依次调用 planner/solver/critic/judge/verifier，返回角色调用结果与耗时/模型/provider 追踪信息。"""
        gen = self._run_roles_stream(
            input_kind, input_text, contextual_memory, models,
            effective_mode, effective_rounds, role_models, role_providers, evidence_pack,
            deadline=deadline,
            transcript=transcript,
        )
        try:
            while True:
                next(gen)
        except StopIteration as exc:
            return exc.value

    def _run_roles_stream(
        self,
        input_kind: str,
        input_text: str,
        contextual_memory: str,
        models: list[str],
        effective_mode: str,
        effective_rounds: int,
        role_models: dict[str, str],
        role_providers: dict[str, str],
        evidence_pack: str,
        deadline: float | None = None,
        transcript: TranscriptWriter | None = None,
    ) -> Iterator[tuple[str, dict[str, Any]]]:
        """与 _run_roles 相同的角色调用顺序/分支逻辑，但在每个角色调用完成后 yield (event_type, payload)。
        生成器耗尽后通过 return 带出与 _run_roles 完全一致的结果字典（StopIteration.value）。
        """

        def _model(role: str) -> str | None:
            return self._resolve_model(models, role, role_models)

        resolved_role_models: dict[str, str] = {}
        resolved_role_providers: dict[str, str] = {}
        per_role_latency: dict[str, int] = {}
        per_role_usage: dict[str, dict[str, int]] = {}
        role_max_tokens: dict[str, int] = {}
        repair_attempted = False
        critic_failures: list[str] = []
        state_machine = DebateStateMachine()
        round_traces: list[APRoundTrace] = []
        actual_rounds = 1
        convergence_reason = "non_parliament_single_round: simple / compare 模式不启用 critic 驱动的动态收敛，仅执行单轮。"
        stage_sequence = 0

        def _stage(name: str, round_number: int = 1) -> tuple[str, dict[str, Any]]:
            nonlocal stage_sequence
            stage_sequence += 1
            return (
                "stage",
                {
                    "name": name,
                    "label": _AP_STAGE_LABELS[name],
                    "status": "started",
                    "sequence": stage_sequence,
                    "round_number": round_number,
                },
            )

        def _enter_role(role: str) -> None:
            if state_machine.state != role:
                state_machine.transition(role)

        def _client(role: str) -> "LLMClient":
            provider_name, client = self._resolve_client(role, role_providers, role_models)
            resolved_role_providers[role] = provider_name
            return client

        def _c(
            role: str,
            prompt: str,
            model: type[T],
            logical_call: str | None = None,
            judge_constraints: list[str] | None = None,
        ) -> tuple[T, int, dict[str, int] | None]:
            client = _client(role)
            model_override = _model(role)
            max_tokens = (
                role_preset_limits().get(role)
                if self.role_preset == DEFAULT_ROLE_PRESET_NAME
                else _AP_ROLE_MAX_TOKENS.get(role)
            )
            if max_tokens is not None:
                role_max_tokens[role] = max_tokens
            return self._call(
                client,
                prompt,
                model,
                model_override,
                deadline,
                attempt_context={
                    "logical_call": logical_call or role,
                    "role": role,
                    "model": model_override or client.model,
                },
                max_tokens=max_tokens,
                judge_constraints=judge_constraints,
                transcript=transcript,
            )

        def _run_solver_pair(
            conservative_prompt: str,
            ambitious_prompt: str,
            conservative_logical_call: str,
            ambitious_logical_call: str,
        ) -> tuple[
            tuple[_APSolverResult, int, dict[str, int] | None],
            tuple[_APSolverResult, int, dict[str, int] | None],
            dict[str, Any],
            dict[str, Any],
        ]:
            def _prepare(role: str, prompt: str, logical_call: str) -> dict[str, Any]:
                provider_name, client = self._resolve_client(role, role_providers, role_models)
                model_override = _model(role)
                max_tokens = (
                    role_preset_limits().get(role)
                    if self.role_preset == DEFAULT_ROLE_PRESET_NAME
                    else None
                )
                if max_tokens is not None:
                    role_max_tokens[role] = max_tokens
                return {
                    "client": client,
                    "prompt": prompt,
                    "model_override": model_override,
                    "provider_name": provider_name,
                    "model_name": model_override or client.model,
                    "max_tokens": max_tokens,
                    "attempt_context": {
                        "logical_call": logical_call,
                        "role": role,
                        "model": model_override or client.model,
                    },
                }

            conservative_call = _prepare("solver_conservative", conservative_prompt, conservative_logical_call)
            ambitious_call = _prepare("solver_ambitious", ambitious_prompt, ambitious_logical_call)

            def _worker(prepared: dict[str, Any]) -> tuple[_APSolverResult, int, dict[str, int] | None]:
                return self._call(
                    prepared["client"],
                    prepared["prompt"],
                    _APSolverResult,
                    prepared["model_override"],
                    deadline,
                    attempt_context=prepared["attempt_context"],
                    max_tokens=prepared["max_tokens"],
                    transcript=transcript,
                )

            with ThreadPoolExecutor(max_workers=2) as executor:
                futures = {
                    "solver_conservative": executor.submit(_worker, conservative_call),
                    "solver_ambitious": executor.submit(_worker, ambitious_call),
                }
                done, _ = wait(futures.values(), return_when=FIRST_EXCEPTION)
                if any(future.exception() is not None for future in done):
                    for future in futures.values():
                        future.cancel()

            exceptions = {}
            for role, future in futures.items():
                if future.cancelled():
                    continue
                exception = future.exception()
                if exception is not None and not isinstance(exception, CancelledError):
                    exceptions[role] = exception
            if exceptions:
                for role in ("solver_conservative", "solver_ambitious"):
                    if role in exceptions:
                        raise exceptions[role]
            return (
                futures["solver_conservative"].result(),
                futures["solver_ambitious"].result(),
                conservative_call,
                ambitious_call,
            )

        # --- planner (all modes) ---
        yield _stage("problem_framing")
        _enter_role("planner")
        planner, lat, usage = _c(
            "planner",
            build_ap_planner_prompt(input_kind, input_text, contextual_memory, evidence_pack),
            _APPlannerResult,
        )
        planner.constraint_items = _assign_planner_constraint_ids(planner.constraints)
        per_role_latency["planner"] = lat
        per_role_usage["planner"] = usage or {}
        resolved_role_models["planner"] = _model("planner") or self.client.model
        yield ("planner_done", {"role": "planner", "round_number": 1, **planner.model_dump()})

        # --- conservative solver (all modes), paired with ambitious where required ---
        yield _stage("independent_analysis")
        if effective_mode in ("compare", "parliament"):
            _enter_role("solver_conservative")
            conservative, ambitious, conservative_call, ambitious_call = _run_solver_pair(
                build_ap_solver_conservative_prompt(input_kind, input_text, contextual_memory, planner.model_dump(), evidence_pack),
                build_ap_solver_ambitious_prompt(input_kind, input_text, contextual_memory, planner.model_dump(), evidence_pack),
                "solver_conservative_r1",
                "solver_ambitious_r1",
            )
            for role, result, prepared in (
                ("solver_conservative", conservative, conservative_call),
                ("solver_ambitious", ambitious, ambitious_call),
            ):
                _, latency, usage = result
                per_role_latency[f"{role}_r1"] = latency
                per_role_usage[f"{role}_r1"] = usage or {}
                resolved_role_models[role] = prepared["model_name"]
                resolved_role_providers[role] = prepared["provider_name"]
            conservative = conservative[0]
            ambitious = ambitious[0]
            _enter_role("solver_ambitious")
            _valid_ids = {item.id for item in planner.constraint_items}
            _filter_solver_constraint_ids(conservative, _valid_ids)
            _filter_solver_constraint_ids(ambitious, _valid_ids)
            _assign_solver_claim_ids(conservative, "solver_conservative", 1, _valid_ids)
            _assign_solver_claim_ids(ambitious, "solver_ambitious", 1, _valid_ids)
            yield ("solver_conservative_done", {"role": "solver_conservative", "round_number": 1, **conservative.model_dump()})
            yield ("solver_ambitious_done", {"role": "solver_ambitious", "round_number": 1, **ambitious.model_dump()})
        else:
            _enter_role("solver_conservative")
            conservative, lat, usage = _c(
                "solver_conservative",
                build_ap_solver_conservative_prompt(input_kind, input_text, contextual_memory, planner.model_dump(), evidence_pack),
                _APSolverResult,
            )
            _filter_solver_constraint_ids(conservative, {item.id for item in planner.constraint_items})
            _assign_solver_claim_ids(conservative, "solver_conservative", 1, {item.id for item in planner.constraint_items})
            per_role_latency["solver_conservative_r1"] = lat
            per_role_usage["solver_conservative_r1"] = usage or {}
            resolved_role_models["solver_conservative"] = _model("solver_conservative") or self.client.model
            yield ("solver_conservative_done", {"role": "solver_conservative", "round_number": 1, **conservative.model_dump()})
            # simple: reuse conservative result, no second solver call — no usage entry either
            ambitious = conservative
            resolved_role_models["solver_ambitious"] = resolved_role_models["solver_conservative"]
            resolved_role_providers["solver_ambitious"] = resolved_role_providers.get("solver_conservative", "default")
            _enter_role("judge")

        # --- critic + optional round 2 (parliament only) ---
        if effective_mode == "parliament":
            convergence_reason = (
                "parliament_single_round_budget_limited: 当前请求只允许 1 轮议会，完成首轮 critic 后直接进入 judge。"
            )
            yield _stage("cross_examination")
            _enter_role("critic")
            try:
                critic, lat, usage = _c(
                    "critic",
                    build_ap_critic_prompt(input_kind, input_text, contextual_memory, conservative.model_dump(), ambitious.model_dump(), evidence_pack, planner.model_dump()),
                    _APCriticResult,
                )
            except ParliamentServiceError as exc:
                critic = _APCriticResult()
                lat, usage = 0, None
                critic_failures.append(f"critic_r1: {exc}")
            per_role_latency["critic_r1"] = lat
            per_role_usage["critic_r1"] = usage or {}
            resolved_role_models["critic"] = _model("critic") or self.client.model
            _assign_critic_finding_ids(critic, 1, _valid_ids, {c.id for c in conservative.claims} | {c.id for c in ambitious.claims})
            yield ("critic_done", {"role": "critic", "round_number": 1, **critic.model_dump()})
            round_traces.append(APRoundTrace(
                round_number=1,
                solver_conservative=APDebateSolver(**conservative.model_dump()),
                solver_ambitious=APDebateSolver(**ambitious.model_dump()),
                critic=APDebateCritic(**critic.model_dump()),
            ))

            if effective_rounds >= 2 and critic.substantive_disagreement:
                actual_rounds = 2
                convergence_reason = (
                    "parliament_continue_round2_due_to_substantive_disagreement: "
                    "critic 判断 conservative 与 ambitious 在关键取舍上仍有实质分歧，预算允许，继续第二轮 refinement。"
                )
                r1_conservative = APDebateSolver(**conservative.model_dump())
                r1_ambitious = APDebateSolver(**ambitious.model_dump())

                yield _stage("cross_examination", round_number=2)
                _enter_role("solver_conservative")
                conservative, ambitious, conservative_call, ambitious_call = _run_solver_pair(
                    build_ap_solver_refine_prompt(input_kind, input_text, contextual_memory, planner.model_dump(), conservative.model_dump(), critic.model_dump(), "conservative", evidence_pack),
                    build_ap_solver_refine_prompt(input_kind, input_text, contextual_memory, planner.model_dump(), ambitious.model_dump(), critic.model_dump(), "ambitious", evidence_pack),
                    "solver_conservative_r2",
                    "solver_ambitious_r2",
                )
                for role, result, prepared in (
                    ("solver_conservative", conservative, conservative_call),
                    ("solver_ambitious", ambitious, ambitious_call),
                ):
                    _, latency, usage = result
                    per_role_latency[f"{role}_r2"] = latency
                    per_role_usage[f"{role}_r2"] = usage or {}
                    resolved_role_models[role] = prepared["model_name"]
                    resolved_role_providers[role] = prepared["provider_name"]
                conservative = conservative[0]
                ambitious = ambitious[0]
                _enter_role("solver_ambitious")
                _valid_ids = {item.id for item in planner.constraint_items}
                _filter_solver_constraint_ids(conservative, _valid_ids)
                _filter_solver_constraint_ids(ambitious, _valid_ids)
                _assign_solver_claim_ids(conservative, "solver_conservative", 2, _valid_ids)
                _assign_solver_claim_ids(ambitious, "solver_ambitious", 2, _valid_ids)
                yield ("solver_conservative_done", {"role": "solver_conservative", "round_number": 2, **conservative.model_dump()})
                yield ("solver_ambitious_done", {"role": "solver_ambitious", "round_number": 2, **ambitious.model_dump()})

                _enter_role("critic")
                try:
                    critic, lat, usage = _c(
                        "critic",
                        build_ap_critic_prompt(input_kind, input_text, contextual_memory, conservative.model_dump(), ambitious.model_dump(), evidence_pack, planner.model_dump()),
                        _APCriticResult,
                        logical_call="critic_r2",
                    )
                except ParliamentServiceError as exc:
                    critic = _APCriticResult()
                    lat, usage = 0, None
                    critic_failures.append(f"critic_r2: {exc}")
                per_role_latency["critic_r2"] = lat
                per_role_usage["critic_r2"] = usage or {}
                _assign_critic_finding_ids(critic, 2, _valid_ids, {c.id for c in conservative.claims} | {c.id for c in ambitious.claims})
                yield ("critic_done", {"role": "critic", "round_number": 2, **critic.model_dump()})
                stance_shift_conservative = self._diff_solver_stance(r1_conservative, APDebateSolver(**conservative.model_dump()))
                stance_shift_ambitious = self._diff_solver_stance(r1_ambitious, APDebateSolver(**ambitious.model_dump()))
                round_traces.append(APRoundTrace(
                    round_number=2,
                    solver_conservative=APDebateSolver(**conservative.model_dump()),
                    solver_ambitious=APDebateSolver(**ambitious.model_dump()),
                    critic=APDebateCritic(**critic.model_dump()),
                    stance_shift_conservative=stance_shift_conservative,
                    stance_shift_ambitious=stance_shift_ambitious,
                ))
                convergence_reason = (
                    f"{convergence_reason} "
                    f"{self._describe_refinement_effect(stance_shift_conservative, stance_shift_ambitious)}"
                )
            elif effective_rounds >= 2:
                sycophancy_suffix = ""
                if critic.sycophancy_flag != "none":
                    sycophancy_suffix = f"；critic 同时标记为 {critic.sycophancy_flag} sycophancy"
                convergence_reason = (
                    "parliament_skip_round2_no_substantive_disagreement: "
                    "critic 判断 conservative 与 ambitious 没有实质分歧，提前收敛并跳过第二轮。"
                    f"{sycophancy_suffix}"
                )
        else:
            critic = _APCriticResult()  # empty for simple/compare

        # --- judge (all modes) ---
        yield _stage("decision")
        _enter_role("judge")
        judge, lat, usage = _c(
            "judge",
            build_ap_judge_prompt(
                input_kind,
                input_text,
                contextual_memory,
                conservative.model_dump(),
                ambitious.model_dump(),
                critic.model_dump(),
                evidence_pack,
                planner_output=planner.model_dump(),
            ),
            _APJudgeResult,
            logical_call=f"judge_r{actual_rounds}",
            judge_constraints=planner.constraints,
        )
        judge.next_steps = _merge_adopted_constraint_actions(judge.next_steps, judge)
        _assign_judge_decision_ids(
            judge, 1,
            {item.id for item in planner.constraint_items},
            {c.id for c in conservative.claims} | {c.id for c in ambitious.claims},
            {f.id for f in critic.findings},
        )
        if judge.decisions:
            judge.next_steps = _derive_next_steps_from_decisions(judge)
        per_role_latency["judge"] = lat
        per_role_usage["judge"] = usage or {}
        resolved_role_models["judge"] = _model("judge") or self.client.model
        yield ("judge_done", {"role": "judge", "round_number": 1, **judge.model_dump()})

        # --- verifier (parliament only) ---
        if effective_mode == "parliament":
            yield _stage("verification")
            _enter_role("verifier")
            try:
                verifier, lat, usage = _c(
                    "verifier",
                    build_ap_verifier_prompt(
                        input_kind,
                        input_text,
                        contextual_memory,
                        judge.final_answer,
                        evidence_pack,
                        planner_output=planner.model_dump(),
                        next_steps=judge.next_steps,
                        rejected_alternatives=judge.rejected_alternatives,
                        constraint_dispositions=[item.model_dump() for item in judge.constraint_dispositions],
                    ),
                    _APVerifierResult,
                    logical_call=f"verifier_r{actual_rounds}",
                )
            except LLMUpstreamTimeoutError as exc:
                verifier = _APVerifierResult(
                    passed=False,
                    issues=[f"验证超时：{exc}"],
                    verification_status="verifier_timeout",
                )
                per_role_latency["verifier"] = 0
                per_role_usage["verifier"] = {}
                resolved_role_models["verifier"] = _model("verifier") or self.client.model
                yield ("verifier_done", {"role": "verifier", "round_number": 1, **verifier.model_dump()})
            except (RequestBudgetExceededError, VerifierBudgetUnavailableError):
                verifier = _APVerifierResult(
                    passed=False,
                    issues=["request_budget_exhausted"],
                    verification_status="budget_exhausted",
                )
                per_role_latency["verifier"] = 0
                per_role_usage["verifier"] = {}
                resolved_role_models["verifier"] = _model("verifier") or self.client.model
                yield ("verifier_done", {"role": "verifier", "round_number": 1, **verifier.model_dump()})
            else:
                per_role_latency["verifier"] = lat
                per_role_usage["verifier"] = usage or {}
                resolved_role_models["verifier"] = _model("verifier") or self.client.model
                if critic_failures:
                    verifier.passed = False
                    verifier.verification_status = "critic_needs_review"
                    verifier.issues.extend(critic_failures)
                try:
                    structural_errors = (
                        _check_id_integrity(planner, conservative, ambitious, critic, judge)
                        + _check_constraint_coverage(planner, judge)
                        + _check_decision_fields(judge)
                        + _check_decision_bundling(judge)
                    )
                except Exception:
                    structural_errors = []
                if self.role_preset == DEFAULT_ROLE_PRESET_NAME and judge.decisions:
                    structural_errors.extend(
                        quality_gate_errors(
                            constraint_ids=[item.id for item in planner.constraint_items],
                            decisions=[item.model_dump() for item in judge.decisions],
                        )
                    )
                if structural_errors:
                    verifier.structural_errors = structural_errors
                    verifier.passed = False
                if (
                    self.role_preset == DEFAULT_ROLE_PRESET_NAME
                    and not verifier.passed
                    and verifier.verification_status not in {"verifier_timeout", "budget_exhausted"}
                ):
                    repair_attempted = True
                    repair_prompt = build_ap_judge_prompt(
                        input_kind,
                        input_text,
                        contextual_memory,
                        conservative.model_dump(),
                        ambitious.model_dump(),
                        critic.model_dump(),
                        evidence_pack,
                        planner_output=planner.model_dump(),
                    )
                    try:
                        repaired_judge, repair_latency, repair_usage = _c(
                            "judge",
                            build_ap_judge_verifier_repair_prompt(
                                repair_prompt,
                                verifier.issues,
                                verifier.missing_constraints,
                                verifier.format_warnings,
                                verifier.citation_gaps,
                            ),
                            _APJudgeResult,
                            logical_call=f"judge_repair_r{actual_rounds}",
                            judge_constraints=planner.constraints,
                        )
                        repaired_judge.next_steps = _merge_adopted_constraint_actions(
                            repaired_judge.next_steps, repaired_judge
                        )
                        _assign_judge_decision_ids(
                            repaired_judge,
                            actual_rounds,
                            {item.id for item in planner.constraint_items},
                            {c.id for c in conservative.claims} | {c.id for c in ambitious.claims},
                            {f.id for f in critic.findings},
                        )
                        if repaired_judge.decisions:
                            repaired_judge.next_steps = _derive_next_steps_from_decisions(repaired_judge)
                        judge = repaired_judge
                        per_role_latency["judge_repair"] = repair_latency
                        per_role_usage["judge_repair"] = repair_usage or {}
                        verifier.issues.append("judge_repair_completed; verifier rerun required")
                    except Exception as exc:
                        verifier.issues.append(f"judge_repair_failed: {exc}")
                    verifier.verification_status = "needs_review"
                    yield ("judge_repair_done", {"role": "judge", "round_number": actual_rounds, **judge.model_dump()})
                yield ("verifier_done", {"role": "verifier", "round_number": 1, **verifier.model_dump()})
            _enter_role("done")
        else:
            verifier = _APVerifierResult(passed=True)
            try:
                structural_errors = (
                    _check_id_integrity(planner, conservative, ambitious, critic, judge)
                    + _check_constraint_coverage(planner, judge)
                    + _check_decision_fields(judge)
                    + _check_decision_bundling(judge)
                )
            except Exception:
                structural_errors = []
            if structural_errors:
                verifier.structural_errors = structural_errors
                verifier.passed = False
            _enter_role("done")

        return {
            "planner": planner,
            "conservative": conservative,
            "ambitious": ambitious,
            "critic": critic,
            "judge": judge,
            "verifier": verifier,
            "resolved_role_models": resolved_role_models,
            "resolved_role_providers": resolved_role_providers,
            "per_role_latency": per_role_latency,
            "per_role_usage": per_role_usage,
            "role_max_tokens": role_max_tokens,
            "round_traces": round_traces,
            "actual_rounds": actual_rounds,
            "convergence_reason": convergence_reason,
            "transcript_path": transcript.path_string if transcript is not None else "",
            "repair_attempted": repair_attempted,
        }
