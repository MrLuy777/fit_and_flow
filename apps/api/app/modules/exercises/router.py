import json
import mimetypes
import sqlite3
from pathlib import Path
from typing import Literal, Optional
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field

from app.db import get_connection
from app.modules.exercises.service import row_to_exercise
from app.schemas.common import ok_response
from app.utils.media import (
    crop_video_black_bars,
    safe_remove_file,
    stream_media_file,
    trim_or_copy_video,
)

MuscleGroup = Literal[
    "chest",
    "back",
    "legs",
    "shoulders",
    "arms",
    "core",
    "full_body",
    "cardio",
]

EquipmentType = Literal[
    "杠铃",
    "哑铃",
    "器械",
    "龙门架",
    "自重",
    "壶铃",
    "弹力带",
    "有氧器械",
    "其他",
]

MetricType = Literal[
    "weighted_reps",
    "bodyweight_reps",
    "duration",
    "distance_duration",
]

ExerciseCategory = Literal[
    "warmup",
    "activation",
    "strength",
    "stretch",
]

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v"}
MAX_VIDEO_BYTES = 200 * 1024 * 1024  # 200 MB


class CreateExerciseRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: ExerciseCategory = "strength"
    muscleGroup: MuscleGroup
    equipment: EquipmentType
    metricType: MetricType = "weighted_reps"
    cues: list[str] = Field(default_factory=list)
    commonMistakes: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)


class UpdateExerciseRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    category: Optional[ExerciseCategory] = None
    muscleGroup: Optional[MuscleGroup] = None
    equipment: Optional[EquipmentType] = None
    metricType: Optional[MetricType] = None
    cues: Optional[list[str]] = None
    commonMistakes: Optional[list[str]] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    isArchived: Optional[bool] = None


class TrimExerciseVideoRequest(BaseModel):
    startSec: Optional[float] = Field(default=None, ge=0)
    endSec: Optional[float] = Field(default=None, gt=0)


def _clean_lines(items: list[str]) -> list[str]:
    return [line.strip() for line in items if line and line.strip()]


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


router = APIRouter(prefix="/api/exercises", tags=["exercises"])


@router.get("/media/{filename}")
def stream_exercise_video(filename: str, request: Request):
    return stream_media_file(request.app.state.settings.videos_dir, filename, request)


