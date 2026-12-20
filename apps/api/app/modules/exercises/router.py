import json
import mimetypes
import re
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
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from app.db import get_connection
from app.modules.exercises.service import row_to_exercise
from app.schemas.common import ok_response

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

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".m4v"}
MAX_VIDEO_BYTES = 200 * 1024 * 1024  # 200 MB


class CreateExerciseRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    muscleGroup: MuscleGroup
    equipment: EquipmentType
    metricType: MetricType = "weighted_reps"
    cues: list[str] = Field(default_factory=list)
    commonMistakes: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=2000)


class UpdateExerciseRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    muscleGroup: Optional[MuscleGroup] = None
    equipment: Optional[EquipmentType] = None
    metricType: Optional[MetricType] = None
    cues: Optional[list[str]] = None
    commonMistakes: Optional[list[str]] = None
    notes: Optional[str] = Field(default=None, max_length=2000)
    isArchived: Optional[bool] = None


def _clean_lines(items: list[str]) -> list[str]:
    return [line.strip() for line in items if line and line.strip()]


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def _safe_remove_video(videos_dir: Path, filename: str | None) -> None:
    if not filename:
        return
    clean_name = Path(filename).name
    target = (videos_dir / clean_name).resolve()
    if target.parent == videos_dir.resolve() and target.is_file():
        target.unlink(missing_ok=True)


router = APIRouter(prefix="/api/exercises", tags=["exercises"])


@router.get("/media/{filename}")
def stream_exercise_video(filename: str, request: Request):
    if Path(filename).name != filename:
        raise HTTPException(status_code=400, detail="非法视频文件名")

    videos_dir = request.app.state.settings.videos_dir.resolve()
    file_path = (videos_dir / filename).resolve()
    if file_path.parent != videos_dir or not file_path.is_file():
        raise HTTPException(status_code=404, detail="视频文件不存在")

    file_size = file_path.stat().st_size
    media_type, _ = mimetypes.guess_type(str(file_path))
    content_type = media_type or "video/mp4"

    range_header = request.headers.get("range")
    if not range_header:
        return FileResponse(
            path=file_path,
            media_type=content_type,
            headers={"Accept-Ranges": "bytes"},
        )

    match = re.match(r"^bytes=(\d*)-(\d*)$", range_header.strip())
    if not match:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="无效的 Range 请求头",
        )

    start_str, end_str = match.groups()
    if not start_str and not end_str:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="无效的 Range 范围",
        )

    if start_str:
        start = int(start_str)
        end = int(end_str) if end_str else file_size - 1
    else:
        suffix_len = int(end_str)
        start = max(file_size - suffix_len, 0)
        end = file_size - 1

    if start >= file_size or end < start:
        return StreamingResponse(
            iter(()),
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    end = min(end, file_size - 1)
    content_length = end - start + 1

    def file_iterator(chunk_size: int = 256 * 1024):
        with open(file_path, "rb") as f:
            f.seek(start)
            remaining = content_length
            while remaining > 0:
                chunk = f.read(min(chunk_size, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
    }
    return StreamingResponse(
        file_iterator(),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type=content_type,
        headers=headers,
    )


@router.get("")
def list_exercises(
    q: Optional[str] = Query(default=None),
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
                user_id, name, muscle_group, equipment, metric_type,
                cues_json, common_mistakes_json, notes
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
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
        _safe_remove_video(videos_dir, old_video_path)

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

    _safe_remove_video(request.app.state.settings.videos_dir, old_video_path)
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

    _safe_remove_video(request.app.state.settings.videos_dir, existing["video_path"])
    return ok_response({"deleted": True, "archived": False, "id": exercise_id})
