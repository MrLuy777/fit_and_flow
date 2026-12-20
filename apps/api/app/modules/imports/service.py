import json
import mimetypes
import sqlite3
import subprocess
from pathlib import Path
from typing import Any, Optional

from app.config import Settings
from app.db import get_connection
from app.modules.exercises.service import (
    create_exercise_with_source_video,
    find_exercise_by_name,
)
from app.modules.imports.analyzer import AIConfigMissingError, analyze_transcript_to_drafts
from app.modules.imports.asr import ASRError, transcribe_video_local
from app.modules.imports.extractors import (
    DOUYIN_URL_RE,
    extract_douyin_url,
    resolve_canonical_douyin_url,
)
from app.utils.media import (
    generate_thumbnail,
    probe_video,
    safe_remove_file,
    trim_or_copy_video,
)


def _format_yt_dlp_error(stderr: str) -> str:
    lower = stderr.lower()
    if "fresh cookies" in lower or "cookies" in lower or "sign in" in lower or "login" in lower:
        return "抖音接口要求有效的登录 Cookie，请在右上角设置中配置抖音 cookies.txt 后重试。"
    if "captcha" in lower or "verify" in lower or "blocked" in lower or "403" in lower:
        return "抖音返回风控校验（验证码/403），服务端无法绕过，请稍后再试或更换公开链接。"
    if "timed out" in lower or "network" in lower or "connection" in lower:
        return "拉取抖音视频超时或网络受限，请稍后重试。"
    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    tail = lines[-1] if lines else "未知错误"
    return f"获取抖音视频失败：{tail[:240]}"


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


