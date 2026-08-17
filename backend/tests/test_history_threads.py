from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from app.history_store import HistoryStore
from app.main import create_app
from test_routes import FakeService


def create_client(tmp_path: Path) -> TestClient:
    return TestClient(
        create_app(
            parliament_service=FakeService(),
            history_store=HistoryStore(tmp_path / "history_threads.sqlite3"),
        )
    )


def run_agent_parliament(client: TestClient, **overrides: object) -> dict:
    payload = {
        "input_kind": "idea",
        "input_text": "线程关系测试",
        "contextual_memory": "",
        "models": [],
        "debate_rounds": 1,
        **overrides,
    }
    response = client.post("/api/v1/product-parliament/agent-parliament/run", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def test_legacy_history_rows_migrate_to_independent_threads_without_data_loss(tmp_path: Path) -> None:
    database_path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE history_records (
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
            """
            INSERT INTO history_records (
                id, type, title, summary, source_input, generated_markdown,
                structured_data, product_memory, status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "legacy-ap-record",
                "product_decision",
                "旧 AP 记录",
                "旧摘要",
                "旧输入",
                "旧输出",
                '{"kind":"agent_parliament"}',
                "旧记忆",
                "generated",
                "2026-01-01T00:00:00Z",
                "2026-01-02T00:00:00Z",
            ),
        )

    store = HistoryStore(database_path)
    migrated = store.get_record("legacy-ap-record")

    assert migrated is not None
    assert migrated.thread_id == "legacy-ap-record"
    assert migrated.parent_record_id is None
    assert migrated.title == "旧 AP 记录"
    assert migrated.project_id is None
    with sqlite3.connect(database_path) as connection:
        index_names = {row[1] for row in connection.execute("PRAGMA index_list(history_records)")}
    assert {"idx_history_records_thread_id", "idx_history_records_parent_record_id", "idx_history_records_project_updated_at"} <= index_names


def test_agent_parliament_root_and_child_records_preserve_thread_relationship(tmp_path: Path) -> None:
    client = create_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "线程项目"}).json()

    root_response = run_agent_parliament(client, project_id=project["id"])
    root = client.get(f"/api/v1/product-parliament/history/{root_response['history_record_id']}").json()
    child_response = run_agent_parliament(
        client,
        project_id=project["id"],
        parent_record_id=root["id"],
        input_text="继续追问根记录",
    )
    child = client.get(f"/api/v1/product-parliament/history/{child_response['history_record_id']}").json()

    assert root["parent_record_id"] is None
    assert root["thread_id"] == root["id"]
    assert child["parent_record_id"] == root["id"]
    assert child["thread_id"] == root["thread_id"]

    history = client.get(f"/api/v1/product-parliament/history?project_id={project['id']}").json()["items"]
    assert history[0]["id"] == child["id"]
    assert history[0]["thread_id"] == root["thread_id"]


def test_agent_parliament_rejects_missing_cross_project_illegal_parent_and_forged_thread_id(tmp_path: Path) -> None:
    client = create_client(tmp_path)
    project_a = client.post("/api/v1/product-parliament/projects", json={"name": "项目 A"}).json()
    project_b = client.post("/api/v1/product-parliament/projects", json={"name": "项目 B"}).json()
    root = run_agent_parliament(client, project_id=project_a["id"])
    idea = client.post(
        "/api/v1/product-parliament/ideas",
        json={"title": "普通想法", "description": "不能作为 AP 父记录", "project_id": project_a["id"]},
    ).json()

    missing = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "缺失父记录", "parent_record_id": "missing"},
    )
    cross_project = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "跨项目", "project_id": project_b["id"], "parent_record_id": root["history_record_id"]},
    )
    illegal_parent = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "非法父记录", "project_id": project_a["id"], "parent_record_id": idea["id"]},
    )
    forged_thread = client.post(
        "/api/v1/product-parliament/agent-parliament/run",
        json={"input_kind": "idea", "input_text": "伪造线程", "thread_id": "not-client-controlled"},
    )

    assert missing.status_code == 404
    assert cross_project.status_code == 409
    assert illegal_parent.status_code == 422
    assert forged_thread.status_code == 422


def test_history_delete_rejects_parent_with_children_and_allows_leaf_without_cascade(tmp_path: Path) -> None:
    client = create_client(tmp_path)
    root = run_agent_parliament(client)
    child = run_agent_parliament(client, parent_record_id=root["history_record_id"], input_text="叶子记录")

    blocked = client.delete(f"/api/v1/product-parliament/history/{root['history_record_id']}")
    removed = client.delete(f"/api/v1/product-parliament/history/{child['history_record_id']}")

    assert blocked.status_code == 409
    assert removed.status_code == 200
    assert client.get(f"/api/v1/product-parliament/history/{root['history_record_id']}").status_code == 200
    assert client.get(f"/api/v1/product-parliament/history/{child['history_record_id']}").status_code == 404
