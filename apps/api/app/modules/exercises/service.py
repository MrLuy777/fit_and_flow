import json
import mimetypes
import sqlite3
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from app.utils.media import trim_or_copy_video

MUSCLE_GROUPS = (
    "chest",
    "back",
    "legs",
    "shoulders",
    "arms",
    "core",
    "full_body",
    "cardio",
)

EXERCISE_CATEGORIES = (
    "warmup",
    "activation",
    "strength",
    "stretch",
)

EQUIPMENT_TYPES = (
    "杠铃",
    "哑铃",
    "器械",
    "龙门架",
    "自重",
    "壶铃",
    "弹力带",
    "有氧器械",
    "其他",
)

METRIC_TYPES = (
    "weighted_reps",
    "bodyweight_reps",
    "duration",
    "distance_duration",
)


def _parse_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(item) for item in parsed if str(item).strip()]
    except json.JSONDecodeError:
        pass
    return []


def compute_exercise_pr(
    db: sqlite3.Connection,
    exercise_id: int,
    metric_type: str,
    exclude_session_date: Optional[str] = None,
    exclude_session_id: Optional[int] = None,
) -> Optional[dict[str, Any]]:
    query = """
        SELECT ws.id, ws.weight_kg, ws.reps, ws.duration_sec, ws.distance_m, sess.session_date
        FROM workout_sets ws
        JOIN workout_entries we ON we.id = ws.entry_id
        JOIN workout_sessions sess ON sess.id = we.session_id
        WHERE we.exercise_id = ?
          AND we.user_id = 1
          AND ws.completed = 1
    """
    params: list[Any] = [exercise_id]
    if exclude_session_date is not None:
        query += " AND sess.session_date != ?"
        params.append(exclude_session_date)
    if exclude_session_id is not None:
        query += " AND sess.id != ?"
        params.append(exclude_session_id)

    rows = db.execute(query, tuple(params)).fetchall()
    if not rows:
        return None

    best_row: sqlite3.Row | None = None

    if metric_type == "weighted_reps":
        candidates = [
            r for r in rows if (r["weight_kg"] or 0) > 0 or (r["reps"] or 0) > 0
        ]
        if candidates:
            best_row = max(
                candidates,
                key=lambda r: (
                    float(r["weight_kg"] or 0),
                    int(r["reps"] or 0),
                    r["session_date"],
                    r["id"],
                ),
            )
            w = float(best_row["weight_kg"] or 0)
            reps = int(best_row["reps"] or 0)
            est_1rm = round(w * (1 + reps / 30.0), 1) if w > 0 and reps > 1 else w
            return {
                "weightKg": w,
                "reps": reps,
                "durationSec": None,
                "distanceM": None,
                "estimated1Rm": est_1rm,
                "date": best_row["session_date"],
            }

    elif metric_type == "bodyweight_reps":
        candidates = [
            r for r in rows if (r["reps"] or 0) > 0 or (r["weight_kg"] or 0) > 0
        ]
        if candidates:
            best_row = max(
                candidates,
                key=lambda r: (
                    float(r["weight_kg"] or 0),
                    int(r["reps"] or 0),
                    r["session_date"],
                    r["id"],
                ),
            )
            return {
                "weightKg": float(best_row["weight_kg"] or 0),
                "reps": int(best_row["reps"] or 0),
                "durationSec": None,
                "distanceM": None,
                "estimated1Rm": None,
                "date": best_row["session_date"],
            }

    elif metric_type == "duration":
        candidates = [r for r in rows if (r["duration_sec"] or 0) > 0]
        if candidates:
            best_row = max(
                candidates,
                key=lambda r: (
                    int(r["duration_sec"] or 0),
                    r["session_date"],
                    r["id"],
                ),
            )
            return {
                "weightKg": None,
                "reps": None,
                "durationSec": int(best_row["duration_sec"] or 0),
                "distanceM": None,
                "estimated1Rm": None,
                "date": best_row["session_date"],
            }

    elif metric_type == "distance_duration":
        candidates = [
            r for r in rows if (r["distance_m"] or 0) > 0 or (r["duration_sec"] or 0) > 0
        ]
        if candidates:
            best_row = max(
                candidates,
                key=lambda r: (
                    float(r["distance_m"] or 0),
                    int(r["duration_sec"] or 0),
                    r["session_date"],
                    r["id"],
                ),
            )
            return {
                "weightKg": None,
                "reps": None,
                "durationSec": (
                    int(best_row["duration_sec"])
                    if best_row["duration_sec"] is not None
                    else None
                ),
                "distanceM": (
                    float(best_row["distance_m"])
                    if best_row["distance_m"] is not None
                    else None
                ),
                "estimated1Rm": None,
                "date": best_row["session_date"],
            }

    return None


