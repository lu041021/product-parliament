from __future__ import annotations

import sqlite3
import uuid

from .history_store_common import PROJECT_STATUSES, ProjectRecord, _utc_now


class ProjectStoreMixin:
    def _row_to_project(self, row: sqlite3.Row) -> ProjectRecord:
        return ProjectRecord(
            id=str(row["id"]),
            name=str(row["name"]),
            description=str(row["description"]),
            status=str(row["status"]),
            created_at=str(row["created_at"]),
            updated_at=str(row["updated_at"]),
            repository_path=str(row["repository_path"] or ""),
        )

    def create_project(
        self,
        *,
        name: str,
        description: str = "",
        status: str = "active",
        repository_path: str = "",
    ) -> ProjectRecord:
        if status not in PROJECT_STATUSES:
            status = "active"
        timestamp = _utc_now()
        project_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO projects (id, name, description, status, repository_path, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (project_id, name, description, status, repository_path, timestamp, timestamp),
            )
            connection.commit()
        project = self.get_project(project_id)
        assert project is not None
        return project

    def list_projects(self) -> list[ProjectRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM projects ORDER BY updated_at DESC, created_at DESC"
            ).fetchall()
        return [self._row_to_project(row) for row in rows]

    def get_project(self, project_id: str) -> ProjectRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
        return self._row_to_project(row) if row is not None else None

    def update_project(
        self,
        project_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        status: str | None = None,
        repository_path: str | None = None,
    ) -> ProjectRecord | None:
        current = self.get_project(project_id)
        if current is None:
            return None
        new_name = name.strip() if name is not None else current.name
        new_desc = description if description is not None else current.description
        new_status = status if (status is not None and status in PROJECT_STATUSES) else current.status
        new_repository_path = repository_path.strip() if repository_path is not None else current.repository_path
        timestamp = _utc_now()
        with self._connect() as connection:
            connection.execute(
                "UPDATE projects SET name=?, description=?, status=?, repository_path=?, updated_at=? WHERE id=?",
                (new_name, new_desc, new_status, new_repository_path, timestamp, project_id),
            )
            connection.commit()
        return self.get_project(project_id)
