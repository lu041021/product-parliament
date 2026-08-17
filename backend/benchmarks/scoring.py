from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from copy import deepcopy
from typing import Any


@dataclass
class CaseScore:
    case_id: str
    mode: str
    required_total: int = 0
    required_hit: int = 0
    required_miss: int = 0
    required_miss_count: int = 0
    forbidden_hit: int = 0
    forbidden_hit_count: int = 0
    follow_up_count: int = 0
    follow_up_missing: bool = False
    actionable_next_steps_present: bool = False
    actionable_next_steps_missing: bool = False
    critical_required_total: int | None = None
    critical_required_hit: int | None = None
    critical_miss_count: int | None = None
    critical_miss_rate: float | None = None
    verifier_issue_count: int = 0
    verifier_missing_constraints_count: int = 0
    verifier_format_warning_count: int = 0
    latency_ms: int = 0
    success: bool = False
    coverage_rate: float = 0.0
    must_fix_count: int = 0
    execution_error: bool = False
    error: str = ""
    score_version: str = "v2.2"
    matched_evidence: list[dict[str, Any]] = field(default_factory=list)
    scoring_diagnostics: list[dict[str, Any]] = field(default_factory=list)


_SCORE_INPUT_FIELDS = (
    "final_answer",
    "judge_reasoning",
    "parliament_markdown",
    "evidence_summary",
    "next_steps",
    "needs_more_information",
    "rejected_alternatives",
    "debate_trace",
    "verification",
)

_CREDENTIAL_REVOCATION = "credential_revocation"
_HISTORY_REWRITE = "history_rewrite"
_STAGED_ROLLOUT = "staged_rollout"
_MULTI_TENANT = "multi_tenant"
_DUAL_VERSION = "dual_version"
_SUNSET_DEPRECATION = "sunset_deprecation"

_CANONICAL_SYNONYMS: dict[str, frozenset[str]] = {
    _CREDENTIAL_REVOCATION: frozenset({
        "revoke", "disable", "invalidate", "delete", "撤销", "吊销", "禁用", "作废", "删除",
    }),
    _HISTORY_REWRITE: frozenset({
        "rewrite history", "git history rewrite", "rewrite git history", "git filter repo",
        "git filter branch", "bfg", "bfg repo cleaner", "重写提交历史", "重写 git 历史", "清理提交历史",
        "清理 git 历史",
    }),
    _STAGED_ROLLOUT: frozenset({
        "灰度", "分批", "切流", "canary", "rollout", "staged rollout",
    }),
    _MULTI_TENANT: frozenset({
        "tenant", "tenancy", "multi-tenant", "multi tenant", "multitenant",
        "租户", "多租户", "租户隔离",
    }),
    _DUAL_VERSION: frozenset({
        "dual version", "双版本", "backward compat", "backward compatibility",
        "向后兼容", "v1 v2", "兼容迁移", "migration tool", "迁移工具",
    }),
    _SUNSET_DEPRECATION: frozenset({
        "sunset", "deprecat", "下线", "停用", "废弃", "日落", "到期",
        "deprecation timeline", "下线时间表", "兼容期结束", "sunset 时间",
        "兼容期", "迁移窗口",
    }),
}

# 需要同句上下文才能命中的词 -> 必须在同一 clause 内同时出现的上下文词集
_CONTEXT_REQUIRED: dict[str, frozenset[str]] = {
    # "到期" 单独出现不命中，需同句含废弃/迁移/版本/sunset 语义
    "到期": frozenset({
        "迁移", "废弃", "下线", "停用", "兼容", "版本", "v1", "v2", "sunset", "deprecat",
        "升级", "切换", "api", "接口",
    }),
}

_GROUP_ANCHORS: dict[str, frozenset[str]] = {
    _CREDENTIAL_REVOCATION: _CANONICAL_SYNONYMS[_CREDENTIAL_REVOCATION],
    _HISTORY_REWRITE: _CANONICAL_SYNONYMS[_HISTORY_REWRITE] | frozenset({"rewrite", "git history", "清理历史"}),
    _STAGED_ROLLOUT: _CANONICAL_SYNONYMS[_STAGED_ROLLOUT],
    _MULTI_TENANT: frozenset({"多租户", "租户隔离", "multi-tenant", "multi tenant", "multitenant"}),
    _DUAL_VERSION: frozenset({"双版本", "向后兼容", "dual version", "backward compat", "v1 维护"}),
    _SUNSET_DEPRECATION: frozenset({"日落", "deprecation", "下线时间表", "sunset", "下线", "停用", "废弃"}),
}

