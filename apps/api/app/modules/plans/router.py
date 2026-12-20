import sqlite3
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from app.db import get_connection
from app.schemas.common import ok_response


class PlanItemInput(BaseModel):
    exerciseId: int
    targetSets: Optional[int] = Field(default=None, ge=1, le=30)
    targetWeightKg: Optional[float] = Field(default=None, ge=0)
    targetReps: Optional[int] = Field(default=None, ge=0)
    targetDurationSec: Optional[int] = Field(default=None, ge=0)
    targetDistanceM: Optional[float] = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=500)


class CreatePlanRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=1000)
    items: list[PlanItemInput] = Field(default_factory=list)


class UpdatePlanRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=1000)
    items: Optional[list[PlanItemInput]] = None


class ReorderPlansRequest(BaseModel):
    planIds: list[int] = Field(min_length=1)


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def _validate_exercise_ids(db: sqlite3.Connection, items: list[PlanItemInput]) -> None:
    if not items:
        return
    ids = list({item.exerciseId for item in items})
    placeholders = ",".join("?" for _ in ids)
    rows = db.execute(
        f"SELECT id FROM exercises WHERE user_id = 1 AND is_archived = 0 AND id IN ({placeholders})",
        tuple(ids),
    ).fetchall()
    found = {r["id"] for r in rows}
    missing = [eid for eid in ids if eid not in found]
    if missing:
        raise HTTPException(status_code=400, detail=f"动作不存在或已归档: {missing[0]}")


def _serialize_plan(db: sqlite3.Connection, plan_row: sqlite3.Row) -> dict[str, Any]:
    rows = db.execute(
        """
        SELECT
            wpi.id,
            wpi.plan_id,
            wpi.exercise_id,
            wpi.sort_order,
            wpi.target_sets,
            wpi.target_weight_kg,
            wpi.target_reps,
            wpi.target_duration_sec,
            wpi.target_distance_m,
            wpi.notes,
            ex.name AS ex_name,
            ex.category AS ex_category,
            ex.muscle_group AS ex_muscle_group,
            ex.equipment AS ex_equipment,
            ex.metric_type AS ex_metric_type,
            ex.video_path AS ex_video_path,
            ex.is_archived AS ex_is_archived
        FROM workout_plan_items wpi
        JOIN exercises ex ON ex.id = wpi.exercise_id
        WHERE wpi.plan_id = ? AND wpi.user_id = 1
        ORDER BY wpi.sort_order ASC, wpi.id ASC
        """,
        (plan_row["id"],),
    ).fetchall()

    category_counts = {
        "warmup": 0,
        "activation": 0,
        "strength": 0,
        "stretch": 0,
    }
    items: list[dict[str, Any]] = []
    for r in rows:
        cat = r["ex_category"]
        if cat in category_counts:
            category_counts[cat] += 1

        last_set = db.execute(
            """
            SELECT ws.weight_kg, ws.reps, ws.duration_sec, ws.distance_m, sess.session_date
            FROM workout_sets ws
            JOIN workout_entries we ON we.id = ws.entry_id
            JOIN workout_sessions sess ON sess.id = we.session_id
            WHERE we.exercise_id = ? AND we.user_id = 1 AND ws.completed = 1
            ORDER BY sess.session_date DESC, sess.id DESC, ws.id DESC
            LIMIT 1
            """,
            (r["exercise_id"],),
        ).fetchone()

        items.append(
            {
                "id": r["id"],
                "planId": r["plan_id"],
                "exerciseId": r["exercise_id"],
                "sortOrder": r["sort_order"],
                "targetSets": int(r["target_sets"]),
                "targetWeightKg": float(r["target_weight_kg"])
                if r["target_weight_kg"] is not None
                else None,
                "targetReps": int(r["target_reps"])
                if r["target_reps"] is not None
                else None,
                "targetDurationSec": int(r["target_duration_sec"])
                if r["target_duration_sec"] is not None
                else None,
                "targetDistanceM": float(r["target_distance_m"])
                if r["target_distance_m"] is not None
                else None,
                "notes": r["notes"] or "",
                "lastRecord": (
                    {
                        "weightKg": float(last_set["weight_kg"])
                        if last_set["weight_kg"] is not None
                        else None,
                        "reps": int(last_set["reps"])
                        if last_set["reps"] is not None
                        else None,
                        "durationSec": int(last_set["duration_sec"])
                        if last_set["duration_sec"] is not None
                        else None,
                        "distanceM": float(last_set["distance_m"])
                        if last_set["distance_m"] is not None
                        else None,
                        "sessionDate": last_set["session_date"],
                    }
                    if last_set
                    else None
                ),
                "exercise": {
                    "id": r["exercise_id"],
                    "name": r["ex_name"],
                    "category": r["ex_category"],
                    "muscleGroup": r["ex_muscle_group"],
                    "equipment": r["ex_equipment"],
                    "metricType": r["ex_metric_type"],
                    "hasVideo": bool(r["ex_video_path"]),
                    "videoUrl": (
                        f"/api/exercises/media/{r['ex_video_path']}"
                        if r["ex_video_path"]
                        else None
                    ),
                    "isArchived": bool(r["ex_is_archived"]),
                },
            }
        )

    return {
        "id": plan_row["id"],
        "name": plan_row["name"],
        "description": plan_row["description"] or "",
        "sortOrder": int(plan_row["sort_order"]),
        "itemCount": len(items),
        "categoryCounts": category_counts,
        "items": items,
        "createdAt": plan_row["created_at"],
        "updatedAt": plan_row["updated_at"],
    }


