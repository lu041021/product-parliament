from __future__ import annotations

import json
import re
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal


RoleName = Literal[
    "planner",
    "solver_conservative",
    "solver_ambitious",
    "critic",
    "judge",
    "verifier",
]

DEFAULT_ROLE_PRESET_NAME = "default-parliament-v1"


@dataclass(frozen=True)
class RolePreset:
    role: RoleName
    label: str
    default_model: str
    max_tokens: int | None
    focus: str


DEFAULT_ROLE_PRESET: tuple[RolePreset, ...] = (
    RolePreset("planner", "Planner", "deepseek-v4-flash", 1200, "extract constraints and evaluation criteria"),
    RolePreset("solver_conservative", "Conservative Solver", "deepseek-v4-flash", 1800, "prefer low-risk executable plans"),
    RolePreset("solver_ambitious", "Ambitious Solver", "gpt-5.4-mini", 2000, "explore higher-upside alternatives"),
    RolePreset("critic", "Critic", "deepseek-v4-flash", 1400, "find conflicts, omissions, and shared blind spots"),
    RolePreset("judge", "Judge", "gpt-5.4-mini", 6144, "make evidence-linked decisions"),
    RolePreset("verifier", "Verifier", "deepseek-v4-flash", 1000, "check structure and constraint coverage"),
)

ROLE_PRESET_BY_NAME = {item.role: item for item in DEFAULT_ROLE_PRESET}

LITE_ROLE_MAX_TOKENS = {
    "planner": 800,
    "solver_conservative": 1000,
    "solver_ambitious": 1000,
    "judge": 1400,
    "verifier": 800,
}


@dataclass(frozen=True)
class ProviderAdapter:
    """Thin adapter that keeps provider selection separate from role logic."""

    name: str
    client: Any

    @property
    def default_model(self) -> str:
        return str(getattr(self.client, "model", ""))


def role_preset_models() -> dict[str, str]:
    return {item.role: item.default_model for item in DEFAULT_ROLE_PRESET}


def role_preset_limits() -> dict[str, int]:
    return {
        item.role: item.max_tokens
        for item in DEFAULT_ROLE_PRESET
        if item.max_tokens is not None
    }


class DebateStateMachine:
    """Small finite-state guard for the fixed Parliament protocol."""

    _TRANSITIONS: dict[str, set[str]] = {
        "idle": {"planner"},
        "planner": {"solver_conservative"},
        "solver_conservative": {"solver_ambitious", "critic", "judge"},
        "solver_ambitious": {"critic", "judge"},
        "critic": {"solver_conservative", "judge"},
        "judge": {"verifier", "done"},
        "verifier": {"done"},
        "done": set(),
    }

    def __init__(self) -> None:
        self.state = "idle"

    def transition(self, next_state: str) -> None:
        allowed = self._TRANSITIONS.get(self.state, set())
        if next_state not in allowed:
            raise ValueError(f"invalid debate transition: {self.state} -> {next_state}")
        self.state = next_state


class TranscriptWriter:
    """Append-only, one-record-per-attempt transcript writer."""

    def __init__(self, runs_root: Path | None, run_id: str | None = None) -> None:
        self.run_id = run_id or uuid.uuid4().hex
        self.path: Path | None = None
        self._lock = threading.Lock()
        if runs_root is not None:
            run_dir = Path(runs_root) / self.run_id
            run_dir.mkdir(parents=True, exist_ok=True)
            self.path = run_dir / "transcript.jsonl"

    @property
    def path_string(self) -> str:
        return str(self.path) if self.path is not None else ""

    def append(
        self,
        *,
        round_number: int,
        role: str,
        model: str,
        prompt: str,
        response: str = "",
        usage: dict[str, int] | None = None,
        latency_ms: int = 0,
        status: str = "ok",
        error: str = "",
        logical_call: str = "",
        include_content: bool = False,
    ) -> None:
        if self.path is None:
            return
        record: dict[str, Any] = {
            "run_id": self.run_id,
            "round": round_number,
            "role": role,
            "model": model,
            "usage": usage or {},
            "latency_ms": max(0, int(latency_ms)),
            "status": status,
        }
        if error:
            record["error"] = error
        if logical_call:
            record["logical_call"] = logical_call
        if include_content:
            record["prompt"] = prompt[:2000]
            record["response"] = response[:4000]
        record["recorded_at"] = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n")


def transcript_round(logical_call: str, default: int = 1) -> int:
    match = re.search(r"_r(\d+)(?:$|_)", logical_call)
    return int(match.group(1)) if match else default


def quality_gate_errors(
    *,
    constraint_ids: list[str],
    decisions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Validate final constraint disposition without making another LLM call."""

    errors: list[dict[str, Any]] = []
    seen: dict[str, int] = {item: 0 for item in constraint_ids if item}
    for index, decision in enumerate(decisions):
        refs = decision.get("constraint_ids") or []
        for constraint_id in refs:
            if constraint_id in seen:
                seen[constraint_id] += 1
        status = decision.get("status")
        if status not in {"adopted", "rejected", "pending"}:
            errors.append({"code": "invalid_decision_status", "index": index, "status": status})
        if status == "adopted" and not str(decision.get("action", "")).strip():
            errors.append({"code": "adopted_missing_action", "index": index})
        if status in {"rejected", "pending"} and not str(decision.get("reason", "")).strip():
            errors.append({"code": f"{status}_missing_reason", "index": index})
        if not (decision.get("claim_ids") or decision.get("finding_ids")):
            errors.append({"code": "decision_missing_evidence_refs", "index": index})

    for constraint_id, count in seen.items():
        if count == 0:
            errors.append({"code": "constraint_not_handled", "id": constraint_id})
        elif count > 1:
            errors.append({"code": "constraint_handled_multiple_times", "id": constraint_id, "count": count})
    return errors
