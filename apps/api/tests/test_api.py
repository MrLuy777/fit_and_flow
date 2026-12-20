import subprocess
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
        assert ex["category"] == "strength"
        assert ex["commonMistakes"] == ["手肘外展过大"]
        assert ex["pr"] is None

        # Search and filter
        assert len(client.get("/api/exercises?q=卧推").json()["data"]) == 1
        assert len(client.get("/api/exercises?category=strength").json()["data"]) == 1
        assert len(client.get("/api/exercises?category=warmup").json()["data"]) == 0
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


def test_local_video_upload_ai_review_pipeline(tmp_path: Path, monkeypatch):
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
        # Pre-seed existing exercises to test per-category duplicate matching
        client.post(
            "/api/exercises",
            json={
                "name": "高位下拉",
                "category": "strength",
                "muscleGroup": "back",
                "equipment": "龙门架",
                "metricType": "weighted_reps",
            },
        )
        warmup_band = client.post(
            "/api/exercises",
            json={
                "name": "弹力带绕肩",
                "category": "warmup",
                "muscleGroup": "shoulders",
                "equipment": "弹力带",
                "metricType": "bodyweight_reps",
            },
        ).json()["data"]

        # 1. Config lifecycle (pure-text LLM)
        cfg0 = client.get("/api/imports/config").json()["data"]
        assert cfg0["hasAiKey"] is False

        cfg1 = client.put(
            "/api/imports/config",
            json={
                "provider": "gemini",
                "apiKey": "fake-key-for-test",
                "model": "gemini-2.5-flash",
            },
        ).json()["data"]
        assert cfg1["hasAiKey"] is True

        # 2. Mock local ASR + pure-text LLM analyzer
        def fake_transcribe(video_path, settings, on_progress=None):
            if on_progress:
                on_progress("mock 转写完成")
            return [
                {"start": 0.0, "end": 1.0, "text": "第一个动作高位下拉，注意沉肩启动。"},
                {"start": 1.0, "end": 2.0, "text": "第二个动作俯身杠铃划船，保持核心收紧。"},
            ]

        def fake_analyze(transcript_segments, title, duration_sec, settings, metadata=None):
            assert len(transcript_segments) == 2
            return [
                {
                    "sortOrder": 1,
                    "name": "高位下拉",
                    "category": "strength",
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
                    "name": "弹力带绕肩",
                    "category": "activation",
                    "muscleGroup": "shoulders",
                    "equipment": "弹力带",
                    "metricType": "bodyweight_reps",
                    "cues": ["核心收紧"],
                    "commonMistakes": ["耸肩"],
                    "notes": "动作2",
                    "startSec": 1.0,
                    "endSec": 2.0,
                },
            ]

        monkeypatch.setattr("app.modules.imports.service.transcribe_video_local", fake_transcribe)
        monkeypatch.setattr("app.modules.imports.service.analyze_transcript_to_drafts", fake_analyze)

        # 3. Upload local video (triggers ffprobe + thumbnail + background ASR + LLM + ffmpeg slicing)
        up_res = client.post(
            "/api/imports/upload",
            files={"file": ("back_workout.mp4", sample_mp4.read_bytes(), "video/mp4")},
            data={"title": "练背两个黄金动作"},
        )
        assert up_res.status_code == 201
        import_id = up_res.json()["data"]["id"]

        # Verify local transcript, progress logs, + 2 drafts generated with sliced clips and duplicate match
        detail = client.get(f"/api/imports/{import_id}").json()["data"]
        assert detail["status"] == "ready_for_review"
        assert detail["progressMessage"] != ""
        assert len(detail["progressLogs"]) >= 4
        assert detail["title"] == "练背两个黄金动作"
        assert detail["width"] == 160
        assert detail["height"] == 120
        assert detail["thumbnailUrl"] is not None
        assert len(detail["transcript"]) == 2
        assert detail["transcript"][0]["text"] == "第一个动作高位下拉，注意沉肩启动。"
        assert len(detail["drafts"]) == 2
        d1, d2 = detail["drafts"]
        assert d1["name"] == "高位下拉"
        assert d1["category"] == "strength"
        assert d1["matchedExerciseId"] is not None
        assert d1["clipUrl"] is not None
        assert d2["name"] == "弹力带绕肩"
        assert d2["category"] == "activation"
        # Same name in a different category ('warmup' vs 'activation') is NOT a duplicate
        assert d2["matchedExerciseId"] is None
        assert client.get(d2["clipUrl"], headers={"Range": "bytes=0-15"}).status_code == 206

        # 4. Human review: reject d1 (duplicate), verify switching d2 into 'warmup' triggers match, then approve as activation
        rej = client.post(f"/api/imports/drafts/{d1['id']}/reject").json()["data"]
        assert rej["reviewStatus"] == "rejected"

        matched_warmup = client.patch(
            f"/api/imports/drafts/{d2['id']}",
            json={"category": "warmup"},
        ).json()["data"]
        assert matched_warmup["matchedExerciseId"] == warmup_band["id"]

        edited = client.patch(
            f"/api/imports/drafts/{d2['id']}",
            json={
                "name": "弹力带肩部激活",
                "category": "activation",
                "startSec": 0.5,
                "endSec": 1.5,
            },
        ).json()["data"]
        assert edited["name"] == "弹力带肩部激活"
        assert edited["category"] == "activation"
        assert edited["matchedExerciseId"] is None

        app_res = client.post(f"/api/imports/drafts/{d2['id']}/approve")
        assert app_res.status_code == 201
        approved_ex = app_res.json()["data"]["exercise"]
        assert approved_ex["name"] == "弹力带肩部激活"
        assert approved_ex["category"] == "activation"
        assert approved_ex["hasVideo"] is True

        # Parent import is now completed; exercise library has 3 items (2 pre-seeded + 1 approved)
        after_imp = client.get(f"/api/imports/{import_id}").json()["data"]
        assert after_imp["status"] == "completed"
        assert len(client.get("/api/exercises").json()["data"]) == 3
        assert len(client.get("/api/exercises?category=activation").json()["data"]) == 1

        # Restore rejected d1 -> reverts draft to pending and parent import to ready_for_review
        restored = client.post(f"/api/imports/drafts/{d1['id']}/restore")
        assert restored.status_code == 200
        assert restored.json()["data"]["reviewStatus"] == "pending"
        assert restored.json()["data"]["matchedExerciseId"] is not None
        assert client.get(f"/api/imports/{import_id}").json()["data"]["status"] == "ready_for_review"

        # Approved d2 cannot be restored
        assert client.post(f"/api/imports/drafts/{d2['id']}/restore").status_code == 400

        # Manually add a missing draft on the same import -> auto-slices clip and sets status ready_for_review
        manual_res = client.post(
            f"/api/imports/{import_id}/drafts",
            json={
                "name": "直臂下压",
                "category": "strength",
                "muscleGroup": "back",
                "equipment": "龙门架",
                "metricType": "weighted_reps",
                "cues": ["肘微屈", "下压到底"],
                "commonMistakes": ["借力俯身"],
                "notes": "补录漏掉的动作",
                "startSec": 0.2,
                "endSec": 1.2,
            },
        )
        assert manual_res.status_code == 201
        manual_draft = manual_res.json()["data"]
        assert manual_draft["name"] == "直臂下压"
        assert manual_draft["reviewStatus"] == "pending"
        assert manual_draft["clipUrl"] is not None
        assert client.get(manual_draft["clipUrl"], headers={"Range": "bytes=0-15"}).status_code == 206

        # Approve the manually added draft
        manual_app = client.post(f"/api/imports/drafts/{manual_draft['id']}/approve")
        assert manual_app.status_code == 201
        assert manual_app.json()["data"]["exercise"]["name"] == "直臂下压"
        assert manual_app.json()["data"]["exercise"]["hasVideo"] is True

        # Test POST /api/imports/{import_id}/analyze-range
        def fake_analyze_range(
            transcript_segments,
            *,
            title,
            duration_sec,
            start_sec,
            end_sec,
            hint_name,
            settings,
        ):
            assert len(transcript_segments) == 2
            assert start_sec == 0.0
            assert end_sec == 1.0
            return {
                "name": hint_name or "高位下拉",
                "category": "strength",
                "muscleGroup": "back",
                "equipment": "龙门架",
                "metricType": "weighted_reps",
                "cues": ["沉肩启动", "拉至锁骨上方"],
                "commonMistakes": ["耸肩借力"],
                "notes": "AI 补全要点",
            }

        monkeypatch.setattr(
            "app.modules.imports.router.analyze_range_to_single_exercise",
            fake_analyze_range,
        )
        range_res = client.post(
            f"/api/imports/{import_id}/analyze-range",
            json={"startSec": 0.0, "endSec": 1.0, "hintName": ""},
        )
        assert range_res.status_code == 200
        range_data = range_res.json()["data"]
        assert range_data["name"] == "高位下拉"
        assert range_data["cues"] == ["沉肩启动", "拉至锁骨上方"]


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
    assert drafts[0]["category"] == "strength"
    assert drafts[0]["muscleGroup"] == "shoulders"
    assert len(sent_payloads) == 1
    user_content = sent_payloads[0]["json"]["messages"][1]["content"]
    assert isinstance(user_content, str)
    assert "[1.0s - 8.5s] 哑铃侧平举注意沉肩不要耸肩" in user_content
    from app.modules.imports.analyzer import SYSTEM_PROMPT

    assert "热身" in SYSTEM_PROMPT
    assert "泡沫轴" in SYSTEM_PROMPT
    assert "开场白" in SYSTEM_PROMPT or "废话" in SYSTEM_PROMPT