def _default_target_sets(category: str) -> int:
    if category == "strength":
        return 3
    if category == "activation":
        return 2
    return 1


def _insert_plan_items(
    db: sqlite3.Connection, plan_id: int, items: list[PlanItemInput]
) -> None:
    for idx, item in enumerate(items, start=1):
        target_sets = item.targetSets
        if target_sets is None:
            ex = db.execute(
                "SELECT category FROM exercises WHERE id = ?", (item.exerciseId,)
            ).fetchone()
            target_sets = _default_target_sets(ex["category"] if ex else "strength")
        db.execute(
            """
            INSERT INTO workout_plan_items (
                user_id, plan_id, exercise_id, sort_order, target_sets,
                target_weight_kg, target_reps, target_duration_sec, target_distance_m, notes
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_id,
                item.exerciseId,
                idx,
                target_sets,
                item.targetWeightKg,
                item.targetReps,
                item.targetDurationSec,
                item.targetDistanceM,
                item.notes.strip(),
            ),
        )


router = APIRouter(prefix="/api/plans", tags=["plans"])


@router.get("")
def list_plans(db: sqlite3.Connection = Depends(_get_db)):
    rows = db.execute(
        """
        SELECT * FROM workout_plans
        WHERE user_id = 1
        ORDER BY sort_order ASC, id ASC
        """
    ).fetchall()
    return ok_response([_serialize_plan(db, r) for r in rows])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: CreatePlanRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    clean_name = payload.name.strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="计划名称不能为空")

    _validate_exercise_ids(db, payload.items)

    with db:
        max_row = db.execute(
            "SELECT COALESCE(MAX(sort_order), 0) AS m FROM workout_plans WHERE user_id = 1"
        ).fetchone()
        next_order = int(max_row["m"]) + 1
        cur = db.execute(
            """
            INSERT INTO workout_plans (user_id, name, description, sort_order)
            VALUES (1, ?, ?, ?)
            """,
            (clean_name, payload.description.strip(), next_order),
        )
        plan_id = cur.lastrowid
        _insert_plan_items(db, plan_id, payload.items)
        created = db.execute(
            "SELECT * FROM workout_plans WHERE id = ?", (plan_id,)
        ).fetchone()

    return ok_response(_serialize_plan(db, created))


@router.patch("/reorder")
def reorder_plans(
    payload: ReorderPlansRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing_rows = db.execute(
        "SELECT id FROM workout_plans WHERE user_id = 1 ORDER BY sort_order ASC, id ASC"
    ).fetchall()
    existing_ids = [r["id"] for r in existing_rows]
    existing_set = set(existing_ids)

    ordered: list[int] = []
    seen: set[int] = set()
    for pid in payload.planIds:
        if pid in existing_set and pid not in seen:
            ordered.append(pid)
            seen.add(pid)
    for pid in existing_ids:
        if pid not in seen:
            ordered.append(pid)

    with db:
        for idx, pid in enumerate(ordered, start=1):
            db.execute(
                """
                UPDATE workout_plans
                SET sort_order = ?, updated_at = datetime('now')
                WHERE id = ? AND user_id = 1
                """,
                (idx, pid),
            )

    rows = db.execute(
        "SELECT * FROM workout_plans WHERE user_id = 1 ORDER BY sort_order ASC, id ASC"
    ).fetchall()
    return ok_response([_serialize_plan(db, r) for r in rows])


@router.get("/{plan_id}")
def get_plan(plan_id: int, db: sqlite3.Connection = Depends(_get_db)):
    row = db.execute(
        "SELECT * FROM workout_plans WHERE id = ? AND user_id = 1",
        (plan_id,),
    ).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="训练计划不存在")
    return ok_response(_serialize_plan(db, row))


@router.patch("/{plan_id}")
def update_plan(
    plan_id: int,
    payload: UpdatePlanRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM workout_plans WHERE id = ? AND user_id = 1",
        (plan_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="训练计划不存在")

    data = payload.model_dump(exclude_unset=True)
    next_name = (
        data["name"].strip()
        if "name" in data and data["name"] is not None
        else existing["name"]
    )
    if not next_name:
        raise HTTPException(status_code=400, detail="计划名称不能为空")

    next_desc = (
        data["description"].strip()
        if "description" in data and data["description"] is not None
        else existing["description"]
    )

    if payload.items is not None:
        _validate_exercise_ids(db, payload.items)

    with db:
        db.execute(
            """
            UPDATE workout_plans
            SET name = ?, description = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (next_name, next_desc, plan_id),
        )
        if payload.items is not None:
            db.execute(
                "DELETE FROM workout_plan_items WHERE plan_id = ? AND user_id = 1",
                (plan_id,),
            )
            _insert_plan_items(db, plan_id, payload.items)

        updated = db.execute(
            "SELECT * FROM workout_plans WHERE id = ?", (plan_id,)
        ).fetchone()

    return ok_response(_serialize_plan(db, updated))