def row_to_draft(row: sqlite3.Row) -> dict[str, Any]:
    clip_path = row["clip_path"]
    return {
        "id": row["id"],
        "importId": row["import_id"],
        "sortOrder": row["sort_order"],
        "name": row["name"],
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
        "shareText": row["share_text"],
        "sourceUrl": row["source_url"],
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
        "transcript": _parse_transcript(row["transcript_json"]),
        "drafts": [row_to_draft(d) for d in draft_rows],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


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
        try:
            transcript_segments = transcribe_video_local(source_video, settings)
            with db:
                db.execute(
                    """
                    UPDATE video_imports
                    SET transcript_json = ?, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (json.dumps(transcript_segments, ensure_ascii=False), import_id),
                )
        except ASRError as exc:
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
    with db:
        db.execute(
            """
            UPDATE video_imports
            SET status = 'analyzing', error_message = '', updated_at = datetime('now')
            WHERE id = ?
            """,
            (import_id,),
        )

    try:
        items = analyze_transcript_to_drafts(
            transcript_segments=transcript_segments,
            title=row["title"] or "",
            duration_sec=row["duration_sec"],
            settings=settings,
        )
    except AIConfigMissingError as exc:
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
        with db:
            db.execute(
                """
                UPDATE video_imports
                SET status = 'analysis_failed', error_message = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (f"纯文本 LLM 解析失败：{str(exc)[:260]}", import_id),
            )
        return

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

    for item in items:
        matched = find_exercise_by_name(db, item["name"])
        matched_id = matched["id"] if matched else None

        with db:
            cur = db.execute(
                """
                INSERT INTO exercise_drafts (
                    user_id, import_id, sort_order, name, muscle_group, equipment,
                    metric_type, cues_json, common_mistakes_json, notes,
                    start_sec, end_sec, matched_exercise_id, review_status
                )
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
                """,
                (
                    import_id,
                    item["sortOrder"],
                    item["name"],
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


def fetch_douyin_video_task(import_id: int, settings: Settings) -> None:
    """Background task: download Douyin video with yt-dlp, inspect metadata, then run AI analysis."""
    conn = get_connection(settings.db_path)
    try:
        row = conn.execute(
            "SELECT * FROM video_imports WHERE id = ?", (import_id,)
        ).fetchone()
        if not row:
            return

        source_url = resolve_canonical_douyin_url(row["source_url"])
        with conn:
            conn.execute(
                """
                UPDATE video_imports
                SET status = 'downloading', resolved_url = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (source_url, import_id),
            )

        imports_dir = settings.imports_dir
        imports_dir.mkdir(parents=True, exist_ok=True)
        output_tpl = str(imports_dir / f"imp_{import_id}.%(ext)s")

        cmd = [
            "yt-dlp",
            "--no-playlist",
            "--write-info-json",
            "--merge-output-format",
            "mp4",
            "-f",
            "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/b",
            "-o",
            output_tpl,
        ]
        cookies_path = settings.douyin_cookies_path
        if cookies_path.is_file():
            cmd.extend(["--cookies", str(cookies_path)])
        cmd.append(source_url)

        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired:
            with conn:
                conn.execute(
                    """
                    UPDATE video_imports
                    SET status = 'failed',
                        error_message = '下载抖音视频超时（超过 120 秒），请稍后重试。',
                        updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (import_id,),
                )
            return

        info_json_path = imports_dir / f"imp_{import_id}.info.json"
        meta_title = ""
        meta_author = ""
        resolved_url = None

        if info_json_path.is_file():
            try:
                info_data = json.loads(info_json_path.read_text(encoding="utf-8"))
                meta_title = str(info_data.get("title") or info_data.get("description") or "").strip()
                meta_author = str(
                    info_data.get("uploader")
                    or info_data.get("creator")
                    or info_data.get("channel")
                    or ""
                ).strip()
                resolved_url = info_data.get("webpage_url") or None
            except (OSError, json.JSONDecodeError):
                pass
            finally:
                info_json_path.unlink(missing_ok=True)

        if proc.returncode != 0:
            err_msg = _format_yt_dlp_error(proc.stderr or proc.stdout or "")
            with conn:
                conn.execute(
                    """
                    UPDATE video_imports
                    SET status = 'failed',
                        error_message = ?,
                        updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (err_msg, import_id),
                )
            return

        downloaded_video: Optional[Path] = None
        for candidate in sorted(imports_dir.glob(f"imp_{import_id}.*")):
            if candidate.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv", ".m4v"}:
                downloaded_video = candidate
                break

        if not downloaded_video or not downloaded_video.is_file():
            with conn:
                conn.execute(
                    """
                    UPDATE video_imports
                    SET status = 'failed',
                        error_message = 'yt-dlp 执行完成但未生成视频文件。',
                        updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (import_id,),
                )
            return

        probe = probe_video(downloaded_video)
        thumb_filename = f"imp_{import_id}_thumb.jpg"
        thumb_path = imports_dir / thumb_filename
        has_thumb = generate_thumbnail(downloaded_video, thumb_path)
        mime_type = mimetypes.guess_type(str(downloaded_video))[0] or "video/mp4"

        with conn:
            conn.execute(
                """
                UPDATE video_imports
                SET resolved_url = COALESCE(?, resolved_url),
                    title = CASE WHEN ? != '' THEN ? ELSE title END,
                    author = ?,
                    video_path = ?,
                    video_mime = ?,
                    thumbnail_path = ?,
                    duration_sec = ?,
                    width = ?,
                    height = ?,
                    file_size_bytes = ?,
                    error_message = '',
                    updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    resolved_url,
                    meta_title,
                    meta_title[:200],
                    meta_author[:100],
                    downloaded_video.name,
                    mime_type,
                    thumb_filename if has_thumb else None,
                    probe["duration_sec"],
                    probe["width"],
                    probe["height"],
                    probe["file_size_bytes"],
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


__all__ = [
    "DOUYIN_URL_RE",
    "analyze_import_background_task",
    "approve_draft_to_exercise",
    "extract_douyin_url",
    "fetch_douyin_video_task",
    "row_to_draft",
    "row_to_import",
    "run_ai_analysis_for_import",
    "sync_import_review_status",
]
