from __future__ import annotations

import hashlib
import json
import math
import re
import sys
import time
import uuid
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock, local
from typing import Any, Callable
from urllib.parse import urlparse

from dotenv import load_dotenv

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(_PROJECT_ROOT / ".env")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import get_settings
from app.agent_parliament_protocol import (
    DEFAULT_ROLE_PRESET_NAME,
    role_preset_models,
)
from app.llm_client import LLMClient
from app.prompts import get_agent_parliament_prompt_versions
from app.providers import build_provider_clients
from app.service import AgentParliamentService
from benchmarks.direct import DIRECT_PROMPT_VERSION, run_direct
from benchmarks.pricing import PricingConfig, calculate_cost, load_pricing
from benchmarks.scoring import CaseScore, aggregate, normalize_score_input, score_case, score_error_case


_CORPUS_PATH = Path(__file__).with_name("benchmark_corpus_v1.json")
_DEFAULT_MODELS = ["default"]
_LEGACY_MODES = ("direct", "simple", "compare", "parliament", "auto")
_LITE_MODES = ("fast", "standard", "risk")
_SAME_MODEL_MODES = ("direct", "fast", "standard", "risk")
_TARGET_MODES = ("deepseek_single", "gpt_single", "parliament_one_round", "parliament_auto")
_VALID_MODES = _LEGACY_MODES + _LITE_MODES + _TARGET_MODES
_TARGET_MODEL_BY_MODE = {
    "deepseek_single": ("deepseek", "deepseek-v4-flash"),
    "gpt_single": ("openai", "gpt-5.4-mini"),
}
_TARGET_ROLE_PROVIDERS = {
    role: "openai" if model == "gpt-5.4-mini" else "deepseek"
    for role, model in role_preset_models().items()
}
_BENCHMARK_VERSION = "phase0-v1"
_TARGET_BENCHMARK_VERSION = "target-v1"
_BENCHMARK_TEMPERATURE = 0.2
_CHECKPOINT_FORMAT_VERSION = 1
_HARNESS_VERSION = "same-model-harness-v2"
_MAX_CONSECUTIVE_EXTERNAL_FAILURES = 3
_LOCAL_BENCHMARK_HOSTS = {"", "example.com", "example.org", "example.test", "localhost", "127.0.0.1", "::1"}


@dataclass
class AttemptAudit:
    records: list[dict[str, Any]] = field(default_factory=list)
    _attempt_counts: dict[str, int] = field(default_factory=dict)
    on_change: Callable[[list[dict[str, Any]]], None] | None = None
    _lock: Any = field(default_factory=RLock, init=False, repr=False)

    @property
    def actual_attempts(self) -> int:
        with self._lock:
            return len(self.records)

    def _notify_locked(self) -> None:
        if self.on_change is not None:
            self.on_change(deepcopy(self.records))

    def start(self, metadata: dict[str, str], mode: str, case_id: str, model: str) -> str:
        with self._lock:
            logical_call = metadata.get("logical_call", "unknown")
            attempt_index = self._attempt_counts.get(logical_call, 0) + 1
            self._attempt_counts[logical_call] = attempt_index
            attempt_id = f"{logical_call}:{attempt_index}"
            self.records.append({
                "attempt_id": attempt_id,
                "mode": mode,
                "case_id": case_id,
                "logical_call": logical_call,
                "role": metadata.get("role", logical_call),
                "attempt_index": attempt_index,
                "started_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "finished_at": None,
                "success": False,
                "failure_stage": None,
                "failure_detail": None,
                "usage": None,
                "usage_status": "missing",
                "model": model,
                "estimated_cost": None,
            })
            self._notify_locked()
            return attempt_id

    def finish(
        self,
        attempt_id: str,
        usage: dict[str, int] | None,
        usage_status: str,
        estimated_cost: float | None,
        success: bool,
        failure_stage: str | None,
        failure_detail: dict[str, Any] | None = None,
    ) -> None:
        with self._lock:
            record = next(record for record in self.records if record["attempt_id"] == attempt_id)
            record.update({
                "finished_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "usage": usage,
                "usage_status": usage_status,
                "estimated_cost": estimated_cost,
                "success": success,
                "failure_stage": failure_stage,
                "failure_detail": failure_detail,
            })
            self._notify_locked()

    def finalize(
        self,
        attempt_id: str,
        success: bool,
        failure_stage: str | None,
        failure_detail: dict[str, Any] | None,
    ) -> None:
        with self._lock:
            record = next(record for record in self.records if record["attempt_id"] == attempt_id)
            record.update({
                "finished_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                "success": success,
                "failure_stage": failure_stage,
                "failure_detail": failure_detail,
            })
            self._notify_locked()


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def _record_key(case_id: str, mode: str, repetition: int) -> str:
    return f"{case_id}:{mode}:{repetition}"


def _redact_sensitive(value: Any) -> str | None:
    if value is None:
        return None
    redacted = str(value)
    redacted = re.sub(r"(?i)\bsk-[A-Za-z0-9_-]{12,}", "[REDACTED]", redacted)
    redacted = re.sub(
        r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]+",
        "Bearer [REDACTED]",
        redacted,
    )
    redacted = re.sub(
        r"(?i)(api[_-]?key|access[_-]?token|secret|password)\s*[:=]\s*[^\s,;]+",
        r"\1=[REDACTED]",
        redacted,
    )
    redacted = re.sub(
        r"(?i)([?&](?:api_key|access_token|token|key)=)[^&\s]+",
        r"\1[REDACTED]",
        redacted,
    )
    return redacted


def _failure_signature(
    failure_stage: str | None,
    error: str | None,
    attempts: list[dict[str, Any]],
) -> str | None:
    text = " ".join(
        str(value or "")
        for value in [failure_stage, error, *(attempt.get("failure_stage") for attempt in attempts)]
    ).lower()
    for status_code in ("401", "402", "403", "429"):
        if re.search(rf"\b{status_code}\b", text):
            return f"http_{status_code}"
    if "budget" in text:
        return "budget_exhausted"
    if "timeout" in text:
        return "timeout"
    if any(marker in text for marker in ("network", "connect", "upstream", "http")):
        return "network_or_upstream"
    return None


def _terminal_status(
    result_status: str,
    quality_success: bool,
    error_classification: str,
) -> str:
    if result_status == "failed" or error_classification not in {"none", "content_quality_failure", "verifier_degraded"}:
        return "failed"
    if result_status == "needs_review" or not quality_success:
        return "needs_review"
    return "success"


def _verifier_issue_count(snapshot: dict[str, Any]) -> int:
    verification = snapshot.get("verification", {})
    if not isinstance(verification, dict):
        return 0
    return sum(
        len(values)
        for key in ("issues", "missing_constraints", "format_warnings", "citation_gaps")
        for values in [verification.get(key, [])]
        if isinstance(values, list)
    )