@router.post("/{plan_id}/items", status_code=status.HTTP_201_CREATED)
def add_item_to_plan(
    plan_id: int,
    payload: PlanItemInput,
    db: sqlite3.Connection = Depends(_get_db),
):
    plan_row = db.execute(
        "SELECT * FROM workout_plans WHERE id = ? AND user_id = 1",
        (plan_id,),
    ).fetchone()
    if not plan_row:
        raise HTTPException(status_code=404, detail="训练计划不存在")

    ex_row = db.execute(
        "SELECT id, category FROM exercises WHERE id = ? AND user_id = 1 AND is_archived = 0",
        (payload.exerciseId,),
    ).fetchone()
    if not ex_row:
        raise HTTPException(status_code=404, detail="动作不存在或已归档")

    target_sets = (
        payload.targetSets
        if payload.targetSets is not None
        else _default_target_sets(ex_row["category"])
    )

    with db:
        max_row = db.execute(
            "SELECT COALESCE(MAX(sort_order), 0) AS m FROM workout_plan_items WHERE plan_id = ?",
            (plan_id,),
        ).fetchone()
        next_order = int(max_row["m"]) + 1
        db.execute(
            """
            INSERT INTO workout_plan_items (
                user_id, plan_id, exercise_id, sort_order, target_sets,
                target_weight_kg, target_reps, target_duration_sec, target_distance_m, notes
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plan_id,
                ex_row["id"],
                next_order,
                target_sets,
                payload.targetWeightKg,
                payload.targetReps,
                payload.targetDurationSec,
                payload.targetDistanceM,
                payload.notes.strip(),
            ),
        )
        db.execute(
            "UPDATE workout_plans SET updated_at = datetime('now') WHERE id = ?",
            (plan_id,),
        )
        refreshed = db.execute(
            "SELECT * FROM workout_plans WHERE id = ?", (plan_id,)
        ).fetchone()

    return ok_response(_serialize_plan(db, refreshed))


@router.delete("/{plan_id}")
def delete_plan(plan_id: int, db: sqlite3.Connection = Depends(_get_db)):
    with db:
        cur = db.execute(
            "DELETE FROM workout_plans WHERE id = ? AND user_id = 1",
            (plan_id,),
        )
    if cur.rowcount == 0:
        raise HTTPException(status_code=404, detail="训练计划不存在")
    return ok_response({"deleted": True, "id": plan_id})
