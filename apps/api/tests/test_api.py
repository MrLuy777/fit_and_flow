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
        create_res = client.post(
            "/api/tasks",
            json={"title": "深蹲 5 组", "category": "fitness"},
        )
        assert create_res.status_code == 201
        created = create_res.json()["data"]
        assert created["title"] == "深蹲 5 组"
        assert created["completed"] is False

        list_res = client.get("/api/tasks")
        assert list_res.status_code == 200
        assert len(list_res.json()["data"]) == 1

        patch_res = client.patch(
            f"/api/tasks/{created['id']}",
            json={"completed": True},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["data"]["completed"] is True

        del_res = client.delete(f"/api/tasks/{created['id']}")
        assert del_res.status_code == 200

        after_res = client.get("/api/tasks")
        assert after_res.json()["data"] == []


def test_exercise_library_starts_empty_and_crud_with_video(tmp_path: Path):
    with _make_client(tmp_path) as client:
        # Starts completely empty
        empty_res = client.get("/api/exercises")
        assert empty_res.status_code == 200
        assert empty_res.json()["data"] == []

        # Create custom exercise
        create_res = client.post(
            "/api/exercises",
            json={
                "name": "杠铃平板卧推",
                "muscleGroup": "chest",
                "equipment": "杠铃",
                "metricType": "weighted_reps",
                "cues": ["肩胛后缩下沉", "小臂垂直地面"],
                "commonMistakes": ["手肘外展过大"],
                "notes": "握距比肩宽一拳",
            },
        )
        assert create_res.status_code == 201
        ex = create_res.json()["data"]
        ex_id = ex["id"]
        assert ex["name"] == "杠铃平板卧推"
        assert ex["commonMistakes"] == ["手肘外展过大"]
        assert ex["pr"] is None

        # Search and filter
        assert len(client.get("/api/exercises?q=卧推").json()["data"]) == 1
        assert len(client.get("/api/exercises?muscleGroup=chest").json()["data"]) == 1
        assert len(client.get("/api/exercises?muscleGroup=back").json()["data"]) == 0
        assert len(client.get("/api/exercises?equipment=杠铃").json()["data"]) == 1

        # Upload video v1
        video_bytes_v1 = b"\x00\x00\x00\x18ftypmp42" + b"A" * 1024
        up1 = client.post(
            f"/api/exercises/{ex_id}/video",
            files={"file": ("bench_v1.mp4", video_bytes_v1, "video/mp4")},
        )
        assert up1.status_code == 200
        video_url_1 = up1.json()["data"]["videoUrl"]
        assert video_url_1 is not None
        videos_dir = tmp_path / "uploads" / "videos"
        assert len(list(videos_dir.iterdir())) == 1

        # Range request streaming
        stream_res = client.get(video_url_1, headers={"Range": "bytes=0-15"})
        assert stream_res.status_code == 206
        assert stream_res.headers["accept-ranges"] == "bytes"
        assert len(stream_res.content) == 16

        # Replace video v2 -> old file should be removed
        video_bytes_v2 = b"\x00\x00\x00\x18ftypmp42" + b"B" * 512
        up2 = client.post(
            f"/api/exercises/{ex_id}/video",
            files={"file": ("bench_v2.mp4", video_bytes_v2, "video/mp4")},
        )
        assert up2.status_code == 200
        assert len(list(videos_dir.iterdir())) == 1

        # Unreferenced exercise deletes physically along with video
        del_res = client.delete(f"/api/exercises/{ex_id}")
        assert del_res.status_code == 200
        assert del_res.json()["data"]["deleted"] is True
        assert list(videos_dir.iterdir()) == []


def test_workout_history_pr_linkage_and_archive_protection(tmp_path: Path):
    with _make_client(tmp_path) as client:
        # 1. Weighted exercise + duration exercise
        bench = client.post(
            "/api/exercises",
            json={
                "name": "哑铃卧推",
                "muscleGroup": "chest",
                "equipment": "哑铃",
                "metricType": "weighted_reps",
            },
        ).json()["data"]

        plank = client.post(
            "/api/exercises",
            json={
                "name": "平板支撑",
                "muscleGroup": "core",
                "equipment": "自重",
                "metricType": "duration",
            },
        ).json()["data"]

        # 2. Add both to 2026-12-19 session
        sess_res = client.post(
            "/api/workouts/entries",
            json={"exerciseId": bench["id"], "sessionDate": "2026-12-19"},
        )
        assert sess_res.status_code == 201
        bench_entry = sess_res.json()["data"]["entries"][0]
        set1_id = bench_entry["sets"][0]["id"]

        # Complete set 1: 30kg x 10
        p1 = client.patch(
            f"/api/workouts/sets/{set1_id}",
            json={"weightKg": 30, "reps": 10, "completed": True},
        )
        assert p1.status_code == 200

        # Add set 2 and complete: 35kg x 8
        set2 = client.post(f"/api/workouts/entries/{bench_entry['id']}/sets").json()["data"]
        client.patch(
            f"/api/workouts/sets/{set2['id']}",
            json={"weightKg": 35, "reps": 8, "completed": True},
        )

        # Add plank on 2026-12-20 and complete 90s
        plank_sess = client.post(
            "/api/workouts/entries",
            json={"exerciseId": plank["id"], "sessionDate": "2026-12-20"},
        ).json()["data"]
        plank_set_id = plank_sess["entries"][0]["sets"][0]["id"]
        client.patch(
            f"/api/workouts/sets/{plank_set_id}",
            json={"durationSec": 90, "completed": True},
        )

        # Verify bench detail: PR = 35kg x 8, totalVolume = 30*10 + 35*8 = 580
        bench_detail = client.get(f"/api/exercises/{bench['id']}").json()["data"]
        assert bench_detail["pr"]["weightKg"] == 35.0
        assert bench_detail["pr"]["reps"] == 8
        assert bench_detail["historySummary"]["totalSessions"] == 1
        assert bench_detail["historySummary"]["totalSets"] == 2
        assert bench_detail["historySummary"]["cumulativeVolumeKg"] == 580.0
        assert len(bench_detail["history"][0]["sets"]) == 2

        # Verify plank detail: PR = 90s
        plank_detail = client.get(f"/api/exercises/{plank['id']}").json()["data"]
        assert plank_detail["pr"]["durationSec"] == 90
        assert plank_detail["historySummary"]["cumulativeDurationSec"] == 90

        # Deleting referenced bench exercise archives instead of deleting
        del_res = client.delete(f"/api/exercises/{bench['id']}").json()["data"]
        assert del_res["archived"] is True
        assert del_res["deleted"] is False

        # Excluded from default list, but workout session still intact
        assert len(client.get("/api/exercises").json()["data"]) == 1
        saved_sess = client.get("/api/workouts/session?date=2026-12-19").json()["data"]
        assert saved_sess["entries"][0]["exercise"]["name"] == "哑铃卧推"
        assert saved_sess["entries"][0]["exercise"]["isArchived"] is True
