from __future__ import annotations

import json
import uuid
from typing import Any

from .history_store_common import HistoryRecord, HistoryRecordHasChildrenError, _utc_now


class HistoryRecordsStoreMixin:
    def save_record(
        self,
        *,
        record_type: str,
        title: str,
        summary: str,
        source_input: str,
        generated_markdown: str,
        structured_data: dict[str, Any],
        product_memory: str,
        status: str = "saved",
        project_id: str | None = None,
        parent_record_id: str | None = None,
    ) -> HistoryRecord:
        timestamp = _utc_now()
        record_id = str(uuid.uuid4())
        normalized_status = self._normalize_status(record_type, status)
        parent = self.get_record(parent_record_id) if parent_record_id else None
        if parent_record_id and parent is None:
            raise ValueError("parent record not found")
        if parent is not None and parent.project_id != project_id:
            raise ValueError("parent record belongs to another project")
        thread_id = parent.thread_id if parent is not None else record_id

        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO history_records (
                    id, type, title, summary, source_input, generated_markdown,
                    structured_data, product_memory, status, created_at, updated_at, project_id,
                    thread_id, parent_record_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_id, record_type, title, summary, source_input, generated_markdown,
                    json.dumps(structured_data, ensure_ascii=False), product_memory,
                    normalized_status, timestamp, timestamp, project_id,
                    thread_id, parent_record_id,
                ),
            )
            connection.commit()

        record = self.get_record(record_id)
        assert record is not None
        return record

    def update_record(
        self,
        record_id: str,
        *,
        title: str | None = None,
        summary: str | None = None,
        source_input: str | None = None,
        generated_markdown: str | None = None,
        structured_data: dict[str, Any] | None = None,
        product_memory: str | None = None,
        status: str | None = None,
    ) -> HistoryRecord | None:
        current = self.get_record(record_id)
        if current is None:
            return None

        updated_title = title if title is not None else current.title
        updated_summary = summary if summary is not None else current.summary
        updated_source_input = source_input if source_input is not None else current.source_input
        updated_generated_markdown = (
            generated_markdown if generated_markdown is not None else current.generated_markdown
        )
        updated_structured_data = structured_data if structured_data is not None else current.structured_data
        updated_product_memory = product_memory if product_memory is not None else current.product_memory
        updated_status = self._normalize_status(current.type, status or current.status)
        timestamp = _utc_now()

        with self._connect() as connection:
            connection.execute(
                """
                UPDATE history_records
                SET title = ?,
                    summary = ?,
                    source_input = ?,
                    generated_markdown = ?,
                    structured_data = ?,
                    product_memory = ?,
                    status = ?,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    updated_title,
                    updated_summary,
                    updated_source_input,
                    updated_generated_markdown,
                    json.dumps(updated_structured_data, ensure_ascii=False),
                    updated_product_memory,
                    updated_status,
                    timestamp,
                    record_id,
                ),
            )
            connection.commit()

        return self.get_record(record_id)

    def delete_record(self, record_id: str) -> None:
        with self._connect() as connection:
            child = connection.execute(
                "SELECT 1 FROM history_records WHERE parent_record_id = ? LIMIT 1",
                (record_id,),
            ).fetchone()
            if child is not None:
                raise HistoryRecordHasChildrenError("record has child history records")
            connection.execute("DELETE FROM history_records WHERE id = ?", (record_id,))
            connection.commit()

    def list_records(
        self,
        limit: int = 20,
        record_type: str | None = None,
        status: str | None = None,
        offset: int = 0,
        project_id: str | None = None,
    ) -> list[HistoryRecord]:
        conditions: list[str] = []
        params: list[Any] = []

        if record_type:
            conditions.append("type = ?")
            params.append(record_type)
        if status:
            conditions.append("status = ?")
            params.append(status)
        if project_id:
            conditions.append("project_id = ?")
            params.append(project_id)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        safe_offset = max(0, offset)

        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT * FROM history_records
                {where_clause}
                ORDER BY updated_at DESC, created_at DESC
                LIMIT ? OFFSET ?
                """,
                (*params, limit, safe_offset),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def count_records(
        self,
        record_type: str | None = None,
        status: str | None = None,
        project_id: str | None = None,
    ) -> int:
        conditions: list[str] = []
        params: list[Any] = []

        if record_type:
            conditions.append("type = ?")
            params.append(record_type)
        if status:
            conditions.append("status = ?")
            params.append(status)
        if project_id:
            conditions.append("project_id = ?")
            params.append(project_id)

        where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        with self._connect() as connection:
            row = connection.execute(
                f"SELECT COUNT(*) AS total FROM history_records {where_clause}",
                tuple(params),
            ).fetchone()
        return int(row["total"]) if row is not None else 0

    def get_record(self, record_id: str) -> HistoryRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT
                    id,
                    type,
                    title,
                    summary,
                    source_input,
                    generated_markdown,
                    structured_data,
                    product_memory,
                    status,
                    created_at,
                    updated_at,
                    project_id,
                    thread_id,
                    parent_record_id
                FROM history_records
                WHERE id = ?
                """,
                (record_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_record(row)

    def list_thread_records(
        self,
        record_id: str,
        *,
        project_id: str | None = None,
    ) -> list[HistoryRecord]:
        """Return one persisted workflow thread in creation order."""
        anchor = self.get_record(record_id)
        if anchor is None:
            return []
        if project_id is not None and anchor.project_id != project_id:
            raise ValueError("record belongs to another project")

        conditions = ["thread_id = ?"]
        params: list[Any] = [anchor.thread_id]
        if project_id is not None:
            conditions.append("project_id = ?")
            params.append(project_id)

        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT
                    id, type, title, summary, source_input, generated_markdown,
                    structured_data, product_memory, status, created_at, updated_at,
                    project_id, thread_id, parent_record_id
                FROM history_records
                WHERE {' AND '.join(conditions)}
                ORDER BY created_at ASC, updated_at ASC
                """,
                tuple(params),
            ).fetchall()
        return [self._row_to_record(row) for row in rows]

    def list_delivery_records(
        self,
        *,
        record_id: str | None = None,
        project_id: str | None = None,
    ) -> list[HistoryRecord]:
        """Select the latest record for each delivery stage from durable history."""
        if record_id:
            records = self.list_thread_records(record_id, project_id=project_id)
        else:
            records = self.list_records(limit=200, project_id=project_id)

        stage_types = {
            "idea",
            "tech_plan",
            "task",
            "coding_prompt",
            "review",
            "test_checklist",
            "release_review",
        }
        latest_by_type: dict[str, HistoryRecord] = {}
        for record in records:
            if record.type not in stage_types:
                continue
            current = latest_by_type.get(record.type)
            if current is None or (record.updated_at, record.created_at) > (current.updated_at, current.created_at):
                latest_by_type[record.type] = record

        return sorted(latest_by_type.values(), key=lambda record: (record.created_at, record.updated_at))

    def update_record_status(self, record_id: str, status: str) -> HistoryRecord | None:
        return self.update_record(record_id, status=status)