def get_exercise_history(
    db: sqlite3.Connection,
    exercise_id: int,
    metric_type: str,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rows = db.execute(
        """
        SELECT
            sess.id AS session_id,
            sess.session_date,
            sess.title AS session_title,
            ws.id AS set_id,
            ws.set_order,
            ws.weight_kg,
            ws.reps,
            ws.duration_sec,
            ws.distance_m
        FROM workout_sets ws
        JOIN workout_entries we ON we.id = ws.entry_id
        JOIN workout_sessions sess ON sess.id = we.session_id
        WHERE we.exercise_id = ?
          AND we.user_id = 1
          AND ws.completed = 1
        ORDER BY sess.session_date DESC, sess.id DESC, we.sort_order ASC, ws.set_order ASC, ws.id ASC
        """,
        (exercise_id,),
    ).fetchall()

    sessions_map: dict[int, dict[str, Any]] = {}
    session_order: list[int] = []

    cumulative_volume = 0.0
    cumulative_reps = 0
    cumulative_duration = 0
    cumulative_distance = 0.0

    for row in rows:
        sid = row["session_id"]
        if sid not in sessions_map:
            sessions_map[sid] = {
                "sessionId": sid,
                "sessionDate": row["session_date"],
                "sessionTitle": row["session_title"],
                "setCount": 0,
                "totalVolumeKg": 0.0,
                "totalReps": 0,
                "totalDurationSec": 0,
                "totalDistanceM": 0.0,
                "sets": [],
            }
            session_order.append(sid)

        weight = float(row["weight_kg"]) if row["weight_kg"] is not None else None
        reps = int(row["reps"]) if row["reps"] is not None else None
        duration_sec = (
            int(row["duration_sec"]) if row["duration_sec"] is not None else None
        )
        distance_m = float(row["distance_m"]) if row["distance_m"] is not None else None

        set_vol = (weight or 0.0) * (reps or 0)
        entry = sessions_map[sid]
        entry["setCount"] += 1
        entry["totalVolumeKg"] = round(entry["totalVolumeKg"] + set_vol, 2)
        entry["totalReps"] += reps or 0
        entry["totalDurationSec"] += duration_sec or 0
        entry["totalDistanceM"] = round(entry["totalDistanceM"] + (distance_m or 0.0), 2)
        entry["sets"].append(
            {
                "id": row["set_id"],
                "setOrder": row["set_order"],
                "weightKg": weight,
                "reps": reps,
                "durationSec": duration_sec,
                "distanceM": distance_m,
            }
        )

        cumulative_volume += set_vol
        cumulative_reps += reps or 0
        cumulative_duration += duration_sec or 0
        cumulative_distance += distance_m or 0.0

    history = [sessions_map[sid] for sid in session_order]
    summary = {
        "totalSessions": len(history),
        "totalSets": len(rows),
        "cumulativeVolumeKg": round(cumulative_volume, 2),
        "cumulativeReps": cumulative_reps,
        "cumulativeDurationSec": cumulative_duration,
        "cumulativeDistanceM": round(cumulative_distance, 2),
    }
    return summary, history


def row_to_exercise(
    db: sqlite3.Connection,
    row: sqlite3.Row,
    include_history: bool = False,
) -> dict[str, Any]:
    video_path = row["video_path"]
    stats_row = db.execute(
        """
        SELECT
            COUNT(DISTINCT sess.id) AS total_sessions,
            MAX(sess.session_date) AS last_used_date
        FROM workout_sets ws
        JOIN workout_entries we ON we.id = ws.entry_id
        JOIN workout_sessions sess ON sess.id = we.session_id
        WHERE we.exercise_id = ? AND we.user_id = 1 AND ws.completed = 1
        """,
        (row["id"],),
    ).fetchone()

    pr = compute_exercise_pr(db, row["id"], row["metric_type"])

    payload: dict[str, Any] = {
        "id": row["id"],
        "userId": row["user_id"],
        "name": row["name"],
        "category": row["category"],
        "muscleGroup": row["muscle_group"],
        "equipment": row["equipment"],
        "metricType": row["metric_type"],
        "cues": _parse_json_list(row["cues_json"]),
        "commonMistakes": _parse_json_list(row["common_mistakes_json"]),
        "notes": row["notes"] or "",
        "videoUrl": f"/api/exercises/media/{video_path}" if video_path else None,
        "hasVideo": bool(video_path),
        "isArchived": bool(row["is_archived"]),
        "pr": pr,
        "totalSessions": int(stats_row["total_sessions"]) if stats_row else 0,
        "lastUsedDate": stats_row["last_used_date"] if stats_row else None,
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }

    if include_history:
        summary, history = get_exercise_history(db, row["id"], row["metric_type"])
        payload["historySummary"] = summary
        payload["history"] = history

    return payload


def find_exercise_by_name(
    db: sqlite3.Connection,
    name: str,
    *,
    category: str = "strength",
) -> Optional[dict[str, Any]]:
    """Find an active exercise matching the given name within the same category."""
    clean = name.strip()
    if not clean:
        return None
    row = db.execute(
        """
        SELECT id, name, category, muscle_group, equipment, metric_type
        FROM exercises
        WHERE user_id = 1
          AND is_archived = 0
          AND category = ?
          AND LOWER(TRIM(name)) = LOWER(?)
        LIMIT 1
        """,
        (category, clean),
    ).fetchone()
    if not row:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "category": row["category"],
        "muscleGroup": row["muscle_group"],
        "equipment": row["equipment"],
        "metricType": row["metric_type"],
    }


