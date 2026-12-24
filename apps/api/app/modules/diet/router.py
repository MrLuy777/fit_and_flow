import mimetypes
import sqlite3
from datetime import date
from pathlib import Path
from typing import Optional

import httpx
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field

from app.db import get_connection
from app.modules.diet.analyzer import (
    estimate_meal_from_image,
    parse_diet_text_with_library,
)
from app.modules.diet.service import (
    MealType,
    WeightRange,
    build_daily_summary,
    compute_macros_from_weight,
    create_diet_log_from_food,
    get_latest_body_weight,
    get_or_create_diet_goals,
    list_body_weights,
    row_to_body_weight,
    row_to_diet_log,
)
from app.modules.foods.router import ALLOWED_IMAGE_EXTENSIONS, MAX_IMAGE_BYTES
from app.modules.foods.service import (
    compute_intake_nutrition,
    infer_traffic_light,
    kcal_to_kj,
)
from app.modules.imports.analyzer import AIConfigMissingError
from app.schemas.common import ok_response


class UpdateDietGoalsRequest(BaseModel):
    planName: Optional[str] = Field(default=None, min_length=1, max_length=60)
    proteinPerKg: Optional[float] = Field(default=None, ge=0, le=20)
    carbsPerKg: Optional[float] = Field(default=None, ge=0, le=30)
    fatPerKg: Optional[float] = Field(default=None, ge=0, le=10)
    useWeightPlan: Optional[bool] = None
    caloriesTarget: Optional[float] = Field(default=None, gt=0, le=20000)
    proteinGTarget: Optional[float] = Field(default=None, ge=0, le=2000)
    carbsGTarget: Optional[float] = Field(default=None, ge=0, le=3000)
    fatGTarget: Optional[float] = Field(default=None, ge=0, le=1000)


class UpsertBodyWeightRequest(BaseModel):
    weightKg: float = Field(gt=10, le=500)
    logDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    notes: str = Field(default="", max_length=200)


class CreateDietLogRequest(BaseModel):
    logDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    mealType: MealType = "snack"
    foodId: Optional[int] = None
    foodName: Optional[str] = Field(default=None, max_length=100)
    amount: float = Field(default=100.0, gt=0)
    unit: str = Field(default="g", min_length=1, max_length=16)
    calories: Optional[float] = Field(default=None, ge=0)
    proteinG: Optional[float] = Field(default=None, ge=0)
    fatG: Optional[float] = Field(default=None, ge=0)
    carbsG: Optional[float] = Field(default=None, ge=0)
    fiberG: Optional[float] = Field(default=None, ge=0)
    sodiumMg: Optional[float] = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=500)


class UpdateDietLogRequest(BaseModel):
    mealType: Optional[MealType] = None
    amount: Optional[float] = Field(default=None, gt=0)
    unit: Optional[str] = Field(default=None, min_length=1, max_length=16)
    notes: Optional[str] = Field(default=None, max_length=500)


class BatchDietLogEntryInput(BaseModel):
    foodId: Optional[int] = None
    foodName: str = Field(min_length=1, max_length=100)
    amount: float = Field(default=100.0, gt=0)
    unit: str = Field(default="g", min_length=1, max_length=16)
    calories: float = Field(default=0.0, ge=0)
    proteinG: float = Field(default=0.0, ge=0)
    fatG: float = Field(default=0.0, ge=0)
    carbsG: float = Field(default=0.0, ge=0)
    fiberG: Optional[float] = Field(default=None, ge=0)
    sodiumMg: Optional[float] = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=500)
    saveToLibrary: bool = False


class BatchCreateDietLogsRequest(BaseModel):
    logDate: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    mealType: MealType = "snack"
    items: list[BatchDietLogEntryInput] = Field(min_length=1, max_length=30)


class AiParseDietTextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


router = APIRouter(prefix="/api/diet", tags=["diet"])


