import sqlite3
from datetime import date, timedelta
from typing import Any, Literal, Optional

from app.modules.foods.service import compute_intake_nutrition

MealType = Literal["breakfast", "lunch", "dinner", "snack"]
MEAL_TYPES: tuple[str, ...] = ("breakfast", "lunch", "dinner", "snack")
WeightRange = Literal["7d", "15d", "30d", "90d", "1y", "all"]

RANGE_DAYS: dict[str, int] = {
    "7d": 7,
    "15d": 15,
    "30d": 30,
    "90d": 90,
    "1y": 365,
}


def row_to_diet_log(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "userId": row["user_id"],
        "logDate": row["log_date"],
        "mealType": row["meal_type"],
        "foodId": row["food_id"],
        "foodName": row["food_name"],
        "amount": row["amount"],
        "unit": row["unit"],
        "calories": row["calories"],
        "proteinG": row["protein_g"],
        "fatG": row["fat_g"],
        "carbsG": row["carbs_g"],
        "fiberG": row["fiber_g"],
        "sodiumMg": row["sodium_mg"],
        "notes": row["notes"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def row_to_body_weight(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "userId": row["user_id"],
        "logDate": row["log_date"],
        "weightKg": round(float(row["weight_kg"]), 2),
        "notes": row["notes"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def get_latest_body_weight(db: sqlite3.Connection) -> Optional[dict[str, Any]]:
    rows = db.execute(
        """
        SELECT * FROM body_weights
        WHERE user_id = 1
        ORDER BY log_date DESC, id DESC
        LIMIT 2
        """
    ).fetchall()
    if not rows:
        return None
    latest = row_to_body_weight(rows[0])
    delta_kg = (
        round(float(rows[0]["weight_kg"]) - float(rows[1]["weight_kg"]), 2)
        if len(rows) > 1
        else None
    )
    latest["deltaKg"] = delta_kg
    return latest


def list_body_weights(
    db: sqlite3.Connection,
    *,
    range_key: str = "30d",
    end_date: Optional[str] = None,
) -> dict[str, Any]:
    latest = get_latest_body_weight(db)
    if range_key in RANGE_DAYS:
        end_dt = date.fromisoformat(end_date) if end_date else date.today()
        if not end_date and latest:
            latest_dt = date.fromisoformat(latest["logDate"])
            if latest_dt > end_dt:
                end_dt = latest_dt
        start_dt = end_dt - timedelta(days=RANGE_DAYS[range_key] - 1)
        rows = db.execute(
            """
            SELECT * FROM body_weights
            WHERE user_id = 1 AND log_date >= ? AND log_date <= ?
            ORDER BY log_date ASC, id ASC
            """,
            (start_dt.isoformat(), end_dt.isoformat()),
        ).fetchall()
    else:
        rows = db.execute(
            """
            SELECT * FROM body_weights
            WHERE user_id = 1
            ORDER BY log_date ASC, id ASC
            """
        ).fetchall()

    items = [row_to_body_weight(r) for r in rows]
    if items:
        weights = [item["weightKg"] for item in items]
        stats = {
            "count": len(items),
            "minKg": round(min(weights), 2),
            "maxKg": round(max(weights), 2),
            "avgKg": round(sum(weights) / len(weights), 2),
            "startKg": weights[0],
            "endKg": weights[-1],
            "changeKg": round(weights[-1] - weights[0], 2) if len(weights) >= 2 else 0.0,
        }
    else:
        stats = {
            "count": 0,
            "minKg": None,
            "maxKg": None,
            "avgKg": None,
            "startKg": None,
            "endKg": None,
            "changeKg": None,
        }

    return {
        "range": range_key,
        "latest": latest,
        "items": items,
        "stats": stats,
    }


def compute_macros_from_weight(
    weight_kg: float,
    *,
    protein_per_kg: float,
    carbs_per_kg: float,
    fat_per_kg: float,
) -> dict[str, float]:
    protein_g = round(weight_kg * protein_per_kg, 1)
    carbs_g = round(weight_kg * carbs_per_kg, 1)
    fat_g = round(weight_kg * fat_per_kg, 1)
    calories = round(protein_g * 4.0 + carbs_g * 4.0 + fat_g * 9.0, 0)
    return {
        "proteinGTarget": protein_g,
        "carbsGTarget": carbs_g,
        "fatGTarget": fat_g,
        "caloriesTarget": calories,
    }


def get_or_create_diet_goals(db: sqlite3.Connection) -> dict[str, Any]:
    row = db.execute("SELECT * FROM diet_goals WHERE user_id = 1").fetchone()
    if not row:
        with db:
            db.execute(
                """
                INSERT INTO diet_goals (
                    user_id, plan_name, protein_per_kg, carbs_per_kg, fat_per_kg,
                    use_weight_plan, calories_target, protein_g_target, carbs_g_target, fat_g_target
                )
                VALUES (1, '标准均衡方案', 1.8, 3.0, 0.8, 1, 2000, 130, 220, 60)
                """
            )
        row = db.execute("SELECT * FROM diet_goals WHERE user_id = 1").fetchone()

    use_weight_plan = bool(row["use_weight_plan"])
    protein_per_kg = round(float(row["protein_per_kg"]), 2)
    carbs_per_kg = round(float(row["carbs_per_kg"]), 2)
    fat_per_kg = round(float(row["fat_per_kg"]), 2)
    latest_weight = get_latest_body_weight(db)

    based_on_weight_kg: Optional[float] = None
    if use_weight_plan and latest_weight is not None:
        based_on_weight_kg = latest_weight["weightKg"]
        computed = compute_macros_from_weight(
            based_on_weight_kg,
            protein_per_kg=protein_per_kg,
            carbs_per_kg=carbs_per_kg,
            fat_per_kg=fat_per_kg,
        )
        calories_target = computed["caloriesTarget"]
        protein_g_target = computed["proteinGTarget"]
        carbs_g_target = computed["carbsGTarget"]
        fat_g_target = computed["fatGTarget"]
    else:
        calories_target = round(float(row["calories_target"]), 1)
        protein_g_target = round(float(row["protein_g_target"]), 1)
        carbs_g_target = round(float(row["carbs_g_target"]), 1)
        fat_g_target = round(float(row["fat_g_target"]), 1)

    return {
        "planName": row["plan_name"],
        "proteinPerKg": protein_per_kg,
        "carbsPerKg": carbs_per_kg,
        "fatPerKg": fat_per_kg,
        "useWeightPlan": use_weight_plan,
        "basedOnWeightKg": based_on_weight_kg,
        "caloriesTarget": calories_target,
        "proteinGTarget": protein_g_target,
        "carbsGTarget": carbs_g_target,
        "fatGTarget": fat_g_target,
        "updatedAt": row["updated_at"],
    }


def create_diet_log_from_food(
    db: sqlite3.Connection,
    *,
    food_row: sqlite3.Row,
    log_date: str,
    meal_type: str,
    amount: float,
    unit: str,
    notes: str = "",
) -> sqlite3.Row:
    macros = compute_intake_nutrition(food_row, amount, unit)
    with db:
        cur = db.execute(
            """
            INSERT INTO diet_logs (
                user_id, log_date, meal_type, food_id, food_name,
                amount, unit, calories, protein_g, fat_g, carbs_g, fiber_g, sodium_mg, notes
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                log_date,
                meal_type,
                food_row["id"],
                food_row["name"],
                round(amount, 2),
                unit,
                macros["calories"],
                macros["proteinG"],
                macros["fatG"],
                macros["carbsG"],
                macros["fiberG"],
                macros["sodiumMg"],
                notes,
            ),
        )
        db.execute(
            """
            UPDATE foods
            SET eat_count = eat_count + 1,
                last_eaten_at = datetime('now'),
                updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (food_row["id"],),
        )
        row = db.execute(
            "SELECT * FROM diet_logs WHERE id = ?",
            (cur.lastrowid,),
        ).fetchone()
    return row


def build_daily_summary(db: sqlite3.Connection, target_date: str) -> dict[str, Any]:
    current_weight = get_latest_body_weight(db)
    goals = get_or_create_diet_goals(db)
    rows = db.execute(
        """
        SELECT * FROM diet_logs
        WHERE user_id = 1 AND log_date = ?
        ORDER BY id ASC
        """,
        (target_date,),
    ).fetchall()

    logs = [row_to_diet_log(r) for r in rows]
    totals = {
        "calories": round(sum(item["calories"] for item in logs), 1),
        "proteinG": round(sum(item["proteinG"] for item in logs), 1),
        "fatG": round(sum(item["fatG"] for item in logs), 1),
        "carbsG": round(sum(item["carbsG"] for item in logs), 1),
        "fiberG": round(sum(item["fiberG"] or 0.0 for item in logs), 1),
        "sodiumMg": round(sum(item["sodiumMg"] or 0.0 for item in logs), 1),
    }

    end_dt = date.fromisoformat(target_date)
    start_dt = end_dt - timedelta(days=6)
    trend_rows = db.execute(
        """
        SELECT log_date,
               COUNT(*) AS log_count,
               COALESCE(SUM(calories), 0) AS calories,
               COALESCE(SUM(protein_g), 0) AS protein_g,
               COALESCE(SUM(fat_g), 0) AS fat_g,
               COALESCE(SUM(carbs_g), 0) AS carbs_g
        FROM diet_logs
        WHERE user_id = 1 AND log_date >= ? AND log_date <= ?
        GROUP BY log_date
        ORDER BY log_date ASC
        """,
        (start_dt.isoformat(), end_dt.isoformat()),
    ).fetchall()
    by_day = {r["log_date"]: r for r in trend_rows}

    weekly_trend = []
    for offset in range(7):
        d = (start_dt + timedelta(days=offset)).isoformat()
        r = by_day.get(d)
        weekly_trend.append(
            {
                "date": d,
                "logCount": int(r["log_count"]) if r else 0,
                "calories": round(float(r["calories"]), 1) if r else 0.0,
                "proteinG": round(float(r["protein_g"]), 1) if r else 0.0,
                "fatG": round(float(r["fat_g"]), 1) if r else 0.0,
                "carbsG": round(float(r["carbs_g"]), 1) if r else 0.0,
            }
        )

    return {
        "date": target_date,
        "currentWeight": current_weight,
        "goals": goals,
        "totals": totals,
        "logs": logs,
        "weeklyTrend": weekly_trend,
    }
