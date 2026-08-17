from __future__ import annotations

import json
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


TASK_RECORD_STATUSES = {"todo", "in_progress", "done", "blocked"}
IDEA_ASSET_STATUSES = {"inbox", "reviewing", "ready", "parked"}
MEMORY_ITEM_STATUSES = {"active", "archived", "stale"}
MEMORY_SCOPE_VALUES = {"global", "project"}
MEMORY_CATEGORIES = {
    "product_positioning",
    "tech_stack",
    "architecture_rule",
    "api_contract",
    "ui_rule",
    "decision",
    "risk",
    "release_note",
    "todo",
}


class HistoryRecordHasChildrenError(ValueError):
    pass

MEMORY_CATEGORY_LABELS = {
    "product_positioning": "产品定位",
    "tech_stack": "技术栈",
    "architecture_rule": "架构规则",
    "api_contract": "API 约定",
    "ui_rule": "UI 规则",
    "decision": "产品决策",
    "risk": "风险",
    "release_note": "发布说明",
    "todo": "待办",
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _dedupe_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        item = value.strip()
        if not item or item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def _truncate(value: str, limit: int = 90) -> str:
    stripped = value.strip()
    if len(stripped) <= limit:
        return stripped
    return f"{stripped[: limit - 1].rstrip()}..."


def _first_non_empty_line(value: str) -> str:
    for line in value.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


@dataclass(frozen=True)
class HistoryRecord:
    id: str
    type: str
    title: str
    summary: str
    source_input: str
    generated_markdown: str
    structured_data: dict[str, Any]
    product_memory: str
    status: str
    created_at: str
    updated_at: str
    project_id: str | None = None
    thread_id: str = ""
    parent_record_id: str | None = None

    @property
    def history_kind(self) -> str:
        kind = self.structured_data.get("kind")
        return kind if isinstance(kind, str) else ""

    def to_summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "title": self.title,
            "summary": self.summary,
            "status": self.status,
            "project_id": self.project_id,
            "thread_id": self.thread_id,
            "parent_record_id": self.parent_record_id,
            "history_kind": self.history_kind,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_detail(self) -> dict[str, Any]:
        payload = self.to_summary()
        payload.update(
            {
                "source_input": self.source_input,
                "generated_markdown": self.generated_markdown,
                "structured_data": self.structured_data,
                "product_memory": self.product_memory,
            }
        )
        return payload


@dataclass(frozen=True)
class ProductMemoryItem:
    id: str
    title: str
    category: str
    content: str
    tags: list[str]
    source_type: str
    source_record_id: str
    status: str
    pinned: bool
    created_at: str
    updated_at: str
    summary: str
    scope: str = "global"
    project_id: str | None = None
    merged_from_ids: list[str] = field(default_factory=list)

    def to_summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "tags": self.tags,
            "source_type": self.source_type,
            "source_record_id": self.source_record_id,
            "status": self.status,
            "pinned": self.pinned,
            "summary": self.summary,
            "scope": self.scope,
            "project_id": self.project_id,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    def to_detail(self) -> dict[str, Any]:
        payload = self.to_summary()
        payload.update(
            {
                "content": self.content,
                "merged_from_ids": self.merged_from_ids,
            }
        )
        return payload


PROJECT_STATUSES = {"active", "paused", "archived"}


@dataclass(frozen=True)
class ProjectRecord:
    id: str
    name: str
    description: str
    status: str
    created_at: str
    updated_at: str
    repository_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "status": self.status,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "repository_path": self.repository_path,
        }

