import json
import mimetypes
import sqlite3
from pathlib import Path
from typing import Literal, Optional
from uuid import uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field

from app.db import get_connection
from app.modules.exercises.router import (
    EquipmentType,
    ExerciseCategory,
    MetricType,
    MuscleGroup,
)
from app.modules.exercises.service import find_exercise_by_name
from app.modules.imports.analyzer import (
    AIConfigMissingError,
    analyze_range_to_single_exercise,
    get_public_ai_config,
    save_ai_config,
    test_ai_connection,
)
from app.modules.imports.bilibili import extract_bilibili_url
from app.modules.imports.service import (
    _parse_transcript,
    analyze_import_background_task,
    append_import_progress,
    approve_draft_to_exercise,
    fetch_bilibili_video_task,
    row_to_draft,
    row_to_import,
    sync_import_review_status,
)
from app.schemas.common import ok_response
from app.utils.media import (
    crop_video_black_bars,
    generate_thumbnail,
    probe_video,
    safe_remove_file,
    stream_media_file,
    trim_or_copy_video,
)

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v"}
MAX_VIDEO_BYTES = 200 * 1024 * 1024


class CreateBilibiliImportRequest(BaseModel):
    shareText: str = Field(min_length=1, max_length=2000)


class UpdateImportConfigRequest(BaseModel):
    provider: Optional[Literal["gemini", "openai"]] = None
    apiKey: Optional[str] = Field(default=None, max_length=500)
    model: Optional[str] = Field(default=None, max_length=120)
    baseUrl: Optional[str] = Field(default=None, max_length=300)


class AnalyzeRangeRequest(BaseModel):
    startSec: Optional[float] = Field(default=None, ge=0)
    endSec: Optional[float] = Field(default=None, gt=0)
    hintName: str = Field(default="", max_length=100)


class CreateDraftRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: ExerciseCategory = "strength"
    muscleGroup: MuscleGroup = "full_body"
    equipment: EquipmentType = "其他"
    metricType: MetricType = "weighted_reps"
    cues: list[str] = Field(default_factory=list)
    commonMistakes: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)
    startSec: Optional[float] = Field(default=None, ge=0)
    endSec: Optional[float] = Field(default=None, gt=0)


class UpdateDraftRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    category: Optional[ExerciseCategory] = None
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
    return ok_response(get_public_ai_config(request.app.state.settings))


@router.put("/config")
def update_import_config(payload: UpdateImportConfigRequest, request: Request):
    settings = request.app.state.settings
    data = payload.model_dump(exclude_unset=True)

    if any(k in data for k in ("provider", "apiKey", "model", "baseUrl")):
        current = get_public_ai_config(settings)
        save_ai_config(
            settings,
            provider=payload.provider or current["provider"],
            api_key=payload.apiKey if "apiKey" in data else None,
            model=payload.model if payload.model is not None else current["model"],
            base_url=payload.baseUrl if payload.baseUrl is not None else current["baseUrl"],
        )

    return ok_response(get_public_ai_config(settings))


@router.post("/config/test")
def test_import_config(payload: UpdateImportConfigRequest, request: Request):
    settings = request.app.state.settings
    data = payload.model_dump(exclude_unset=True)
    try:
        res = test_ai_connection(
            settings,
            provider=data.get("provider"),
            api_key=data.get("apiKey") if "apiKey" in data and data.get("apiKey") else None,
            model=data.get("model"),
            base_url=data.get("baseUrl"),
        )
        return ok_response(res)
    except AIConfigMissingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"连接测试失败：{exc}") from exc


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


