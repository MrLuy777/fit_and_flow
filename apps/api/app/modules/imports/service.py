import json
import mimetypes
import sqlite3
from datetime import datetime
from typing import Any, Optional

from app.config import Settings
from app.db import get_connection
from app.modules.exercises.service import (
    create_exercise_with_source_video,
    find_exercise_by_name,
)
from app.modules.imports.analyzer import (
    AIConfigMissingError,
    analyze_transcript_to_drafts,
    get_public_ai_config,
)
from app.modules.imports.asr import ASRError, transcribe_video_local
from app.modules.imports.bilibili import BilibiliDownloadError, download_bilibili_video
from app.utils.media import (
    generate_thumbnail,
    probe_video,
    safe_remove_file,
    trim_or_copy_video,
)


def append_import_progress(
    db: sqlite3.Connection,
    import_id: int,
    stage: str,
    message: str,
) -> None:
    """Update current progress message and append a timestamped entry to progress_logs_json."""
    row = db.execute(
        "SELECT progress_logs_json FROM video_imports WHERE id = ?", (import_id,)
    ).fetchone()
    logs: list[dict[str, str]] = []
    if row and row["progress_logs_json"]:
        try:
            parsed = json.loads(row["progress_logs_json"])
            if isinstance(parsed, list):
                logs = parsed[-49:]
        except json.JSONDecodeError:
            logs = []

    logs.append(
        {
            "time": datetime.now().strftime("%H:%M:%S"),
            "stage": stage,
            "message": message,
        }
    )
    with db:
        db.execute(
            """
            UPDATE video_imports
            SET progress_message = ?,
                progress_logs_json = ?,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (message[:300], json.dumps(logs, ensure_ascii=False), import_id),
        )


def set_import_live_message(
    db: sqlite3.Connection,
    import_id: int,
    message: str,
) -> None:
    """Update only the live progress banner message without spamming progress_logs_json."""
    with db:
        db.execute(
            """
            UPDATE video_imports
            SET progress_message = ?,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (message[:300], import_id),
        )


def _parse_json_list(raw: Optional[str]) -> list[str]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [str(x) for x in data if str(x).strip()]
    except json.JSONDecodeError:
        pass
    return []


