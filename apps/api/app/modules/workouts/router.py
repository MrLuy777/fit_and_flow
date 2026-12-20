import sqlite3
from datetime import datetime
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.db import get_connection
from app.modules.exercises.service import compute_exercise_pr
from app.schemas.common import ok_response


class AddWorkoutEntryRequest(BaseModel):
    exerciseId: int
    sessionDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    title: Optional[str] = Field(default=None, max_length=100)


class UpdateSessionRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=100)
    notes: Optional[str] = Field(default=None, max_length=2000)


class UpdateSetRequest(BaseModel):
    weightKg: Optional[float] = Field(default=None, ge=0)
    reps: Optional[int] = Field(default=None, ge=0)
    durationSec: Optional[int] = Field(default=None, ge=0)
    distanceM: Optional[float] = Field(default=None, ge=0)
    completed: Optional[bool] = None


def _today_str() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def _default_set_values(
    db: sqlite3.Connection, exercise_id: int, metric_type: str
) -> dict[str, Any]:
    last_set = db.execute(
        """
        SELECT ws.weight_kg, ws.reps, ws.duration_sec, ws.distance_m
        FROM workout_sets ws
        JOIN workout_entries we ON we.id = ws.entry_id
        JOIN workout_sessions sess ON sess.id = we.session_id
        WHERE we.exercise_id = ? AND we.user_id = 1 AND ws.completed = 1
        ORDER BY sess.session_date DESC, ws.id DESC
        LIMIT 1
        """,
        (exercise_id,),
    ).fetchone()

    if last_set:
        return {
            "weight_kg": last_set["weight_kg"],
            "reps": last_set["reps"],
            "duration_sec": last_set["duration_sec"],
            "distance_m": last_set["distance_m"],
        }

    if metric_type == "weighted_reps":
        return {"weight_kg": 20.0, "reps": 10, "duration_sec": None, "distance_m": None}
    if metric_type == "bodyweight_reps":
        return {"weight_kg": 0.0, "reps": 10, "duration_sec": None, "distance_m": None}
    if metric_type == "duration":
        return {"weight_kg": None, "reps": None, "duration_sec": 60, "distance_m": None}
    return {"weight_kg": None, "reps": None, "duration_sec": 600, "distance_m": 1000.0}


def _row_to_set(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "entryId": row["entry_id"],
        "setOrder": row["set_order"],
        "weightKg": float(row["weight_kg"]) if row["weight_kg"] is not None else None,
        "reps": int(row["reps"]) if row["reps"] is not None else None,
        "durationSec": int(row["duration_sec"]) if row["duration_sec"] is not None else None,
        "distanceM": float(row["distance_m"]) if row["distance_m"] is not None else None,
        "completed": bool(row["completed"]),
    }


def _serialize_session(
    db: sqlite3.Connection, session_row: sqlite3.Row
) -> dict[str, Any]:
    entry_rows = db.execute(
        """
        SELECT
            we.id AS entry_id,
            we.sort_order,
            ex.id AS ex_id,
            ex.name AS ex_name,
            ex.category AS ex_category,
            ex.muscle_group AS ex_muscle_group,
            ex.equipment AS ex_equipment,
            ex.metric_type AS ex_metric_type,
            ex.video_path AS ex_video_path,
            ex.is_archived AS ex_is_archived
        FROM workout_entries we
        JOIN exercises ex ON ex.id = we.exercise_id
        WHERE we.session_id = ? AND we.user_id = 1
        ORDER BY we.sort_order ASC, we.id ASC
        """,
        (session_row["id"],),
    ).fetchall()

    entries: list[dict[str, Any]] = []
    for er in entry_rows:
        set_rows = db.execute(
            """
            SELECT * FROM workout_sets
            WHERE entry_id = ? AND user_id = 1
            ORDER BY set_order ASC, id ASC
            """,
            (er["entry_id"],),
        ).fetchall()

        baseline_pr = compute_exercise_pr(
            db,
            er["ex_id"],
            er["ex_metric_type"],
            exclude_session_date=session_row["session_date"],
        )
        current_pr = compute_exercise_pr(db, er["ex_id"], er["ex_metric_type"])

        entries.append(
            {
                "id": er["entry_id"],
                "exerciseId": er["ex_id"],
                "sortOrder": er["sort_order"],
                "exercise": {
                    "id": er["ex_id"],
                    "name": er["ex_name"],
                    "category": er["ex_category"],
                    "muscleGroup": er["ex_muscle_group"],
                    "equipment": er["ex_equipment"],
                    "metricType": er["ex_metric_type"],
                    "hasVideo": bool(er["ex_video_path"]),
                    "videoUrl": (
                        f"/api/exercises/media/{er['ex_video_path']}"
                        if er["ex_video_path"]
                        else None
                    ),
                    "isArchived": bool(er["ex_is_archived"]),
                },
                "baselinePr": baseline_pr,
                "currentPr": current_pr,
                "sets": [_row_to_set(sr) for sr in set_rows],
            }
        )

    return {
        "id": session_row["id"],
        "sessionDate": session_row["session_date"],
        "title": session_row["title"],
        "notes": session_row["notes"] or "",
        "entries": entries,
    }


