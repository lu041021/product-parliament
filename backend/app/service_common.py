from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, TypeVar

T = TypeVar("T")

logger = logging.getLogger(__name__)


@dataclass
class GenerationResult:
    data: dict[str, Any]
    markdown: str
    next_action: str
    raw_text: str


@dataclass(frozen=True)
class StreamEvent:
    event_type: str
    payload: dict[str, Any]


class ParliamentServiceError(RuntimeError):
    pass


def _truncate(value: str, limit: int = 140) -> str:
    compact = " ".join(value.strip().split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."