def _parse_transcript(raw: Optional[str]) -> list[dict[str, Any]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [
                {
                    "start": float(seg.get("start", 0.0)),
                    "end": float(seg.get("end", 0.0)),
                    "text": str(seg.get("text", "")),
                }
                for seg in data
                if isinstance(seg, dict) and str(seg.get("text", "")).strip()
            ]
    except json.JSONDecodeError:
        pass
    return []


def row_to_draft(row: sqlite3.Row) -> dict[str, Any]:
    clip_path = row["clip_path"]
    return {
        "id": row["id"],
        "importId": row["import_id"],
        "sortOrder": row["sort_order"],
        "name": row["name"],
        "category": row["category"],
        "muscleGroup": row["muscle_group"],
        "equipment": row["equipment"],
        "metricType": row["metric_type"],
        "cues": _parse_json_list(row["cues_json"]),
        "commonMistakes": _parse_json_list(row["common_mistakes_json"]),
        "notes": row["notes"] or "",
        "startSec": float(row["start_sec"]) if row["start_sec"] is not None else None,
        "endSec": float(row["end_sec"]) if row["end_sec"] is not None else None,
        "clipUrl": f"/api/imports/media/{clip_path}" if clip_path else None,
        "matchedExerciseId": row["matched_exercise_id"],
        "reviewStatus": row["review_status"],
        "approvedExerciseId": row["approved_exercise_id"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def row_to_import(db: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    video_path = row["video_path"]
    thumb_path = row["thumbnail_path"]
    draft_rows = db.execute(
        """
        SELECT * FROM exercise_drafts
        WHERE import_id = ? AND user_id = 1
        ORDER BY sort_order ASC, id ASC
        """,
        (row["id"],),
    ).fetchall()

    return {
        "id": row["id"],
        "userId": row["user_id"],
        "sourceType": row["source_type"],
        "sourceUrl": row["source_url"] or "",
        "resolvedUrl": row["resolved_url"],
        "title": row["title"] or "",
        "author": row["author"] or "",
        "status": row["status"],
        "errorMessage": row["error_message"] or "",
        "videoUrl": f"/api/imports/media/{video_path}" if video_path else None,
        "thumbnailUrl": f"/api/imports/media/{thumb_path}" if thumb_path else None,
        "durationSec": float(row["duration_sec"]) if row["duration_sec"] is not None else None,
        "width": int(row["width"]) if row["width"] is not None else None,
        "height": int(row["height"]) if row["height"] is not None else None,
        "fileSizeBytes": int(row["file_size_bytes"]) if row["file_size_bytes"] is not None else None,
        "metadata": _parse_metadata(row["metadata_json"]) if "metadata_json" in row.keys() else {},
        "progressMessage": (row["progress_message"] or "") if "progress_message" in row.keys() else "",
        "progressLogs": _parse_progress_logs(row["progress_logs_json"]) if "progress_logs_json" in row.keys() else [],
        "transcript": _parse_transcript(row["transcript_json"]),
        "drafts": [row_to_draft(d) for d in draft_rows],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def _parse_progress_logs(raw: Optional[str]) -> list[dict[str, str]]:
    if not raw:
        return []
    try:
        data = json.loads(raw)
        if isinstance(data, list):
            return [
                {
                    "time": str(x.get("time", "")),
                    "stage": str(x.get("stage", "")),
                    "message": str(x.get("message", "")),
                }
                for x in data
                if isinstance(x, dict) and str(x.get("message", "")).strip()
            ]
    except json.JSONDecodeError:
        pass
    return []


def _parse_metadata(raw: Optional[str]) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        data = json.loads(raw)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    return {}


def sync_import_review_status(db: sqlite3.Connection, import_id: int) -> None:
    counts = db.execute(
        """
        SELECT
            COUNT(*) AS total,
            SUM(CASE WHEN review_status = 'pending' THEN 1 ELSE 0 END) AS pending_cnt
        FROM exercise_drafts
        WHERE import_id = ? AND user_id = 1
        """,
        (import_id,),
    ).fetchone()
    if counts and counts["total"] > 0:
        next_status = "completed" if (counts["pending_cnt"] or 0) == 0 else "ready_for_review"
        with db:
            db.execute(
                "UPDATE video_imports SET status = ?, updated_at = datetime('now') WHERE id = ?",
                (next_status, import_id),
            )


def run_ai_analysis_for_import(
    db: sqlite3.Connection,
    import_id: int,
    settings: Settings,
    *,
    force_retranscribe: bool = False,
) -> None:
    row = db.execute(
        "SELECT * FROM video_imports WHERE id = ? AND user_id = 1",
        (import_id,),
    ).fetchone()
    if not row or not row["video_path"]:
        return

    source_video = (settings.imports_dir / row["video_path"]).resolve()
    if not source_video.is_file():
        with db:
            db.execute(
                """
                UPDATE video_imports
                SET status = 'analysis_failed',
                    error_message = '本地视频文件不存在，无法提取时间轴。',
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (import_id,),
            )
        return

    # Step 1: Local GPU Whisper ASR (only if transcript_json is empty or force_retranscribe)
    transcript_segments = [] if force_retranscribe else _parse_transcript(row["transcript_json"])
    if not transcript_segments:
        with db:
            db.execute(
                """
                UPDATE video_imports
                SET status = 'transcribing', error_message = '', updated_at = datetime('now')
                WHERE id = ?
                """,
                (import_id,),
            )
        append_import_progress(
            db,
            import_id,
            "transcribe",
            f"开始提取音轨并启动本机 GPU ({settings.asr_model_name}) 语音转写...",
        )
        try:
            transcript_segments = transcribe_video_local(
                source_video,
                settings,
                on_progress=lambda msg: append_import_progress(db, import_id, "transcribe", msg),
            )
            with db:
                db.execute(
                    """
                    UPDATE video_imports
                    SET transcript_json = ?, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (json.dumps(transcript_segments, ensure_ascii=False), import_id),
                )
            append_import_progress(
                db,
                import_id,
                "transcribe",
                f"语音转写完成，共识别出 {len(transcript_segments)} 段带时间戳的中文讲解。",
            )
        except ASRError as exc:
            append_import_progress(db, import_id, "error", str(exc))
            with db:
                db.execute(
                    """
                    UPDATE video_imports
                    SET status = 'analysis_failed', error_message = ?, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (str(exc), import_id),
                )
            return

    # Step 2: Pure-text LLM parsing using ONLY prompt + transcript timeline
    ai_cfg = get_public_ai_config(settings)
    model_hint = ai_cfg["model"] or ("gemini-2.5-flash" if ai_cfg["provider"] == "gemini" else "gpt-4o-mini")
    with db:
        db.execute(
            """
            UPDATE video_imports
            SET status = 'analyzing', error_message = '', updated_at = datetime('now')
            WHERE id = ?
            """,
            (import_id,),
        )
    append_import_progress(
        db,
        import_id,
        "analyze",
        f"正在发送 {len(transcript_segments)} 段纯文字时间轴给 {ai_cfg['provider']} ({model_hint}) 拆解动作...",
    )

    try:
        metadata = _parse_metadata(row["metadata_json"]) if "metadata_json" in row.keys() else {}
        items = analyze_transcript_to_drafts(
            transcript_segments=transcript_segments,
            title=row["title"] or "",
            duration_sec=row["duration_sec"],
            settings=settings,
            metadata=metadata,
        )
    except AIConfigMissingError as exc:
        append_import_progress(db, import_id, "warning", "已保存语音时间轴，等待配置纯文本 LLM API Key。")
        with db:
            db.execute(
                """
                UPDATE video_imports
                SET status = 'needs_ai_config', error_message = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (str(exc), import_id),
            )
        return
    except Exception as exc:
        err_msg = f"纯文本 LLM 解析失败：{str(exc)[:260]}"
        append_import_progress(db, import_id, "error", err_msg)
        with db:
            db.execute(
                """
                UPDATE video_imports
                SET status = 'analysis_failed', error_message = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (err_msg, import_id),
            )
        return

    append_import_progress(
        db,
        import_id,
        "slice",
        f"LLM 已拆解出 {len(items)} 个动作，正在使用 ffmpeg 逐个裁切演示片段...",
    )

    # Clear old pending drafts & clips before writing newly analyzed drafts
    old_drafts = db.execute(
        "SELECT id, clip_path FROM exercise_drafts WHERE import_id = ? AND review_status = 'pending'",
        (import_id,),
    ).fetchall()
    for od in old_drafts:
        safe_remove_file(settings.imports_dir, od["clip_path"])
    with db:
        db.execute(
            "DELETE FROM exercise_drafts WHERE import_id = ? AND review_status = 'pending'",
            (import_id,),
        )

    total_items = len(items)
    for idx, item in enumerate(items, start=1):
        category = item.get("category") or "strength"
        matched = find_exercise_by_name(db, item["name"], category=category)
        matched_id = matched["id"] if matched else None

        with db:
            cur = db.execute(
                """
                INSERT INTO exercise_drafts (
                    user_id, import_id, sort_order, name, category, muscle_group, equipment,
                    metric_type, cues_json, common_mistakes_json, notes,
                    start_sec, end_sec, matched_exercise_id, review_status
                )
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                """,
                (
                    import_id,
                    item["sortOrder"],
                    item["name"],
                    category,
                    item["muscleGroup"],
                    item["equipment"],
                    item["metricType"],
                    json.dumps(item["cues"], ensure_ascii=False),
                    json.dumps(item["commonMistakes"], ensure_ascii=False),
                    item["notes"],
                    item["startSec"],
                    item["endSec"],
                    matched_id,
                ),
            )
            draft_id = cur.lastrowid

        append_import_progress(
            db,
            import_id,
            "slice",
            f"正在裁切动作片段 ({idx}/{total_items})：{item['name']}（{item['startSec'] or 0}s - {item['endSec'] or '末'}s）",
        )
        clip_filename = f"draft_{import_id}_{draft_id}.mp4"
        clip_dest = settings.imports_dir / clip_filename
        try:
            trim_or_copy_video(
                source_video,
                clip_dest,
                item["startSec"],
                item["endSec"],
            )
            with db:
                db.execute(
                    "UPDATE exercise_drafts SET clip_path = ? WHERE id = ?",
                    (clip_filename, draft_id),
                )
        except Exception:
            safe_remove_file(settings.imports_dir, clip_filename)

    append_import_progress(
        db,
        import_id,
        "done",
        f"全部处理完成！共生成 {total_items} 个待审核动作，请逐条核对或一键入库。",
    )
    with db:
        db.execute(
            """
            UPDATE video_imports
            SET status = 'ready_for_review', error_message = '', updated_at = datetime('now')
            WHERE id = ?
            """,
            (import_id,),
        )


def analyze_import_background_task(import_id: int, settings: Settings) -> None:
    conn = get_connection(settings.db_path)
    try:
        run_ai_analysis_for_import(conn, import_id, settings)
    finally:
        conn.close()


def fetch_bilibili_video_task(import_id: int, settings: Settings) -> None:
    """Background task: download Bilibili 480p-720p H.264 MP4 (proxy then direct) and run AI analysis."""
    conn = get_connection(settings.db_path)
    try:
        row = conn.execute(
            "SELECT * FROM video_imports WHERE id = ?", (import_id,)
        ).fetchone()
        if not row:
            return

        with conn:
            conn.execute(
                "UPDATE video_imports SET status = 'downloading', error_message = '', updated_at = datetime('now') WHERE id = ?",
                (import_id,),
            )
        append_import_progress(conn, import_id, "download", "开始解析 B站视频信息...")

        try:
            dl = download_bilibili_video(
                row["source_url"],
                settings.imports_dir,
                import_id,
                on_progress=lambda msg: append_import_progress(conn, import_id, "download", msg),
                on_live_progress=lambda msg: set_import_live_message(conn, import_id, msg),
            )
        except BilibiliDownloadError as exc:
            append_import_progress(conn, import_id, "error", str(exc))
            with conn:
                conn.execute(
                    """
                    UPDATE video_imports
                    SET status = 'failed', error_message = ?, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (str(exc), import_id),
                )
            return

        video_path = dl["videoPath"]
        probe = probe_video(video_path)
        thumb_filename = f"imp_{import_id}_thumb.jpg"
        has_thumb = generate_thumbnail(video_path, settings.imports_dir / thumb_filename)
        mime_type = mimetypes.guess_type(str(video_path))[0] or "video/mp4"
        size_mb = round((probe["file_size_bytes"] or 0) / (1024 * 1024), 1)
        ch_count = len(dl["chapters"])
        append_import_progress(
            conn,
            import_id,
            "download",
            f"B站视频下载完成（{probe['width'] or '?'}×{probe['height'] or '?'}，{size_mb}MB，识别到 {ch_count} 个章节）。",
        )
        metadata_json = json.dumps(
            {
                "description": dl["description"],
                "chapters": dl["chapters"],
            },
            ensure_ascii=False,
        )

        with conn:
            conn.execute(
                """
                UPDATE video_imports
                SET resolved_url = ?,
                    title = CASE WHEN ? != '' THEN ? ELSE title END,
                    author = ?,
                    video_path = ?,
                    video_mime = ?,
                    thumbnail_path = ?,
                    duration_sec = ?,
                    width = ?,
                    height = ?,
                    file_size_bytes = ?,
                    metadata_json = ?,
                    error_message = '',
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    dl["resolvedUrl"],
                    dl["title"],
                    dl["title"],
                    dl["author"],
                    video_path.name,
                    mime_type,
                    thumb_filename if has_thumb else None,
                    probe["duration_sec"],
                    probe["width"],
                    probe["height"],
                    probe["file_size_bytes"],
                    metadata_json,
                    import_id,
                ),
            )

        run_ai_analysis_for_import(conn, import_id, settings)
    finally:
        conn.close()


def approve_draft_to_exercise(
    db: sqlite3.Connection, draft_id: int, settings: Settings
) -> dict[str, Any]:
    draft = db.execute(
        "SELECT * FROM exercise_drafts WHERE id = ? AND user_id = 1",
        (draft_id,),
    ).fetchone()
    if not draft:
        raise LookupError("待审核动作不存在")
    if draft["review_status"] == "approved" and draft["approved_exercise_id"]:
        raise ValueError("该动作已审核入库")

    import_row = db.execute(
        "SELECT * FROM video_imports WHERE id = ? AND user_id = 1",
        (draft["import_id"],),
    ).fetchone()
    if not import_row or not import_row["video_path"]:
        raise ValueError("关联源视频不存在")

    clip_path = draft["clip_path"]
    if clip_path and (settings.imports_dir / clip_path).is_file():
        source_for_exercise = (settings.imports_dir / clip_path).resolve()
        start_sec = None
        end_sec = None
    else:
        source_for_exercise = (settings.imports_dir / import_row["video_path"]).resolve()
        start_sec = draft["start_sec"]
        end_sec = draft["end_sec"]

    created_ex = create_exercise_with_source_video(
        db,
        settings.videos_dir,
        name=draft["name"],
        category=draft["category"],
        muscle_group=draft["muscle_group"],
        equipment=draft["equipment"],
        metric_type=draft["metric_type"],
        cues=_parse_json_list(draft["cues_json"]),
        common_mistakes=_parse_json_list(draft["common_mistakes_json"]),
        notes=draft["notes"] or "",
        source_video_path=source_for_exercise,
        start_sec=start_sec,
        end_sec=end_sec,
    )

    with db:
        db.execute(
            """
            UPDATE exercise_drafts
            SET review_status = 'approved',
                approved_exercise_id = ?,
                updated_at = datetime('now')
            WHERE id = ?
            """,
            (created_ex["id"], draft_id),
        )
        updated_draft = db.execute(
            "SELECT * FROM exercise_drafts WHERE id = ?", (draft_id,)
        ).fetchone()

    sync_import_review_status(db, draft["import_id"])
    return {"draft": row_to_draft(updated_draft), "exercise": created_ex}