def create_exercise_with_source_video(
    db: sqlite3.Connection,
    videos_dir: Path,
    *,
    name: str,
    category: str = "strength",
    muscle_group: str,
    equipment: str,
    metric_type: str,
    cues: list[str],
    common_mistakes: list[str],
    notes: str,
    source_video_path: Path,
    start_sec: Optional[float] = None,
    end_sec: Optional[float] = None,
) -> dict[str, Any]:
    """Domain service entry point for external modules to create an exercise with a video clip."""
    clean_name = name.strip()
    if not clean_name:
        raise ValueError("动作名称不能为空")

    cues_json = json.dumps([c.strip() for c in cues if c and c.strip()], ensure_ascii=False)
    mistakes_json = json.dumps(
        [m.strip() for m in common_mistakes if m and m.strip()], ensure_ascii=False
    )

    videos_dir.mkdir(parents=True, exist_ok=True)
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
                clean_name,
                category,
                muscle_group,
                equipment,
                metric_type,
                cues_json,
                mistakes_json,
                notes.strip(),
            ),
        )
        ex_id = cur.lastrowid

    is_trimmed = start_sec is not None or end_sec is not None
    dest_ext = ".mp4" if is_trimmed else source_video_path.suffix.lower()
    dest_filename = f"ex_{ex_id}_{uuid4().hex[:12]}{dest_ext}"
    dest_video = videos_dir / dest_filename

    try:
        trim_or_copy_video(source_video_path, dest_video, start_sec, end_sec)
    except Exception:
        with db:
            db.execute("DELETE FROM exercises WHERE id = ?", (ex_id,))
        raise

    mime_type = mimetypes.guess_type(str(dest_video))[0] or "video/mp4"
    with db:
        db.execute(
            """
            UPDATE exercises
            SET video_path = ?, video_mime = ?, updated_at = datetime('now')
            WHERE id = ?
            """,
            (dest_filename, mime_type, ex_id),
        )
        row = db.execute("SELECT * FROM exercises WHERE id = ?", (ex_id,)).fetchone()

    return row_to_exercise(db, row, include_history=True)