_NEGATION_MARKERS_ZH = ("不要", "无需", "不建议", "不采用", "禁止", "暂不", "避免", "不")
_NEGATION_PATTERN_EN = re.compile(
    r"\b(?:not|never|without|avoid|don[' ]?t|do not|should not|must not)\b",
    re.IGNORECASE,
)
_CLAUSE_SPLIT_PATTERN = re.compile(r"[。！？!?；;，,]+|\b(?:but|however)\b|(?:但是|不过|而是|但)", re.IGNORECASE)
_NORMALIZE_SEPARATORS = re.compile(r"[^\w\u4e00-\u9fff]+", re.UNICODE)


def normalize_score_input(result: dict[str, Any] | None) -> dict[str, Any]:
    """Return the stable, persisted input used by the benchmark scorer."""
    source = result if isinstance(result, dict) else {}
    normalized: dict[str, Any] = {}
    for field in _SCORE_INPUT_FIELDS:
        value = source.get(field)
        if field in {"next_steps", "needs_more_information", "rejected_alternatives"}:
            normalized[field] = deepcopy(value) if isinstance(value, list) else []
        elif field in {"debate_trace", "verification"}:
            normalized[field] = deepcopy(value) if isinstance(value, dict) else {}
        else:
            normalized[field] = value if isinstance(value, str) else ""
    return normalized


