import json
import sqlite3
from typing import Any, Optional

FOOD_CATEGORIES = (
    "grain",
    "protein",
    "dairy",
    "snack",
    "beverage",
    "fruit_veg",
    "condiment",
    "meal",
    "other",
)

BASIS_TYPES = ("per_100g", "per_100ml", "per_serving")

TRAFFIC_LIGHTS = ("green", "yellow", "red")

KJ_PER_KCAL = 4.184


def infer_traffic_light(
    *,
    category: str,
    basis_type: str,
    basis_amount: float,
    basis_unit: str,
    calories: float,
    protein_g: float,
    fat_g: float,
    sugar_g: Optional[float] = None,
    sodium_mg: Optional[float] = None,
) -> str:
    """Infer green/yellow/red traffic light rating from nutrition density."""
    scale = 1.0
    if basis_unit in ("g", "ml") and basis_amount > 0:
        scale = 100.0 / basis_amount

    cal_100 = calories * scale
    pro_100 = protein_g * scale
    fat_100 = fat_g * scale
    sugar_100 = (sugar_g * scale) if sugar_g is not None else None
    sodium_100 = (sodium_mg * scale) if sodium_mg is not None else None

    if basis_type == "per_100ml" or category == "beverage":
        if cal_100 >= 60 or fat_100 >= 5 or (sugar_100 is not None and sugar_100 >= 8):
            return "red"
        if cal_100 <= 35 and fat_100 <= 1.5 and (sugar_100 is None or sugar_100 <= 2.5):
            return "green"
        return "yellow"

    if (
        cal_100 >= 380
        or fat_100 >= 20
        or (sugar_100 is not None and sugar_100 >= 18)
        or (sodium_100 is not None and sodium_100 >= 800)
    ):
        return "red"

    if (
        (cal_100 <= 160 and fat_100 <= 5)
        or (pro_100 >= 15 and cal_100 <= 220 and fat_100 <= 6)
    ) and (sugar_100 is None or sugar_100 <= 5) and (sodium_100 is None or sodium_100 <= 400):
        return "green"

    return "yellow"


def kj_to_kcal(kj: float) -> float:
    return round(kj / KJ_PER_KCAL, 1)


def kcal_to_kj(kcal: float) -> float:
    return round(kcal * KJ_PER_KCAL, 1)


def _safe_json_dict(raw: Optional[str]) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError):
        return {}


def row_to_food(row: sqlite3.Row) -> dict[str, Any]:
    image_path = row["image_path"]
    return {
        "id": row["id"],
        "userId": row["user_id"],
        "name": row["name"],
        "brand": row["brand"],
        "category": row["category"],
        "trafficLight": row["traffic_light"] if "traffic_light" in row.keys() else "yellow",
        "basisType": row["basis_type"],
        "basisAmount": row["basis_amount"],
        "basisUnit": row["basis_unit"],
        "servingSize": row["serving_size"],
        "servingUnit": row["serving_unit"],
        "energyKj": row["energy_kj"],
        "calories": row["calories"],
        "proteinG": row["protein_g"],
        "fatG": row["fat_g"],
        "carbsG": row["carbs_g"],
        "fiberG": row["fiber_g"],
        "sugarG": row["sugar_g"],
        "sodiumMg": row["sodium_mg"],
        "imageUrl": f"/api/foods/media/{image_path}" if image_path else None,
        "hasImage": bool(image_path),
        "rawOcr": _safe_json_dict(row["raw_ocr_json"]),
        "notes": row["notes"],
        "eatCount": row["eat_count"],
        "lastEatenAt": row["last_eaten_at"],
        "createdAt": row["created_at"],
        "updatedAt": row["updated_at"],
    }


def compute_intake_nutrition(
    food: sqlite3.Row | dict[str, Any],
    amount: float,
    unit: str,
) -> dict[str, Optional[float]]:
    """Compute scaled nutrition values for a logged intake amount and unit."""
    basis_type = food["basis_type"] if isinstance(food, sqlite3.Row) else food["basisType"]
    basis_amount = float(
        (food["basis_amount"] if isinstance(food, sqlite3.Row) else food["basisAmount"]) or 100.0
    )
    basis_unit = (
        food["basis_unit"] if isinstance(food, sqlite3.Row) else food["basisUnit"]
    ) or "g"
    serving_size = food["serving_size"] if isinstance(food, sqlite3.Row) else food["servingSize"]

    if basis_amount <= 0:
        basis_amount = 100.0

    clean_unit = (unit or basis_unit).strip()

    if clean_unit in ("g", "ml"):
        if basis_type in ("per_100g", "per_100ml"):
            ratio = amount / basis_amount
        elif basis_unit in ("g", "ml"):
            ratio = amount / basis_amount
        elif serving_size and float(serving_size) > 0:
            ratio = amount / float(serving_size)
        else:
            ratio = amount / basis_amount
    else:
        # Serving-based unit ('份', '瓶', '袋', '个', etc.)
        if basis_type == "per_serving":
            if basis_unit in ("g", "ml"):
                # Basis is e.g. 30g per serving -> 1 份 = 1 * basis
                ratio = amount
            else:
                ratio = amount / basis_amount
        elif serving_size and float(serving_size) > 0:
            ratio = (amount * float(serving_size)) / basis_amount
        else:
            ratio = amount

    ratio = max(0.0, ratio)

    def _scale(val: Optional[float], digits: int = 1) -> Optional[float]:
        if val is None:
            return None
        return round(float(val) * ratio, digits)

    cal = float((food["calories"] if isinstance(food, sqlite3.Row) else food["calories"]) or 0.0)
    pro = float((food["protein_g"] if isinstance(food, sqlite3.Row) else food["proteinG"]) or 0.0)
    fat = float((food["fat_g"] if isinstance(food, sqlite3.Row) else food["fatG"]) or 0.0)
    carbs = float((food["carbs_g"] if isinstance(food, sqlite3.Row) else food["carbsG"]) or 0.0)
    fiber = food["fiber_g"] if isinstance(food, sqlite3.Row) else food["fiberG"]
    sodium = food["sodium_mg"] if isinstance(food, sqlite3.Row) else food["sodiumMg"]

    return {
        "calories": round(cal * ratio, 1),
        "proteinG": round(pro * ratio, 1),
        "fatG": round(fat * ratio, 1),
        "carbsG": round(carbs * ratio, 1),
        "fiberG": _scale(fiber, 1),
        "sodiumMg": _scale(sodium, 1),
    }