@dataclass
class _CheckpointStore:
    path: Path
    manifest: dict[str, Any]

    @classmethod
    def create(
        cls,
        path: Path,
        *,
        run_id: str,
        config_hash: str,
        config_fingerprint: dict[str, Any],
        planned_records: list[dict[str, Any]],
    ) -> "_CheckpointStore":
        store = cls(path, {
            "format_version": _CHECKPOINT_FORMAT_VERSION,
            "run_id": run_id,
            "config_hash": config_hash,
            "config_fingerprint": config_fingerprint,
            "planned_records": planned_records,
            "terminal_records": [],
            "interrupted_records": [],
            "active_record": None,
            "resume_metadata": [],
        })
        store.save()
        return store

    @classmethod
    def resume(
        cls,
        path: Path,
        *,
        config_hash: str,
    ) -> "_CheckpointStore":
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("config_hash") != config_hash:
            raise ValueError("resume checkpoint config_hash does not match the requested benchmark configuration")
        store = cls(path, manifest)
        active = store.manifest.get("active_record")
        if isinstance(active, dict):
            interrupted = deepcopy(active)
            interrupted["status"] = "unfinished"
            interrupted["interrupted_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
            store.manifest.setdefault("interrupted_records", []).append(interrupted)
            store.manifest["active_record"] = None
        store.manifest.setdefault("resume_metadata", []).append({
            "resume_id": uuid.uuid4().hex,
            "resumed_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        })
        store.save()
        return store

    def save(self) -> None:
        _atomic_write_json(self.path, self.manifest)

    @property
    def terminal_keys(self) -> set[str]:
        return {
            record["record_key"]
            for record in self.manifest.get("terminal_records", [])
            if isinstance(record, dict) and isinstance(record.get("record_key"), str)
        }

    def start_record(self, record: dict[str, Any]) -> None:
        if self.manifest.get("active_record") is not None:
            raise RuntimeError("checkpoint already has an active record")
        self.manifest["active_record"] = {
            **record,
            "status": "running",
            "attempts": [],
        }
        self.save()

    def update_active_attempts(self, attempts: list[dict[str, Any]]) -> None:
        active = self.manifest.get("active_record")
        if isinstance(active, dict):
            active["attempts"] = deepcopy(attempts)
            self.save()

    def finish_record(self, record: dict[str, Any]) -> None:
        key = record["record_key"]
        if key in self.terminal_keys:
            raise RuntimeError(f"checkpoint already has terminal record {key}")
        self.manifest.setdefault("terminal_records", []).append(deepcopy(record))
        self.manifest["active_record"] = None
        self.save()

    def completeness(self) -> dict[str, Any]:
        terminal_records = self.manifest.get("terminal_records", [])
        active = self.manifest.get("active_record")
        unfinished = [deepcopy(active)] if isinstance(active, dict) else []
        failed = [record for record in terminal_records if not record.get("success", False)]
        planned_count = len(self.manifest.get("planned_records", []))
        completed_count = len(terminal_records)
        partial = bool(unfinished) or completed_count < planned_count
        return {
            "status": "partial" if partial else "complete",
            "partial": partial,
            "planned_record_count": planned_count,
            "completed_record_count": completed_count,
            "failed_record_count": len(failed),
            "unfinished_record_count": len(unfinished),
            "completed_records": [record["record_key"] for record in terminal_records],
            "failed_records": [record["record_key"] for record in failed],
            "unfinished_records": unfinished,
            "interrupted_record_history": deepcopy(self.manifest.get("interrupted_records", [])),
            "resume_metadata": deepcopy(self.manifest.get("resume_metadata", [])),
        }


class AttemptTrackingClient:
    """Benchmark-only proxy that counts calls without retaining request data."""

    def __init__(
        self,
        client: LLMClient,
        audit: AttemptAudit,
        *,
        mode: str = "",
        case_id: str = "",
        pricing: PricingConfig | None = None,
    ) -> None:
        self._client = client
        self._audit = audit
        self._mode = mode
        self._case_id = case_id
        self._pricing = pricing
        self._pending_metadata = local()

    @property
    def model(self) -> str:
        return self._client.model

    def begin_benchmark_attempt(self, metadata: dict[str, str]) -> None:
        self._pending_metadata.value = metadata

    def complete_text(self, *args: Any, **kwargs: Any) -> Any:
        metadata = getattr(self._pending_metadata, "value", None) or {"logical_call": "unknown", "role": "unknown"}
        self._pending_metadata.value = None
        model = metadata.get("model") or kwargs.get("model_override") or self._client.model
        attempt_id = self._audit.start(metadata, self._mode, self._case_id, model)
        try:
            completion = self._client.complete_text(*args, **kwargs)
        except Exception as exc:
            failure_stage = getattr(exc, "failure_stage", None) or getattr(exc, "stage", None) or "upstream_error"
            self._audit.finish(attempt_id, None, "missing", None, False, failure_stage)
            raise
        usage = completion.usage if isinstance(completion.usage, dict) else None
        usage_status = getattr(completion, "usage_status", "provider" if usage is not None else "missing")
        estimated_cost = calculate_cost(self._pricing, model, usage)
        self._audit.finish(attempt_id, usage, usage_status, estimated_cost, True, None)
        return replace(completion, benchmark_attempt_id=attempt_id)

    def finalize_benchmark_attempt(
        self,
        completion: Any,
        *,
        success: bool,
        failure_stage: str | None,
        failure_detail: dict[str, Any] | None = None,
    ) -> None:
        attempt_id = getattr(completion, "benchmark_attempt_id", None)
        if attempt_id is None:
            return
        self._audit.finalize(
            attempt_id,
            success,
            failure_stage,
            failure_detail,
        )

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


def _load_corpus_payload(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise ValueError(f"corpus file does not exist: {path}")
    try:
        with path.open(encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as exc:
        raise ValueError(f"corpus file is not valid JSON: {path}") from exc

    if isinstance(data, dict) and isinstance(data.get("sources"), list):
        merged: list[dict[str, Any]] = []
        for source in data["sources"]:
            if not isinstance(source, str) or not source.strip():
                raise ValueError(f"corpus manifest contains an invalid source: {source!r}")
            merged.extend(_load_corpus_payload(path.parent / source))
        return merged
    if not isinstance(data, list):
        raise ValueError("corpus.json must be a JSON array")
    return data


def load_corpus(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or _CORPUS_PATH
    data = _load_corpus_payload(p)
    required_fields = {"id", "title", "input_kind", "input_text", "required_groups", "forbidden_patterns"}
    seen_ids: set[str] = set()
    for i, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"corpus[{i}] must be a JSON object")
        missing = required_fields - set(item.keys())
        if missing:
            raise ValueError(f"corpus[{i}] (id={item.get('id', '?')}) missing fields: {missing}")
        case_id = item["id"]
        if not isinstance(case_id, str) or not case_id:
            raise ValueError(f"corpus[{i}] has an invalid id")
        if case_id in seen_ids:
            raise ValueError(f"corpus contains duplicate case id: {case_id}")
        seen_ids.add(case_id)
        risk_level = item.get("risk_level")
        if risk_level is not None and risk_level not in {"high"}:
            raise ValueError(f"corpus[{i}] has unsupported risk_level: {risk_level}")
        critical_groups = item.get("critical_required_groups")
        if critical_groups is not None:
            if risk_level != "high":
                raise ValueError(f"corpus[{i}] critical_required_groups requires risk_level=high")
            if not isinstance(critical_groups, list) or not critical_groups:
                raise ValueError(f"corpus[{i}] critical_required_groups must be a non-empty list")
            if not all(isinstance(group, list) and group and all(isinstance(keyword, str) for keyword in group) for group in critical_groups):
                raise ValueError(f"corpus[{i}] critical_required_groups must contain keyword lists")
    return data


def _corpus_metadata(path: Path, corpus: list[dict[str, Any]]) -> dict[str, Any]:
    canonical = json.dumps(corpus, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {
        "file": str(path.resolve()),
        "sha256": hashlib.sha256(canonical).hexdigest(),
        "case_count": len(corpus),
    }


def _run_single(
    svc: AgentParliamentService,
    case: dict[str, Any],
    mode: str,
    models: list[str],
    debate_rounds: int,
    *,
    role_models: dict[str, str] | None = None,
    role_providers: dict[str, str] | None = None,
    max_rounds: int | None = None,
    evidence_pack: str = "",
) -> tuple[dict[str, Any], int]:
    t0 = time.monotonic()
    result = svc.run(
        input_kind=case["input_kind"],
        input_text=case["input_text"],
        contextual_memory=case.get("contextual_memory", ""),
        models=models,
        debate_rounds=debate_rounds,
        mode=mode,
        role_models=role_models,
        role_providers=role_providers,
        max_rounds=max_rounds,
        evidence_pack=evidence_pack,
    )
    latency_ms = int((time.monotonic() - t0) * 1000)
    return result, latency_ms


def _run_direct(client: LLMClient, case: dict[str, Any]) -> tuple[dict[str, Any], int]:
    t0 = time.monotonic()
    result = run_direct(client, case)
    return result, int((time.monotonic() - t0) * 1000)


def _case_evidence(case: dict[str, Any]) -> str:
    for key in ("evidence_pack", "project_evidence", "project_context"):
        value = case.get(key)
        if isinstance(value, str) and value.strip():
            return value
    return ""


def _attempt_usage(attempts: list[dict[str, Any]]) -> dict[str, int] | None:
    if not attempts or any(attempt.get("usage_status") == "missing" for attempt in attempts):
        return None
    return {
        key: sum(attempt["usage"][key] for attempt in attempts)
        for key in ("prompt_tokens", "completion_tokens", "total_tokens")
    }


def _attempt_cost(attempts: list[dict[str, Any]]) -> float | None:
    if not attempts or any(attempt.get("estimated_cost") is None for attempt in attempts):
        return None
    return round(sum(attempt["estimated_cost"] for attempt in attempts), 12)


def _logical_call_units(attempts: list[dict[str, Any]]) -> int:
    return len({attempt["logical_call"] for attempt in attempts})


def _pricing_metadata(pricing: PricingConfig | None, model: str | None) -> dict[str, str] | None:
    if pricing is None or not model:
        return None
    model_pricing = pricing.models.get(model)
    if model_pricing is None:
        return None
    return {
        "currency": pricing.currency,
        "effective_date": model_pricing.effective_date,
        "source": model_pricing.source,
    }


def _pricing_metadata_for_models(
    pricing: PricingConfig | None,
    models: list[str],
) -> dict[str, str] | None:
    if pricing is None or not models:
        return None
    entries = [pricing.models.get(model) for model in models]
    if any(entry is None for entry in entries):
        return None
    assert all(entry is not None for entry in entries)
    return {
        "currency": pricing.currency,
        "effective_date": ", ".join(sorted({entry.effective_date for entry in entries})),
        "source": "; ".join(sorted({entry.source for entry in entries})),
    }


def _tracked_provider_clients(
    provider_clients: dict[str, LLMClient] | None,
    audit: AttemptAudit,
    mode: str,
    case_id: str,
    pricing: PricingConfig | None,
) -> dict[str, AttemptTrackingClient]:
    return {
        name: AttemptTrackingClient(client, audit, mode=mode, case_id=case_id, pricing=pricing)
        for name, client in (provider_clients or {}).items()
    }


def _bind_model(client: LLMClient, model: str) -> LLMClient:
    """Bind a discovered provider client to the model used by the target suite."""
    if getattr(client, "model", None) == model:
        return client

    class _ModelBoundClient:
        def __init__(self, wrapped: LLMClient, bound_model: str) -> None:
            self._wrapped = wrapped
            self.model = bound_model

        def complete_text(self, messages: list[Any], **kwargs: Any) -> Any:
            kwargs.setdefault("model_override", self.model)
            return self._wrapped.complete_text(messages, **kwargs)

        def __getattr__(self, name: str) -> Any:
            return getattr(self._wrapped, name)

    return _ModelBoundClient(client, model)  # type: ignore[return-value]


def _provider_host(client: LLMClient) -> str:
    return (urlparse(str(getattr(client, "base_url", ""))).hostname or "").lower()


def _external_benchmark_blocker(
    settings: Any,
    base_client: LLMClient,
    *,
    provider_clients: dict[str, LLMClient] | None,
    allow_external: bool | None,
) -> str | None:
    if allow_external is None:
        allow_external = False
    if provider_clients is not None:
        return None
    if getattr(base_client, "model", None) != getattr(settings, "model", None):
        return None
    host = _provider_host(base_client)
    if host in _LOCAL_BENCHMARK_HOSTS:
        return None
    if not allow_external:
        return "external benchmark requires explicit allow_external confirmation"
    if not settings.api_key:
        return "external benchmark has no configured API key"
    return None


def _build_target_clients(
    settings: Any,
    base_client: LLMClient,
    provider_clients: dict[str, LLMClient] | None,
    modes: list[str],
) -> tuple[dict[str, LLMClient], dict[str, LLMClient]]:
    """Resolve target models without silently routing one provider to another."""
    if not any(mode in _TARGET_MODES for mode in modes):
        return {}, {}

    discovered = {
        name.strip().lower(): client
        for name, client in (provider_clients or build_provider_clients(settings.timeout_seconds)).items()
    }
    default_host = _provider_host(base_client)
    target_providers: dict[str, LLMClient] = {}
    target_clients: dict[str, LLMClient] = {}
    target_specs = {
        mode: _TARGET_MODEL_BY_MODE[mode]
        for mode in modes
        if mode in _TARGET_MODEL_BY_MODE
    }
    if any(mode in {"parliament_one_round", "parliament_auto"} for mode in modes):
        target_specs.update(_TARGET_MODEL_BY_MODE)
    needed = set(target_specs.values())
    for provider, model in sorted(needed):
        client = discovered.get(provider)
        if client is None:
            expected_host = f"{provider}.com"
            if provider == "openai":
                expected_host = "api.openai.com"
            if provider == "deepseek":
                expected_host = "api.deepseek.com"
            if expected_host in default_host:
                client = base_client
        if client is None:
            raise ValueError(
                f"target benchmark requires provider '{provider}' for model '{model}'; "
                "configure LLM_PROVIDER_<NAME>_API_KEY and _BASE_URL"
            )
        target_providers.setdefault(provider, client)
    for mode, (provider, model) in target_specs.items():
        target_clients[mode] = _bind_model(target_providers[provider], model)
    return target_clients, target_providers


def _target_plan(mode: str) -> tuple[str, int, int | None, dict[str, str] | None, dict[str, str] | None]:
    if mode == "parliament_one_round":
        return "parliament", 1, 1, role_preset_models(), dict(_TARGET_ROLE_PROVIDERS)
    if mode == "parliament_auto":
        return "auto", 2, 2, role_preset_models(), dict(_TARGET_ROLE_PROVIDERS)
    raise ValueError(f"target mode does not have a Parliament plan: {mode}")


def _prompt_version(result: dict[str, Any], mode: str) -> str | dict[str, str]:
    if mode == "direct":
        return DIRECT_PROMPT_VERSION
    trace = result.get("trace")
    versions = trace.get("prompt_versions") if isinstance(trace, dict) else None
    return versions if isinstance(versions, dict) else _BENCHMARK_VERSION


def _is_structured_success(result: dict[str, Any] | None) -> bool:
    if not isinstance(result, dict):
        return False
    final_answer = result.get("final_answer")
    next_steps = result.get("next_steps")
    follow_ups = result.get("needs_more_information")
    return bool(
        isinstance(final_answer, str)
        and final_answer.strip()
        and isinstance(next_steps, list)
        and all(isinstance(item, str) for item in next_steps)
        and isinstance(follow_ups, list)
        and all(isinstance(item, str) for item in follow_ups)
    )


def _classify_failure(
    failure_stage: str | None,
    error: str | None,
    *,
    structured_success: bool,
    quality_success: bool,
    result_status: str,
    attempts: list[dict[str, Any]],
) -> str:
    stages = " ".join(
        str(value or "")
        for value in [failure_stage, error, *(attempt.get("failure_stage") for attempt in attempts)]
    ).lower()
    if "budget" in stages:
        return "budget_exhausted"
    if "timeout" in stages:
        return "timeout"
    if "json" in stages or "format_validation" in stages or "model_validation" in stages:
        return "json_or_schema_failure"
    if "http" in stages or "upstream" in stages or "network" in stages or "connect" in stages:
        return "http_or_upstream_error"
    if result_status == "needs_review":
        return "verifier_degraded"
    if not structured_success:
        return "structured_output_failure"
    if not quality_success:
        return "content_quality_failure"
    return "none"


def _result_snapshot(
    result: dict[str, Any],
    *,
    failure_stage: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    snapshot = normalize_score_input(result)
    snapshot["trace"] = result.get("trace", {})
    snapshot["score_input_version"] = "v1"
    snapshot["score_input_complete"] = True
    if failure_stage is not None:
        snapshot["verification"] = {
            "passed": False,
            "status": "unavailable",
            "issues": [error or failure_stage],
            "missing_constraints": [],
            "format_warnings": [],
            "citation_gaps": [],
        }
        snapshot["failure_stage"] = failure_stage
    return snapshot


def _report_result_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Persist only scoring metadata, never the complete provider response."""
    return {
        key: snapshot[key]
        for key in ("verification", "trace", "failure_stage", "score_input_version", "score_input_complete")
        if key in snapshot
    }


def _percentile(values: list[int], percentile: int) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, math.ceil((percentile / 100) * len(ordered)) - 1)
    return ordered[index]


def _summarize_mode(records: list[dict[str, Any]]) -> dict[str, Any]:
    scores = [CaseScore(**record["score"]) for record in records]
    summary = aggregate(scores)
    if not summary:
        return {}

    attempts = [attempt for record in records for attempt in record["attempts"]]
    usage_complete = all(record["token_usage"] is not None for record in records)
    cost_complete = all(record["estimated_cost"] is not None for record in records)
    high_risk = [record for record in records if record["is_high_risk"]]
    critical_scores = [
        record["score"] for record in high_risk
        if record["score"].get("critical_required_total") is not None
    ]
    critical_total = sum(score["critical_required_total"] for score in critical_scores)
    critical_misses = sum(score["critical_miss_count"] for score in critical_scores)
    latencies = [record["latency_ms"] for record in records]
    statuses = [
        "failed" if record["score"]["execution_error"] else record.get("result_status", "ok")
        for record in records
    ]
    timeout_count = sum(
        1
        for record in records
        if record.get("timeout")
        or "timeout" in str(record.get("failure_stage", "")).lower()
        or any("timeout" in str(attempt.get("failure_stage", "")).lower() for attempt in record["attempts"])
    )
    structured_success_count = sum(bool(record.get("structured_success")) for record in records)
    retry_record_count = sum(record.get("retry_attempts", 0) > 0 for record in records)
    summary.update(
        {
            "sample_count": len(records),
            "ok_count": sum(status == "ok" for status in statuses),
            "needs_review_count": sum(status == "needs_review" for status in statuses),
            "failed_count": sum(status == "failed" for status in statuses),
            "blocked_count": sum(status == "blocked" for status in statuses),
            "skipped_count": sum(status == "skipped" for status in statuses),
            "needs_review_rate": round(sum(status == "needs_review" for status in statuses) / len(records), 3),
            "degraded_result_rate": round(sum(bool(record.get("degraded")) for record in records) / len(records), 3),
            "verifier_issue_rate": round(sum(bool(record.get("verifier_issue_count")) for record in records) / len(records), 3),
            "structured_success_rate": round(
                structured_success_count / len(records), 3
            ),
            "execution_error_rate": round(
                sum(bool(record["score"]["execution_error"]) for record in records) / len(records), 3
            ),
            "p50_latency_ms": _percentile(latencies, 50),
            "p95_latency_ms": _percentile(latencies, 95),
            "avg_tokens": round(sum(record["token_usage"]["total_tokens"] for record in records) / len(records), 2) if usage_complete else None,
            "avg_cost": round(sum(record["estimated_cost"] for record in records) / len(records), 6) if cost_complete else None,
            "total_estimated_cost": round(sum(record["estimated_cost"] for record in records), 12) if cost_complete else None,
            "attempt_count": len(attempts),
            "attempt_usage_complete": usage_complete,
            "missing_usage_attempts": sum(1 for attempt in attempts if attempt["usage_status"] == "missing"),
            "unmeasurable_cost_samples": sum(1 for record in records if record["estimated_cost"] is None),
            "execution_error_samples": sum(1 for record in records if record["score"]["execution_error"]),
            "total_required_miss_count": sum(record["score"]["required_miss_count"] for record in records),
            "total_actual_attempts": sum(record["actual_attempts"] for record in records),
            "total_retry_attempts": sum(record["retry_attempts"] for record in records),
            "average_call_count": round(sum(record["logical_call_units"] for record in records) / len(records), 2),
            "total_llm_calls": sum(record["actual_attempts"] for record in records),
            "average_calls_per_sample": round(sum(record["actual_attempts"] for record in records) / len(records), 2),
            "retry_count": sum(record["retry_attempts"] for record in records),
            "retry_rate": round(retry_record_count / len(records), 3),
            "timeout_count": timeout_count,
            "timeout_rate": round(timeout_count / len(records), 3),
            "json_parse_failure_count": sum(record.get("error_classification") == "json_or_schema_failure" for record in records),
            "budget_exhausted_count": sum(record.get("error_classification") == "budget_exhausted" for record in records),
            "verifier_degraded_count": sum(record.get("error_classification") == "verifier_degraded" for record in records),
            "content_quality_failure_count": sum(record.get("error_classification") == "content_quality_failure" for record in records),
            "high_risk_samples": len(high_risk),
            "high_risk_avg_coverage": round(
                sum(record["score"]["coverage_rate"] for record in high_risk) / len(high_risk), 3
            ) if high_risk else None,
            "critical_miss_count": critical_misses if critical_scores else None,
            "critical_miss_rate": round(critical_misses / critical_total, 3) if critical_total else None,
        }
    )
    return summary


def _relative_to_direct(summary: dict[str, dict[str, Any]]) -> dict[str, dict[str, float | None]]:
    direct = summary.get("direct")
    if not direct:
        return {}
    comparison: dict[str, dict[str, float | None]] = {}
    for mode, stats in summary.items():
        if mode == "direct":
            continue
        direct_coverage = direct.get("avg_coverage")
        mode_coverage = stats.get("avg_coverage")
        direct_latency = direct.get("p95_latency_ms")
        mode_latency = stats.get("p95_latency_ms")
        direct_cost = direct.get("avg_cost")
        mode_cost = stats.get("avg_cost")
        comparison[mode] = {
            "avg_coverage_delta": round(mode_coverage - direct_coverage, 3)
            if isinstance(mode_coverage, (float, int)) and isinstance(direct_coverage, (float, int)) else None,
            "p95_latency_delta_ms": float(mode_latency - direct_latency)
            if isinstance(mode_latency, int) and isinstance(direct_latency, int) else None,
            "avg_token_delta": round(stats["avg_tokens"] - direct["avg_tokens"], 2)
            if isinstance(stats.get("avg_tokens"), (float, int)) and isinstance(direct.get("avg_tokens"), (float, int)) else None,
            "avg_cost_delta": round(mode_cost - direct_cost, 6)
            if isinstance(mode_cost, (float, int)) and isinstance(direct_cost, (float, int)) else None,
        }
    return comparison


def _threshold(status: str, actual: float | int | None = None) -> dict[str, Any]:
    return {"status": status, "actual": actual}


def _evaluate_thresholds(summary: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    direct = summary.get("direct", {})
    parliament = summary.get("parliament", {})
    direct_high_coverage = direct.get("high_risk_avg_coverage")
    parliament_high_coverage = parliament.get("high_risk_avg_coverage")
    if not isinstance(direct_high_coverage, (int, float)) or not isinstance(parliament_high_coverage, (int, float)):
        coverage = _threshold("insufficient_data")
    else:
        delta = parliament_high_coverage - direct_high_coverage
        coverage = _threshold("pass" if delta >= 0.10 else "fail", round(delta, 3))

    miss_rate = parliament.get("critical_miss_rate")
    risk = _threshold("pass" if miss_rate <= 0.05 else "fail", miss_rate) if isinstance(miss_rate, (int, float)) else _threshold("insufficient_data")

    p95_latency = parliament.get("p95_latency_ms")
    parliament_success_rate = parliament.get("success_rate")
    if isinstance(parliament_success_rate, (int, float)) and parliament_success_rate <= 0:
        latency = _threshold("insufficient_data")
    else:
        latency = _threshold("pass" if p95_latency <= 150000 else "fail", p95_latency) if isinstance(p95_latency, int) else _threshold("insufficient_data")

    direct_cost = direct.get("avg_cost")
    parliament_cost = parliament.get("avg_cost")
    if not isinstance(direct_cost, (int, float)) or not isinstance(parliament_cost, (int, float)):
        cost = _threshold("insufficient_data")
    else:
        if direct_cost == 0:
            cost = _threshold("insufficient_data")
        else:
            multiple = parliament_cost / direct_cost
            cost = _threshold("pass" if multiple <= 3 else "fail", multiple)

    return {
        "coverage_improvement": coverage,
        "critical_risk_miss_rate": risk,
        "p95_latency": latency,
        "cost_multiple": cost,
    }


def _target_quality_key(record: dict[str, Any]) -> tuple[int, int, float, int]:
    score = record.get("score", {})
    return (
        int(bool(score.get("success"))),
        -(score.get("critical_miss_count") or 0),
        float(score.get("coverage_rate", 0.0)),
        -(score.get("must_fix_count") or 0),
    )


def _target_win_tie_rates(details: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    groups: dict[tuple[str, int], dict[str, dict[str, Any]]] = {}
    for detail in details:
        mode = detail.get("mode")
        if isinstance(mode, str):
            groups.setdefault((str(detail.get("case_id")), int(detail.get("repetition", 1))), {})[mode] = detail

    output: dict[str, dict[str, Any]] = {}
    for candidate in ("parliament_one_round", "parliament_auto"):
        wins = ties = losses = 0
        for modes in groups.values():
            candidate_record = modes.get(candidate)
            baselines = [
                modes.get(mode)
                for mode in ("deepseek_single", "gpt_single")
            ]
            baselines = [record for record in baselines if record is not None and not record.get("error")]
            if candidate_record is None or candidate_record.get("error") or not baselines:
                continue
            best_baseline = max(baselines, key=_target_quality_key)
            candidate_key = _target_quality_key(candidate_record)
            baseline_key = _target_quality_key(best_baseline)
            if candidate_key > baseline_key:
                wins += 1
            elif candidate_key == baseline_key:
                ties += 1
            else:
                losses += 1
        samples = wins + ties + losses
        output[candidate] = {
            "baseline": "best_single_model",
            "method": "deterministic_case_score",
            "wins": wins,
            "ties": ties,
            "losses": losses,
            "samples": samples,
            "win_tie_rate": round((wins + ties) / samples, 3) if samples else None,
        }
    return output


def _evaluate_target_thresholds(summary: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Evaluate the acceptance lines for the two-model 30-case benchmark."""
    singles = [summary.get(mode, {}) for mode in ("deepseek_single", "gpt_single")]
    single_coverages = [item.get("high_risk_avg_coverage") for item in singles if isinstance(item.get("high_risk_avg_coverage"), (int, float))]
    single_candidates = [
        item for item in singles
        if isinstance(item.get("high_risk_avg_coverage"), (int, float))
        and isinstance(item.get("avg_cost"), (int, float))
    ]
    best_single = max(
        single_candidates,
        key=lambda item: (item["high_risk_avg_coverage"], -item["avg_cost"]),
        default=None,
    )
    baseline_coverage = max(single_coverages) if single_coverages else None
    baseline_cost = best_single.get("avg_cost") if best_single is not None else None

    one_round = summary.get("parliament_one_round", {})
    auto = summary.get("parliament_auto", {})
    structured_values = [
        item.get("structured_success_rate")
        for item in (one_round, auto)
        if isinstance(item.get("structured_success_rate"), (int, float))
    ]
    structured_actual = min(structured_values) if structured_values else None
    coverage_candidate = auto if isinstance(auto.get("high_risk_avg_coverage"), (int, float)) else one_round
    coverage_actual = (
        coverage_candidate.get("high_risk_avg_coverage") - baseline_coverage
        if isinstance(coverage_candidate.get("high_risk_avg_coverage"), (int, float)) and baseline_coverage is not None
        else None
    )
    critical_actual = auto.get("critical_miss_rate")
    p95_actual = one_round.get("p95_latency_ms")
    cost_actual = (
        one_round.get("avg_cost") / baseline_cost
        if isinstance(one_round.get("avg_cost"), (int, float)) and baseline_cost not in (None, 0)
        else None
    )
    win_tie_actual = auto.get("win_tie_rate")

    return {
        "structured_success_rate": _threshold(
            "pass" if isinstance(structured_actual, (int, float)) and structured_actual >= 0.98 else "fail"
            if structured_actual is not None else "insufficient_data",
            structured_actual,
        ),
        "high_risk_coverage_improvement": _threshold(
            "pass" if isinstance(coverage_actual, (int, float)) and coverage_actual >= 0.10 else "fail"
            if coverage_actual is not None else "insufficient_data",
            coverage_actual,
        ),
        "critical_risk_miss_rate": _threshold(
            "pass" if isinstance(critical_actual, (int, float)) and critical_actual <= 0.05 else "fail"
            if critical_actual is not None else "insufficient_data",
            critical_actual,
        ),
        "ordinary_p95_latency": _threshold(
            "pass" if isinstance(p95_actual, int) and p95_actual <= 90000 else "fail"
            if p95_actual is not None else "insufficient_data",
            p95_actual,
        ),
        "one_round_cost_multiple": _threshold(
            "pass" if isinstance(cost_actual, (int, float)) and cost_actual <= 6 else "fail"
            if cost_actual is not None else "insufficient_data",
            cost_actual,
        ),
        "multi_model_win_tie_rate": _threshold(
            "pass" if isinstance(win_tie_actual, (int, float)) and win_tie_actual >= 0.80 else "fail"
            if win_tie_actual is not None else "insufficient_data",
            win_tie_actual,
        ),
    }


def _same_model_comparisons(details: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    groups: dict[tuple[str, int], dict[str, dict[str, Any]]] = {}
    for detail in details:
        mode = detail.get("mode")
        if mode in _SAME_MODEL_MODES:
            groups.setdefault((str(detail.get("case_id")), int(detail.get("repetition", 1))), {})[mode] = detail

    output: dict[str, dict[str, Any]] = {}
    for mode in ("fast", "standard", "risk"):
        improvements: list[str] = []
        no_extra_value: list[str] = []
        positive = neutral = negative = 0
        for (case_id, repetition), records in sorted(groups.items()):
            direct = records.get("direct")
            candidate = records.get(mode)
            if direct is None or candidate is None:
                continue
            direct_key = _target_quality_key(direct)
            candidate_key = _target_quality_key(candidate)
            label = f"{case_id} (repetition {repetition})"
            if candidate_key > direct_key:
                positive += 1
                improvements.append(label)
            elif candidate_key == direct_key:
                neutral += 1
                no_extra_value.append(label)
            else:
                negative += 1
        comparable = positive + neutral + negative
        output[mode] = {
            "comparable_samples": comparable,
            "improvement_count": positive,
            "no_extra_value_count": neutral,
            "regression_count": negative,
            "improvement_rate": round(positive / comparable, 3) if comparable else None,
            "stable_improvement": comparable > 0 and positive / comparable >= (2 / 3),
            "improvement_cases": improvements,
            "no_extra_value_cases": no_extra_value,
        }
    return output


def _evaluate_same_model_gate(
    summary: dict[str, dict[str, Any]], details: list[dict[str, Any]],
) -> dict[str, Any]:
    """Evaluate product routing evidence for one model across four modes."""
    missing_modes = [mode for mode in _SAME_MODEL_MODES if mode not in summary]
    comparisons = _same_model_comparisons(details)
    if missing_modes:
        return {
            "schema_version": "same-model-gate-v1",
            "status": "insufficient_data",
            "required_modes": list(_SAME_MODEL_MODES),
            "missing_modes": missing_modes,
            "default_mode": None,
            "mode_checks": {},
            "comparisons": comparisons,
            "reason": "direct/fast/standard/risk must all be present in the same run",
        }

    direct = summary["direct"]
    mode_checks: dict[str, Any] = {}
    for mode in _SAME_MODEL_MODES:
        stats = summary[mode]
        structured = stats.get("structured_success_rate")
        execution = stats.get("execution_error_rate")
        mode_checks[mode] = {
            "structured_success_rate": _threshold(
                "pass" if isinstance(structured, (int, float)) and structured >= 0.99 else "fail"
                if structured is not None else "insufficient_data",
                structured,
            ),
            "execution_error_rate": _threshold(
                "pass" if isinstance(execution, (int, float)) and execution <= 0.05 else "fail"
                if execution is not None else "insufficient_data",
                execution,
            ),
        }

    direct_coverage = direct.get("avg_coverage")
    direct_p95 = direct.get("p95_latency_ms")
    direct_cost = direct.get("avg_cost")
    fast = summary["fast"]
    fast_coverage = fast.get("avg_coverage")
    fast_p95 = fast.get("p95_latency_ms")
    fast_cost = fast.get("avg_cost")
    mode_checks["fast"].update({
        "quality_close_to_direct": _threshold(
            "pass" if isinstance(fast_coverage, (int, float)) and isinstance(direct_coverage, (int, float)) and fast_coverage >= direct_coverage - 0.05 else "insufficient_data"
            if fast_coverage is None or direct_coverage is None else "fail",
            round(fast_coverage - direct_coverage, 3) if isinstance(fast_coverage, (int, float)) and isinstance(direct_coverage, (int, float)) else None,
        ),
        "efficiency_vs_direct": _threshold(
            "pass" if isinstance(fast_p95, int) and isinstance(direct_p95, int) and fast_p95 <= direct_p95 and isinstance(fast_cost, (int, float)) and isinstance(direct_cost, (int, float)) and fast_cost <= direct_cost else "insufficient_data"
            if not all(isinstance(value, (int, float)) for value in (fast_p95, direct_p95, fast_cost, direct_cost)) else "fail",
            {"p95_latency_ms": fast_p95, "avg_cost": fast_cost},
        ),
    })

    for mode in ("standard", "risk"):
        stats = summary[mode]
        direct_critical = direct.get("critical_miss_rate")
        candidate_critical = stats.get("critical_miss_rate")
        comparison = comparisons[mode]
        mode_checks[mode].update({
            "critical_miss_not_higher_than_direct": _threshold(
                "pass" if isinstance(candidate_critical, (int, float)) and isinstance(direct_critical, (int, float)) and candidate_critical <= direct_critical else "insufficient_data"
                if candidate_critical is None or direct_critical is None else "fail",
                candidate_critical,
            ),
            "stable_improvement": _threshold(
                "pass" if comparison["stable_improvement"] else "fail" if comparison["comparable_samples"] else "insufficient_data",
                comparison["improvement_rate"],
            ),
            "needs_review_not_rampant": _threshold(
                "pass" if isinstance(stats.get("needs_review_count"), int) and stats["sample_count"] and stats["needs_review_count"] / stats["sample_count"] <= 0.5 else "insufficient_data"
                if not isinstance(stats.get("needs_review_count"), int) or not stats.get("sample_count") else "fail",
                stats.get("needs_review_count"),
            ),
        })

    def _hard_pass(mode: str) -> bool:
        checks = mode_checks[mode]
        return all(item.get("status") == "pass" for item in checks.values())

    recommendations = {
        mode: _hard_pass(mode)
        for mode in _SAME_MODEL_MODES
    }
    if recommendations.get("fast"):
        default_mode = "fast"
        reason = "fast meets the quality-close and efficiency gates against direct"
    elif recommendations.get("standard"):
        default_mode = "direct"
        reason = "standard is reserved for cases where its high-risk improvement is explicitly triggered"
    else:
        default_mode = "direct"
        reason = "direct remains the default until a bounded mode passes its comparison gates"

    complete = all(
        mode_checks[mode]["structured_success_rate"]["status"] != "insufficient_data"
        and mode_checks[mode]["execution_error_rate"]["status"] != "insufficient_data"
        for mode in _SAME_MODEL_MODES
    )
    cost_complete = all(
        isinstance(summary[mode].get("avg_cost"), (int, float))
        for mode in _SAME_MODEL_MODES
    )
    return {
        "schema_version": "same-model-gate-v1",
        "status": "pass" if complete and cost_complete else "insufficient_data",
        "required_modes": list(_SAME_MODEL_MODES),
        "missing_modes": [],
        "thresholds": {
            "structured_success_rate": ">= 0.99",
            "execution_error_rate": "<= 0.05",
            "stable_improvement": ">= 2/3 comparable samples",
            "needs_review_rate": "<= 0.50",
        },
        "default_mode": default_mode,
        "default_reason": reason,
        "cost_measurement": "available" if cost_complete else "blocked",
        "mode_checks": mode_checks,
        "comparisons": comparisons,
        "limitations": [
            "automatic scorer is deterministic corpus evidence, not human product validation",
            "cost/performance recommendations require complete token usage and pricing",
        ],
    }


def _cost_measurement(pricing_metadata: dict[str, str] | None, details: list[dict[str, Any]]) -> dict[str, Any]:
    if pricing_metadata is None:
        return {"status": "blocked", "reason": "no matching pricing configuration"}
    attempts = [attempt for detail in details for attempt in detail["attempts"]]
    missing_usage_attempts = sum(1 for attempt in attempts if attempt["usage_status"] == "missing")
    if missing_usage_attempts:
        return {
            "status": "blocked",
            "reason": "token usage is unavailable for one or more attempts",
            "attempt_count": len(attempts),
            "missing_usage_attempts": missing_usage_attempts,
        }
    if any(attempt.get("estimated_cost") is None for attempt in attempts):
        return {
            "status": "blocked",
            "reason": "cost could not be calculated for one or more attempts",
            "attempt_count": len(attempts),
            "missing_usage_attempts": 0,
        }
    return {
        "status": "available",
        "reason": "all attempts have token usage and estimated cost",
        "attempt_count": len(attempts),
        "missing_usage_attempts": 0,
    }


def _phase_2_gate(
    thresholds: dict[str, dict[str, Any]],
    cost_measurement: dict[str, str],
    run_configuration: dict[str, Any],
    *,
    partial: bool = False,
) -> dict[str, Any]:
    blockers = [name for name, outcome in thresholds.items() if outcome.get("status") != "pass"]
    if cost_measurement["status"] != "available":
        blockers.append("cost_measurement")
    if not run_configuration["api_key_configured"]:
        blockers.append("api_key_configured")
    if partial:
        blockers.append("partial_benchmark")
    return {
        "status": "allow" if not blockers else "blocked",
        "blockers": blockers,
    }


def _format_metric(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value)


def _render_markdown(
    summary: dict[str, dict[str, Any]],
    details: list[dict[str, Any]],
    modes: list[str],
    relative_to_direct: dict[str, dict[str, float | None]] | None = None,
    thresholds: dict[str, dict[str, Any]] | None = None,
    pricing_metadata: dict[str, str] | None = None,
    corpus_metadata: dict[str, Any] | None = None,
    run_configuration: dict[str, Any] | None = None,
    cost_measurement: dict[str, str] | None = None,
    phase_2_gate: dict[str, Any] | None = None,
    checkpoint_completeness: dict[str, Any] | None = None,
    target_comparisons: dict[str, dict[str, Any]] | None = None,
    decision_gate: dict[str, Any] | None = None,
) -> str:
    relative_to_direct = relative_to_direct if relative_to_direct is not None else _relative_to_direct(summary)
    thresholds = thresholds if thresholds is not None else _evaluate_thresholds(summary)
    lines = ["# Agent Parliament Benchmark Report", "", "## Summary", ""]
    lines.extend([
        "| mode | samples | ok | needs_review | failed | blocked | skipped | success_rate | structured_success_rate | critical_miss_rate | avg_tokens | avg_cost | total_calls | avg_calls | retries | timeouts | p50_ms | p95_ms |",
        "|------|---------|----|--------------|--------|---------|---------|--------------|-------------------------|--------------------|------------|----------|-------------|-----------|---------|----------|--------|--------|",
    ])
    for mode in modes:
        stats = summary.get(mode, {})
        lines.append(
            f"| {mode} | {stats.get('sample_count', 0)} | {stats.get('ok_count', 0)} "
            f"| {stats.get('needs_review_count', 0)} | {stats.get('failed_count', 0)} "
            f"| {stats.get('blocked_count', 0)} | {stats.get('skipped_count', 0)} "
            f"| {stats.get('success_rate', 0):.1%} | {_format_metric(stats.get('structured_success_rate'))} "
            f"| {_format_metric(stats.get('critical_miss_rate'))} | {_format_metric(stats.get('avg_tokens'))} "
            f"| {_format_metric(stats.get('avg_cost'))} | {stats.get('total_llm_calls', 0)} "
            f"| {_format_metric(stats.get('average_calls_per_sample'))} | {stats.get('retry_count', 0)} "
            f"| {stats.get('timeout_count', 0)} | {_format_metric(stats.get('p50_latency_ms'))} "
            f"| {_format_metric(stats.get('p95_latency_ms'))} |"
        )

    lines.extend(["", "## Run Configuration", ""])
    if run_configuration:
        lines.extend([
            f"- started_at: {run_configuration['started_at']}",
            f"- model: {run_configuration['model']}",
            f"- provider_host: {run_configuration.get('provider_host', '')}",
            f"- benchmark_models: {', '.join(run_configuration.get('benchmark_models', []))}",
            f"- temperature: {run_configuration['temperature']}",
            f"- modes: {', '.join(run_configuration['modes'])}",
            f"- repetitions: {run_configuration['repetitions']}",
            f"- api_key_configured: {run_configuration['api_key_configured']}",
            f"- harness_version: {run_configuration.get('harness_version', '')}",
            f"- execution_status: {run_configuration.get('execution_status', 'unknown')}",
            f"- blocked_reason: {run_configuration.get('blocked_reason') or 'none'}",
        ])
    else:
        lines.append("- insufficient_data: run configuration unavailable")

    lines.extend(["", "## Corpus", ""])
    if corpus_metadata:
        lines.append(
            f"- file: {corpus_metadata['file']}; sha256: {corpus_metadata['sha256']}; case_count: {corpus_metadata['case_count']}"
        )
    else:
        lines.append("- insufficient_data: corpus metadata unavailable")

    lines.extend(["", "## Pricing", ""])
    if pricing_metadata:
        lines.append(
            f"- currency: {pricing_metadata['currency']}; effective_date: {pricing_metadata['effective_date']}; source: {pricing_metadata['source']}"
        )
    else:
        lines.append("- insufficient_data: no matching pricing configuration")

    lines.extend(["", "## Cost Measurement", ""])
    if cost_measurement:
        lines.append(f"- status: {cost_measurement['status']}; reason: {cost_measurement['reason']}")
    else:
        lines.append("- status: blocked; reason: cost measurement status unavailable")

    lines.extend(["", "## Checkpoint Completeness", ""])
    if checkpoint_completeness:
        lines.extend([
            f"- status: {checkpoint_completeness['status']}",
            f"- completed_records: {checkpoint_completeness['completed_record_count']}",
            f"- failed_records: {checkpoint_completeness['failed_record_count']}",
            f"- unfinished_records: {checkpoint_completeness['unfinished_record_count']}",
            f"- gate_eligible: {not checkpoint_completeness['partial']}",
        ])
    else:
        lines.append("- status: complete; checkpointing disabled")

    lines.extend(["", "## Relative To Direct", ""])
    if relative_to_direct:
        lines.extend([
            "| mode | coverage_delta | p95_latency_delta_ms | avg_token_delta | avg_cost_delta |",
            "|------|----------------|----------------------|-----------------|----------------|",
        ])
        for mode, delta in relative_to_direct.items():
            lines.append(
                f"| {mode} | {_format_metric(delta['avg_coverage_delta'])} | "
                f"{_format_metric(delta['p95_latency_delta_ms'])} | {_format_metric(delta['avg_token_delta'])} "
                f"| {_format_metric(delta['avg_cost_delta'])} |"
            )
    else:
        lines.append("- insufficient_data: direct baseline was not run")

    lines.extend(["", "## Thresholds", ""])
    for name, outcome in thresholds.items():
        lines.append(f"- {name}: {outcome['status']} (actual={_format_metric(outcome['actual'])})")
    lines.append("")

    if decision_gate:
        lines.extend(["## Same-Model Decision Gate", ""])
        lines.append(f"- status: {decision_gate.get('status', 'insufficient_data')}")
        lines.append(f"- default_mode: {decision_gate.get('default_mode') or 'none'}")
        lines.append(f"- reason: {decision_gate.get('default_reason') or decision_gate.get('reason', '')}")
        for mode, comparison in decision_gate.get("comparisons", {}).items():
            lines.append(
                f"- {mode}: improvements={comparison.get('improvement_count', 0)}, "
                f"no_extra_value={comparison.get('no_extra_value_count', 0)}, "
                f"regressions={comparison.get('regression_count', 0)}, "
                f"stable_improvement={comparison.get('stable_improvement', False)}"
            )
        lines.append("")

    if target_comparisons:
        lines.extend(["## Target Pairwise Comparison", ""])
        lines.extend([
            "| candidate | baseline | method | wins | ties | losses | samples | win_tie_rate |",
            "|-----------|----------|--------|------|------|--------|---------|---------------|",
        ])
        for mode, comparison in target_comparisons.items():
            lines.append(
                f"| {mode} | {comparison.get('baseline', '')} | {comparison.get('method', '')} "
                f"| {comparison.get('wins', 0)} | {comparison.get('ties', 0)} | {comparison.get('losses', 0)} "
                f"| {comparison.get('samples', 0)} | {_format_metric(comparison.get('win_tie_rate'))} |"
            )
        lines.append("")

    lines.extend(["## Phase 2 Gate", ""])
    if phase_2_gate:
        lines.append(f"- decision: {phase_2_gate['status']}")
        lines.append(f"- blockers: {', '.join(phase_2_gate['blockers']) or 'none'}")
    else:
        lines.append("- decision: blocked")
        lines.append("- blockers: gate evaluation unavailable")
    lines.append("")

    pairs: dict[tuple[str, int], dict[str, dict[str, Any]]] = {}
    for detail in details:
        score = detail.get("score", {})
        mode = detail.get("mode", score.get("mode"))
        if isinstance(mode, str):
            pairs.setdefault((detail["case_id"], detail.get("repetition", 1)), {})[mode] = detail
    gains: list[str] = []
    no_gains: list[str] = []
    for (case_id, repetition), paired in pairs.items():
        direct = paired.get("direct")
        parliament = paired.get("parliament")
        if not direct or not parliament:
            continue
        direct_coverage = direct.get("coverage", direct.get("score", {}).get("coverage_rate", 0.0))
        parliament_coverage = parliament.get("coverage", parliament.get("score", {}).get("coverage_rate", 0.0))
        delta = parliament_coverage - direct_coverage
        label = f"{case_id} (repetition {repetition}, coverage delta {delta:+.0%})"
        if delta > 0:
            gains.append(label)
        else:
            no_gains.append(label)

    lines.extend(["## Parliament Versus Direct", "", "### Parliament Improved", ""])
    lines.extend([f"- {item}" for item in gains] or ["- none or insufficient paired data"])
    lines.extend(["", "### Parliament No Additional Benefit", ""])
    lines.extend([f"- {item}" for item in no_gains] or ["- none or insufficient paired data"])

    routing_hints = []
    for (case_id, _repetition), paired in pairs.items():
        simple = paired.get("simple")
        parliament = paired.get("parliament")
        if not simple or not parliament:
            continue
        simple_success = simple.get("success", simple.get("score", {}).get("success", False))
        parliament_success = parliament.get("success", parliament.get("score", {}).get("success", False))
        if not simple_success and parliament_success:
            routing_hints.append(case_id)
    lines.extend(["", "### \u6700\u503c\u5f97\u7528\u6765\u8c03 PR-E \u8def\u7531\u9608\u503c\u7684 case", ""])
    lines.extend([f"- {case_id}" for case_id in routing_hints] or ["- none"])

    lines.extend(["", "## Details", ""])
    lines.extend([
        "| timestamp | case_id | mode | repetition | model | prompt_version | status | structured | degraded | needs_review | timeout | coverage | required_miss | critical_miss | verifier_issues | calls | retries | latency_ms | prompt_tokens | completion_tokens | total_tokens | estimated_cost | cost_status | error_classification | error_message_redacted |",
        "|-----------|---------|------|------------|-------|----------------|--------|------------|----------|--------------|---------|----------|---------------|---------------|-----------------|-------|---------|------------|--------------|------------------|--------------|----------------|-------------|---------------------|------------------------|",
    ])
    for detail in details:
        score = detail.get("score", {})
        mode = detail.get("mode", score.get("mode", ""))
        repetition = detail.get("repetition", 1)
        success = detail.get("success", score.get("success", False))
        coverage = detail.get("coverage", score.get("coverage_rate", 0.0))
        must_fix_count = detail.get("must_fix_count", score.get("must_fix_count", 0))
        latency_ms = detail.get("latency_ms", score.get("latency_ms", 0))
        token_usage = detail.get("token_usage")
        total_tokens = token_usage.get("total_tokens") if isinstance(token_usage, dict) else None
        lines.append(
            f"| {detail.get('recorded_at', '')} | {detail['case_id']} | {mode} | {repetition} | {detail.get('model')} | {detail.get('prompt_version')} | {detail.get('status', 'failed' if not success else 'success')} "
            f"| {detail.get('structured_success', False)} | {detail.get('degraded', False)} | {detail.get('needs_review', False)} | {detail.get('timeout', False)} "
            f"| {coverage:.0%} | {score.get('required_miss_count', score.get('required_miss', 0))} "
            f"| {_format_metric(score.get('critical_miss_count'))} | {must_fix_count} | {detail.get('verifier_issue_count', 0)} "
            f"| {detail.get('total_calls', detail.get('actual_attempts', 0))} | {detail.get('retry_count', detail.get('retry_attempts', 0))} "
            f"| {latency_ms} | {_format_metric(detail.get('prompt_tokens'))} | {_format_metric(detail.get('completion_tokens'))} | {_format_metric(total_tokens)} "
            f"| {_format_metric(detail.get('estimated_cost'))} | {detail.get('cost_status', 'blocked')} | {detail.get('error_classification', 'none')} "
            f"| {detail.get('error_message_redacted') or ''} |"
        )
    lines.extend(["", "Coverage and critical-risk metrics are deterministic corpus heuristics, not standalone quality conclusions."])
    return "\n".join(lines)


def _artifact_stem(model: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    model_tag = re.sub(r"[^A-Za-z0-9._-]+", "-", model).strip("-") or "unknown-model"
    return f"benchmark_{timestamp}_{model_tag}"


def _build_output(
    *,
    raw_results: list[dict[str, Any]],
    modes: list[str],
    pricing_metadata: dict[str, str] | None,
    corpus_metadata: dict[str, Any],
    run_configuration: dict[str, Any],
    checkpoint_completeness: dict[str, Any] | None,
    blocked_reason: str | None = None,
    benchmark_version: str = _BENCHMARK_VERSION,
) -> dict[str, Any]:
    summary = {
        mode: _summarize_mode([record for record in raw_results if record["mode"] == mode])
        for mode in modes
    }
    target_comparisons = _target_win_tie_rates(raw_results) if any(mode in _TARGET_MODES for mode in modes) else {}
    for mode, comparison in target_comparisons.items():
        if mode in summary:
            summary[mode]["win_tie_rate"] = comparison["win_tie_rate"]
    relative_to_direct = _relative_to_direct(summary)
    decision_gate = (
        _evaluate_same_model_gate(summary, raw_results)
        if all(mode in modes for mode in _SAME_MODEL_MODES)
        else {}
    )
    thresholds = (
        {"same_model_gate": _threshold(decision_gate["status"], decision_gate.get("default_mode"))}
        if decision_gate
        else _evaluate_target_thresholds(summary) if target_comparisons else _evaluate_thresholds(summary)
    )
    cost_measurement = _cost_measurement(pricing_metadata, raw_results)
    partial = bool(checkpoint_completeness and checkpoint_completeness["partial"])
    record_status_counts = {
        status: sum(1 for record in raw_results if record.get("status") == status)
        for status in ("success", "needs_review", "failed", "blocked", "skipped")
    }
    phase_2_gate = _phase_2_gate(
        thresholds,
        cost_measurement,
        run_configuration,
        partial=partial,
    )
    output = {
        "benchmark_version": benchmark_version,
        "execution_status": "blocked" if blocked_reason else "complete" if not partial else "partial",
        "blocked_reason": blocked_reason,
        "run_configuration": run_configuration,
        "summary": summary,
        "relative_to_direct": relative_to_direct,
        "thresholds": thresholds,
        "pricing": pricing_metadata,
        "cost_measurement": cost_measurement,
        "phase_2_gate": phase_2_gate,
        "decision_gate": decision_gate,
        "target_comparisons": target_comparisons,
        "corpus": corpus_metadata,
        "details": raw_results,
        "record_status_counts": record_status_counts,
        "partial": partial,
    }
    if checkpoint_completeness is not None:
        output.update({
            "checkpoint_completeness": checkpoint_completeness,
            "completed_records": checkpoint_completeness["completed_records"],
            "failed_records": checkpoint_completeness["failed_records"],
            "unfinished_records": checkpoint_completeness["unfinished_records"],
            "resume_metadata": checkpoint_completeness["resume_metadata"],
        })
    return output


def _write_artifacts(
    output: dict[str, Any],
    *,
    output_dir: Path,
    model_name: str,
    partial: bool,
) -> None:
    stem = _artifact_stem(model_name or "unknown-model")
    if partial:
        stem = stem.replace("benchmark_", "benchmark_partial_", 1)
    json_path = output_dir / f"{stem}.json"
    md_path = output_dir / f"{stem}.md"
    _atomic_write_json(json_path, output)
    md_path.write_text(
        _render_markdown(
            output["summary"],
            output["details"],
            output["run_configuration"]["modes"],
            output["relative_to_direct"],
            output["thresholds"],
            output["pricing"],
            output["corpus"],
            output["run_configuration"],
            output["cost_measurement"],
            output["phase_2_gate"],
            output.get("checkpoint_completeness"),
            output.get("target_comparisons"),
            output.get("decision_gate"),
        ),
        encoding="utf-8",
    )
    output["artifacts"] = {"json": str(json_path), "markdown": str(md_path)}


def _configuration_fingerprint(
    *,
    model_name: str | None,
    base_url: str,
    modes: list[str],
    case_ids: list[str],
    repetitions: int,
    debate_rounds: int,
    corpus_sha256: str,
    pricing_sha256: str | None,
) -> dict[str, Any]:
    return {
        "harness_version": _HARNESS_VERSION,
        "model": model_name,
        "provider_base_url_host": urlparse(base_url).hostname or "",
        "temperature": _BENCHMARK_TEMPERATURE,
        "modes": modes,
        "case_ids": case_ids,
        "repetitions": repetitions,
        "debate_rounds": debate_rounds,
        "corpus_sha256": corpus_sha256,
        "pricing_sha256": pricing_sha256,
        "prompt_versions": {
            "direct": DIRECT_PROMPT_VERSION,
            "agent_parliament": get_agent_parliament_prompt_versions(),
        },
        "scorer_version": CaseScore(case_id="", mode="").score_version,
    }


def _configuration_hash(fingerprint: dict[str, Any]) -> str:
    encoded = json.dumps(fingerprint, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _planned_records(corpus: list[dict[str, Any]], modes: list[str], repetitions: int) -> list[dict[str, Any]]:
    return [
        {
            "record_key": _record_key(case["id"], mode, repetition),
            "case_id": case["id"],
            "mode": mode,
            "repetition": repetition,
        }
        for case in corpus
        for mode in modes
        for repetition in range(1, repetitions + 1)
    ]


def run_benchmark(
    modes: list[str] | None = None,
    case_ids: list[str] | None = None,
    max_cases: int | None = None,
    output_dir: Path | None = None,
    debate_rounds: int = 1,
    corpus_path: Path | None = None,
    repetitions: int = 3,
    pricing_file: Path | None = None,
    provider_clients: dict[str, LLMClient] | None = None,
    checkpoint_path: Path | None = None,
    resume_checkpoint: Path | None = None,
    allow_external: bool = False,
) -> dict[str, Any]:
    run_started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    modes = modes or list(_LEGACY_MODES)
    invalid_modes = sorted(set(modes) - set(_VALID_MODES))
    if invalid_modes:
        raise ValueError(f"unsupported benchmark modes: {invalid_modes}")
    if repetitions < 1:
        raise ValueError("repetitions must be at least 1")
    benchmark_version = (
        _TARGET_BENCHMARK_VERSION
        if any(mode in _TARGET_MODES for mode in modes)
        else "lite-v1"
        if any(mode in _LITE_MODES for mode in modes)
        else _BENCHMARK_VERSION
    )

    corpus_file = Path(corpus_path) if corpus_path is not None else _CORPUS_PATH
    corpus = load_corpus(corpus_file)
    corpus_metadata = _corpus_metadata(corpus_file, corpus)
    if case_ids:
        corpus = [case for case in corpus if case["id"] in case_ids]
    if max_cases is not None:
        corpus = corpus[:max_cases]

    settings = get_settings()
    base_client = LLMClient(
        api_key=settings.api_key,
        base_url=settings.base_url,
        model=settings.model,
        timeout_seconds=settings.timeout_seconds,
    )
    external_blocker = _external_benchmark_blocker(
        settings,
        base_client,
        provider_clients=provider_clients,
        allow_external=allow_external,
    )
    if external_blocker:
        raise ValueError(
            f"benchmark blocked before external calls: {external_blocker}; "
            "provide a matching pricing file and confirm allow_external=True"
        )
    target_clients, target_provider_clients = _build_target_clients(
        settings, base_client, provider_clients, modes,
    )
    models = [settings.model] if settings.model else _DEFAULT_MODELS
    model_name = settings.model or getattr(base_client, "model", None)
    benchmark_models = sorted({
        model
        for mode in modes
        for model in (
            [_TARGET_MODEL_BY_MODE[mode][1]]
            if mode in _TARGET_MODEL_BY_MODE
            else list(role_preset_models().values())
            if mode in {"parliament_one_round", "parliament_auto"}
            else [model_name]
        )
        if model
    })
    pricing_path = Path(pricing_file) if pricing_file is not None else None
    pricing = load_pricing(pricing_path) if pricing_path is not None else None
    pricing_metadata = (
        _pricing_metadata_for_models(pricing, benchmark_models)
        if any(mode in _TARGET_MODES for mode in modes)
        else _pricing_metadata(pricing, model_name)
    )
    if (
        allow_external is not None
        and provider_clients is None
        and getattr(base_client, "model", None) == getattr(settings, "model", None)
        and _provider_host(base_client) not in _LOCAL_BENCHMARK_HOSTS
        and pricing_metadata is None
    ):
        raise ValueError(
            "benchmark blocked before external calls: matching pricing configuration is required"
        )
    config_fingerprint = _configuration_fingerprint(
        model_name=model_name,
        base_url=settings.base_url,
        modes=modes,
        case_ids=[case["id"] for case in corpus],
        repetitions=repetitions,
        debate_rounds=debate_rounds,
        corpus_sha256=corpus_metadata["sha256"],
        pricing_sha256=hashlib.sha256(pricing_path.read_bytes()).hexdigest() if pricing_path is not None else None,
    )
    config_hash = _configuration_hash(config_fingerprint)
    run_configuration = {
        "started_at": run_started_at,
        "model": model_name,
        "provider_host": _provider_host(base_client),
        "temperature": _BENCHMARK_TEMPERATURE,
        "modes": modes,
        "benchmark_profile": (
            "target-v1" if any(mode in _TARGET_MODES for mode in modes)
            else "lite-v1" if any(mode in _LITE_MODES for mode in modes)
            else "legacy"
        ),
        "benchmark_version": benchmark_version,
        "harness_version": _HARNESS_VERSION,
        "repetitions": repetitions,
        "debate_rounds": debate_rounds,
        "api_key_configured": bool(settings.api_key) or bool(target_provider_clients),
        "benchmark_models": benchmark_models,
        "corpus_sha256": corpus_metadata["sha256"],
        "corpus_case_count": len(corpus),
        "config_hash": config_hash,
    }
    planned_records = _planned_records(corpus, modes, repetitions)
    if output_dir is not None:
        output_dir.mkdir(parents=True, exist_ok=True)
    effective_checkpoint_path = (
        Path(resume_checkpoint)
        if resume_checkpoint is not None
        else Path(checkpoint_path)
        if checkpoint_path is not None
        else output_dir / ".checkpoint.json"
        if output_dir is not None
        else None
    )
    checkpoint: _CheckpointStore | None = None
    run_id = uuid.uuid4().hex
    if effective_checkpoint_path is not None:
        if resume_checkpoint is not None:
            checkpoint = _CheckpointStore.resume(effective_checkpoint_path, config_hash=config_hash)
        else:
            checkpoint = _CheckpointStore.create(
                effective_checkpoint_path,
                run_id=uuid.uuid4().hex,
                config_hash=config_hash,
                config_fingerprint=config_fingerprint,
                planned_records=planned_records,
            )
        run_id = checkpoint.manifest["run_id"]
        run_configuration["resume_metadata"] = checkpoint.manifest.get("resume_metadata", [])
    run_configuration["run_id"] = run_id
    raw_results: list[dict[str, Any]] = deepcopy(
        checkpoint.manifest["terminal_records"] if checkpoint is not None else []
    )
    blocked_reason: str | None = None
    consecutive_external_failure_signature: str | None = None
    consecutive_external_failure_count = 0

    try:
        for case in corpus:
            if blocked_reason:
                break
            for mode in modes:
                if blocked_reason:
                    break
                for repetition in range(1, repetitions + 1):
                    if blocked_reason:
                        break
                    record_key = _record_key(case["id"], mode, repetition)
                    if checkpoint is not None and record_key in checkpoint.terminal_keys:
                        continue
                    print(f"[{case['id']}] mode={mode} repetition={repetition}", flush=True)
                    started = time.monotonic()
                    started_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                    if checkpoint is not None:
                        checkpoint.start_record({
                            "run_id": run_id,
                            "config_hash": config_hash,
                            "record_key": record_key,
                            "case_id": case["id"],
                            "mode": mode,
                            "repetition": repetition,
                            "recorded_at": started_at,
                        })
                    audit = AttemptAudit(
                        on_change=checkpoint.update_active_attempts if checkpoint is not None else None,
                    )
                    tracked_providers = _tracked_provider_clients(
                        target_provider_clients if mode in {"parliament_one_round", "parliament_auto"} else provider_clients,
                        audit,
                        mode,
                        case["id"],
                        pricing,
                    )
                    selected_client = target_clients.get(mode, base_client)
                    if mode in {"parliament_one_round", "parliament_auto"}:
                        client = tracked_providers["deepseek"]
                    else:
                        client = AttemptTrackingClient(
                            selected_client,
                            audit,
                            mode=mode,
                            case_id=case["id"],
                            pricing=pricing,
                        )
                    evidence_pack = _case_evidence(case)
                    result_payload: dict[str, Any] = {}
                    try:
                        if mode == "direct" or mode in _TARGET_MODEL_BY_MODE:
                            result, latency_ms = _run_direct(client, case)
                        elif mode in {"parliament_one_round", "parliament_auto"}:
                            service_mode, service_rounds, service_max_rounds, role_models, role_providers = _target_plan(mode)
                            svc = AgentParliamentService(
                                client,
                                provider_clients=tracked_providers,
                                role_preset=DEFAULT_ROLE_PRESET_NAME,
                                transcript_root=(output_dir / "runs") if output_dir is not None else None,
                            )
                            result, latency_ms = _run_single(
                                svc,
                                case,
                                service_mode,
                                list(role_models.values()) if role_models else models,
                                service_rounds,
                                role_models=role_models,
                                role_providers=role_providers,
                                max_rounds=service_max_rounds,
                                evidence_pack=evidence_pack,
                            )
                        else:
                            svc = (
                                AgentParliamentService(client, provider_clients=tracked_providers)
                                if tracked_providers
                                else AgentParliamentService(client)
                            )
                            result, latency_ms = _run_single(
                                svc, case, mode, models, debate_rounds, evidence_pack=evidence_pack,
                            )
                        result_payload = result
                        snapshot = _result_snapshot(result)
                        result_status = str(result.get("status") or result.get("result_status") or "ok")
                        if result_status not in {"ok", "needs_review"}:
                            result_status = "needs_review"
                        score = score_case(case, snapshot, mode, latency_ms)
                        error = None
                        failure_stage = None
                        prompt_version = _prompt_version(result, mode)
                    except Exception as exc:
                        latency_ms = int((time.monotonic() - started) * 1000)
                        error = _redact_sensitive(exc)
                        score = score_error_case(case, mode, error or "benchmark execution failed", latency_ms=latency_ms)
                        failure_stage = getattr(exc, "failure_stage", "execution_error")
                        snapshot = _result_snapshot({}, failure_stage=failure_stage, error=error)
                        result_status = "failed"
                        prompt_version = DIRECT_PROMPT_VERSION if mode == "direct" or mode in _TARGET_MODEL_BY_MODE else benchmark_version

                    attempts = audit.records
                    structured_success = _is_structured_success(result_payload)
                    token_usage = _attempt_usage(attempts)
                    estimated_cost = _attempt_cost(attempts)
                    logical_call_units = _logical_call_units(attempts)
                    retry_attempts = sum(1 for attempt in attempts if attempt["attempt_index"] > 1)
                    timeout = any(
                        "timeout" in str(attempt.get("failure_stage", "")).lower()
                        for attempt in attempts
                    ) or "timeout" in str(failure_stage or "").lower()
                    error_classification = _classify_failure(
                        failure_stage,
                        error,
                        structured_success=structured_success,
                        quality_success=score.success,
                        result_status=result_status,
                        attempts=attempts,
                    )
                    record_model = getattr(client, "model", model_name)
                    completed_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
                    terminal_status = _terminal_status(
                        result_status,
                        score.success,
                        error_classification,
                    )
                    verifier_issue_count = _verifier_issue_count(snapshot)
                    degraded = result_status == "needs_review" or error_classification == "verifier_degraded"
                    failure_signature = _failure_signature(failure_stage, error, attempts)
                    if failure_signature:
                        if failure_signature == consecutive_external_failure_signature:
                            consecutive_external_failure_count += 1
                        else:
                            consecutive_external_failure_signature = failure_signature
                            consecutive_external_failure_count = 1
                    else:
                        consecutive_external_failure_signature = None
                        consecutive_external_failure_count = 0

                    record = {
                        "run_id": run_id,
                        "config_hash": config_hash,
                        "record_key": record_key,
                        "recorded_at": completed_at,
                        "started_at": started_at,
                        "completed_at": completed_at,
                        "case_id": case["id"],
                        "case_title": case["title"],
                        "input_kind": case["input_kind"],
                        "corpus_hash": corpus_metadata["sha256"],
                        "input": {
                            "input_kind": case["input_kind"],
                            "input_text": case["input_text"],
                            "contextual_memory": case.get("contextual_memory", ""),
                            "evidence_pack": evidence_pack,
                        },
                        "mode": mode,
                        "repetition": repetition,
                        "model": record_model,
                        "provider": _provider_host(client),
                        "benchmark_models": benchmark_models,
                        "temperature": _BENCHMARK_TEMPERATURE,
                        "prompt_version": prompt_version,
                        "benchmark_version": benchmark_version,
                        "harness_version": _HARNESS_VERSION,
                        "scorer_version": score.score_version,
                        "status": terminal_status,
                        "success": score.success,
                        "structured_success": structured_success,
                        "critical_miss": bool(score.critical_miss_count),
                        "needs_review": result_status == "needs_review",
                        "degraded": degraded,
                        "verifier_issue_count": verifier_issue_count,
                        "timeout": timeout,
                        "error_class": error_classification,
                        "error_classification": error_classification,
                        "error_message_redacted": error,
                        "result_status": result_status,
                        "coverage": score.coverage_rate,
                        "must_fix_count": score.must_fix_count,
                        "follow_up_count": score.follow_up_count,
                        "latency_ms": latency_ms,
                        "token_usage": token_usage,
                        "prompt_tokens": token_usage.get("prompt_tokens") if token_usage else None,
                        "completion_tokens": token_usage.get("completion_tokens") if token_usage else None,
                        "total_tokens": token_usage.get("total_tokens") if token_usage else None,
                        "estimated_cost": estimated_cost,
                        "cost_status": "available" if estimated_cost is not None else "blocked",
                        "pricing": pricing_metadata,
                        "logical_call_units": logical_call_units,
                        "actual_attempts": audit.actual_attempts,
                        "total_calls": audit.actual_attempts,
                        "retry_attempts": retry_attempts,
                        "retry_count": retry_attempts,
                        "attempts": attempts,
                        "error": error,
                        "failure_stage": failure_stage,
                        "is_high_risk": case.get("risk_level") == "high",
                        "score": score.__dict__,
                        "trace": snapshot.get("trace", {}),
                        "result": _report_result_snapshot(snapshot),
                    }
                    raw_results.append(record)
                    if checkpoint is not None:
                        checkpoint.finish_record(record)
                    if failure_signature in {"http_401", "http_402", "http_403", "budget_exhausted"}:
                        blocked_reason = (
                            f"benchmark stopped after non-retryable external failure: {failure_signature}"
                        )
                    elif consecutive_external_failure_count >= _MAX_CONSECUTIVE_EXTERNAL_FAILURES:
                        blocked_reason = (
                            f"benchmark stopped after {consecutive_external_failure_count} consecutive "
                            f"external failures of type {consecutive_external_failure_signature}"
                        )
                    if blocked_reason and checkpoint is not None:
                        checkpoint.manifest["blocked_reason"] = blocked_reason
                        checkpoint.save()

        run_configuration["execution_status"] = "blocked" if blocked_reason else "complete"
        run_configuration["blocked_reason"] = blocked_reason
    except BaseException:
        run_configuration["execution_status"] = "partial"
        run_configuration["blocked_reason"] = blocked_reason
        if checkpoint is not None and output_dir is not None:
            partial_output = _build_output(
                raw_results=raw_results,
                modes=modes,
                pricing_metadata=pricing_metadata,
                corpus_metadata=corpus_metadata,
                run_configuration=run_configuration,
                checkpoint_completeness=checkpoint.completeness(),
                blocked_reason=blocked_reason,
                benchmark_version=benchmark_version,
            )
            artifact_model = "dual-model-target" if any(mode in _TARGET_MODES for mode in modes) else model_name or "unknown-model"
            _write_artifacts(partial_output, output_dir=output_dir, model_name=artifact_model, partial=True)
        raise

    checkpoint_completeness = checkpoint.completeness() if checkpoint is not None else None
    output = _build_output(
        raw_results=raw_results,
        modes=modes,
        pricing_metadata=pricing_metadata,
        corpus_metadata=corpus_metadata,
        run_configuration=run_configuration,
        checkpoint_completeness=checkpoint_completeness,
        blocked_reason=blocked_reason,
        benchmark_version=benchmark_version,
    )
    if output_dir is not None:
        artifact_model = "dual-model-target" if any(mode in _TARGET_MODES for mode in modes) else model_name or "unknown-model"
        _write_artifacts(output, output_dir=output_dir, model_name=artifact_model, partial=output["partial"])
        print(f"JSON: {output['artifacts']['json']}")
        print(f"Markdown: {output['artifacts']['markdown']}")
    return output


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Agent Parliament Benchmark Runner")
    parser.add_argument("--profile", choices=("legacy", "target-v1"), default="legacy")
    parser.add_argument("--modes", nargs="+", choices=_VALID_MODES, default=None)
    parser.add_argument("--case", dest="cases", nargs="+", help="Run only specified case IDs")
    parser.add_argument("--output-dir", default="benchmark_output")
    parser.add_argument("--max-cases", type=int, default=None)
    parser.add_argument("--debate-rounds", type=int, default=1)
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--pricing-file", type=Path, default=None)
    parser.add_argument("--corpus-file", type=Path, default=None)
    parser.add_argument("--resume-checkpoint", type=Path, default=None)
    parser.add_argument("--allow-external", action="store_true")
    args = parser.parse_args()

    run_benchmark(
        modes=args.modes or (list(_TARGET_MODES) if args.profile == "target-v1" else list(_LEGACY_MODES)),
        case_ids=args.cases,
        max_cases=args.max_cases,
        output_dir=Path(args.output_dir),
        debate_rounds=args.debate_rounds,
        repetitions=args.repetitions,
        pricing_file=args.pricing_file,
        corpus_path=args.corpus_file,
        resume_checkpoint=args.resume_checkpoint,
        allow_external=args.allow_external,
    )


if __name__ == "__main__":
    main()
