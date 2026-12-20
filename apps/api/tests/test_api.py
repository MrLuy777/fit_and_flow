import subprocess
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.modules.imports.extractors import extract_douyin_url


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


def test_douyin_url_extractor_and_ai_review_pipeline(tmp_path: Path, monkeypatch):
    # 1. URL extraction from messy Douyin share text & browser modal_id URLs
    extracted = extract_douyin_url(
        "4.82 复制打开抖音，看看【练背干货】 https://v.douyin.com/abcDEF123/ 点击查看！"
    )
    assert extracted == "https://v.douyin.com/abcDEF123/"
    modal_extracted = extract_douyin_url(
        "https://www.douyin.com/user/self?from_tab_name=main&modal_id=7715330252884619387&showSubTab=video&showTab=favorite_collection"
    )
    assert modal_extracted == "https://www.douyin.com/video/7715330252884619387"
    assert extract_douyin_url("没有链接的纯文本") is None

    # Generate a real 2-second synthetic mp4 via ffmpeg
    sample_mp4 = tmp_path / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=160x120:d=2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(sample_mp4),
        ],
        check=True,
        capture_output=True,
    )

    with _make_client(tmp_path) as client:
        # Pre-seed an existing exercise to test duplicate matching
        client.post(
            "/api/exercises",
            json={
                "name": "高位下拉",
                "muscleGroup": "back",
                "equipment": "龙门架",
                "metricType": "weighted_reps",
            },
        )

        # 2. Invalid Douyin text returns 400
        bad_res = client.post("/api/imports/douyin", json={"shareText": "纯文字无链接"})
        assert bad_res.status_code == 400

        # 3. Config lifecycle (AI Key + Cookies)
        cfg0 = client.get("/api/imports/config").json()["data"]
        assert cfg0["hasCookies"] is False
        assert cfg0["hasAiKey"] is False

        cfg1 = client.put(
            "/api/imports/config",
            json={
                "provider": "gemini",
                "apiKey": "fake-key-for-test",
                "model": "gemini-2.5-flash",
                "asrModel": "large-v3-turbo",
                "cookiesText": "# Netscape\n.douyin.com\tTRUE\t/\tTRUE\t0\tttwid\t123",
            },
        ).json()["data"]
        assert cfg1["hasCookies"] is True
        assert cfg1["hasAiKey"] is True
        assert cfg1["asrModel"] == "large-v3-turbo"

        import http.cookiejar

        cfg_raw = client.put(
            "/api/imports/config",
            json={"cookiesText": "Cookie: ttwid=abc123; sessionid=xyz456"},
        ).json()["data"]
        assert cfg_raw["hasCookies"] is True
        assert cfg_raw["cookiesLineCount"] == 2
        cj = http.cookiejar.MozillaCookieJar(str(tmp_path / "douyin_cookies.txt"))
        cj.load()
        assert len(cj) == 2

        # 4. Mock Douyin yt-dlp download + local ASR + pure-text LLM analyzer
        import shutil
        from app.modules.imports.service import run_ai_analysis_for_import
        from app.db import get_connection

        def fake_fetch(import_id: int, settings: Settings):
            settings.imports_dir.mkdir(parents=True, exist_ok=True)
            dest = settings.imports_dir / f"imp_{import_id}.mp4"
            shutil.copy2(sample_mp4, dest)
            conn = get_connection(settings.db_path)
            try:
                with conn:
                    conn.execute(
                        """
                        UPDATE video_imports
                        SET title = '练背两个黄金动作',
                            author = '健身博主',
                            video_path = ?,
                            video_mime = 'video/mp4',
                            duration_sec = 2.0,
                            width = 160,
                            height = 120
                        WHERE id = ?
                        """,
                        (dest.name, import_id),
                    )
                run_ai_analysis_for_import(conn, import_id, settings)
            finally:
                conn.close()

        def fake_transcribe(video_path, settings):
            return [
                {"start": 0.0, "end": 1.0, "text": "第一个动作高位下拉，注意沉肩启动。"},
                {"start": 1.0, "end": 2.0, "text": "第二个动作俯身杠铃划船，保持核心收紧。"},
            ]

        def fake_analyze(transcript_segments, title, duration_sec, settings):
            assert len(transcript_segments) == 2
            return [
                {
                    "sortOrder": 1,
                    "name": "高位下拉",
                    "muscleGroup": "back",
                    "equipment": "龙门架",
                    "metricType": "weighted_reps",
                    "cues": ["沉肩启动"],
                    "commonMistakes": ["过度后仰"],
                    "notes": "动作1",
                    "startSec": 0.0,
                    "endSec": 1.0,
                },
                {
                    "sortOrder": 2,
                    "name": "俯身杠铃划船",
                    "muscleGroup": "back",
                    "equipment": "杠铃",
                    "metricType": "weighted_reps",
                    "cues": ["核心收紧"],
                    "commonMistakes": ["弓背"],
                    "notes": "动作2",
                    "startSec": 1.0,
                    "endSec": 2.0,
                },
            ]

        monkeypatch.setattr("app.modules.imports.router.fetch_douyin_video_task", fake_fetch)
        monkeypatch.setattr("app.modules.imports.service.transcribe_video_local", fake_transcribe)
        monkeypatch.setattr("app.modules.imports.service.analyze_transcript_to_drafts", fake_analyze)

        dy_res = client.post(
            "/api/imports/douyin",
            json={"shareText": "4.82 复制打开抖音 https://v.douyin.com/xyz999/"},
        )
        assert dy_res.status_code == 201
        import_id = dy_res.json()["data"]["id"]

        # Verify local transcript saved + 2 drafts generated with sliced clips and duplicate match
        detail = client.get(f"/api/imports/{import_id}").json()["data"]
        assert detail["status"] == "ready_for_review"
        assert len(detail["transcript"]) == 2
        assert detail["transcript"][0]["text"] == "第一个动作高位下拉，注意沉肩启动。"
        assert len(detail["drafts"]) == 2
        d1, d2 = detail["drafts"]
        assert d1["name"] == "高位下拉"
        assert d1["matchedExerciseId"] is not None
        assert d1["clipUrl"] is not None
        assert d2["name"] == "俯身杠铃划船"
        assert d2["matchedExerciseId"] is None
        assert client.get(d2["clipUrl"], headers={"Range": "bytes=0-15"}).status_code == 206

        # 5. Human review: reject d1 (duplicate), edit & approve d2
        rej = client.post(f"/api/imports/drafts/{d1['id']}/reject").json()["data"]
        assert rej["reviewStatus"] == "rejected"

        edited = client.patch(
            f"/api/imports/drafts/{d2['id']}",
            json={"name": "俯身划船（抖音版）", "startSec": 0.5, "endSec": 1.5},
        ).json()["data"]
        assert edited["name"] == "俯身划船（抖音版）"

        app_res = client.post(f"/api/imports/drafts/{d2['id']}/approve")
        assert app_res.status_code == 201
        approved_ex = app_res.json()["data"]["exercise"]
        assert approved_ex["name"] == "俯身划船（抖音版）"
        assert approved_ex["hasVideo"] is True

        # Parent import is now completed; exercise library has 2 items (1 pre-seeded + 1 approved)
        after_imp = client.get(f"/api/imports/{import_id}").json()["data"]
        assert after_imp["status"] == "completed"
        assert len(client.get("/api/exercises").json()["data"]) == 2