def normalize_scoring_evidence(result: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Return the final adopted content that may satisfy coverage groups."""
    source = result if isinstance(result, dict) else {}
    evidence: list[dict[str, Any]] = []
    final_answer = source.get("final_answer")
    if isinstance(final_answer, str) and final_answer.strip():
        evidence.append({"source_field": "final_answer", "source_index": None, "text": final_answer.strip()})
    next_steps = source.get("next_steps")
    if isinstance(next_steps, list):
        for index, step in enumerate(next_steps):
            if isinstance(step, str) and step.strip():
                evidence.append({"source_field": "next_steps", "source_index": index, "text": step.strip()})
    return evidence


def _normalize_match_text(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).lower()
    return " ".join(_NORMALIZE_SEPARATORS.sub(" ", normalized).split())


def _split_clauses(text: str) -> list[str]:
    return [clause.strip() for clause in _CLAUSE_SPLIT_PATTERN.split(text) if clause.strip()]


def _canonical_candidates(group: list[str]) -> list[tuple[str, str]]:
    normalized_group = {_normalize_match_text(keyword) for keyword in group if isinstance(keyword, str) and keyword.strip()}
    candidates: list[tuple[str, str]] = []
    handled_terms: set[str] = set()
    for canonical, synonyms in _CANONICAL_SYNONYMS.items():
        normalized_synonyms = {_normalize_match_text(item) for item in synonyms}
        normalized_anchors = {_normalize_match_text(item) for item in _GROUP_ANCHORS[canonical]}
        if normalized_group & normalized_anchors:
            candidates.extend((canonical, item) for item in sorted(normalized_synonyms, key=len, reverse=True))
            handled_terms.update(normalized_synonyms)
    candidates.extend(
        (keyword, keyword) for keyword in sorted(normalized_group - handled_terms, key=len, reverse=True)
    )
    return candidates


def _is_negated(normalized_clause: str, match_start: int) -> bool:
    prefix = normalized_clause[max(0, match_start - 32):match_start].strip()
    if _NEGATION_PATTERN_EN.search(prefix):
        return True
    return any(marker in prefix for marker in _NEGATION_MARKERS_ZH)


def _find_group_match(
    group: list[str], evidence: list[dict[str, Any]], group_index: int,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    diagnostics: list[dict[str, Any]] = []
    for item in evidence:
        for clause in _split_clauses(item["text"]):
            normalized_clause = _normalize_match_text(clause)
            for canonical, candidate in _canonical_candidates(group):
                start = normalized_clause.find(candidate)
                if start < 0:
                    continue
                diagnostic = {
                    "group_index": group_index,
                    "group": list(group),
                    "normalized_term": canonical,
                    "source_field": item["source_field"],
                    "source_index": item["source_index"],
                    "evidence_snippet": clause,
                }
                if _is_negated(normalized_clause, start):
                    diagnostics.append({**diagnostic, "status": "ignored_negated"})
                    continue
                ctx_required = _CONTEXT_REQUIRED.get(candidate)
                if ctx_required and not any(ctx in normalized_clause for ctx in ctx_required):
                    diagnostics.append({**diagnostic, "status": "ignored_no_context"})
                    continue
                return diagnostic, diagnostics
    return None, diagnostics


def _check_required_groups(
    evidence: list[dict[str, Any]], required_groups: list[list[str]], *, collect_evidence: bool,
) -> tuple[int, int, int, list[dict[str, Any]], list[dict[str, Any]]]:
    matches: list[dict[str, Any]] = []
    diagnostics: list[dict[str, Any]] = []
    for index, group in enumerate(required_groups):
        match, ignored = _find_group_match(group, evidence, index)
        diagnostics.extend(ignored)
        if match is not None:
            matches.append(match)
    total = len(required_groups)
    hit = len(matches)
    return total, hit, total - hit, matches if collect_evidence else [], diagnostics


def _text_blob(result: dict[str, Any]) -> str:
    return " ".join(item["text"] for item in normalize_scoring_evidence(result))


def _check_forbidden(text: str, forbidden_patterns: list[str]) -> int:
    lower = text.lower()
    return sum(1 for p in forbidden_patterns if p.lower() in lower)


def score_case(
    case: dict[str, Any],
    result: dict[str, Any],
    mode: str,
    latency_ms: int = 0,
) -> CaseScore:
    result = normalize_score_input(result)
    sc = CaseScore(case_id=case["id"], mode=mode, latency_ms=latency_ms)
    evidence = normalize_scoring_evidence(result)

    sc.required_total, sc.required_hit, sc.required_miss_count, sc.matched_evidence, sc.scoring_diagnostics = _check_required_groups(
        evidence, case.get("required_groups", []), collect_evidence=True,
    )
    sc.required_miss = sc.required_miss_count
    sc.forbidden_hit_count = _check_forbidden(_text_blob(result), case.get("forbidden_patterns", []))
    sc.forbidden_hit = sc.forbidden_hit_count

    critical_groups = case.get("critical_required_groups")
    if isinstance(critical_groups, list) and critical_groups:
        critical_total, critical_hit, critical_miss, _, critical_diagnostics = _check_required_groups(
            evidence, critical_groups, collect_evidence=False,
        )
        sc.scoring_diagnostics.extend(critical_diagnostics)
        sc.critical_required_total = critical_total
        sc.critical_required_hit = critical_hit
        sc.critical_miss_count = critical_miss
        sc.critical_miss_rate = critical_miss / critical_total if critical_total else None

    needs_more = result.get("needs_more_information") or []
    sc.follow_up_count = len(needs_more) if isinstance(needs_more, list) else 0
    sc.follow_up_missing = bool(case.get("should_ask_for_more_info")) and sc.follow_up_count == 0

    next_steps = result.get("next_steps") or []
    sc.actionable_next_steps_present = bool(next_steps and len(next_steps) > 0)
    sc.actionable_next_steps_missing = bool(case.get("requires_actionable_next_steps")) and not sc.actionable_next_steps_present

    verification = result.get("verification") or {}
    sc.verifier_issue_count = len(verification.get("issues") or [])
    sc.verifier_missing_constraints_count = len(verification.get("missing_constraints") or [])
    sc.verifier_format_warning_count = len(verification.get("format_warnings") or [])

    sc.coverage_rate = sc.required_hit / sc.required_total if sc.required_total > 0 else 0.0

    sc.must_fix_count = (
        sc.required_miss_count
        + sc.forbidden_hit_count
        + int(sc.follow_up_missing)
        + int(sc.actionable_next_steps_missing)
        + int(sc.execution_error)
    )

    all_required_hit = sc.required_miss == 0
    no_forbidden = sc.forbidden_hit == 0
    follow_up_ok = not sc.follow_up_missing
    next_steps_ok = not sc.actionable_next_steps_missing
    sc.success = all_required_hit and no_forbidden and follow_up_ok and next_steps_ok

    return sc


def score_error_case(case: dict[str, Any], mode: str, error: str, latency_ms: int = 0) -> CaseScore:
    sc = CaseScore(case_id=case["id"], mode=mode, latency_ms=latency_ms)
    sc.required_total = len(case.get("required_groups", []))
    sc.required_miss = sc.required_total
    sc.required_miss_count = sc.required_total
    critical_groups = case.get("critical_required_groups")
    if isinstance(critical_groups, list) and critical_groups:
        sc.critical_required_total = len(critical_groups)
        sc.critical_required_hit = 0
        sc.critical_miss_count = sc.critical_required_total
        sc.critical_miss_rate = 1.0
    sc.error = error
    sc.success = False
    sc.execution_error = True
    sc.must_fix_count = 1
    return sc


def aggregate(scores: list[CaseScore]) -> dict[str, Any]:
    if not scores:
        return {}
    total = len(scores)
    success_count = sum(1 for s in scores if s.success)
    return {
        "samples": total,
        "success_rate": round(success_count / total, 3),
        "avg_coverage": round(sum(s.coverage_rate for s in scores) / total, 3),
        "total_must_fix": sum(s.must_fix_count for s in scores),
        "total_critical_miss_count": sum(s.critical_miss_count or 0 for s in scores),
        "avg_follow_up_count": round(sum(s.follow_up_count for s in scores) / total, 2),
        "total_verifier_issues": sum(s.verifier_issue_count for s in scores),
        "avg_latency_ms": round(sum(s.latency_ms for s in scores) / total),
    }
