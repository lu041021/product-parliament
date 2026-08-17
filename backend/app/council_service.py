from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Iterator

from pydantic import ValidationError

from .agent_parliament_service import AgentParliamentService
from .llm_client import ChatMessage, LLMClient, LLMClientError, extract_json_candidate
from .prompts import (
    COUNCIL_EXECUTION_MODE,
    build_council_architect_prompt,
    build_council_judge_prompt,
    build_council_product_owner_prompt,
    build_council_task_planner_prompt,
    build_council_user_advocate_prompt,
    build_idea_to_spec_prompt,
    build_prd_to_tech_plan_prompt,
    build_release_review_prompt,
    build_review_code_change_prompt,
    build_spec_to_tasks_prompt,
    build_task_to_coding_prompt_prompt,
    build_test_checklist_prompt,
    get_council_prompt_versions,
)
from .schemas import (
    CouncilJudgeDecision,
    CouncilRoleOpinion,
    CouncilTaskPlannerOpinion,
    IdeaToSpecData,
    ReleaseReviewData,
    ReviewCodeChangeData,
    SpecToTasksData,
    TaskToCodingPromptData,
    TechPlanData,
    TestChecklistData,
)
from .service_common import GenerationResult, ParliamentServiceError, StreamEvent, T, _truncate