def test_pure_text_llm_payload_contains_only_timeline_text(tmp_path: Path, monkeypatch):
    from app.modules.imports.analyzer import analyze_transcript_to_drafts

    settings = Settings(
        port=3000,
        host="0.0.0.0",
        data_dir=tmp_path,
        db_path=tmp_path / "test.db",
        web_dist_dir=tmp_path / "no-dist",
    )
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("AI_PROVIDER", "openai")

    sent_payloads: list[dict] = []

    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "choices": [
                    {
                        "message": {
                            "content": '{"exercises":[{"name":"哑铃侧平举","muscleGroup":"shoulders","equipment":"哑铃","metricType":"weighted_reps","cues":["沉肩"],"commonMistakes":["耸肩"],"notes":"","startSec":1.0,"endSec":8.5}]}'
                        }
                    }
                ]
            }

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            sent_payloads.append({"url": url, "json": json})
            return FakeResponse()

    monkeypatch.setattr("app.modules.imports.analyzer.httpx.Client", FakeClient)

    drafts = analyze_transcript_to_drafts(
        transcript_segments=[{"start": 1.0, "end": 8.5, "text": "哑铃侧平举注意沉肩不要耸肩"}],
        title="练肩教程",
        duration_sec=10.0,
        settings=settings,
    )

    assert len(drafts) == 1
    assert drafts[0]["name"] == "哑铃侧平举"
    assert drafts[0]["muscleGroup"] == "shoulders"
    assert len(sent_payloads) == 1
    user_content = sent_payloads[0]["json"]["messages"][1]["content"]
    assert isinstance(user_content, str)
    assert "[1.0s - 8.5s] 哑铃侧平举注意沉肩不要耸肩" in user_content