@router.get("/summary")
def get_diet_summary(
    target_date: Optional[str] = Query(default=None, alias="date"),
    db: sqlite3.Connection = Depends(_get_db),
):
    resolved_date = (target_date or "").strip() or date.today().isoformat()
    try:
        date.fromisoformat(resolved_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD")

    return ok_response(build_daily_summary(db, resolved_date))


@router.get("/weights")
def get_body_weights(
    range_key: WeightRange = Query(default="30d", alias="range"),
    end_date: Optional[str] = Query(default=None, alias="endDate"),
    db: sqlite3.Connection = Depends(_get_db),
):
    if end_date:
        try:
            date.fromisoformat(end_date)
        except ValueError:
            raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD")

    return ok_response(
        list_body_weights(db, range_key=range_key, end_date=end_date)
    )


@router.post("/weights", status_code=status.HTTP_201_CREATED)
def upsert_body_weight(
    payload: UpsertBodyWeightRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    target_date = payload.logDate or date.today().isoformat()
    weight_kg = round(payload.weightKg, 2)
    notes = payload.notes.strip()

    with db:
        db.execute(
            """
            INSERT INTO body_weights (user_id, log_date, weight_kg, notes)
            VALUES (1, ?, ?, ?)
            ON CONFLICT(user_id, log_date) DO UPDATE SET
                weight_kg = excluded.weight_kg,
                notes = excluded.notes,
                updated_at = datetime('now')
            """,
            (target_date, weight_kg, notes),
        )
        row = db.execute(
            "SELECT * FROM body_weights WHERE user_id = 1 AND log_date = ?",
            (target_date,),
        ).fetchone()
    return ok_response(row_to_body_weight(row))


@router.delete("/weights/{weight_id}")
def delete_body_weight(
    weight_id: int,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM body_weights WHERE id = ? AND user_id = 1",
        (weight_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="体重记录不存在")

    with db:
        db.execute("DELETE FROM body_weights WHERE id = ? AND user_id = 1", (weight_id,))
    return ok_response({"deleted": True})


@router.put("/goals")
def update_diet_goals(
    payload: UpdateDietGoalsRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    current = get_or_create_diet_goals(db)
    data = payload.model_dump(exclude_unset=True)

    next_plan_name = (
        data["planName"].strip()
        if "planName" in data and data["planName"] is not None
        else current["planName"]
    )
    next_use_weight_plan = (
        bool(data["useWeightPlan"])
        if "useWeightPlan" in data and data["useWeightPlan"] is not None
        else current["useWeightPlan"]
    )
    next_p_kg = (
        round(float(data["proteinPerKg"]), 2)
        if "proteinPerKg" in data and data["proteinPerKg"] is not None
        else current["proteinPerKg"]
    )
    next_c_kg = (
        round(float(data["carbsPerKg"]), 2)
        if "carbsPerKg" in data and data["carbsPerKg"] is not None
        else current["carbsPerKg"]
    )
    next_f_kg = (
        round(float(data["fatPerKg"]), 2)
        if "fatPerKg" in data and data["fatPerKg"] is not None
        else current["fatPerKg"]
    )

    latest_weight = get_latest_body_weight(db)
    if next_use_weight_plan and latest_weight is not None:
        computed = compute_macros_from_weight(
            latest_weight["weightKg"],
            protein_per_kg=next_p_kg,
            carbs_per_kg=next_c_kg,
            fat_per_kg=next_f_kg,
        )
        next_cal = computed["caloriesTarget"]
        next_pro = computed["proteinGTarget"]
        next_carb = computed["carbsGTarget"]
        next_fat = computed["fatGTarget"]
    else:
        next_cal = (
            round(float(data["caloriesTarget"]), 1)
            if "caloriesTarget" in data and data["caloriesTarget"] is not None
            else current["caloriesTarget"]
        )
        next_pro = (
            round(float(data["proteinGTarget"]), 1)
            if "proteinGTarget" in data and data["proteinGTarget"] is not None
            else current["proteinGTarget"]
        )
        next_carb = (
            round(float(data["carbsGTarget"]), 1)
            if "carbsGTarget" in data and data["carbsGTarget"] is not None
            else current["carbsGTarget"]
        )
        next_fat = (
            round(float(data["fatGTarget"]), 1)
            if "fatGTarget" in data and data["fatGTarget"] is not None
            else current["fatGTarget"]
        )

    with db:
        db.execute(
            """
            UPDATE diet_goals
            SET plan_name = ?,
                protein_per_kg = ?,
                carbs_per_kg = ?,
                fat_per_kg = ?,
                use_weight_plan = ?,
                calories_target = ?,
                protein_g_target = ?,
                carbs_g_target = ?,
                fat_g_target = ?,
                updated_at = datetime('now')
            WHERE user_id = 1
            """,
            (
                next_plan_name or "自定义方案",
                next_p_kg,
                next_c_kg,
                next_f_kg,
                int(next_use_weight_plan),
                next_cal,
                next_pro,
                next_carb,
                next_fat,
            ),
        )
    return ok_response(get_or_create_diet_goals(db))


@router.post("/logs", status_code=status.HTTP_201_CREATED)
def create_diet_log(
    payload: CreateDietLogRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    target_date = payload.logDate or date.today().isoformat()

    if payload.foodId is not None:
        food_row = db.execute(
            "SELECT * FROM foods WHERE id = ? AND user_id = 1",
            (payload.foodId,),
        ).fetchone()
        if not food_row:
            raise HTTPException(status_code=404, detail="所选食品不存在")
        row = create_diet_log_from_food(
            db,
            food_row=food_row,
            log_date=target_date,
            meal_type=payload.mealType,
            amount=payload.amount,
            unit=payload.unit.strip(),
            notes=payload.notes.strip(),
        )
        return ok_response(row_to_diet_log(row))

    clean_name = (payload.foodName or "").strip()
    if not clean_name:
        raise HTTPException(status_code=400, detail="请选择食品或填写食物名称")

    with db:
        cur = db.execute(
            """
            INSERT INTO diet_logs (
                user_id, log_date, meal_type, food_id, food_name,
                amount, unit, calories, protein_g, fat_g, carbs_g, fiber_g, sodium_mg, notes
            )
            VALUES (1, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                target_date,
                payload.mealType,
                clean_name,
                round(payload.amount, 2),
                payload.unit.strip(),
                round(payload.calories or 0.0, 1),
                round(payload.proteinG or 0.0, 1),
                round(payload.fatG or 0.0, 1),
                round(payload.carbsG or 0.0, 1),
                round(payload.fiberG, 1) if payload.fiberG is not None else None,
                round(payload.sodiumMg, 1) if payload.sodiumMg is not None else None,
                payload.notes.strip(),
            ),
        )
        row = db.execute("SELECT * FROM diet_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
    return ok_response(row_to_diet_log(row))


def _save_batch_item_to_library(
    db: sqlite3.Connection, item: BatchDietLogEntryInput
) -> sqlite3.Row:
    clean_unit = item.unit.strip() or "g"
    amt = max(0.01, float(item.amount))
    if clean_unit == "g":
        basis_type, basis_amount, basis_unit = "per_100g", 100.0, "g"
        scale = 100.0 / amt
    elif clean_unit == "ml":
        basis_type, basis_amount, basis_unit = "per_100ml", 100.0, "ml"
        scale = 100.0 / amt
    else:
        basis_type, basis_amount, basis_unit = "per_serving", 1.0, clean_unit
        scale = 1.0 / amt

    cal = round(item.calories * scale, 1)
    pro = round(item.proteinG * scale, 1)
    fat = round(item.fatG * scale, 1)
    carbs = round(item.carbsG * scale, 1)
    fiber = round(item.fiberG * scale, 1) if item.fiberG is not None else None
    sodium = round(item.sodiumMg * scale, 1) if item.sodiumMg is not None else None
    energy_kj = kcal_to_kj(cal) if cal > 0 else None
    traffic_light = infer_traffic_light(
        category="other",
        basis_type=basis_type,
        basis_amount=basis_amount,
        basis_unit=basis_unit,
        calories=cal,
        protein_g=pro,
        fat_g=fat,
        sodium_mg=sodium,
    )

    with db:
        cur = db.execute(
            """
            INSERT INTO foods (
                user_id, name, brand, category, traffic_light,
                basis_type, basis_amount, basis_unit,
                serving_size, serving_unit,
                energy_kj, calories, protein_g, fat_g, carbs_g,
                fiber_g, sodium_mg, notes
            )
            VALUES (1, ?, '', 'other', ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                item.foodName.strip(),
                traffic_light,
                basis_type,
                basis_amount,
                basis_unit,
                clean_unit,
                energy_kj,
                cal,
                pro,
                fat,
                carbs,
                fiber,
                sodium,
                item.notes.strip(),
            ),
        )
        return db.execute("SELECT * FROM foods WHERE id = ?", (cur.lastrowid,)).fetchone()


@router.post("/logs/batch", status_code=status.HTTP_201_CREATED)
def batch_create_diet_logs(
    payload: BatchCreateDietLogsRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    target_date = payload.logDate or date.today().isoformat()
    created_rows = []
    for item in payload.items:
        food_row = None
        if item.foodId is not None:
            food_row = db.execute(
                "SELECT * FROM foods WHERE id = ? AND user_id = 1",
                (item.foodId,),
            ).fetchone()
        elif item.saveToLibrary:
            food_row = _save_batch_item_to_library(db, item)

        if food_row is not None:
            row = create_diet_log_from_food(
                db,
                food_row=food_row,
                log_date=target_date,
                meal_type=payload.mealType,
                amount=item.amount,
                unit=item.unit.strip(),
                notes=item.notes.strip(),
            )
            created_rows.append(row_to_diet_log(row))
            continue

        with db:
            cur = db.execute(
                """
                INSERT INTO diet_logs (
                    user_id, log_date, meal_type, food_id, food_name,
                    amount, unit, calories, protein_g, fat_g, carbs_g, fiber_g, sodium_mg, notes
                )
                VALUES (1, ?, ?, NULL, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    target_date,
                    payload.mealType,
                    item.foodName.strip(),
                    round(item.amount, 2),
                    item.unit.strip(),
                    round(item.calories, 1),
                    round(item.proteinG, 1),
                    round(item.fatG, 1),
                    round(item.carbsG, 1),
                    round(item.fiberG, 1) if item.fiberG is not None else None,
                    round(item.sodiumMg, 1) if item.sodiumMg is not None else None,
                    item.notes.strip(),
                ),
            )
            row = db.execute("SELECT * FROM diet_logs WHERE id = ?", (cur.lastrowid,)).fetchone()
            created_rows.append(row_to_diet_log(row))

    return ok_response(created_rows)


@router.post("/ai-estimate-image")
async def ai_estimate_meal_image(
    request: Request,
    file: UploadFile = File(...),
    hintText: str = Form(default=""),
):
    ext = Path(file.filename or "meal.jpg").suffix.lower() or ".jpg"
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="仅支持 jpg / jpeg / png / webp / heic / heif 格式的图片",
        )
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="上传的图片为空")
    if len(content) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=400, detail="图片大小不能超过 20 MB")

    mime_type = (
        file.content_type
        if file.content_type and file.content_type.startswith("image/")
        else (mimetypes.guess_type(f"meal{ext}")[0] or "image/jpeg")
    )
    try:
        result = estimate_meal_from_image(
            content,
            mime_type,
            request.app.state.settings,
            hint_text=hintText,
        )
    except AIConfigMissingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"AI 图片估算请求失败（HTTP {exc.response.status_code}）",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"食物图片估算失败：{exc}") from exc

    return ok_response(result)


@router.post("/ai-parse-text")
def ai_parse_diet_text(
    payload: AiParseDietTextRequest,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    try:
        result = parse_diet_text_with_library(
            payload.text,
            db,
            request.app.state.settings,
        )
    except AIConfigMissingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"AI 解析请求失败（HTTP {exc.response.status_code}）",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"饮食描述解析失败：{exc}") from exc

    return ok_response(result)


@router.patch("/logs/{log_id}")
def update_diet_log(
    log_id: int,
    payload: UpdateDietLogRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM diet_logs WHERE id = ? AND user_id = 1",
        (log_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="饮食记录不存在")

    data = payload.model_dump(exclude_unset=True)
    next_meal = data.get("mealType") or existing["meal_type"]
    next_amount = float(data["amount"]) if "amount" in data and data["amount"] is not None else float(existing["amount"])
    next_unit = (data.get("unit") or existing["unit"]).strip()
    next_notes = (
        data["notes"].strip()
        if "notes" in data and data["notes"] is not None
        else existing["notes"]
    )

    calories = existing["calories"]
    protein_g = existing["protein_g"]
    fat_g = existing["fat_g"]
    carbs_g = existing["carbs_g"]
    fiber_g = existing["fiber_g"]
    sodium_mg = existing["sodium_mg"]

    if ("amount" in data or "unit" in data) and existing["food_id"]:
        food_row = db.execute(
            "SELECT * FROM foods WHERE id = ? AND user_id = 1",
            (existing["food_id"],),
        ).fetchone()
        if food_row:
            macros = compute_intake_nutrition(food_row, next_amount, next_unit)
            calories = macros["calories"]
            protein_g = macros["proteinG"]
            fat_g = macros["fatG"]
            carbs_g = macros["carbsG"]
            fiber_g = macros["fiberG"]
            sodium_mg = macros["sodiumMg"]

    with db:
        db.execute(
            """
            UPDATE diet_logs
            SET meal_type = ?, amount = ?, unit = ?,
                calories = ?, protein_g = ?, fat_g = ?, carbs_g = ?,
                fiber_g = ?, sodium_mg = ?, notes = ?,
                updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (
                next_meal,
                round(next_amount, 2),
                next_unit,
                calories,
                protein_g,
                fat_g,
                carbs_g,
                fiber_g,
                sodium_mg,
                next_notes,
                log_id,
            ),
        )
        row = db.execute("SELECT * FROM diet_logs WHERE id = ?", (log_id,)).fetchone()
    return ok_response(row_to_diet_log(row))


@router.delete("/logs/{log_id}")
def delete_diet_log(
    log_id: int,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM diet_logs WHERE id = ? AND user_id = 1",
        (log_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="饮食记录不存在")

    with db:
        db.execute("DELETE FROM diet_logs WHERE id = ? AND user_id = 1", (log_id,))
    return ok_response({"deleted": True})