def test_bilibili_url_extractor_proxy_fallback_and_endpoint(tmp_path: Path, monkeypatch):
    import json
    import shutil
    from types import SimpleNamespace

    from app.modules.imports.bilibili import (
        BILIBILI_FORMAT_SELECTOR,
        download_bilibili_video,
        extract_bilibili_url,
        format_yt_dlp_progress_line,
    )

    assert (
        format_yt_dlp_progress_line("PROG| 42.3%|  28.4MiB|  67.1MiB|  4.1MiB/s|00:09")
        == "正在拉取 B站视频：42.3% · 28.4MiB / 67.1MiB · 4.1MiB/s（预计剩余 00:09）"
    )
    assert format_yt_dlp_progress_line("[Merger] Merging formats into \"x.mp4\"") == "音视频流下载完成，正在封装为 MP4..."

    # Verify whisper_worker enforces local_files_only=True (manual download only)
    from pathlib import Path as _P
    worker_src = _P("app/modules/imports/whisper_worker.py").read_text(encoding="utf-8")
    assert "local_files_only=True" in worker_src
    assert "local_files_only=False" not in worker_src

    assert (
        extract_bilibili_url("【练背必看】https://www.bilibili.com/video/BV1xx411c7mD/?p=2&spm_id_from=333")
        == "https://www.bilibili.com/video/BV1xx411c7mD?p=2"
    )
    assert extract_bilibili_url("看看这个 https://b23.tv/AbCdEfG 很实用") == "https://b23.tv/AbCdEfG"
    assert extract_bilibili_url("没有 B 站链接") is None

    # Verify fixed 480p-720p H.264 format selector
    assert "height<=720" in BILIBILI_FORMAT_SELECTOR
    assert "vcodec^=avc" in BILIBILI_FORMAT_SELECTOR

    # Verify proxy -> direct (--proxy "") fallback behavior in download_bilibili_video
    sample_mp4 = tmp_path / "sample_bili.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=black:s=160x120:d=1",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(sample_mp4),
        ],
        check=True,
        capture_output=True,
    )

    calls: list[dict] = []

    def fake_run_yt_dlp(cmd: list[str], env: dict[str, str], on_live_progress=None):
        calls.append({"cmd": cmd, "has_proxy_flag": "--proxy" in cmd, "env_http": env.get("HTTP_PROXY")})
        if len(calls) == 1:
            return SimpleNamespace(returncode=1, stderr="ERROR: Proxy 412", stdout="")

        # Second attempt (direct without proxy) succeeds and writes video + info.json
        imports_dir = tmp_path / "bili_dl"
        shutil.copy2(sample_mp4, imports_dir / "imp_99.mp4")
        (imports_dir / "imp_99.info.json").write_text(
            json.dumps(
                {
                    "title": "B站背部训练教学",
                    "uploader": "科学健身UP",
                    "description": "高位下拉+划船",
                    "webpage_url": "https://www.bilibili.com/video/BV1xx411c7mD",
                    "chapters": [{"start_time": 0, "end_time": 1, "title": "高位下拉"}],
                }
            ),
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stderr="", stdout="")

    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:18080")
    monkeypatch.setattr("app.modules.imports.bilibili._run_yt_dlp", fake_run_yt_dlp)

    dl = download_bilibili_video(
        "https://www.bilibili.com/video/BV1xx411c7mD",
        tmp_path / "bili_dl",
        99,
    )
    assert len(calls) == 2
    assert calls[0]["has_proxy_flag"] is False
    assert calls[0]["env_http"] == "http://127.0.0.1:18080"
    assert calls[1]["has_proxy_flag"] is True
    assert calls[1]["env_http"] is None
    assert dl["title"] == "B站背部训练教学"
    assert dl["chapters"][0]["title"] == "高位下拉"

    # Verify POST /api/imports/bilibili validation and background task dispatch
    with _make_client(tmp_path) as client:
        assert client.post("/api/imports/bilibili", json={"shareText": "无效链接"}).status_code == 400

        dispatched: list[int] = []
        monkeypatch.setattr(
            "app.modules.imports.router.fetch_bilibili_video_task",
            lambda import_id, settings: dispatched.append(import_id),
        )
        res = client.post(
            "/api/imports/bilibili",
            json={"shareText": "推荐看 https://www.bilibili.com/video/BV1xx411c7mD/?p=2"},
        )
        assert res.status_code == 201
        data = res.json()["data"]
        assert data["sourceType"] == "bilibili_url"
        assert data["sourceUrl"] == "https://www.bilibili.com/video/BV1xx411c7mD?p=2"
        assert dispatched == [data["id"]]


