import json
import mimetypes
import sqlite3
from datetime import date
from pathlib import Path
from typing import Literal, Optional
from uuid import uuid4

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
from app.modules.diet.service import MealType, create_diet_log_from_food, row_to_diet_log
from app.modules.foods.analyzer import analyze_nutrition_label_image
from app.modules.foods.service import (
    infer_traffic_light,
    kcal_to_kj,
    kj_to_kcal,
    row_to_food,
)
from app.modules.imports.analyzer import AIConfigMissingError
from app.schemas.common import ok_response
from app.utils.media import safe_remove_file, stream_media_file

FoodCategory = Literal[
    "grain",
    "protein",
    "dairy",
    "snack",
    "beverage",
    "fruit_veg",
    "condiment",
    "meal",
    "other",
]
BasisType = Literal["per_100g", "per_100ml", "per_serving"]
TrafficLight = Literal["green", "yellow", "red"]

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}
MAX_IMAGE_BYTES = 20 * 1024 * 1024  # 20 MB


class CreateFoodRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    brand: str = Field(default="", max_length=80)
    category: FoodCategory = "other"
    trafficLight: Optional[TrafficLight] = None
    basisType: BasisType = "per_100g"
    basisAmount: float = Field(default=100.0, gt=0)
    basisUnit: str = Field(default="g", min_length=1, max_length=16)
    servingSize: Optional[float] = Field(default=None, gt=0)
    servingUnit: str = Field(default="份", min_length=1, max_length=16)
    energyKj: Optional[float] = Field(default=None, ge=0)
    calories: Optional[float] = Field(default=None, ge=0)
    proteinG: float = Field(default=0.0, ge=0)
    fatG: float = Field(default=0.0, ge=0)
    carbsG: float = Field(default=0.0, ge=0)
    fiberG: Optional[float] = Field(default=None, ge=0)
    sugarG: Optional[float] = Field(default=None, ge=0)
    sodiumMg: Optional[float] = Field(default=None, ge=0)
    notes: str = Field(default="", max_length=1000)


class UpdateFoodRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    brand: Optional[str] = Field(default=None, max_length=80)
    category: Optional[FoodCategory] = None
    trafficLight: Optional[TrafficLight] = None
    basisType: Optional[BasisType] = None
    basisAmount: Optional[float] = Field(default=None, gt=0)
    basisUnit: Optional[str] = Field(default=None, min_length=1, max_length=16)
    servingSize: Optional[float] = Field(default=None, gt=0)
    servingUnit: Optional[str] = Field(default=None, min_length=1, max_length=16)
    energyKj: Optional[float] = Field(default=None, ge=0)
    calories: Optional[float] = Field(default=None, ge=0)
    proteinG: Optional[float] = Field(default=None, ge=0)
    fatG: Optional[float] = Field(default=None, ge=0)
    carbsG: Optional[float] = Field(default=None, ge=0)
    fiberG: Optional[float] = Field(default=None, ge=0)
    sugarG: Optional[float] = Field(default=None, ge=0)
    sodiumMg: Optional[float] = Field(default=None, ge=0)
    notes: Optional[str] = Field(default=None, max_length=1000)


class ReanalyzeFoodRequest(BaseModel):
    hintName: str = Field(default="", max_length=100)


def _get_db(request: Request):
    conn = get_connection(request.app.state.settings.db_path)
    try:
        yield conn
    finally:
        conn.close()


def _resolve_energy(calories: Optional[float], energy_kj: Optional[float]) -> tuple[float, Optional[float]]:
    if calories is None and energy_kj is not None:
        return kj_to_kcal(energy_kj), round(energy_kj, 1)
    if calories is not None and energy_kj is None:
        return round(calories, 1), kcal_to_kj(calories) if calories > 0 else None
    if calories is not None and energy_kj is not None:
        return round(calories, 1), round(energy_kj, 1)
    return 0.0, None


def _guess_mime_from_upload(file: UploadFile, ext: str) -> str:
    if file.content_type and file.content_type.startswith("image/"):
        return file.content_type
    guessed, _ = mimetypes.guess_type(f"label{ext}")
    return guessed or "image/jpeg"


router = APIRouter(prefix="/api/foods", tags=["foods"])


@router.get("/media/{filename}")
def stream_food_image(filename: str, request: Request):
    return stream_media_file(
        request.app.state.settings.foods_dir,
        filename,
        request,
        default_mime="image/jpeg",
    )