@router.post("/bilibili", status_code=status.HTTP_201_CREATED)
def create_bilibili_import(
    payload: CreateBilibiliImportRequest,
    background_tasks: BackgroundTasks,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    share_text = payload.shareText.strip()
    extracted_url = extract_bilibili_url(share_text)
    if not extracted_url:
        raise HTTPException(
            status_code=400,
            detail="未识别到有效的 B站视频链接（需包含 bilibili.com/video/BV... 或 b23.tv/...）",
        )

    with db:
        cur = db.execute(
            """
            INSERT INTO video_imports (
                user_id, source_type, share_text, source_url, status
            )
            VALUES (1, 'bilibili_url', ?, ?, 'pending')
            """,
            (share_text, extracted_url),
        )
        import_id = cur.lastrowid

    append_import_progress(
        db,
        import_id,
        "pending",
        f"已识别 B站视频链接（{extracted_url}），正在排队准备拉取...",
    )
    row = db.execute("SELECT * FROM video_imports WHERE id = ?", (import_id,)).fetchone()

    background_tasks.add_task(
        fetch_bilibili_video_task, import_id, request.app.state.settings
    )
    return ok_response(row_to_import(db, row))


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_video_for_ai_import(
    background_tasks: BackgroundTasks,
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(default=""),
    db: sqlite3.Connection = Depends(_get_db),
):
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="仅支持 mp4、mov、webm、m4v 格式的本地视频文件",
        )

    imports_dir = request.app.state.settings.imports_dir
    imports_dir.mkdir(parents=True, exist_ok=True)
    video_filename = f"imp_{uuid4().hex[:12]}{ext}"
    dest_path = imports_dir / video_filename

    total_bytes = 0
    try:
        with open(dest_path, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_VIDEO_BYTES:
                    raise HTTPException(status_code=400, detail="视频文件不能超过 200MB")
                out.write(chunk)
    except Exception:
        dest_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    if total_bytes == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="上传的视频文件为空")

    probe = probe_video(dest_path)
    thumb_filename = f"{Path(video_filename).stem}_thumb.jpg"
    has_thumb = generate_thumbnail(dest_path, imports_dir / thumb_filename)
    mime_type = file.content_type or mimetypes.guess_type(str(dest_path))[0] or "video/mp4"
    effective_title = title.strip() or Path(file.filename or "本地导入视频").stem

    with db:
        cur = db.execute(
            """
            INSERT INTO video_imports (
                user_id, source_type, share_text, source_url, title, status,
                video_path, video_mime, thumbnail_path, duration_sec, width, height, file_size_bytes
            )
            VALUES (1, 'upload', '', '', ?, 'pending', ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                effective_title[:200],
                video_filename,
                mime_type,
                thumb_filename if has_thumb else None,
                probe["duration_sec"],
                probe["width"],
                probe["height"],
                probe["file_size_bytes"],
            ),
        )
        import_id = cur.lastrowid

    size_mb = round((probe["file_size_bytes"] or 0) / (1024 * 1024), 1)
    append_import_progress(
        db,
        import_id,
        "upload",
        f"离线视频上传完成（{probe['width'] or '?'}×{probe['height'] or '?'}，{size_mb}MB），已加入本机转写队列...",
    )
    row = db.execute("SELECT * FROM video_imports WHERE id = ?", (import_id,)).fetchone()

    background_tasks.add_task(
        analyze_import_background_task, import_id, request.app.state.settings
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
        raise HTTPException(status_code=400, detail="视频文件未就绪")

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


@router.post("/{import_id}/analyze-range")
def analyze_import_time_range(
    import_id: int,
    payload: AnalyzeRangeRequest,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    row = db.execute(
        "SELECT * FROM video_imports WHERE id = ? AND user_id = 1",
        (import_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="视频导入记录不存在")

    if (
        payload.startSec is not None
        and payload.endSec is not None
        and payload.endSec <= payload.startSec
    ):
        raise HTTPException(status_code=400, detail="结束时间必须大于开始时间")

    transcript_segments = _parse_transcript(row["transcript_json"])
    try:
        result = analyze_range_to_single_exercise(
            transcript_segments,
            title=row["title"] or "",
            duration_sec=row["duration_sec"],
            start_sec=payload.startSec,
            end_sec=payload.endSec,
            hint_name=payload.hintName,
            settings=request.app.state.settings,
        )
        return ok_response(result)
    except AIConfigMissingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=400, detail=f"AI 填充动作信息失败：{str(exc)[:220]}"
        ) from exc


@router.post("/{import_id}/auto-crop")
def auto_crop_import_video(
    import_id: int,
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
        raise HTTPException(status_code=400, detail="视频文件未就绪")

    imports_dir = request.app.state.settings.imports_dir
    source_video = (imports_dir / row["video_path"]).resolve()
    if not source_video.is_file():
        raise HTTPException(status_code=404, detail="源视频文件不存在")

    new_filename = f"imp_{import_id}_crop_{uuid4().hex[:8]}.mp4"
    dest_video = imports_dir / new_filename
    try:
        cropped, rect = crop_video_black_bars(source_video, dest_video)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not cropped:
        return ok_response(
            {
                "cropped": False,
                "message": "未检测到明显的纯黑边框（视频本身可能已是原生竖屏）",
                "importItem": row_to_import(db, row),
            }
        )

    probe = probe_video(dest_video)
    thumb_filename = f"{Path(new_filename).stem}_thumb.jpg"
    has_thumb = generate_thumbnail(dest_video, imports_dir / thumb_filename)

    old_video = row["video_path"]
    old_thumb = row["thumbnail_path"]

    with db:
        db.execute(
            """
            UPDATE video_imports
            SET video_path = ?,
                video_mime = 'video/mp4',
                thumbnail_path = ?,
                width = ?,
                height = ?,
                file_size_bytes = ?,
                updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (
                new_filename,
                thumb_filename if has_thumb else old_thumb,
                probe["width"],
                probe["height"],
                probe["file_size_bytes"],
                import_id,
            ),
        )

    if old_video and old_video != new_filename:
        safe_remove_file(imports_dir, old_video)
    if has_thumb and old_thumb and old_thumb != thumb_filename:
        safe_remove_file(imports_dir, old_thumb)

    # Re-slice any pending draft clips from the newly cropped video
    pending_drafts = db.execute(
        "SELECT id, start_sec, end_sec, clip_path FROM exercise_drafts WHERE import_id = ? AND review_status = 'pending'",
        (import_id,),
    ).fetchall()
    for pd in pending_drafts:
        clip_name = f"draft_{import_id}_{pd['id']}_{uuid4().hex[:6]}.mp4"
        try:
            trim_or_copy_video(dest_video, imports_dir / clip_name, pd["start_sec"], pd["end_sec"])
            with db:
                db.execute(
                    "UPDATE exercise_drafts SET clip_path = ?, updated_at = datetime('now') WHERE id = ?",
                    (clip_name, pd["id"]),
                )
            if pd["clip_path"] and pd["clip_path"] != clip_name:
                safe_remove_file(imports_dir, pd["clip_path"])
        except Exception:
            safe_remove_file(imports_dir, clip_name)

    msg = f"已自动裁切视频黑边（新分辨率 {rect[0]}×{rect[1]}）"
    append_import_progress(db, import_id, "crop", msg)
    refreshed = db.execute("SELECT * FROM video_imports WHERE id = ?", (import_id,)).fetchone()
    return ok_response(
        {
            "cropped": True,
            "message": msg,
            "importItem": row_to_import(db, refreshed),
        }
    )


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