router = APIRouter(prefix="/api/workouts", tags=["workouts"])


@router.get("/session")
def get_workout_session(
    date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    db: sqlite3.Connection = Depends(_get_db),
):
    target_date = date or _today_str()
    session_row = db.execute(
        """
        SELECT * FROM workout_sessions
        WHERE user_id = 1 AND session_date = ?
        """,
        (target_date,),
    ).fetchone()

    if not session_row:
        return ok_response(
            {
                "id": None,
                "sessionDate": target_date,
                "title": "今日训练",
                "notes": "",
                "entries": [],
            }
        )

    return ok_response(_serialize_session(db, session_row))


@router.patch("/sessions/{session_id}")
def update_workout_session(
    session_id: int,
    payload: UpdateSessionRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM workout_sessions WHERE id = ? AND user_id = 1",
        (session_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="训练场次不存在")

    data = payload.model_dump(exclude_unset=True)
    next_title = (
        data["title"].strip()
        if "title" in data and data["title"] is not None
        else existing["title"]
    )
    next_notes = (
        data["notes"].strip()
        if "notes" in data and data["notes"] is not None
        else existing["notes"]
    )

    with db:
        db.execute(
            """
            UPDATE workout_sessions
            SET title = ?, notes = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (next_title, next_notes, session_id),
        )
        updated = db.execute(
            "SELECT * FROM workout_sessions WHERE id = ?", (session_id,)
        ).fetchone()

    return ok_response(_serialize_session(db, updated))


@router.post("/entries", status_code=status.HTTP_201_CREATED)
def add_workout_entry(
    payload: AddWorkoutEntryRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    ex = db.execute(
        "SELECT * FROM exercises WHERE id = ? AND user_id = 1 AND is_archived = 0",
        (payload.exerciseId,),
    ).fetchone()
    if not ex:
        raise HTTPException(status_code=404, detail="动作不存在或已归档")

    target_date = payload.sessionDate or _today_str()
    defaults = _default_set_values(db, ex["id"], ex["metric_type"])

    with db:
        session_row = db.execute(
            """
            SELECT * FROM workout_sessions
            WHERE user_id = 1 AND session_date = ?
            """,
            (target_date,),
        ).fetchone()

        if not session_row:
            cur = db.execute(
                """
                INSERT INTO workout_sessions (user_id, session_date, title)
                VALUES (1, ?, ?)
                """,
                (target_date, (payload.title or "今日训练").strip() or "今日训练"),
            )
            session_id = cur.lastrowid
        else:
            session_id = session_row["id"]

        max_order_row = db.execute(
            "SELECT COALESCE(MAX(sort_order), 0) AS m FROM workout_entries WHERE session_id = ?",
            (session_id,),
        ).fetchone()
        next_sort = int(max_order_row["m"]) + 1

        entry_cur = db.execute(
            """
            INSERT INTO workout_entries (user_id, session_id, exercise_id, sort_order)
            VALUES (1, ?, ?, ?)
            """,
            (session_id, ex["id"], next_sort),
        )
        entry_id = entry_cur.lastrowid

        db.execute(
            """
            INSERT INTO workout_sets (
                user_id, entry_id, set_order, weight_kg, reps, duration_sec, distance_m, completed
            )
            VALUES (1, ?, 1, ?, ?, ?, ?, 0)
            """,
            (
                entry_id,
                defaults["weight_kg"],
                defaults["reps"],
                defaults["duration_sec"],
                defaults["distance_m"],
            ),
        )

        updated_session = db.execute(
            "SELECT * FROM workout_sessions WHERE id = ?", (session_id,)
        ).fetchone()

    return ok_response(_serialize_session(db, updated_session))


@router.delete("/entries/{entry_id}")
def delete_workout_entry(entry_id: int, db: sqlite3.Connection = Depends(_get_db)):
    with db:
        cur = db.execute(
            "DELETE FROM workout_entries WHERE id = ? AND user_id = 1",
            (entry_id,),
        )
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="训练动作条目不存在")
    return ok_response({"deleted": True, "id": entry_id})


@router.post("/entries/{entry_id}/sets", status_code=status.HTTP_201_CREATED)
def add_workout_set(entry_id: int, db: sqlite3.Connection = Depends(_get_db)):
    entry_row = db.execute(
        """
        SELECT we.*, ex.metric_type
        FROM workout_entries we
        JOIN exercises ex ON ex.id = we.exercise_id
        WHERE we.id = ? AND we.user_id = 1
        """,
        (entry_id,),
    ).fetchone()
    if not entry_row:
        raise HTTPException(status_code=404, detail="训练动作条目不存在")

    last_set = db.execute(
        """
        SELECT * FROM workout_sets
        WHERE entry_id = ? AND user_id = 1
        ORDER BY set_order DESC, id DESC
        LIMIT 1
        """,
        (entry_id,),
    ).fetchone()

    if last_set:
        values = {
            "weight_kg": last_set["weight_kg"],
            "reps": last_set["reps"],
            "duration_sec": last_set["duration_sec"],
            "distance_m": last_set["distance_m"],
        }
        next_order = int(last_set["set_order"]) + 1
    else:
        values = _default_set_values(
            db, entry_row["exercise_id"], entry_row["metric_type"]
        )
        next_order = 1

    with db:
        cur = db.execute(
            """
            INSERT INTO workout_sets (
                user_id, entry_id, set_order, weight_kg, reps, duration_sec, distance_m, completed
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                entry_id,
                next_order,
                values["weight_kg"],
                values["reps"],
                values["duration_sec"],
                values["distance_m"],
            ),
        )
        created = db.execute(
            "SELECT * FROM workout_sets WHERE id = ?", (cur.lastrowid,)
        ).fetchone()

    return ok_response(_row_to_set(created))


@router.patch("/sets/{set_id}")
def update_workout_set(
    set_id: int,
    payload: UpdateSetRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM workout_sets WHERE id = ? AND user_id = 1",
        (set_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="训练组记录不存在")

    data = payload.model_dump(exclude_unset=True)
    next_weight = data["weightKg"] if "weightKg" in data else existing["weight_kg"]
    next_reps = data["reps"] if "reps" in data else existing["reps"]
    next_duration = (
        data["durationSec"] if "durationSec" in data else existing["duration_sec"]
    )
    next_distance = (
        data["distanceM"] if "distanceM" in data else existing["distance_m"]
    )
    next_completed = (
        int(data["completed"])
        if "completed" in data and data["completed"] is not None
        else existing["completed"]
    )

    with db:
        db.execute(
            """
            UPDATE workout_sets
            SET weight_kg = ?,
                reps = ?,
                duration_sec = ?,
                distance_m = ?,
                completed = ?,
                updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (
                next_weight,
                next_reps,
                next_duration,
                next_distance,
                next_completed,
                set_id,
            ),
        )
        updated = db.execute(
            "SELECT * FROM workout_sets WHERE id = ?", (set_id,)
        ).fetchone()

    return ok_response(_row_to_set(updated))


@router.delete("/sets/{set_id}")
def delete_workout_set(set_id: int, db: sqlite3.Connection = Depends(_get_db)):
    existing = db.execute(
        "SELECT * FROM workout_sets WHERE id = ? AND user_id = 1",
        (set_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="训练组记录不存在")

    entry_id = existing["entry_id"]
    entry_deleted = False

    with db:
        db.execute(
            "DELETE FROM workout_sets WHERE id = ? AND user_id = 1",
            (set_id,),
        )
        remaining = db.execute(
            "SELECT COUNT(*) AS cnt FROM workout_sets WHERE entry_id = ?",
            (entry_id,),
        ).fetchone()
        if remaining and remaining["cnt"] == 0:
            db.execute(
                "DELETE FROM workout_entries WHERE id = ? AND user_id = 1",
                (entry_id,),
            )
            entry_deleted = True

    return ok_response(
        {"deleted": True, "entryDeleted": entry_deleted, "id": set_id}
    )