@router.get("")
def list_foods(
    q: Optional[str] = Query(default=None),
    category: Optional[FoodCategory] = Query(default=None),
    trafficLight: Optional[TrafficLight] = Query(default=None),
    db: sqlite3.Connection = Depends(_get_db),
):
    conditions = ["user_id = 1"]
    params: list = []

    if q and q.strip():
        like = f"%{q.strip()}%"
        conditions.append("(name LIKE ? OR brand LIKE ? OR notes LIKE ?)")
        params.extend([like, like, like])
    if category:
        conditions.append("category = ?")
        params.append(category)
    if trafficLight:
        conditions.append("traffic_light = ?")
        params.append(trafficLight)

    where_sql = " AND ".join(conditions)
    rows = db.execute(
        f"""
        SELECT * FROM foods
        WHERE {where_sql}
        ORDER BY COALESCE(last_eaten_at, created_at) DESC, id DESC
        """,
        params,
    ).fetchall()
    return ok_response([row_to_food(r) for r in rows])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_food(
    payload: CreateFoodRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="食物名称不能为空")

    calories, energy_kj = _resolve_energy(payload.calories, payload.energyKj)
    traffic_light = payload.trafficLight or infer_traffic_light(
        category=payload.category,
        basis_type=payload.basisType,
        basis_amount=round(payload.basisAmount, 2),
        basis_unit=payload.basisUnit.strip(),
        calories=calories,
        protein_g=round(payload.proteinG, 1),
        fat_g=round(payload.fatG, 1),
        sugar_g=round(payload.sugarG, 1) if payload.sugarG is not None else None,
        sodium_mg=round(payload.sodiumMg, 1) if payload.sodiumMg is not None else None,
    )
    with db:
        cur = db.execute(
            """
            INSERT INTO foods (
                user_id, name, brand, category, traffic_light,
                basis_type, basis_amount, basis_unit,
                serving_size, serving_unit,
                energy_kj, calories, protein_g, fat_g, carbs_g,
                fiber_g, sugar_g, sodium_mg, notes
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name,
                payload.brand.strip(),
                payload.category,
                traffic_light,
                payload.basisType,
                round(payload.basisAmount, 2),
                payload.basisUnit.strip(),
                round(payload.servingSize, 2) if payload.servingSize is not None else None,
                payload.servingUnit.strip(),
                energy_kj,
                calories,
                round(payload.proteinG, 1),
                round(payload.fatG, 1),
                round(payload.carbsG, 1),
                round(payload.fiberG, 1) if payload.fiberG is not None else None,
                round(payload.sugarG, 1) if payload.sugarG is not None else None,
                round(payload.sodiumMg, 1) if payload.sodiumMg is not None else None,
                payload.notes.strip(),
            ),
        )
        row = db.execute("SELECT * FROM foods WHERE id = ?", (cur.lastrowid,)).fetchone()
    return ok_response(row_to_food(row))


@router.post("/import-image", status_code=status.HTTP_201_CREATED)
async def import_food_from_image(
    request: Request,
    file: UploadFile = File(...),
    hintName: str = Form(default=""),
    autoLog: bool = Form(default=False),
    logDate: Optional[str] = Form(default=None),
    mealType: MealType = Form(default="snack"),
    amount: Optional[float] = Form(default=None),
    unit: Optional[str] = Form(default=None),
    db: sqlite3.Connection = Depends(_get_db),
):
    ext = Path(file.filename or "label.jpg").suffix.lower() or ".jpg"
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

    target_date = (logDate or "").strip() or date.today().isoformat()
    try:
        date.fromisoformat(target_date)
    except ValueError:
        raise HTTPException(status_code=400, detail="日期格式应为 YYYY-MM-DD")

    mime_type = _guess_mime_from_upload(file, ext)
    settings = request.app.state.settings
    foods_dir = settings.foods_dir
    foods_dir.mkdir(parents=True, exist_ok=True)
    filename = f"food_{uuid4().hex[:12]}{ext}"
    dest = foods_dir / filename
    dest.write_bytes(content)

    try:
        parsed = analyze_nutrition_label_image(
            content,
            mime_type,
            settings,
            hint_name=hintName,
        )
    except AIConfigMissingError as exc:
        safe_remove_file(foods_dir, filename)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        safe_remove_file(foods_dir, filename)
        detail = f"AI 视觉识别请求失败（HTTP {exc.response.status_code}）"
        try:
            err_body = exc.response.json()
            msg = (
                (err_body.get("error") or {}).get("message")
                if isinstance(err_body, dict)
                else None
            )
            if msg:
                detail = f"{detail}: {msg}"
        except Exception:
            pass
        raise HTTPException(status_code=502, detail=detail) from exc
    except Exception as exc:
        safe_remove_file(foods_dir, filename)
        raise HTTPException(
            status_code=422, detail=f"营养成分表识别失败：{exc}"
        ) from exc

    with db:
        cur = db.execute(
            """
            INSERT INTO foods (
                user_id, name, brand, category, traffic_light,
                basis_type, basis_amount, basis_unit,
                serving_size, serving_unit,
                energy_kj, calories, protein_g, fat_g, carbs_g,
                fiber_g, sugar_g, sodium_mg,
                image_path, image_mime, raw_ocr_json, notes
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                parsed["name"],
                parsed["brand"],
                parsed["category"],
                parsed["trafficLight"],
                parsed["basisType"],
                parsed["basisAmount"],
                parsed["basisUnit"],
                parsed["servingSize"],
                parsed["servingUnit"],
                parsed["energyKj"],
                parsed["calories"],
                parsed["proteinG"],
                parsed["fatG"],
                parsed["carbsG"],
                parsed["fiberG"],
                parsed["sugarG"],
                parsed["sodiumMg"],
                filename,
                mime_type,
                json.dumps(parsed["rawOcr"], ensure_ascii=False),
                parsed["notes"],
            ),
        )
        food_id = cur.lastrowid
        food_row = db.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()

    diet_log_row = None
    if autoLog:
        default_unit = unit.strip() if unit and unit.strip() else parsed["basisUnit"]
        if amount is not None and amount > 0:
            intake_amount = float(amount)
        elif parsed["servingSize"] and default_unit == parsed["servingUnit"]:
            intake_amount = float(parsed["servingSize"])
        else:
            intake_amount = float(parsed["basisAmount"])

        diet_log_row = create_diet_log_from_food(
            db,
            food_row=food_row,
            log_date=target_date,
            meal_type=mealType,
            amount=intake_amount,
            unit=default_unit,
        )
        food_row = db.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()

    return ok_response(
        {
            "food": row_to_food(food_row),
            "dietLog": row_to_diet_log(diet_log_row) if diet_log_row else None,
        }
    )


