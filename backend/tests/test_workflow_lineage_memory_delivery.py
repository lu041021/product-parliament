from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.history_store import HistoryStore
from app.main import create_app
from test_routes import FakeService


def make_client(tmp_path: Path) -> TestClient:
    return TestClient(
        create_app(
            parliament_service=FakeService(),
            history_store=HistoryStore(tmp_path / "workflow.sqlite3"),
        )
    )


def test_generation_lineage_is_persisted_across_workflow_stages(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    project = client.post("/api/v1/product-parliament/projects", json={"name": "lineage"}).json()
    project_id = project["id"]
    idea_asset = client.post(
        "/api/v1/product-parliament/ideas",
        json={"title": "workflow idea", "description": "ship a durable workflow", "project_id": project_id},
    ).json()

    prd = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={
            "idea": "ship a durable workflow",
            "project_id": project_id,
            "source_record_id": idea_asset["id"],
            "parent_record_id": idea_asset["id"],
        },
    ).json()
    prd_record = client.get(f"/api/v1/product-parliament/history/{prd['history_record_id']}").json()
    assert prd_record["parent_record_id"] == idea_asset["id"]
    assert prd_record["structured_data"]["lineage"]["source_record_ids"] == [idea_asset["id"]]

    tech = client.post(
        "/api/v1/product-parliament/prd-to-tech-plan",
        json={
            "prd": prd["prd_markdown"],
            "project_id": project_id,
            "source_record_id": prd["history_record_id"],
            "parent_record_id": prd["history_record_id"],
        },
    ).json()
    tech_record = client.get(f"/api/v1/product-parliament/history/{tech['history_record_id']}").json()
    assert tech_record["parent_record_id"] == prd["history_record_id"]
    assert tech_record["structured_data"]["request"]["source_record_id"] == prd["history_record_id"]


def test_memory_selection_is_project_safe_and_records_used_ids(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    project_a = client.post("/api/v1/product-parliament/projects", json={"name": "A"}).json()["id"]
    project_b = client.post("/api/v1/product-parliament/projects", json={"name": "B"}).json()["id"]

    pinned = client.post(
        "/api/v1/product-parliament/product-memory",
        json={
            "title": "local first",
            "content": "A must stay local",
            "category": "architecture_rule",
            "scope": "project",
            "project_id": project_a,
            "pinned": True,
        },
    ).json()
    other_project = client.post(
        "/api/v1/product-parliament/product-memory",
        json={
            "title": "other project",
            "content": "B only",
            "category": "decision",
            "scope": "project",
            "project_id": project_b,
        },
    ).json()
    stale = client.post(
        "/api/v1/product-parliament/product-memory",
        json={
            "title": "stale rule",
            "content": "must not be used",
            "category": "risk",
            "scope": "project",
            "project_id": project_a,
        },
    ).json()
    client.patch(f"/api/v1/product-parliament/product-memory/{stale['id']}/stale")

    result = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={"idea": "local workflow", "project_id": project_a},
    ).json()

    assert pinned["id"] in result["used_memory_ids"]
    assert other_project["id"] not in result["used_memory_ids"]
    assert stale["id"] not in result["used_memory_ids"]

    record = client.get(f"/api/v1/product-parliament/history/{result['history_record_id']}").json()
    assert record["structured_data"]["memory_usage"]["used_memory_ids"] == result["used_memory_ids"]


def test_delivery_package_can_be_built_from_persisted_thread(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    project_id = client.post("/api/v1/product-parliament/projects", json={"name": "delivery"}).json()["id"]
    idea = client.post(
        "/api/v1/product-parliament/idea-to-spec",
        json={"idea": "durable delivery", "project_id": project_id},
    ).json()
    tech = client.post(
        "/api/v1/product-parliament/prd-to-tech-plan",
        json={
            "prd": idea["prd_markdown"],
            "project_id": project_id,
            "source_record_id": idea["history_record_id"],
            "parent_record_id": idea["history_record_id"],
        },
    ).json()
    tasks = client.post(
        "/api/v1/product-parliament/spec-to-tasks",
        json={
            "prd": tech["technical_plan_markdown"],
            "project_id": project_id,
            "source_record_id": tech["history_record_id"],
            "parent_record_id": tech["history_record_id"],
        },
    ).json()

    package = client.post(
        "/api/v1/product-parliament/delivery-package",
        json={"project_id": project_id, "history_record_id": tasks["history_record_id"]},
    )
    assert package.status_code == 200
    assert "PRD" in package.json()["markdown"]
    assert "任务" in package.json()["markdown"]