class HistoryStoreBase:
    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(str(self.database_path))
        connection.row_factory = sqlite3.Row
        return connection

    def _ensure_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS history_records (
                    id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    summary TEXT NOT NULL DEFAULT '',
                    source_input TEXT NOT NULL DEFAULT '',
                    generated_markdown TEXT NOT NULL DEFAULT '',
                    structured_data TEXT NOT NULL DEFAULT '{}',
                    product_memory TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'saved',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_records_updated_at ON history_records(updated_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_records_type_status ON history_records(type, status)"
            )
            # 安全迁移：为旧库加 project_id 列
            cursor = connection.execute("PRAGMA table_info(history_records)")
            existing_cols = {row[1] for row in cursor.fetchall()}
            if "project_id" not in existing_cols:
                connection.execute("ALTER TABLE history_records ADD COLUMN project_id TEXT")
            if "thread_id" not in existing_cols:
                connection.execute("ALTER TABLE history_records ADD COLUMN thread_id TEXT")
            if "parent_record_id" not in existing_cols:
                connection.execute("ALTER TABLE history_records ADD COLUMN parent_record_id TEXT")
            connection.execute(
                "UPDATE history_records SET thread_id = id WHERE thread_id IS NULL OR thread_id = ''"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_records_thread_id ON history_records(thread_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_records_parent_record_id ON history_records(parent_record_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_history_records_project_updated_at "
                "ON history_records(project_id, updated_at DESC, created_at DESC)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    repository_path TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            project_cols = {row[1] for row in connection.execute("PRAGMA table_info(projects)").fetchall()}
            if "repository_path" not in project_cols:
                connection.execute("ALTER TABLE projects ADD COLUMN repository_path TEXT NOT NULL DEFAULT ''")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_projects_updated_at ON projects(updated_at DESC)"
            )
            connection.execute(
                """
                UPDATE history_records
                SET status = 'todo'
                WHERE type = 'task' AND status NOT IN ('todo', 'in_progress', 'done', 'blocked')
                """
            )
            connection.execute(
                """
                UPDATE history_records
                SET status = 'active'
                WHERE type = 'product_memory' AND status NOT IN ('active', 'archived', 'stale')
                """
            )
            connection.commit()

    @staticmethod
    def _normalize_status(record_type: str, status: str) -> str:
        if record_type == "idea_asset" and status not in IDEA_ASSET_STATUSES:
            return "inbox"
        if record_type == "task" and status not in TASK_RECORD_STATUSES:
            return "todo"
        if record_type == "product_memory" and status not in MEMORY_ITEM_STATUSES:
            return "active"
        return status

    @staticmethod
    def _row_to_record(row: sqlite3.Row) -> HistoryRecord:
        try:
            structured_data = json.loads(row["structured_data"])
        except json.JSONDecodeError:
            structured_data = {}

        if not isinstance(structured_data, dict):
            structured_data = {}

        return HistoryRecord(
            id=str(row["id"]),
            type=str(row["type"]),
            title=str(row["title"]),
            summary=str(row["summary"]),
            source_input=str(row["source_input"]),
            generated_markdown=str(row["generated_markdown"]),
            structured_data=structured_data,
            product_memory=str(row["product_memory"]),
            status=HistoryStoreBase._normalize_status(str(row["type"]), str(row["status"])),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            project_id=row["project_id"] if row["project_id"] is not None else None,
            thread_id=str(row["thread_id"] or row["id"]),
            parent_record_id=row["parent_record_id"] if row["parent_record_id"] is not None else None,
        )

    @staticmethod
    def _memory_item_from_record(record: HistoryRecord) -> ProductMemoryItem:
        metadata = record.structured_data if isinstance(record.structured_data, dict) else {}
        raw_tags = metadata.get("tags", [])
        tags = _dedupe_strings([str(item) for item in raw_tags]) if isinstance(raw_tags, list) else []
        raw_merged_ids = metadata.get("merged_from_ids", [])
        merged_from_ids = (
            _dedupe_strings([str(item) for item in raw_merged_ids]) if isinstance(raw_merged_ids, list) else []
        )

        content = str(metadata.get("content") or record.generated_markdown or record.source_input).strip()
        category = str(metadata.get("category") or "product_positioning").strip() or "product_positioning"
        if category not in MEMORY_CATEGORIES:
            category = "product_positioning"

        source_type = str(metadata.get("source_type") or "manual").strip() or "manual"
        source_record_id = str(metadata.get("source_record_id") or "").strip()
        pinned = bool(metadata.get("pinned", False))
        raw_scope = str(metadata.get("scope") or "global").strip()
        scope = raw_scope if raw_scope in MEMORY_SCOPE_VALUES else "global"
        raw_project_id = metadata.get("project_id")
        memory_project_id = str(raw_project_id).strip() if raw_project_id else None
        summary = record.summary.strip() or _truncate(_first_non_empty_line(content) or record.title)

        return ProductMemoryItem(
            id=record.id,
            title=record.title,
            category=category,
            content=content,
            tags=tags,
            source_type=source_type,
            source_record_id=source_record_id,
            status=record.status if record.status in MEMORY_ITEM_STATUSES else "active",
            pinned=pinned,
            scope=scope,
            project_id=memory_project_id,
            created_at=record.created_at,
            updated_at=record.updated_at,
            summary=summary,
            merged_from_ids=merged_from_ids,
        )

    @staticmethod
    def _memory_summary(title: str, content: str) -> str:
        return _truncate(_first_non_empty_line(content) or title)
