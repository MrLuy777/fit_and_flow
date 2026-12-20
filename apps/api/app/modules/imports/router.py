import json
import sqlite3
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.db import get_connection
from app.modules.exercises.router import EquipmentType, MetricType, MuscleGroup
from app.modules.exercises.service import find_exercise_by_name
from app.modules.imports.analyzer import get_public_ai_config, save_ai_config
from app.modules.imports.extractors import extract_douyin_url
from app.modules.imports.service import (
    analyze_import_background_task,
    approve_draft_to_exercise,
    fetch_douyin_video_task,
    row_to_draft,
    row_to_import,
    sync_import_review_status,
)
from app.schemas.common import ok_response
from app.utils.media import safe_remove_file, stream_media_file, trim_or_copy_video


class CreateDouyinImportRequest(BaseModel):
    shareText: str = Field(min_length=1, max_length=2000)


class UpdateImportConfigRequest(BaseModel):
    cookiesText: Optional[str] = Field(default=None, max_length=200_000)
    provider: Optional[Literal["gemini", "openai"]] = None
    apiKey: Optional[str] = Field(default=None, max_length=500)
    model: Optional[str] = Field(default=None, max_length=120)
    baseUrl: Optional[str] = Field(default=None, max_length=300)
    asrModel: Optional[Literal["small", "medium", "large-v3-turbo"]] = None


class UpdateDraftRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    muscleGroup: Optional[MuscleGroup] = None
    equipment: Optional[EquipmentType] = None
    metricType: Optional[MetricType] = None
    cues: Optional[list[str]] = None
    commonMistakes: Optional[list[str]] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    startSec: Optional[float] = Field(default=None, ge=0)
    endSec: Optional[float] = Field(default=None, gt=0)


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


router = APIRouter(prefix="/api/imports", tags=["imports"])


@router.get("/media/{filename}")
def stream_import_media(filename: str, request: Request):
    default_mime = "image/jpeg" if filename.endswith(".jpg") else "video/mp4"
    return stream_media_file(
        request.app.state.settings.imports_dir,
        filename,
        request,
        default_mime=default_mime,
    )


@router.get("/config")
def get_import_config(request: Request):
    settings = request.app.state.settings
    cookies_path = settings.douyin_cookies_path
    cookie_lines = 0
    if cookies_path.is_file():
        cookie_lines = len(
            [
                line
                for line in cookies_path.read_text(encoding="utf-8", errors="ignore").splitlines()
                if line.strip() and not line.strip().startswith("#")
            ]
        )

    ai_cfg = get_public_ai_config(settings)
    return ok_response(
        {
            "hasCookies": cookie_lines > 0,
            "cookiesLineCount": cookie_lines,
            **ai_cfg,
        }
    )


def _normalize_douyin_cookies(raw: str) -> str:
    """Ensure saved cookies conform to Netscape MozillaCookieJar format."""
    cleaned = raw.strip()
    if not cleaned:
        return ""

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    # Check if input is tab-separated Netscape format
    has_netscape_rows = any(
        not line.startswith("#") and "\t" in line for line in lines
    )
    if has_netscape_rows:
        has_header = lines[0].startswith("# Netscape HTTP Cookie File") or lines[0].startswith(
            "# HTTP Cookie File"
        )
        if has_header:
            return "\n".join(lines) + "\n"
        return "# Netscape HTTP Cookie File\n" + "\n".join(lines) + "\n"

    # Otherwise treat as raw HTTP `Cookie: k1=v1; k2=v2` header string
    header_body = cleaned
    if header_body.lower().startswith("cookie:"):
        header_body = header_body.split(":", 1)[1].strip()

    netscape_rows = ["# Netscape HTTP Cookie File"]
    for part in header_body.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        v = v.strip()
        if k:
            netscape_rows.append(f".douyin.com\tTRUE\t/\tTRUE\t2147483647\t{k}\t{v}")

    return ("\n".join(netscape_rows) + "\n") if len(netscape_rows) > 1 else ""


@router.put("/config")
def update_import_config(payload: UpdateImportConfigRequest, request: Request):
    settings = request.app.state.settings
    data = payload.model_dump(exclude_unset=True)

    if "cookiesText" in data:
        cookies_path = settings.douyin_cookies_path
        normalized = _normalize_douyin_cookies(payload.cookiesText or "")
        if not normalized:
            cookies_path.unlink(missing_ok=True)
        else:
            cookies_path.parent.mkdir(parents=True, exist_ok=True)
            cookies_path.write_text(normalized, encoding="utf-8")

    if any(k in data for k in ("provider", "apiKey", "model", "baseUrl", "asrModel")):
        current = get_public_ai_config(settings)
        save_ai_config(
            settings,
            provider=payload.provider or current["provider"],
            api_key=payload.apiKey if "apiKey" in data else None,
            model=payload.model if payload.model is not None else current["model"],
            base_url=payload.baseUrl if payload.baseUrl is not None else current["baseUrl"],
            asr_model=payload.asrModel if payload.asrModel is not None else current["asrModel"],
        )

    return get_import_config(request)