@router.patch("/{food_id}")
def update_food(
    food_id: int,
    payload: UpdateFoodRequest,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM foods WHERE id = ? AND user_id = 1",
        (food_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="食品不存在")

    data = payload.model_dump(exclude_unset=True)
    next_name = (
        data["name"].strip()
        if "name" in data and data["name"] is not None
        else existing["name"]
    )
    if not next_name:
        raise HTTPException(status_code=400, detail="食物名称不能为空")

    next_cal_raw = data["calories"] if "calories" in data else existing["calories"]
    next_kj_raw = data["energyKj"] if "energyKj" in data else existing["energy_kj"]
    if "energyKj" in data and "calories" not in data and data["energyKj"] is not None:
        next_cal = kj_to_kcal(data["energyKj"])
        next_kj = round(data["energyKj"], 1)
    elif "calories" in data and "energyKj" not in data and data["calories"] is not None:
        next_cal = round(data["calories"], 1)
        next_kj = kcal_to_kj(data["calories"]) if data["calories"] > 0 else None
    else:
        next_cal, next_kj = _resolve_energy(next_cal_raw, next_kj_raw)

    with db:
        db.execute(
            """
            UPDATE foods
            SET name = ?, brand = ?, category = ?, traffic_light = ?,
                basis_type = ?, basis_amount = ?, basis_unit = ?,
                serving_size = ?, serving_unit = ?,
                energy_kj = ?, calories = ?,
                protein_g = ?, fat_g = ?, carbs_g = ?,
                fiber_g = ?, sugar_g = ?, sodium_mg = ?,
                notes = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (
                next_name,
                (data["brand"] if "brand" in data and data["brand"] is not None else existing["brand"]).strip(),
                data.get("category") or existing["category"],
                data.get("trafficLight") or existing["traffic_light"],
                data.get("basisType") or existing["basis_type"],
                round(float(data.get("basisAmount") or existing["basis_amount"]), 2),
                (data.get("basisUnit") or existing["basis_unit"]).strip(),
                round(float(data["servingSize"]), 2)
                if "servingSize" in data and data["servingSize"] is not None
                else (existing["serving_size"] if "servingSize" not in data else None),
                (data.get("servingUnit") or existing["serving_unit"]).strip(),
                next_kj,
                next_cal,
                round(float(data["proteinG"]), 1)
                if "proteinG" in data and data["proteinG"] is not None
                else existing["protein_g"],
                round(float(data["fatG"]), 1)
                if "fatG" in data and data["fatG"] is not None
                else existing["fat_g"],
                round(float(data["carbsG"]), 1)
                if "carbsG" in data and data["carbsG"] is not None
                else existing["carbs_g"],
                round(float(data["fiberG"]), 1)
                if "fiberG" in data and data["fiberG"] is not None
                else (existing["fiber_g"] if "fiberG" not in data else None),
                round(float(data["sugarG"]), 1)
                if "sugarG" in data and data["sugarG"] is not None
                else (existing["sugar_g"] if "sugarG" not in data else None),
                round(float(data["sodiumMg"]), 1)
                if "sodiumMg" in data and data["sodiumMg"] is not None
                else (existing["sodium_mg"] if "sodiumMg" not in data else None),
                (data["notes"] if "notes" in data and data["notes"] is not None else existing["notes"]).strip(),
                food_id,
            ),
        )
        row = db.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()
    return ok_response(row_to_food(row))


@router.post("/{food_id}/reanalyze")
def reanalyze_food(
    food_id: int,
    payload: ReanalyzeFoodRequest,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM foods WHERE id = ? AND user_id = 1",
        (food_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="食品不存在")
    if not existing["image_path"]:
        raise HTTPException(status_code=400, detail="该食品没有关联营养成分表图片")

    settings = request.app.state.settings
    image_file = (settings.foods_dir / existing["image_path"]).resolve()
    if not image_file.is_file():
        raise HTTPException(status_code=404, detail="本地图片文件不存在")

    try:
        parsed = analyze_nutrition_label_image(
            image_file.read_bytes(),
            existing["image_mime"] or "image/jpeg",
            settings,
            hint_name=payload.hintName or existing["name"],
        )
    except AIConfigMissingError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"重新识别失败：{exc}") from exc

    with db:
        db.execute(
            """
            UPDATE foods
            SET name = ?, brand = ?, category = ?, traffic_light = ?,
                basis_type = ?, basis_amount = ?, basis_unit = ?,
                serving_size = ?, serving_unit = ?,
                energy_kj = ?, calories = ?,
                protein_g = ?, fat_g = ?, carbs_g = ?,
                fiber_g = ?, sugar_g = ?, sodium_mg = ?,
                raw_ocr_json = ?, notes = ?, updated_at = datetime('now')
            WHERE id = ? AND user_id = 1
            """,
            (
                parsed["name"],
                parsed["brand"],
                parsed["category"],
                parsed["trafficLight"],
                parsed["basisType"],
                parsed["basisAmount"],
                parsed["basisUnit"],
                parsed["servingSize"],
                parsed["servingUnit"],
                parsed["energyKj"],
                parsed["calories"],
                parsed["proteinG"],
                parsed["fatG"],
                parsed["carbsG"],
                parsed["fiberG"],
                parsed["sugarG"],
                parsed["sodiumMg"],
                json.dumps(parsed["rawOcr"], ensure_ascii=False),
                parsed["notes"],
                food_id,
            ),
        )
        row = db.execute("SELECT * FROM foods WHERE id = ?", (food_id,)).fetchone()
    return ok_response(row_to_food(row))


@router.delete("/{food_id}")
def delete_food(
    food_id: int,
    request: Request,
    db: sqlite3.Connection = Depends(_get_db),
):
    existing = db.execute(
        "SELECT * FROM foods WHERE id = ? AND user_id = 1",
        (food_id,),
    ).fetchone()
    if not existing:
        raise HTTPException(status_code=404, detail="食品不存在")

    with db:
        db.execute("DELETE FROM foods WHERE id = ? AND user_id = 1", (food_id,))

    safe_remove_file(request.app.state.settings.foods_dir, existing["image_path"])
    return ok_response({"deleted": True})