def test_auto_crop_pillarboxed_video_on_import_and_exercise(tmp_path: Path, monkeypatch):
    # Generate a 320x240 video with a 140x240 bright portrait center and black sidebars
    pillarbox_mp4 = tmp_path / "pillarbox.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "color=c=white:s=140x240:d=1,pad=320:240:90:0:black",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(pillarbox_mp4),
        ],
        check=True,
        capture_output=True,
    )

    with _make_client(tmp_path) as client:
        monkeypatch.setattr(
            "app.modules.imports.service.transcribe_video_local",
            lambda vp, settings, on_progress=None: [{"start": 0.0, "end": 1.0, "text": "测试"}],
        )
        monkeypatch.setattr(
            "app.modules.imports.service.analyze_transcript_to_drafts",
            lambda *args, **kwargs: [
                {
                    "sortOrder": 1,
                    "name": "测试动作",
                    "muscleGroup": "core",
                    "equipment": "自重",
                    "metricType": "duration",
                    "cues": [],
                    "commonMistakes": [],
                    "notes": "",
                    "startSec": 0.0,
                    "endSec": 1.0,
                }
            ],
        )
        client.put("/api/imports/config", json={"provider": "gemini", "apiKey": "k"})

        up = client.post(
            "/api/imports/upload",
            files={"file": ("pillar.mp4", pillarbox_mp4.read_bytes(), "video/mp4")},
        ).json()["data"]
        assert up["width"] == 320
        assert up["height"] == 240

        crop_res = client.post(f"/api/imports/{up['id']}/auto-crop")
        assert crop_res.status_code == 200
        crop_data = crop_res.json()["data"]
        assert crop_data["cropped"] is True
        assert crop_data["importItem"]["width"] < 200
        assert crop_data["importItem"]["height"] == 240

        # Also verify exercise auto-crop endpoint
        ex = client.post(
            "/api/exercises",
            json={"name": "侧卧支撑", "muscleGroup": "core", "equipment": "自重", "metricType": "duration"},
        ).json()["data"]
        client.post(
            f"/api/exercises/{ex['id']}/video",
            files={"file": ("pillar.mp4", pillarbox_mp4.read_bytes(), "video/mp4")},
        )
        ex_crop = client.post(f"/api/exercises/{ex['id']}/auto-crop")
        assert ex_crop.status_code == 200
        assert ex_crop.json()["data"]["cropped"] is True

        ex_trim = client.post(
            f"/api/exercises/{ex['id']}/trim",
            json={"startSec": 0.1, "endSec": 0.7},
        )
        assert ex_trim.status_code == 200
        assert ex_trim.json()["data"]["hasVideo"] is True

        bad_trim = client.post(
            f"/api/exercises/{ex['id']}/trim",
            json={"startSec": 0.8, "endSec": 0.5},
        )
        assert bad_trim.status_code == 400


