from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        port=3000,
        host="0.0.0.0",
        data_dir=tmp_path,
        db_path=tmp_path / "test.db",
        web_dist_dir=tmp_path / "no-dist",
    )
    app = create_app(settings)
    return TestClient(app)


def test_health_and_info(tmp_path: Path):
    with _make_client(tmp_path) as client:
        res = client.get("/api/system/health")
        assert res.status_code == 200
        body = res.json()
        assert body["ok"] is True
        assert body["data"]["status"] == "healthy"

        info = client.get("/api/system/info")
        assert info.status_code == 200
        assert info.json()["data"]["backend"] == "FastAPI (Python)"


def test_tasks_crud_lifecycle(tmp_path: Path):
    with _make_client(tmp_path) as client:
        # Create
        create_res = client.post(
            "/api/tasks",
            json={"title": "深蹲 5 组", "category": "fitness"},
        )
        assert create_res.status_code == 201
        created = create_res.json()["data"]
        assert created["title"] == "深蹲 5 组"
        assert created["completed"] is False

        # List
        list_res = client.get("/api/tasks")
        assert list_res.status_code == 200
        assert len(list_res.json()["data"]) == 1

        # Patch
        patch_res = client.patch(
            f"/api/tasks/{created['id']}",
            json={"completed": True},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["data"]["completed"] is True

        # Delete
        del_res = client.delete(f"/api/tasks/{created['id']}")
        assert del_res.status_code == 200

        # Verify empty
        after_res = client.get("/api/tasks")
        assert after_res.json()["data"] == []
