from __future__ import annotations

import json
from typing import Any

from app.llm_client import ChatMessage, LLMClient, extract_json_candidate


DIRECT_PROMPT_VERSION = "benchmark-direct-v2"


class DirectResponseError(ValueError):
    def __init__(self, message: str, *, failure_stage: str = "format_validation") -> None:
        self.failure_stage = failure_stage
        super().__init__(message)


def _parse_direct_response(content: str) -> dict[str, Any]:
    try:
        payload = json.loads(extract_json_candidate(content))
    except json.JSONDecodeError as exc:
        raise DirectResponseError("direct response is not valid JSON", failure_stage="json_parse") from exc
    if not isinstance(payload, dict):
        raise DirectResponseError("direct response must be a JSON object")
    expected_fields = {"final_answer", "next_steps", "needs_more_information"}
    if set(payload) != expected_fields:
        raise DirectResponseError("direct response must contain exactly the unified fields")
    final_answer = payload.get("final_answer")
    next_steps = payload.get("next_steps")
    needs_more_information = payload.get("needs_more_information")
    if not isinstance(final_answer, str):
        raise DirectResponseError("direct response final_answer must be a string")
    if not isinstance(next_steps, list) or not all(isinstance(item, str) for item in next_steps):
        raise DirectResponseError("direct response next_steps must be a list of strings")
    if not isinstance(needs_more_information, list) or not all(isinstance(item, str) for item in needs_more_information):
        raise DirectResponseError("direct response needs_more_information must be a list of strings")
    return {
        "final_answer": final_answer,
        "next_steps": next_steps,
        "needs_more_information": needs_more_information,
    }


def run_direct(client: LLMClient, case: dict[str, Any]) -> dict[str, Any]:
    """Run exactly one baseline completion without invoking Agent Parliament."""
    input_kind = str(case.get("input_kind", "idea"))
    evidence_pack = str(
        case.get("evidence_pack")
        or case.get("project_evidence")
        or case.get("project_context")
        or ""
    )
    contextual_memory = case.get("contextual_memory", "")
    messages = [
        ChatMessage(
            role="system",
            content=(
                "You are a product and engineering assistant. Return only valid JSON with exactly these fields: "
                "final_answer (string), next_steps (array of concrete executable steps), and "
                "needs_more_information (array of specific questions). When the input has enough information, "
                "needs_more_information must be []."
            ),
        ),
        ChatMessage(
            role="user",
            content=(
                f"Input kind: {input_kind}\n"
                f"Original question:\n{case['input_text']}\n\n"
                f"Contextual memory:\n{contextual_memory or '(none)'}\n\n"
                f"Project evidence:\n{evidence_pack or '(none)'}"
            ),
        ),
    ]
    if hasattr(client, "begin_benchmark_attempt"):
        client.begin_benchmark_attempt({"logical_call": "direct", "role": "direct", "model": client.model})
    completion = client.complete_text(messages)
    try:
        response = _parse_direct_response(completion.content)
    except DirectResponseError as exc:
        if hasattr(client, "finalize_benchmark_attempt"):
            client.finalize_benchmark_attempt(completion, success=False, failure_stage=exc.failure_stage)
        raise
    if hasattr(client, "finalize_benchmark_attempt"):
        client.finalize_benchmark_attempt(completion, success=True, failure_stage=None)
    usage = completion.usage if isinstance(completion.usage, dict) else None

    return {
        **response,
        "verification": {},
        "evidence_summary": "",
        "trace": {
            "execution_mode": "benchmark_direct_single_call",
            "models": [client.model],
            "prompt_version": DIRECT_PROMPT_VERSION,
            "adapter": "direct_to_unified_v1",
            "input_kind": input_kind,
            "usage_total": usage,
        },
    }
