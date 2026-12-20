import sqlite3
import time
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from app.db import get_connection
from app.modules.exercises.service import compute_exercise_pr
from app.schemas.common import ok_response


class StartSessionRequest(BaseModel):
    planId: Optional[int] = None
    title: Optional[str] = Field(default=None, max_length=100)
    sessionDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class AddWorkoutEntryRequest(BaseModel):
    exerciseId: int
    sessionId: Optional[int] = None
    sessionDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    title: Optional[str] = Field(default=None, max_length=100)
    targetSets: int = Field(default=1, ge=1, le=30)


class UpdateWorkoutEntryRequest(BaseModel):
    completed: Optional[bool] = None
    targetSets: Optional[int] = Field(default=None, ge=1, le=30)
    weightKg: Optional[float] = Field(default=None, ge=0)
    reps: Optional[int] = Field(default=None, ge=0)
    durationSec: Optional[int] = Field(default=None, ge=0)
    distanceM: Optional[float] = Field(default=None, ge=0)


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


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def _fallback_default_set(metric_type: str) -> dict[str, Any]:
    if metric_type == "weighted_reps":
        return {"weight_kg": 20.0, "reps": 10, "duration_sec": None, "distance_m": None}
    if metric_type == "bodyweight_reps":
        return {"weight_kg": 0.0, "reps": 10, "duration_sec": None, "distance_m": None}
    if metric_type == "duration":
        return {"weight_kg": None, "reps": None, "duration_sec": 60, "distance_m": None}
    return {"weight_kg": None, "reps": None, "duration_sec": 600, "distance_m": 1000.0}


def _default_set_values(
    db: sqlite3.Connection,
    exercise_id: int,
    metric_type: str,
    exclude_session_id: Optional[int] = None,
) -> dict[str, Any]:
    query = """
        SELECT ws.weight_kg, ws.reps, ws.duration_sec, ws.distance_m
        FROM workout_sets ws
        JOIN workout_entries we ON we.id = ws.entry_id
        JOIN workout_sessions sess ON sess.id = we.session_id
        WHERE we.exercise_id = ? AND we.user_id = 1 AND ws.completed = 1
    """
    params: list[Any] = [exercise_id]
    if exclude_session_id is not None:
        query += " AND sess.id != ?"
        params.append(exclude_session_id)
    query += " ORDER BY sess.session_date DESC, sess.id DESC, ws.id DESC LIMIT 1"

    last_set = db.execute(query, tuple(params)).fetchone()
    if last_set:
        return {
            "weight_kg": last_set["weight_kg"],
            "reps": last_set["reps"],
            "duration_sec": last_set["duration_sec"],
            "distance_m": last_set["distance_m"],
        }
    return _fallback_default_set(metric_type)