class ParliamentService:
    def __init__(
        self,
        client: LLMClient,
        provider_clients: dict[str, LLMClient] | None = None,
        *,
        role_preset: str | None = None,
        transcript_root=None,
    ) -> None:
        self.client = client
        self.provider_clients = provider_clients or {}
        self.role_preset = role_preset
        self.transcript_root = transcript_root

    def _call_json(
        self,
        prompt_builder: Callable[[], str],
        model: type[T],
        stream: bool = False,
    ) -> GenerationResult | Iterator[StreamEvent]:
        messages = [
            ChatMessage(role="system", content="你是 Product Parliament 的结构化输出引擎，只输出合法 JSON。"),
            ChatMessage(role="user", content=prompt_builder()),
        ]

        if stream:
            return self._stream_events(messages, model)

        return self._complete_and_parse(messages, model)

    def _complete_and_parse(self, messages: list[ChatMessage], model: type[T]) -> GenerationResult:
        last_error: ParliamentServiceError | None = None
        for attempt in range(2):
            result = self.client.complete_text(messages)
            try:
                return self._parse_model(result.content, model)
            except ParliamentServiceError as exc:
                last_error = exc
                if attempt == 0:
                    continue
        if last_error is not None:
            raise last_error
        raise ParliamentServiceError("AI 返回内容不是可解析的 JSON")

    def _stream_events(
        self,
        messages: list[ChatMessage],
        model: type[T],
    ) -> Iterator[StreamEvent]:
        accumulated = ""
        yield StreamEvent("start", {"success": True})
        try:
            for chunk in self.client.stream_text(messages):
                accumulated += chunk
                yield StreamEvent("delta", {"chunk": chunk, "accumulated": accumulated})
            try:
                parsed = self._parse_model(accumulated, model)
            except ParliamentServiceError:
                parsed = self._complete_and_parse(messages, model)
            yield StreamEvent("final", parsed.data)
        except (LLMClientError, ParliamentServiceError) as exc:
            yield StreamEvent("error", {"success": False, "error": str(exc)})
        except Exception as exc:
            yield StreamEvent("error", {"success": False, "error": str(exc)})

    def _parse_model(self, text: str, model: type[T]) -> GenerationResult:
        candidate = extract_json_candidate(text)
        try:
            payload = json.loads(candidate)
            parsed = model.model_validate(payload)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ParliamentServiceError("AI 返回内容不是可解析的 JSON") from exc

        data = parsed.model_dump()
        markdown = self._pick_markdown(data)
        next_action = str(data.get("next_action", ""))
        return GenerationResult(data=data, markdown=markdown, next_action=next_action, raw_text=text)

    @staticmethod
    def _resolve_council_input(idea: str, prd: str, tech_plan: str, task: str) -> tuple[str, str]:
        candidates = [("idea", idea), ("prd", prd), ("tech_plan", tech_plan), ("task", task)]
        normalized = [(kind, value.strip()) for kind, value in candidates if value and value.strip()]
        if not normalized:
            raise ParliamentServiceError("council input is required")
        if len(normalized) > 1:
            raise ParliamentServiceError("provide exactly one of idea, prd, tech_plan, task")
        return normalized[0]


    @staticmethod
    def _render_council_markdown(data: dict[str, Any]) -> str:
        judge = data.get("judge", {}) if isinstance(data.get("judge"), dict) else {}
        product_owner = data.get("product_owner", {}) if isinstance(data.get("product_owner"), dict) else {}
        user_advocate = data.get("user_advocate", {}) if isinstance(data.get("user_advocate"), dict) else {}
        architect = data.get("architect", {}) if isinstance(data.get("architect"), dict) else {}
        task_planner = data.get("task_planner", {}) if isinstance(data.get("task_planner"), dict) else {}

        def render_list(title: str, items: list[str]) -> str:
            if not items:
                return f"### {title}\n- 无"
            return "\n".join([f"### {title}", *[f"- {item}" for item in items]])

        blocks = [
            "# 议会流结果",
            f"## 输入摘要\n{data.get('input_summary', '').strip() or '无'}",
            f"## Product Owner\n{product_owner.get('summary', '')}\n\n建议：{product_owner.get('recommendation', '')}",
            render_list("Product Owner 风险", product_owner.get("risks", [])),
            f"## User Advocate\n{user_advocate.get('summary', '')}\n\n建议：{user_advocate.get('recommendation', '')}",
            render_list("User Advocate 风险", user_advocate.get("risks", [])),
            f"## Architect\n{architect.get('summary', '')}\n\n建议：{architect.get('recommendation', '')}",
            render_list("Architect 风险", architect.get("risks", [])),
            f"## Task Planner\n{task_planner.get('summary', '')}\n\n建议：{task_planner.get('recommendation', '')}",
            render_list("Task Planner MVP 任务", task_planner.get("mvp_tasks", [])),
            "## Judge 裁决\n"
            + str(judge.get("conclusion", "")).strip()
            + (f"\n\n采纳理由：{judge.get('adopted_rationale', '').strip()}" if judge.get("adopted_rationale") else ""),
            render_list("Judge 分歧点", judge.get("disagreements", [])),
            render_list("Judge 风险", judge.get("risks", [])),
            render_list("Judge 推荐顺序", judge.get("recommended_order", [])),
            render_list("Judge 下一步", judge.get("next_steps", [])),
        ]
        return "\n\n".join(block for block in blocks if block.strip())

    def council_flow(
        self,
        idea: str,
        prd: str,
        tech_plan: str,
        task: str,
        contextual_memory: str,
        stream: bool = False,
    ):
        input_kind, input_text = self._resolve_council_input(idea, prd, tech_plan, task)

        if stream:
            return self._stream_council_flow(input_kind, input_text, contextual_memory)

        product_owner = self._call_json(
            lambda: build_council_product_owner_prompt(input_kind, input_text, contextual_memory),
            CouncilRoleOpinion,
        )
        user_advocate = self._call_json(
            lambda: build_council_user_advocate_prompt(input_kind, input_text, contextual_memory),
            CouncilRoleOpinion,
        )
        architect = self._call_json(
            lambda: build_council_architect_prompt(input_kind, input_text, contextual_memory),
            CouncilRoleOpinion,
        )
        task_planner = self._call_json(
            lambda: build_council_task_planner_prompt(input_kind, input_text, contextual_memory),
            CouncilTaskPlannerOpinion,
        )
        judge = self._call_json(
            lambda: build_council_judge_prompt(
                input_kind,
                input_text,
                contextual_memory,
                product_owner.data,
                user_advocate.data,
                architect.data,
                task_planner.data,
            ),
            CouncilJudgeDecision,
        )

        data = {
            "input_kind": input_kind,
            "input_summary": _truncate(input_text),
            "product_owner": product_owner.data,
            "user_advocate": user_advocate.data,
            "architect": architect.data,
            "task_planner": task_planner.data,
            "judge": judge.data,
            "trace": {
                "execution_mode": COUNCIL_EXECUTION_MODE,
                "role_order": ["product_owner", "user_advocate", "architect", "task_planner", "judge"],
                "prompt_versions": get_council_prompt_versions(),
                "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            },
            "next_action": judge.next_action,
        }
        data["council_markdown"] = self._render_council_markdown(data)
        return GenerationResult(data=data, markdown=data["council_markdown"], next_action=judge.next_action, raw_text="")

    def _stream_council_flow(self, input_kind: str, input_text: str, contextual_memory: str) -> Iterator[StreamEvent]:
        accumulated = ""
        yield StreamEvent("start", {"success": True})
        try:
            product_owner = self._complete_and_parse(
                [
                    ChatMessage(role="system", content="你是 Product Parliament 的结构化输出引擎，只输出合法 JSON。"),
                    ChatMessage(role="user", content=build_council_product_owner_prompt(input_kind, input_text, contextual_memory)),
                ],
                CouncilRoleOpinion,
            )
            accumulated += f"## Product Owner\n{product_owner.data['summary']}\n\n"
            yield StreamEvent("delta", {"chunk": accumulated, "accumulated": accumulated})

            user_advocate = self._complete_and_parse(
                [
                    ChatMessage(role="system", content="你是 Product Parliament 的结构化输出引擎，只输出合法 JSON。"),
                    ChatMessage(role="user", content=build_council_user_advocate_prompt(input_kind, input_text, contextual_memory)),
                ],
                CouncilRoleOpinion,
            )
            accumulated += f"## User Advocate\n{user_advocate.data['summary']}\n\n"
            yield StreamEvent("delta", {"chunk": accumulated, "accumulated": accumulated})

            architect = self._complete_and_parse(
                [
                    ChatMessage(role="system", content="你是 Product Parliament 的结构化输出引擎，只输出合法 JSON。"),
                    ChatMessage(role="user", content=build_council_architect_prompt(input_kind, input_text, contextual_memory)),
                ],
                CouncilRoleOpinion,
            )
            accumulated += f"## Architect\n{architect.data['summary']}\n\n"
            yield StreamEvent("delta", {"chunk": accumulated, "accumulated": accumulated})

            task_planner = self._complete_and_parse(
                [
                    ChatMessage(role="system", content="你是 Product Parliament 的结构化输出引擎，只输出合法 JSON。"),
                    ChatMessage(role="user", content=build_council_task_planner_prompt(input_kind, input_text, contextual_memory)),
                ],
                CouncilTaskPlannerOpinion,
            )
            accumulated += f"## Task Planner\n{task_planner.data['summary']}\n\n"
            yield StreamEvent("delta", {"chunk": accumulated, "accumulated": accumulated})

            judge = self._complete_and_parse(
                [
                    ChatMessage(role="system", content="你是 Product Parliament 的结构化输出引擎，只输出合法 JSON。"),
                    ChatMessage(
                        role="user",
                        content=build_council_judge_prompt(
                            input_kind,
                            input_text,
                            contextual_memory,
                            product_owner.data,
                            user_advocate.data,
                            architect.data,
                            task_planner.data,
                        ),
                    ),
                ],
                CouncilJudgeDecision,
            )
            data = {
                "input_kind": input_kind,
                "input_summary": _truncate(input_text),
                "product_owner": product_owner.data,
                "user_advocate": user_advocate.data,
                "architect": architect.data,
                "task_planner": task_planner.data,
                "judge": judge.data,
                "trace": {
                    "execution_mode": COUNCIL_EXECUTION_MODE,
                    "role_order": ["product_owner", "user_advocate", "architect", "task_planner", "judge"],
                    "prompt_versions": get_council_prompt_versions(),
                    "generated_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
                },
                "next_action": judge.next_action,
            }
            data["council_markdown"] = self._render_council_markdown(data)
            yield StreamEvent("final", data)
        except (LLMClientError, ParliamentServiceError) as exc:
            yield StreamEvent("error", {"success": False, "error": str(exc)})
        except Exception as exc:
            yield StreamEvent("error", {"success": False, "error": str(exc)})

    @staticmethod
    def _pick_markdown(data: dict[str, Any]) -> str:
        for key in (
            "markdown",
            "prd_markdown",
            "technical_plan_markdown",
            "council_markdown",
            "coding_prompt",
            "conclusion",
            "summary",
        ):
            value = data.get(key)
            if isinstance(value, str) and value.strip():
                return value
        tasks = data.get("tasks")
        if isinstance(tasks, list) and tasks:
            lines: list[str] = []
            for task in tasks:
                if not isinstance(task, dict):
                    continue
                title = task.get("title", "")
                goal = task.get("goal", "")
                lines.append(f"- {title}: {goal}".strip())
            if lines:
                return "\n".join(lines)
        return ""

    def idea_to_spec(self, idea: str, product_memory: str, stream: bool = False):
        prompt = lambda: build_idea_to_spec_prompt(idea, product_memory)
        result = self._call_json(prompt, IdeaToSpecData, stream=stream)
        return result

    def prd_to_tech_plan(self, prd: str, product_memory: str, stream: bool = False):
        prompt = lambda: build_prd_to_tech_plan_prompt(prd, product_memory)
        result = self._call_json(prompt, TechPlanData, stream=stream)
        return result

    def spec_to_tasks(self, prd: str, product_memory: str, stream: bool = False):
        prompt = lambda: build_spec_to_tasks_prompt(prd, product_memory)
        result = self._call_json(prompt, SpecToTasksData, stream=stream)
        return result

    def task_to_coding_prompt(
        self,
        task: str,
        product_memory: str,
        related_files: list[str],
        stream: bool = False,
    ):
        prompt = lambda: build_task_to_coding_prompt_prompt(task, product_memory, related_files)
        result = self._call_json(prompt, TaskToCodingPromptData, stream=stream)
        return result

    def review_code_change(
        self,
        original_task: str,
        acceptance_criteria: list[str],
        diff_or_code: str,
        product_memory: str = "",
        stream: bool = False,
    ):
        prompt = lambda: build_review_code_change_prompt(
            original_task, acceptance_criteria, diff_or_code, product_memory,
        )
        result = self._call_json(prompt, ReviewCodeChangeData, stream=stream)
        return result

    def test_checklist(
        self,
        feature_name: str,
        prd: str,
        tasks: str,
        change_summary: str,
        product_memory: str,
        stream: bool = False,
    ):
        prompt = lambda: build_test_checklist_prompt(
            feature_name,
            prd,
            tasks,
            change_summary,
            product_memory,
        )
        result = self._call_json(prompt, TestChecklistData, stream=stream)
        return result

    def release_review(
        self,
        feature_name: str,
        completed_work: str,
        pending_work: str,
        known_issues: str,
        next_suggestions: str,
        qa_checklist: str,
        review_summary: str,
        product_memory: str,
        stream: bool = False,
    ):
        prompt = lambda: build_release_review_prompt(
            feature_name,
            completed_work,
            pending_work,
            known_issues,
            next_suggestions,
            qa_checklist,
            review_summary,
            product_memory,
        )
        result = self._call_json(prompt, ReleaseReviewData, stream=stream)
        return result

    def agent_parliament_run(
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
        ap = AgentParliamentService(
            self.client,
            provider_clients=self.provider_clients,
            role_preset=self.role_preset,
            transcript_root=self.transcript_root,
        )
        return ap.run(
            input_kind=input_kind,
            input_text=input_text,
            contextual_memory=contextual_memory,
            models=models,
            debate_rounds=debate_rounds,
            role_models=role_models,
            role_providers=role_providers,
            evidence_pack=evidence_pack,
            mode=mode,
            max_roles=max_roles,
            max_rounds=max_rounds,
        )
    def agent_parliament_run_stream(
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
    ):
        ap = AgentParliamentService(
            self.client,
            provider_clients=self.provider_clients,
            role_preset=self.role_preset,
            transcript_root=self.transcript_root,
        )
        return ap.run_stream(
            input_kind=input_kind,
            input_text=input_text,
            contextual_memory=contextual_memory,
            models=models,
            debate_rounds=debate_rounds,
            role_models=role_models,
            role_providers=role_providers,
            evidence_pack=evidence_pack,
            mode=mode,
            max_roles=max_roles,
            max_rounds=max_rounds,
        )