@router.post("/{import_id}/drafts", status_code=status.HTTP_201_CREATED)
def create_manual_draft(
    import_id: int,
    payload: CreateDraftRequest,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    imp_row = db.execute(
        "SELECT * FROM video_imports WHERE id = ? AND user_id = 1",
        (import_id,),
    ).fetchone()
    if not imp_row:
        raise HTTPException(status_code=404, detail="视频导入记录不存在")

    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="动作名称不能为空")

    if (
        payload.startSec is not None
        and payload.endSec is not None
        and payload.endSec <= payload.startSec
    ):
        raise HTTPException(status_code=400, detail="结束时间必须大于开始时间")

    cues_json = json.dumps(
        [c.strip() for c in payload.cues if c and c.strip()], ensure_ascii=False
    )
    mistakes_json = json.dumps(
        [m.strip() for m in payload.commonMistakes if m and m.strip()],
        ensure_ascii=False,
    )
    matched = find_exercise_by_name(db, clean_name, category=payload.category)
    matched_id = matched["id"] if matched else None

    with db:
        max_row = db.execute(
            "SELECT COALESCE(MAX(sort_order), 0) AS m FROM exercise_drafts WHERE import_id = ?",
            (import_id,),
        ).fetchone()
        next_order = int(max_row["m"]) + 1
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
                next_order,
                clean_name,
                payload.category,
                payload.muscleGroup,
                payload.equipment,
                payload.metricType,
                cues_json,
                mistakes_json,
                payload.notes.strip(),
                payload.startSec,
                payload.endSec,
                matched_id,
            ),
        )
        draft_id = cur.lastrowid

    clip_path = None
    if (
        imp_row["video_path"]
        and (payload.startSec is not None or payload.endSec is not None)
    ):
        imports_dir = request.app.state.settings.imports_dir
        source_video = (imports_dir / imp_row["video_path"]).resolve()
        if source_video.is_file():
            clip_filename = f"draft_{import_id}_{draft_id}.mp4"
            try:
                trim_or_copy_video(
                    source_video,
                    imports_dir / clip_filename,
                    payload.startSec,
                    payload.endSec,
                )
                clip_path = clip_filename
            except Exception as exc:
                with db:
                    db.execute("DELETE FROM exercise_drafts WHERE id = ?", (draft_id,))
                raise HTTPException(status_code=400, detail=str(exc)) from exc

    with db:
        if clip_path:
            db.execute(
                "UPDATE exercise_drafts SET clip_path = ?, updated_at = datetime('now') WHERE id = ?",
                (clip_path, draft_id),
            )
        created = db.execute(
            "SELECT * FROM exercise_drafts WHERE id = ?", (draft_id,)
        ).fetchone()

    sync_import_review_status(db, import_id)
    return ok_response(row_to_draft(created))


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

    next_category = data.get("category", existing["category"])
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

    matched = find_exercise_by_name(db, next_name, category=next_category)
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
            SET name = ?, category = ?, muscle_group = ?, equipment = ?, metric_type = ?,
                cues_json = ?, common_mistakes_json = ?, notes = ?,
                start_sec = ?, end_sec = ?, clip_path = ?,
                matched_exercise_id = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (
                next_name,
                next_category,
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


@router.post("/drafts/{draft_id}/restore")
def restore_draft(draft_id: int, db: sqlite3.Connection = Depends(_get_db)):
    existing = db.execute(
        "SELECT * FROM exercise_drafts WHERE id = ? AND user_id = 1",
        (draft_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作草稿不存在")
    if existing["review_status"] == "approved":
        raise HTTPException(status_code=400, detail="已入库动作无需解除忽略")

    matched = find_exercise_by_name(
        db, existing["name"], category=existing["category"]
    )
    matched_id = matched["id"] if matched else None

    with db:
        db.execute(
            """
            UPDATE exercise_drafts
            SET review_status = 'pending',
                matched_exercise_id = ?,
                updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (matched_id, draft_id),
        )
        updated = db.execute(
            "SELECT * FROM exercise_drafts WHERE id = ?", (draft_id,)
        ).fetchone()

    sync_import_review_status(db, existing["import_id"])
    return ok_response(row_to_draft(updated))