def _recent_sets_for_exercise(
    db: sqlite3.Connection,
    exercise_id: int,
    metric_type: str,
    count: int,
    exclude_session_id: Optional[int] = None,
    plan_defaults: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    fallback = _fallback_default_set(metric_type)
    if plan_defaults:
        for k in ("weight_kg", "reps", "duration_sec", "distance_m"):
            if plan_defaults.get(k) is not None:
                fallback[k] = plan_defaults[k]

    query = """
        SELECT we.id AS entry_id
        FROM workout_entries we
        JOIN workout_sessions sess ON sess.id = we.session_id
        JOIN workout_sets ws ON ws.entry_id = we.id
        WHERE we.exercise_id = ? AND we.user_id = 1 AND ws.completed = 1
    """
    params: list[Any] = [exercise_id]
    if exclude_session_id is not None:
        query += " AND sess.id != ?"
        params.append(exclude_session_id)
    query += " ORDER BY sess.session_date DESC, sess.id DESC, we.id DESC LIMIT 1"

    last_entry = db.execute(query, tuple(params)).fetchone()
    if not last_entry:
        return [dict(fallback) for _ in range(count)]

    last_sets = db.execute(
        """
        SELECT weight_kg, reps, duration_sec, distance_m
        FROM workout_sets
        WHERE entry_id = ? AND user_id = 1 AND completed = 1
        ORDER BY set_order ASC, id ASC
        """,
        (last_entry["entry_id"],),
    ).fetchall()

    if not last_sets:
        return [dict(fallback) for _ in range(count)]

    result: list[dict[str, Any]] = []
    for idx in range(count):
        src = last_sets[idx] if idx < len(last_sets) else last_sets[-1]
        result.append(
            {
                "weight_kg": src["weight_kg"] if src["weight_kg"] is not None else fallback["weight_kg"],
                "reps": src["reps"] if src["reps"] is not None else fallback["reps"],
                "duration_sec": src["duration_sec"] if src["duration_sec"] is not None else fallback["duration_sec"],
                "distance_m": src["distance_m"] if src["distance_m"] is not None else fallback["distance_m"],
            }
        )
    return result


def _last_record_for_exercise(
    db: sqlite3.Connection,
    exercise_id: int,
    exclude_session_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    query = """
        SELECT ws.weight_kg, ws.reps, ws.duration_sec, ws.distance_m, sess.session_date
        FROM workout_sets ws
        JOIN workout_entries we ON we.id = ws.entry_id
        JOIN workout_sessions sess ON sess.id = we.session_id
        WHERE we.exercise_id = ? AND we.user_id = 1 AND ws.completed = 1
    """
    params: list[Any] = [exercise_id]
    if exclude_session_id is not None:
        query += " AND sess.id != ?"
        params.append(exclude_session_id)
    query += " ORDER BY sess.session_date DESC, sess.id DESC, ws.id DESC LIMIT 1"

    row = db.execute(query, tuple(params)).fetchone()
    if not row:
        return None
    return {
        "weightKg": float(row["weight_kg"]) if row["weight_kg"] is not None else None,
        "reps": int(row["reps"]) if row["reps"] is not None else None,
        "durationSec": int(row["duration_sec"]) if row["duration_sec"] is not None else None,
        "distanceM": float(row["distance_m"]) if row["distance_m"] is not None else None,
        "sessionDate": row["session_date"],
    }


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


def _serialize_entry(
    db: sqlite3.Connection,
    er: sqlite3.Row,
    session_id: int,
) -> dict[str, Any]:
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
        exclude_session_id=session_id,
    )
    current_pr = compute_exercise_pr(db, er["ex_id"], er["ex_metric_type"])
    last_record = _last_record_for_exercise(
        db, er["ex_id"], exclude_session_id=session_id
    )

    return {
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
        "lastRecord": last_record,
        "baselinePr": baseline_pr,
        "currentPr": current_pr,
        "sets": [_row_to_set(sr) for sr in set_rows],
    }


def _fetch_entry_row(db: sqlite3.Connection, entry_id: int) -> Optional[sqlite3.Row]:
    return db.execute(
        """
        SELECT
            we.id AS entry_id,
            we.session_id,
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
        WHERE we.id = ? AND we.user_id = 1
        """,
        (entry_id,),
    ).fetchone()


def _serialize_session(
    db: sqlite3.Connection, session_row: sqlite3.Row
) -> dict[str, Any]:
    entry_rows = db.execute(
        """
        SELECT
            we.id AS entry_id,
            we.session_id,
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

    entries = [
        _serialize_entry(db, er, session_row["id"]) for er in entry_rows
    ]

    now_epoch = time.time()
    accumulated = int(session_row["accumulated_sec"] or 0)
    active_started = session_row["active_started_at"]
    if session_row["status"] == "in_progress" and active_started is not None:
        elapsed_sec = accumulated + max(0, int(round(now_epoch - float(active_started))))
    else:
        elapsed_sec = int(session_row["duration_sec"] or accumulated or 0)

    return {
        "id": session_row["id"],
        "sessionDate": session_row["session_date"],
        "title": session_row["title"],
        "notes": session_row["notes"] or "",
        "planId": session_row["plan_id"],
        "status": session_row["status"],
        "startedAt": session_row["started_at"],
        "endedAt": session_row["ended_at"],
        "activeStartedAt": float(active_started) if active_started is not None else None,
        "accumulatedSec": accumulated,
        "durationSec": int(session_row["duration_sec"] or 0),
        "elapsedSec": elapsed_sec,
        "serverNowEpoch": now_epoch,
        "entries": entries,
    }


router = APIRouter(prefix="/api/workouts", tags=["workouts"])


@router.get("/active")
def get_active_session(db: sqlite3.Connection = Depends(_get_db)):
    row = db.execute(
        """
        SELECT * FROM workout_sessions
        WHERE user_id = 1 AND status = 'in_progress'
        ORDER BY id DESC
        LIMIT 1
        """
    ).fetchone()
    if not row:
        return ok_response(None)
    return ok_response(_serialize_session(db, row))


@router.get("/sessions")
def list_workout_sessions(
    limit: int = Query(default=20, ge=1, le=200),
    month: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}$"),
    session_status: Optional[str] = Query(default=None, alias="status"),
    db: sqlite3.Connection = Depends(_get_db),
):
    query = "SELECT * FROM workout_sessions WHERE user_id = 1"
    params: list[Any] = []
    if month:
        query += " AND substr(session_date, 1, 7) = ?"
        params.append(month)
    if session_status in ("in_progress", "completed"):
        query += " AND status = ?"
        params.append(session_status)
    effective_limit = 200 if month and limit == 20 else limit
    query += " ORDER BY session_date DESC, id DESC LIMIT ?"
    params.append(effective_limit)

    rows = db.execute(query, tuple(params)).fetchall()
    summaries: list[dict[str, Any]] = []
    for s in rows:
        agg = db.execute(
            """
            SELECT
                COUNT(DISTINCT we.id) AS entry_count,
                COUNT(ws.id) AS total_sets,
                COALESCE(SUM(CASE WHEN ws.completed = 1 THEN 1 ELSE 0 END), 0) AS completed_sets,
                COALESCE(SUM(CASE WHEN ws.completed = 1 THEN COALESCE(ws.weight_kg, 0) * COALESCE(ws.reps, 0) ELSE 0 END), 0) AS total_volume
            FROM workout_entries we
            LEFT JOIN workout_sets ws ON ws.entry_id = we.id
            WHERE we.session_id = ? AND we.user_id = 1
            """,
            (s["id"],),
        ).fetchone()
        completed_entries = db.execute(
            """
            SELECT COUNT(*) AS cnt FROM (
                SELECT we.id
                FROM workout_entries we
                JOIN workout_sets ws ON ws.entry_id = we.id
                WHERE we.session_id = ? AND we.user_id = 1
                GROUP BY we.id
                HAVING COUNT(ws.id) > 0 AND SUM(CASE WHEN ws.completed = 0 THEN 1 ELSE 0 END) = 0
            )
            """,
            (s["id"],),
        ).fetchone()
        summaries.append(
            {
                "id": s["id"],
                "sessionDate": s["session_date"],
                "title": s["title"],
                "planId": s["plan_id"],
                "status": s["status"],
                "startedAt": s["started_at"],
                "endedAt": s["ended_at"],
                "durationSec": int(s["duration_sec"] or 0),
                "entryCount": int(agg["entry_count"] or 0) if agg else 0,
                "completedEntryCount": int(completed_entries["cnt"] or 0)
                if completed_entries
                else 0,
                "totalSets": int(agg["total_sets"] or 0) if agg else 0,
                "completedSets": int(agg["completed_sets"] or 0) if agg else 0,
                "totalVolumeKg": round(float(agg["total_volume"] or 0), 1) if agg else 0.0,
            }
        )
    return ok_response(summaries)


@router.post("/sessions/start", status_code=status.HTTP_201_CREATED)
def start_workout_session(
    payload: StartSessionRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    target_date = payload.sessionDate or _today_str()
    plan_row = None
    plan_items: list[sqlite3.Row] = []

    if payload.planId is not None:
        plan_row = db.execute(
            "SELECT * FROM workout_plans WHERE id = ? AND user_id = 1",
            (payload.planId,),
        ).fetchone()
        if not plan_row:
            raise HTTPException(status_code=404, detail="训练计划不存在")

        plan_items = db.execute(
            """
            SELECT wpi.*, ex.metric_type
            FROM workout_plan_items wpi
            JOIN exercises ex ON ex.id = wpi.exercise_id
            WHERE wpi.plan_id = ? AND wpi.user_id = 1
            ORDER BY wpi.sort_order ASC, wpi.id ASC
            """,
            (payload.planId,),
        ).fetchall()

    title = (
        (payload.title or "").strip()
        or (plan_row["name"] if plan_row else "")
        or "自由训练"
    )
    now_iso = _utc_now_iso()
    now_epoch = time.time()

    with db:
        cur = db.execute(
            """
            INSERT INTO workout_sessions (
                user_id, session_date, title, notes, plan_id, status,
                started_at, active_started_at, accumulated_sec, duration_sec
            )
            VALUES (1, ?, ?, '', ?, 'in_progress', ?, ?, 0, 0)
            """,
            (target_date, title, payload.planId, now_iso, now_epoch),
        )
        session_id = cur.lastrowid

        for idx, item in enumerate(plan_items, start=1):
            entry_cur = db.execute(
                """
                INSERT INTO workout_entries (user_id, session_id, exercise_id, sort_order)
                VALUES (1, ?, ?, ?)
                """,
                (session_id, item["exercise_id"], idx),
            )
            entry_id = entry_cur.lastrowid
            set_defaults = _recent_sets_for_exercise(
                db,
                item["exercise_id"],
                item["metric_type"],
                max(1, int(item["target_sets"] or 1)),
                exclude_session_id=session_id,
                plan_defaults={
                    "weight_kg": item["target_weight_kg"],
                    "reps": item["target_reps"],
                    "duration_sec": item["target_duration_sec"],
                    "distance_m": item["target_distance_m"],
                },
            )
            for s_idx, vals in enumerate(set_defaults, start=1):
                db.execute(
                    """
                    INSERT INTO workout_sets (
                        user_id, entry_id, set_order, weight_kg, reps, duration_sec, distance_m, completed
                    )
                    VALUES (1, ?, ?, ?, ?, ?, ?, 0)
                    """,
                    (
                        entry_id,
                        s_idx,
                        vals["weight_kg"],
                        vals["reps"],
                        vals["duration_sec"],
                        vals["distance_m"],
                    ),
                )

        created = db.execute(
            "SELECT * FROM workout_sessions WHERE id = ?", (session_id,)
        ).fetchone()

    return ok_response(_serialize_session(db, created))


@router.get("/sessions/{session_id}")
def get_workout_session_by_id(
    session_id: int,
    db: sqlite3.Connection = Depends(_get_db),
):
    row = db.execute(
        "SELECT * FROM workout_sessions WHERE id = ? AND user_id = 1",
        (session_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="训练场次不存在")
    return ok_response(_serialize_session(db, row))


@router.post("/sessions/{session_id}/finish")
def finish_workout_session(
    session_id: int,
    db: sqlite3.Connection = Depends(_get_db),
):
    row = db.execute(
        "SELECT * FROM workout_sessions WHERE id = ? AND user_id = 1",
        (session_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="训练场次不存在")

    if row["status"] == "in_progress":
        accumulated = int(row["accumulated_sec"] or 0)
        active_started = row["active_started_at"]
        segment = (
            max(0, int(round(time.time() - float(active_started))))
            if active_started is not None
            else 0
        )
        total_sec = accumulated + segment
        ended_iso = _utc_now_iso()

        with db:
            db.execute(
                """
                UPDATE workout_sessions
                SET status = 'completed',
                    ended_at = ?,
                    active_started_at = NULL,
                    accumulated_sec = ?,
                    duration_sec = ?,
                    updated_at = datetime('now')
                WHERE id = ? AND user_id = 1
                """,
                (ended_iso, total_sec, total_sec, session_id),
            )

    updated = db.execute(
        "SELECT * FROM workout_sessions WHERE id = ?", (session_id,)
    ).fetchone()
    return ok_response(_serialize_session(db, updated))


@router.post("/sessions/{session_id}/resume")
def resume_workout_session(
    session_id: int,
    db: sqlite3.Connection = Depends(_get_db),
):
    row = db.execute(
        "SELECT * FROM workout_sessions WHERE id = ? AND user_id = 1",
        (session_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="训练场次不存在")

    if row["status"] != "in_progress":
        now_epoch = time.time()
        accumulated = int(row["accumulated_sec"] or row["duration_sec"] or 0)
        started_at = row["started_at"] or _utc_now_iso()
        with db:
            db.execute(
                """
                UPDATE workout_sessions
                SET status = 'in_progress',
                    started_at = ?,
                    ended_at = NULL,
                    active_started_at = ?,
                    accumulated_sec = ?,
                    updated_at = datetime('now')
                WHERE id = ? AND user_id = 1
                """,
                (started_at, now_epoch, accumulated, session_id),
            )

    updated = db.execute(
        "SELECT * FROM workout_sessions WHERE id = ?", (session_id,)
    ).fetchone()
    return ok_response(_serialize_session(db, updated))


@router.delete("/sessions/{session_id}")
def delete_workout_session(
    session_id: int,
    db: sqlite3.Connection = Depends(_get_db),
):
    with db:
        cur = db.execute(
            "DELETE FROM workout_sessions WHERE id = ? AND user_id = 1",
            (session_id,),
        )
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="训练场次不存在")
    return ok_response({"deleted": True, "id": session_id})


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
        ORDER BY id DESC
        LIMIT 1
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
                "planId": None,
                "status": "in_progress",
                "startedAt": None,
                "endedAt": None,
                "activeStartedAt": None,
                "accumulatedSec": 0,
                "durationSec": 0,
                "elapsedSec": 0,
                "serverNowEpoch": time.time(),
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

    with db:
        session_row = None
        if payload.sessionId is not None:
            session_row = db.execute(
                "SELECT * FROM workout_sessions WHERE id = ? AND user_id = 1",
                (payload.sessionId,),
            ).fetchone()
            if not session_row:
                raise HTTPException(status_code=404, detail="训练场次不存在")
        else:
            session_row = db.execute(
                """
                SELECT * FROM workout_sessions
                WHERE user_id = 1 AND session_date = ? AND status = 'in_progress'
                ORDER BY id DESC
                LIMIT 1
                """,
                (target_date,),
            ).fetchone()

        if not session_row:
            cur = db.execute(
                """
                INSERT INTO workout_sessions (
                    user_id, session_date, title, status, started_at, active_started_at, accumulated_sec, duration_sec
                )
                VALUES (1, ?, ?, 'in_progress', ?, ?, 0, 0)
                """,
                (
                    target_date,
                    (payload.title or "自由训练").strip() or "自由训练",
                    _utc_now_iso(),
                    time.time(),
                ),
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

        set_defaults = _recent_sets_for_exercise(
            db,
            ex["id"],
            ex["metric_type"],
            max(1, payload.targetSets),
            exclude_session_id=session_id,
        )
        for s_idx, vals in enumerate(set_defaults, start=1):
            db.execute(
                """
                INSERT INTO workout_sets (
                    user_id, entry_id, set_order, weight_kg, reps, duration_sec, distance_m, completed
                )
                VALUES (1, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    entry_id,
                    s_idx,
                    vals["weight_kg"],
                    vals["reps"],
                    vals["duration_sec"],
                    vals["distance_m"],
                ),
            )

        updated_session = db.execute(
            "SELECT * FROM workout_sessions WHERE id = ?", (session_id,)
        ).fetchone()

    return ok_response(_serialize_session(db, updated_session))


@router.patch("/entries/{entry_id}")
def update_workout_entry(
    entry_id: int,
    payload: UpdateWorkoutEntryRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    er = _fetch_entry_row(db, entry_id)
    if not er:
        raise HTTPException(status_code=404, detail="训练动作条目不存在")

    data = payload.model_dump(exclude_unset=True)
    current_sets = db.execute(
        """
        SELECT * FROM workout_sets
        WHERE entry_id = ? AND user_id = 1
        ORDER BY set_order ASC, id ASC
        """,
        (entry_id,),
    ).fetchall()

    with db:
        # 1. Adjust targetSets count if requested
        if "targetSets" in data and data["targetSets"] is not None:
            target = int(data["targetSets"])
            curr_len = len(current_sets)
            if target > curr_len:
                if current_sets:
                    template = {
                        "weight_kg": current_sets[-1]["weight_kg"],
                        "reps": current_sets[-1]["reps"],
                        "duration_sec": current_sets[-1]["duration_sec"],
                        "distance_m": current_sets[-1]["distance_m"],
                    }
                    all_done = all(bool(s["completed"]) for s in current_sets)
                    next_order = int(current_sets[-1]["set_order"]) + 1
                else:
                    template = _default_set_values(
                        db, er["ex_id"], er["ex_metric_type"], exclude_session_id=er["session_id"]
                    )
                    all_done = False
                    next_order = 1
                for offset in range(target - curr_len):
                    db.execute(
                        """
                        INSERT INTO workout_sets (
                            user_id, entry_id, set_order, weight_kg, reps, duration_sec, distance_m, completed
                        )
                        VALUES (1, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            entry_id,
                            next_order + offset,
                            template["weight_kg"],
                            template["reps"],
                            template["duration_sec"],
                            template["distance_m"],
                            1 if all_done else 0,
                        ),
                    )
            elif target < curr_len:
                to_delete = [s["id"] for s in current_sets[target:]]
                placeholders = ",".join("?" for _ in to_delete)
                db.execute(
                    f"DELETE FROM workout_sets WHERE user_id = 1 AND id IN ({placeholders})",
                    tuple(to_delete),
                )

        # 2. Batch update metric fields or completed status across all sets in this entry
        updates: list[str] = []
        params: list[Any] = []
        if "weightKg" in data:
            updates.append("weight_kg = ?")
            params.append(data["weightKg"])
        if "reps" in data:
            updates.append("reps = ?")
            params.append(data["reps"])
        if "durationSec" in data:
            updates.append("duration_sec = ?")
            params.append(data["durationSec"])
        if "distanceM" in data:
            updates.append("distance_m = ?")
            params.append(data["distanceM"])
        if "completed" in data and data["completed"] is not None:
            updates.append("completed = ?")
            params.append(1 if data["completed"] else 0)

        if updates:
            updates.append("updated_at = datetime('now')")
            params.append(entry_id)
            db.execute(
                f"UPDATE workout_sets SET {', '.join(updates)} WHERE entry_id = ? AND user_id = 1",
                tuple(params),
            )

    refreshed = _fetch_entry_row(db, entry_id)
    assert refreshed is not None
    return ok_response(_serialize_entry(db, refreshed, refreshed["session_id"]))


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
            db,
            entry_row["exercise_id"],
            entry_row["metric_type"],
            exclude_session_id=entry_row["session_id"],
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