@router.get("")
def list_exercises(
    q: Optional[str] = Query(default=None),
    category: Optional[ExerciseCategory] = Query(default=None),
    muscleGroup: Optional[MuscleGroup] = Query(default=None),
    equipment: Optional[EquipmentType] = Query(default=None),
    metricType: Optional[MetricType] = Query(default=None),
    includeArchived: bool = Query(default=False),
    db: sqlite3.Connection = Depends(_get_db),
):
    clauses = ["user_id = 1"]
    params: list[object] = []

    if not includeArchived:
        clauses.append("is_archived = 0")
    if category:
        clauses.append("category = ?")
        params.append(category)
    if muscleGroup:
        clauses.append("muscle_group = ?")
        params.append(muscleGroup)
    if equipment:
        clauses.append("equipment = ?")
        params.append(equipment)
    if metricType:
        clauses.append("metric_type = ?")
        params.append(metricType)
    if q and q.strip():
        like = f"%{q.strip()}%"
        clauses.append("(name LIKE ? OR notes LIKE ? OR equipment LIKE ?)")
        params.extend([like, like, like])

    sql = f"""
        SELECT * FROM exercises
        WHERE {' AND '.join(clauses)}
        ORDER BY updated_at DESC, id DESC
    """
    rows = db.execute(sql, tuple(params)).fetchall()
    return ok_response([row_to_exercise(db, r) for r in rows])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_exercise(
    payload: CreateExerciseRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="动作名称不能为空")

    cues_json = json.dumps(_clean_lines(payload.cues), ensure_ascii=False)
    mistakes_json = json.dumps(_clean_lines(payload.commonMistakes), ensure_ascii=False)
    notes = payload.notes.strip()

    with db:
        cur = db.execute(
            """
            INSERT INTO exercises (
                user_id, name, category, muscle_group, equipment, metric_type,
                cues_json, common_mistakes_json, notes
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                payload.category,
                payload.muscleGroup,
                payload.equipment,
                payload.metricType,
                cues_json,
                mistakes_json,
                notes,
            ),
        )
        row = db.execute(
            "SELECT * FROM exercises WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()

    return ok_response(row_to_exercise(db, row, include_history=True))


@router.get("/{exercise_id}")
def get_exercise_detail(
    exercise_id: int,
    db: sqlite3.Connection = Depends(_get_db),
):
    row = db.execute(
        "SELECT * FROM exercises WHERE id = ? AND user_id = 1",
        (exercise_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="动作不存在")

    return ok_response(row_to_exercise(db, row, include_history=True))


@router.patch("/{exercise_id}")
def update_exercise(
    exercise_id: int,
    payload: UpdateExerciseRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM exercises WHERE id = ? AND user_id = 1",
        (exercise_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作不存在")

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
        json.dumps(_clean_lines(data["cues"]), ensure_ascii=False)
        if "cues" in data and data["cues"] is not None
        else existing["cues_json"]
    )
    next_mistakes = (
        json.dumps(_clean_lines(data["commonMistakes"]), ensure_ascii=False)
        if "commonMistakes" in data and data["commonMistakes"] is not None
        else existing["common_mistakes_json"]
    )
    next_notes = (
        data["notes"].strip()
        if "notes" in data and data["notes"] is not None
        else existing["notes"]
    )
    next_archived = (
        int(data["isArchived"])
        if "isArchived" in data and data["isArchived"] is not None
        else existing["is_archived"]
    )

    with db:
        db.execute(
            """
            UPDATE exercises
            SET name = ?,
                category = ?,
                muscle_group = ?,
                equipment = ?,
                metric_type = ?,
                cues_json = ?,
                common_mistakes_json = ?,
                notes = ?,
                is_archived = ?,
                updated_at = datetime('now')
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
                next_archived,
                exercise_id,
            ),
        )
        updated = db.execute(
            "SELECT * FROM exercises WHERE id = ?",
            (exercise_id,),
        ).fetchone()

    return ok_response(row_to_exercise(db, updated, include_history=True))