def test_training_plans_and_timed_workout_lifecycle(tmp_path: Path, monkeypatch):
    with _make_client(tmp_path) as client:
        # Create exercises across warmup, activation, strength, stretch
        warmup_ex = client.post(
            "/api/exercises",
            json={
                "name": "开合跳",
                "category": "warmup",
                "muscleGroup": "cardio",
                "equipment": "自重",
                "metricType": "duration",
            },
        ).json()["data"]

        act_ex = client.post(
            "/api/exercises",
            json={
                "name": "弹力带面拉",
                "category": "activation",
                "muscleGroup": "shoulders",
                "equipment": "弹力带",
                "metricType": "bodyweight_reps",
            },
        ).json()["data"]

        bench_ex = client.post(
            "/api/exercises",
            json={
                "name": "杠铃卧推",
                "category": "strength",
                "muscleGroup": "chest",
                "equipment": "杠铃",
                "metricType": "weighted_reps",
            },
        ).json()["data"]

        stretch_ex = client.post(
            "/api/exercises",
            json={
                "name": "胸肌拉伸",
                "category": "stretch",
                "muscleGroup": "chest",
                "equipment": "自重",
                "metricType": "duration",
            },
        ).json()["data"]

        # Seed a completed historical workout for bench_ex (65kg x 8)
        hist_sess = client.post(
            "/api/workouts/entries",
            json={"exerciseId": bench_ex["id"], "sessionDate": "2026-12-18"},
        ).json()["data"]
        hist_set_id = hist_sess["entries"][0]["sets"][0]["id"]
        client.patch(
            f"/api/workouts/sets/{hist_set_id}",
            json={"weightKg": 65.0, "reps": 8, "completed": True},
        )
        client.post(f"/api/workouts/sessions/{hist_sess['id']}/finish")

        # Create 2 plans and verify ordering + reordering
        plan_a = client.post(
            "/api/plans",
            json={
                "name": "推胸分化 A",
                "description": "热身激活+卧推+拉伸",
                "items": [
                    {"exerciseId": warmup_ex["id"], "targetSets": 1, "targetDurationSec": 45},
                    {"exerciseId": act_ex["id"], "targetSets": 2, "targetWeightKg": 0, "targetReps": 15},
                    {"exerciseId": bench_ex["id"], "targetSets": 3, "targetWeightKg": 50, "targetReps": 12},
                    {"exerciseId": stretch_ex["id"], "targetSets": 1, "targetDurationSec": 90},
                ],
            },
        )
        assert plan_a.status_code == 201
        plan_a_data = plan_a.json()["data"]
        assert plan_a_data["sortOrder"] == 1
        assert plan_a_data["itemCount"] == 4
        assert plan_a_data["categoryCounts"] == {
            "warmup": 1,
            "activation": 1,
            "strength": 1,
            "stretch": 1,
        }

        plan_b = client.post(
            "/api/plans",
            json={"name": "拉背分化 B", "items": [{"exerciseId": act_ex["id"], "targetSets": 2}]},
        ).json()["data"]
        assert plan_b["sortOrder"] == 2

        # Append exercise to existing plan via POST /api/plans/{id}/items
        added_to_b = client.post(
            f"/api/plans/{plan_b['id']}/items",
            json={"exerciseId": stretch_ex["id"], "targetSets": 2},
        )
        assert added_to_b.status_code == 201
        assert added_to_b.json()["data"]["itemCount"] == 2
        assert added_to_b.json()["data"]["items"][1]["exerciseId"] == stretch_ex["id"]

        reordered = client.patch(
            "/api/plans/reorder",
            json={"planIds": [plan_b["id"], plan_a_data["id"]]},
        ).json()["data"]
        assert [p["id"] for p in reordered] == [plan_b["id"], plan_a_data["id"]]
        assert reordered[0]["sortOrder"] == 1
        assert reordered[1]["sortOrder"] == 2

        # Start timed workout from plan_a with deterministic clock progression
        fake_now = [1000.0]
        monkeypatch.setattr("app.modules.workouts.router.time.time", lambda: fake_now[0])

        started = client.post(
            "/api/workouts/sessions/start",
            json={"planId": plan_a_data["id"], "sessionDate": "2026-12-20"},
        )
        assert started.status_code == 201
        sess = started.json()["data"]
        assert sess["status"] == "in_progress"
        assert sess["title"] == "推胸分化 A"
        assert sess["activeStartedAt"] == 1000.0
        assert len(sess["entries"]) == 4

        # Verify auto-fill from most recent completed weight (65kg x 8) on bench_ex
        bench_entry = next(e for e in sess["entries"] if e["exerciseId"] == bench_ex["id"])
        assert len(bench_entry["sets"]) == 3
        assert bench_entry["lastRecord"]["weightKg"] == 65.0
        assert all(s["weightKg"] == 65.0 and s["reps"] == 8 and not s["completed"] for s in bench_entry["sets"])

        # Verify plan target metrics apply for exercises without completed history (warmup 45s, act 15 reps)
        warmup_entry = next(e for e in sess["entries"] if e["exerciseId"] == warmup_ex["id"])
        assert warmup_entry["sets"][0]["durationSec"] == 45
        act_entry = next(e for e in sess["entries"] if e["exerciseId"] == act_ex["id"])
        assert all(s["reps"] == 15 for s in act_entry["sets"])

        # Card batch update: change weight to 70kg, targetSets to 4, then click card to complete
        patched_entry = client.patch(
            f"/api/workouts/entries/{bench_entry['id']}",
            json={"weightKg": 70.0, "targetSets": 4, "completed": True},
        ).json()["data"]
        assert len(patched_entry["sets"]) == 4
        assert all(s["weightKg"] == 70.0 and s["reps"] == 8 and s["completed"] for s in patched_entry["sets"])

        # Also test shrinking targetSets down to 2
        shrunk_entry = client.patch(
            f"/api/workouts/entries/{bench_entry['id']}",
            json={"targetSets": 2},
        ).json()["data"]
        assert len(shrunk_entry["sets"]) == 2
        assert all(s["completed"] for s in shrunk_entry["sets"])

        # Advance clock by 120s and finish workout -> stops timer & generates report
        fake_now[0] = 1120.0
        finished = client.post(f"/api/workouts/sessions/{sess['id']}/finish").json()["data"]
        assert finished["status"] == "completed"
        assert finished["activeStartedAt"] is None
        assert finished["durationSec"] == 120
        assert finished["accumulatedSec"] == 120
        assert finished["endedAt"] is not None

        # Active endpoint should now return None
        assert client.get("/api/workouts/active").json()["data"] is None

        # Resume workout at t=1500 -> returns to in_progress keeping 120s accumulated
        fake_now[0] = 1500.0
        resumed = client.post(f"/api/workouts/sessions/{sess['id']}/resume").json()["data"]
        assert resumed["status"] == "in_progress"
        assert resumed["endedAt"] is None
        assert resumed["accumulatedSec"] == 120
        assert resumed["activeStartedAt"] == 1500.0

        # Active endpoint returns the resumed session
        assert client.get("/api/workouts/active").json()["data"]["id"] == sess["id"]

        # Advance 45s and finish again -> total duration should be 165s
        fake_now[0] = 1545.0
        finished_again = client.post(f"/api/workouts/sessions/{sess['id']}/finish").json()["data"]
        assert finished_again["status"] == "completed"
        assert finished_again["durationSec"] == 165

        # Session history summary includes the session and supports ?month=YYYY-MM filter
        history = client.get("/api/workouts/sessions").json()["data"]
        match = next(h for h in history if h["id"] == sess["id"])
        assert match["durationSec"] == 165
        assert match["completedSets"] == 2
        assert match["totalVolumeKg"] == 2 * 70.0 * 8

        dec_sessions = client.get("/api/workouts/sessions?month=2026-12").json()["data"]
        assert any(s["id"] == sess["id"] for s in dec_sessions)
        nov_sessions = client.get("/api/workouts/sessions?month=2026-11").json()["data"]
        assert nov_sessions == []


