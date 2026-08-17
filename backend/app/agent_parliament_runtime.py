from __future__ import annotations

import time
from typing import Any, Iterator

from .agent_parliament_analysis import AgentParliamentAnalysisMixin
from .agent_parliament_common import RequestBudgetExceededError, _AP_REQUEST_BUDGET_SECONDS
from .agent_parliament_execution import AgentParliamentExecutionMixin
from .agent_parliament_protocol import DEFAULT_ROLE_PRESET_NAME, TranscriptWriter
from .agent_parliament_results import AgentParliamentResultMixin
from .routing_config import LITE_MODES, LITE_REQUEST_BUDGET_SECONDS
from .service_common import StreamEvent

class AgentParliamentService(AgentParliamentAnalysisMixin, AgentParliamentExecutionMixin, AgentParliamentResultMixin):
    """Legacy Parliament pipeline plus the bounded default Parliament Lite path."""

    def _should_use_lite(self, requested_mode: str, effective_mode: str) -> bool:
        return effective_mode in LITE_MODES

    @staticmethod
    def _legacy_mode_for_auto(effective_mode: str) -> str:
        return {"fast": "simple", "standard": "compare", "risk": "parliament"}.get(
            effective_mode, effective_mode
        )

    def run(
        self,
        input_kind: str,
        input_text: str,
        contextual_memory: str,
        models: list[str],
        debate_rounds: int,
        role_models: dict[str, str] | None = None,
        role_providers: dict[str, str] | None = None,
        evidence_pack: str = "",
        mode: str = "auto",
        max_roles: int | None = None,
        max_rounds: int | None = None,
    ) -> dict:
        t0 = time.monotonic()
        deadline = t0 + _AP_REQUEST_BUDGET_SECONDS
        role_models = role_models or {}
        role_providers = role_providers or {}
        transcript = TranscriptWriter(self.transcript_root)

        effective_mode, requested_mode, route_reason, effective_rounds, budget_applied, downgrade_reason = (
            self._decide_execution_plan(
                input_kind, input_text, contextual_memory, mode, debate_rounds, max_roles, max_rounds,
            )
        )

        if self._should_use_lite(requested_mode, effective_mode):
            lite_deadline = min(
                deadline,
                t0 + LITE_REQUEST_BUDGET_SECONDS[effective_mode],
            )
            roles = self._run_lite(
                input_kind,
                input_text,
                contextual_memory,
                models,
                effective_mode,
                role_models,
                role_providers,
                evidence_pack,
                deadline=lite_deadline,
                transcript=transcript,
            )
            latency_ms = int((time.monotonic() - t0) * 1000)
            data = self._assemble_lite_result(
                input_kind,
                input_text,
                evidence_pack,
                models,
                effective_mode,
                requested_mode,
                route_reason,
                budget_applied,
                downgrade_reason,
                latency_ms,
                roles,
            )
            return data.model_dump()

        if effective_mode in LITE_MODES:
            effective_mode = self._legacy_mode_for_auto(effective_mode)
            effective_rounds = 2 if effective_mode == "parliament" else 1

        roles = self._run_roles(
            input_kind, input_text, contextual_memory, models,
            effective_mode, effective_rounds, role_models, role_providers, evidence_pack,
            deadline=deadline,
            transcript=transcript,
        )

        latency_ms = int((time.monotonic() - t0) * 1000)

        data = self._assemble_result(
            input_kind, input_text, evidence_pack, models,
            effective_mode, requested_mode, route_reason, effective_rounds,
            budget_applied, downgrade_reason, latency_ms, roles,
        )
        return data.model_dump()

    def run_stream(
        self,
        input_kind: str,
        input_text: str,
        contextual_memory: str,
        models: list[str],
        debate_rounds: int,
        role_models: dict[str, str] | None = None,
        role_providers: dict[str, str] | None = None,
        evidence_pack: str = "",
        mode: str = "auto",
        max_roles: int | None = None,
        max_rounds: int | None = None,
    ) -> Iterator[StreamEvent]:
        """角色级流式版本的 run()：事件序列 start -> *_done(仅已执行角色) -> final / error。
        最终结果结构与 run() 完全一致，中间只是多了角色完成事件。
        """
        role_gen: Iterator[tuple[str, dict[str, Any]]] | None = None
        yield StreamEvent("start", {"success": True})
        try:
            t0 = time.monotonic()
            deadline = t0 + _AP_REQUEST_BUDGET_SECONDS
            role_models = role_models or {}
            role_providers = role_providers or {}
            transcript = TranscriptWriter(self.transcript_root)

            effective_mode, requested_mode, route_reason, effective_rounds, budget_applied, downgrade_reason = (
                self._decide_execution_plan(
                    input_kind, input_text, contextual_memory, mode, debate_rounds, max_roles, max_rounds,
                )
            )

            if self._should_use_lite(requested_mode, effective_mode):
                yield StreamEvent(
                    "stage",
                    {
                        "name": "lite_analysis",
                        "label": (
                            "正在分析问题"
                            if effective_mode == "fast"
                            else "正在检查风险"
                            if effective_mode == "risk"
                            else "正在比较两个方案"
                        ),
                        "status": "started",
                    },
                )
                lite_deadline = min(
                    deadline,
                    t0 + LITE_REQUEST_BUDGET_SECONDS[effective_mode],
                )
                roles = self._run_lite(
                    input_kind,
                    input_text,
                    contextual_memory,
                    models,
                    effective_mode,
                    role_models,
                    role_providers,
                    evidence_pack,
                    deadline=lite_deadline,
                    transcript=transcript,
                )
                latency_ms = int((time.monotonic() - t0) * 1000)
                data = self._assemble_lite_result(
                    input_kind,
                    input_text,
                    evidence_pack,
                    models,
                    effective_mode,
                    requested_mode,
                    route_reason,
                    budget_applied,
                    downgrade_reason,
                    latency_ms,
                    roles,
                )
                yield StreamEvent("final", data.model_dump())
                return

            if effective_mode in LITE_MODES:
                effective_mode = self._legacy_mode_for_auto(effective_mode)
                effective_rounds = 2 if effective_mode == "parliament" else 1

            role_gen = self._run_roles_stream(
                input_kind, input_text, contextual_memory, models,
                effective_mode, effective_rounds, role_models, role_providers, evidence_pack,
                deadline=deadline,
                transcript=transcript,
            )
            roles: dict[str, Any]
            while True:
                try:
                    event_type, payload = next(role_gen)
                except StopIteration as exc:
                    roles = exc.value
                    break
                yield StreamEvent(event_type, payload)

            latency_ms = int((time.monotonic() - t0) * 1000)

            data = self._assemble_result(
                input_kind, input_text, evidence_pack, models,
                effective_mode, requested_mode, route_reason, effective_rounds,
                budget_applied, downgrade_reason, latency_ms, roles,
            )
            yield StreamEvent("final", data.model_dump())
        except GeneratorExit:
            raise
        except RequestBudgetExceededError as exc:
            yield StreamEvent("error", {"success": False, "code": "timeout_error", "error": str(exc)})
        except Exception as exc:
            yield StreamEvent("error", {"success": False, "error": str(exc)})
        finally:
            if role_gen is not None:
                role_gen.close()