@router.get("")
def list_imports(db: sqlite3.Connection = Depends(_get_db)):
    rows = db.execute(
        """
        SELECT * FROM video_imports
        WHERE user_id = 1
        ORDER BY id DESC
        LIMIT 30
        """
    ).fetchall()
    return ok_response([row_to_import(db, r) for r in rows])


@router.post("/douyin", status_code=status.HTTP_201_CREATED)
def create_douyin_import(
    payload: CreateDouyinImportRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    share_text = payload.shareText.strip()
    extracted_url = extract_douyin_url(share_text)
    if not extracted_url:
        raise HTTPException(
            status_code=400,
            detail="未识别到有效的抖音视频链接（需包含 v.douyin.com 或 douyin.com）",
        )

    with db:
        cur = db.execute(
            """
            INSERT INTO video_imports (
                user_id, source_type, share_text, source_url, status
            )
            VALUES (1, 'douyin_url', ?, ?, 'pending')
            """,
            (share_text, extracted_url),
        )
        import_id = cur.lastrowid
        row = db.execute(
            "SELECT * FROM video_imports WHERE id = ?", (import_id,)
        ).fetchone()

    background_tasks.add_task(
        fetch_douyin_video_task, import_id, request.app.state.settings
    )
    return ok_response(row_to_import(db, row))


@router.get("/{import_id}")
def get_import_detail(import_id: int, db: sqlite3.Connection = Depends(_get_db)):
    row = db.execute(
        "SELECT * FROM video_imports WHERE id = ? AND user_id = 1",
        (import_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="视频导入记录不存在")
    return ok_response(row_to_import(db, row))


@router.post("/{import_id}/analyze")
def trigger_ai_analysis(
    import_id: int,
    background_tasks: BackgroundTasks,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    row = db.execute(
        "SELECT * FROM video_imports WHERE id = ? AND user_id = 1",
        (import_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="视频导入记录不存在")
    if not row["video_path"]:
        raise HTTPException(status_code=400, detail="视频尚未下载完成")

    with db:
        db.execute(
            "UPDATE video_imports SET status = 'analyzing', error_message = '', updated_at = datetime('now') WHERE id = ?",
            (import_id,),
        )
        updated = db.execute(
            "SELECT * FROM video_imports WHERE id = ?", (import_id,)
        ).fetchone()

    background_tasks.add_task(
        analyze_import_background_task, import_id, request.app.state.settings
    )
    return ok_response(row_to_import(db, updated))


@router.post("/{import_id}/approve-all")
def approve_all_drafts(
    import_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    imp = db.execute(
        "SELECT * FROM video_imports WHERE id = ? AND user_id = 1",
        (import_id,),
    ).fetchone()
    if not imp:
        raise HTTPException(status_code=404, detail="视频导入记录不存在")

    pending_rows = db.execute(
        """
        SELECT id FROM exercise_drafts
        WHERE import_id = ? AND user_id = 1 AND review_status = 'pending'
        ORDER BY sort_order ASC, id ASC
        """,
        (import_id,),
    ).fetchall()
    if not pending_rows:
        raise HTTPException(status_code=400, detail="没有待审核的动作草稿")

    created_exercises = []
    for pr in pending_rows:
        res = approve_draft_to_exercise(db, pr["id"], request.app.state.settings)
        created_exercises.append(res["exercise"])

    refreshed = db.execute(
        "SELECT * FROM video_imports WHERE id = ?", (import_id,)
    ).fetchone()
    return ok_response(
        {
            "importItem": row_to_import(db, refreshed),
            "createdCount": len(created_exercises),
            "exercises": created_exercises,
        }
    )


@router.delete("/{import_id}")
def delete_import(
    import_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM video_imports WHERE id = ? AND user_id = 1",
        (import_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="视频导入记录不存在")

    draft_clips = db.execute(
        "SELECT clip_path FROM exercise_drafts WHERE import_id = ?",
        (import_id,),
    ).fetchall()

    with db:
        db.execute(
            "DELETE FROM video_imports WHERE id = ? AND user_id = 1",
            (import_id,),
        )

    imports_dir = request.app.state.settings.imports_dir
    safe_remove_file(imports_dir, existing["video_path"])
    safe_remove_file(imports_dir, existing["thumbnail_path"])
    for dc in draft_clips:
        safe_remove_file(imports_dir, dc["clip_path"])
    return ok_response({"deleted": True, "id": import_id})


@router.patch("/drafts/{draft_id}")
def update_draft(
    draft_id: int,
    payload: UpdateDraftRequest,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM exercise_drafts WHERE id = ? AND user_id = 1",
        (draft_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作草稿不存在")
    if existing["review_status"] == "approved":
        raise HTTPException(status_code=400, detail="已入库的动作请在动作库中编辑")

    data = payload.model_dump(exclude_unset=True)
    next_name = (
        data["name"].strip() if "name" in data and data["name"] is not None else existing["name"]
    )
    if not next_name:
        raise HTTPException(status_code=400, detail="动作名称不能为空")

    next_muscle = data.get("muscleGroup", existing["muscle_group"])
    next_equipment = data.get("equipment", existing["equipment"])
    next_metric = data.get("metricType", existing["metric_type"])
    next_cues = (
        json.dumps([c.strip() for c in data["cues"] if c.strip()], ensure_ascii=False)
        if "cues" in data and data["cues"] is not None
        else existing["cues_json"]
    )
    next_mistakes = (
        json.dumps([m.strip() for m in data["commonMistakes"] if m.strip()], ensure_ascii=False)
        if "commonMistakes" in data and data["commonMistakes"] is not None
        else existing["common_mistakes_json"]
    )
    next_notes = (
        data["notes"].strip()
        if "notes" in data and data["notes"] is not None
        else existing["notes"]
    )
    next_start = data["startSec"] if "startSec" in data else existing["start_sec"]
    next_end = data["endSec"] if "endSec" in data else existing["end_sec"]

    if next_start is not None and next_end is not None and next_end <= next_start:
        raise HTTPException(status_code=400, detail="结束时间必须大于开始时间")

    matched = find_exercise_by_name(db, next_name)
    matched_id = matched["id"] if matched else None

    clip_path = existing["clip_path"]
    if "startSec" in data or "endSec" in data:
        imp_row = db.execute(
            "SELECT video_path FROM video_imports WHERE id = ?",
            (existing["import_id"],),
        ).fetchone()
        if imp_row and imp_row["video_path"]:
            imports_dir = request.app.state.settings.imports_dir
            source_video = (imports_dir / imp_row["video_path"]).resolve()
            if source_video.is_file():
                clip_filename = f"draft_{existing['import_id']}_{draft_id}.mp4"
                try:
                    trim_or_copy_video(
                        source_video,
                        imports_dir / clip_filename,
                        next_start,
                        next_end,
                    )
                    clip_path = clip_filename
                except Exception as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc

    with db:
        db.execute(
            """
            UPDATE exercise_drafts
            SET name = ?, muscle_group = ?, equipment = ?, metric_type = ?,
                cues_json = ?, common_mistakes_json = ?, notes = ?,
                start_sec = ?, end_sec = ?, clip_path = ?,
                matched_exercise_id = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (
                next_name,
                next_muscle,
                next_equipment,
                next_metric,
                next_cues,
                next_mistakes,
                next_notes,
                next_start,
                next_end,
                clip_path,
                matched_id,
                draft_id,
            ),
        )
        updated = db.execute(
            "SELECT * FROM exercise_drafts WHERE id = ?", (draft_id,)
        ).fetchone()

    return ok_response(row_to_draft(updated))


@router.post("/drafts/{draft_id}/approve", status_code=status.HTTP_201_CREATED)
def approve_draft(
    draft_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    try:
        res = approve_draft_to_exercise(db, draft_id, request.app.state.settings)
        return ok_response(res)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/drafts/{draft_id}/reject")
def reject_draft(draft_id: int, db: sqlite3.Connection = Depends(_get_db)):
    existing = db.execute(
        "SELECT * FROM exercise_drafts WHERE id = ? AND user_id = 1",
        (draft_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作草稿不存在")
    if existing["review_status"] == "approved":
        raise HTTPException(status_code=400, detail="已入库动作不能直接忽略")

    with db:
        db.execute(
            """
            UPDATE exercise_drafts
            SET review_status = 'rejected', updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (draft_id,),
        )
        updated = db.execute(
            "SELECT * FROM exercise_drafts WHERE id = ?", (draft_id,)
        ).fetchone()

    sync_import_review_status(db, existing["import_id"])
    return ok_response(row_to_draft(updated))