@router.post("/{exercise_id}/video")
async def upload_exercise_video(
    exercise_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM exercises WHERE id = ? AND user_id = 1",
        (exercise_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作不存在")

    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="仅支持 mp4、mov、webm、m4v 格式的本地视频",
        )

    videos_dir = request.app.state.settings.videos_dir
    videos_dir.mkdir(parents=True, exist_ok=True)
    new_filename = f"ex_{exercise_id}_{uuid4().hex[:12]}{ext}"
    dest_path = videos_dir / new_filename

    total_bytes = 0
    try:
        with open(dest_path, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_VIDEO_BYTES:
                    raise HTTPException(
                        status_code=400,
                        detail="视频文件不能超过 200MB",
                    )
                out.write(chunk)
    except Exception:
        dest_path.unlink(missing_ok=True)
        raise
    finally:
        await file.close()

    if total_bytes == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="上传的视频文件为空")

    mime_type = file.content_type or mimetypes.guess_type(str(dest_path))[0] or "video/mp4"
    old_video_path = existing["video_path"]

    with db:
        db.execute(
            """
            UPDATE exercises
            SET video_path = ?, video_mime = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (new_filename, mime_type, exercise_id),
        )
        updated = db.execute(
            "SELECT * FROM exercises WHERE id = ?",
            (exercise_id,),
        ).fetchone()

    if old_video_path and old_video_path != new_filename:
        safe_remove_file(videos_dir, old_video_path)

    return ok_response(row_to_exercise(db, updated, include_history=True))


@router.delete("/{exercise_id}/video")
def delete_exercise_video(
    exercise_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM exercises WHERE id = ? AND user_id = 1",
        (exercise_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作不存在")

    old_video_path = existing["video_path"]
    with db:
        db.execute(
            """
            UPDATE exercises
            SET video_path = NULL, video_mime = NULL, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (exercise_id,),
        )
        updated = db.execute(
            "SELECT * FROM exercises WHERE id = ?",
            (exercise_id,),
        ).fetchone()

    safe_remove_file(request.app.state.settings.videos_dir, old_video_path)
    return ok_response(row_to_exercise(db, updated, include_history=True))


@router.post("/{exercise_id}/auto-crop")
def auto_crop_exercise_video(
    exercise_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM exercises WHERE id = ? AND user_id = 1",
        (exercise_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作不存在")
    if not existing["video_path"]:
        raise HTTPException(status_code=400, detail="该动作尚未上传视频")

    videos_dir = request.app.state.settings.videos_dir
    source_video = (videos_dir / existing["video_path"]).resolve()
    if not source_video.is_file():
        raise HTTPException(status_code=404, detail="视频文件不存在")

    new_filename = f"ex_{exercise_id}_{uuid4().hex[:12]}.mp4"
    dest_video = videos_dir / new_filename
    try:
        cropped, rect = crop_video_black_bars(source_video, dest_video)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not cropped:
        return ok_response(
            {
                "cropped": False,
                "message": "未检测到明显的纯黑边框，保持原视频不变",
                "exercise": row_to_exercise(db, existing, include_history=True),
            }
        )

    old_video_path = existing["video_path"]
    with db:
        db.execute(
            """
            UPDATE exercises
            SET video_path = ?, video_mime = 'video/mp4', updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (new_filename, exercise_id),
        )
        updated = db.execute(
            "SELECT * FROM exercises WHERE id = ?", (exercise_id,)
        ).fetchone()

    if old_video_path and old_video_path != new_filename:
        safe_remove_file(videos_dir, old_video_path)

    return ok_response(
        {
            "cropped": True,
            "message": f"已自动裁切黑边（有效画面 {rect[0]}×{rect[1]}）",
            "exercise": row_to_exercise(db, updated, include_history=True),
        }
    )


@router.post("/{exercise_id}/trim")
def trim_exercise_video_endpoint(
    exercise_id: int,
    payload: TrimExerciseVideoRequest,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM exercises WHERE id = ? AND user_id = 1",
        (exercise_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作不存在")
    if not existing["video_path"]:
        raise HTTPException(status_code=400, detail="该动作尚未上传视频")

    if payload.startSec is None and payload.endSec is None:
        raise HTTPException(status_code=400, detail="请至少指定开始时间或结束时间")
    if (
        payload.startSec is not None
        and payload.endSec is not None
        and payload.endSec <= payload.startSec
    ):
        raise HTTPException(status_code=400, detail="结束时间必须大于开始时间")

    videos_dir = request.app.state.settings.videos_dir
    source_video = (videos_dir / existing["video_path"]).resolve()
    if not source_video.is_file():
        raise HTTPException(status_code=404, detail="视频文件不存在")

    new_filename = f"ex_{exercise_id}_{uuid4().hex[:12]}.mp4"
    dest_video = videos_dir / new_filename
    try:
        trim_or_copy_video(source_video, dest_video, payload.startSec, payload.endSec)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    old_video_path = existing["video_path"]
    with db:
        db.execute(
            """
            UPDATE exercises
            SET video_path = ?, video_mime = 'video/mp4', updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (new_filename, exercise_id),
        )
        updated = db.execute(
            "SELECT * FROM exercises WHERE id = ?", (exercise_id,)
        ).fetchone()

    if old_video_path and old_video_path != new_filename:
        safe_remove_file(videos_dir, old_video_path)

    return ok_response(row_to_exercise(db, updated, include_history=True))


@router.delete("/{exercise_id}")
def delete_or_archive_exercise(
    exercise_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM exercises WHERE id = ? AND user_id = 1",
        (exercise_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="动作不存在")

    ref_row = db.execute(
        "SELECT 1 FROM workout_entries WHERE exercise_id = ? LIMIT 1",
        (exercise_id,),
    ).fetchone()

    if ref_row:
        with db:
            db.execute(
                """
                UPDATE exercises
                SET is_archived = 1, updated_at = datetime('now')
                WHERE id = ? AND user_id = 1
                """,
                (exercise_id,),
            )
        return ok_response({"deleted": False, "archived": True, "id": exercise_id})

    with db:
        db.execute(
            "DELETE FROM exercises WHERE id = ? AND user_id = 1",
            (exercise_id,),
        )

    safe_remove_file(request.app.state.settings.videos_dir, existing["video_path"])
    return ok_response({"deleted": True, "archived": False, "id": exercise_id})
