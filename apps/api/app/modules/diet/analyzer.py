import base64
import json
import sqlite3
from typing import Any, Optional

from app.config import Settings
from app.modules.foods.analyzer import (
    _call_gemini_vision,
    _call_openai_vision,
    _non_neg,
)
from app.modules.foods.service import compute_intake_nutrition, row_to_food
from app.modules.imports.analyzer import (
    _call_llm_text,
    _strip_json_fences,
    load_ai_config,
)
from app.utils.ai_http import shrink_image_for_vision

MEAL_IMAGE_ESTIMATE_PROMPT = """你是一个专业的饮食营养分析助手。
用户会上传一张餐食照片（可能包含多种菜品、主食、饮品或外包装食品），请识别画面中所有的食物并估算每项的份量、热量和宏量营养素。

返回格式必须是纯 JSON 对象，结构如下：
{
  "items": [
    {
      "foodName": "食物名称（如：香煎鸡胸肉、白米饭、西兰花）",
      "amount": 150.0,
      "unit": "g（或 ml / 份 / 个 / 碗）",
      "calories": 215.0,
      "proteinG": 35.0,
      "fatG": 5.5,
      "carbsG": 2.0,
      "notes": "份量与估算依据（如：约1掌心大小）"
    }
  ],
  "summaryNotes": "整餐营养简评或估算说明（1句话即可）"
}

要求：
1. 仅输出合法 JSON，不要输出 Markdown 代码块或任何额外解释文字。
2. 尽量拆分成画面中清晰可辨的独立食物项；若是单一成品菜/奶茶/便当，也可作为 1 项输出。
3. 数值必须为非负数字，单位统一：热量 `kcal`，蛋白质/脂肪/碳水 `g`。
4. 如果用户提供了文字提示（如具体克重、少油做法、半碗米饭），请结合提示修正估算结果。"""


NATURAL_LANGUAGE_DIET_PROMPT = """你是一个智能饮食记录解析助手。
用户输入了一段自然语言描述他吃过的食物及份量（例如：“燕麦120g 火腿200g 两个水煮蛋 无糖豆浆250ml”）。
同时，系统会为你提供用户【个人食品库】中已入库的食品清单（每条含 `id`、名称、品牌、基准单位等）。

请你完成以下任务并输出纯 JSON：
1. 拆分出用户提到的每一种食物及食用量（`amount` 和 `unit`）。
2. **优先匹配用户【个人食品库】**：如果某种食物能在【个人食品库】中找到对应食品（允许品牌缩写或常见同义表述），请将 `matchedFoodId` 设为该食品的整数 `id`，并将 `unit` 尽量对齐为 `g`、`ml` 或该食品的 `servingUnit`/`份`。
3. **库内没有则由你检索营养学知识计算**：如果【个人食品库】里没有匹配项，请将 `matchedFoodId` 设为 `null`，并根据标准营养成分表合理计算该份量对应的 `calories`（kcal）、`proteinG`、`fatG`、`carbsG`（单位均已按用户实际吃的数量算好）。

返回格式必须是纯 JSON 对象：
{
  "items": [
    {
      "matchedFoodId": 12,
      "foodName": "标准食物名称",
      "amount": 120.0,
      "unit": "g",
      "calories": 440.0,
      "proteinG": 16.0,
      "fatG": 8.0,
      "carbsG": 72.0,
      "notes": "匹配依据或营养说明"
    }
  ]
}

要求：
1. 仅输出合法 JSON，不要输出 Markdown 代码块或任何额外解释文字。
2. `amount` 必须大于 0；若用户只说食物名未说克重，请按常见单人份（如 `1 份` 或 `100 g`）合理补全。
3. 严禁编造不存在的 `matchedFoodId`；只有确有匹配时才填清单中的 `id`，否则必须填 `null`。"""


def _normalize_estimated_items(raw_items: Any, default_source: str) -> list[dict[str, Any]]:
    if not isinstance(raw_items, list):
        return []
    result: list[dict[str, Any]] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("foodName") or raw.get("name") or "").strip()
        if not name:
            continue
        amount = _non_neg(raw.get("amount"), default=100.0, digits=2)
        if not amount or amount <= 0:
            amount = 100.0
        unit = str(raw.get("unit") or "g").strip()[:16] or "g"
        calories = _non_neg(raw.get("calories"), default=0.0, digits=1) or 0.0
        protein_g = _non_neg(raw.get("proteinG"), default=0.0, digits=1) or 0.0
        fat_g = _non_neg(raw.get("fatG"), default=0.0, digits=1) or 0.0
        carbs_g = _non_neg(raw.get("carbsG"), default=0.0, digits=1) or 0.0
        notes = str(raw.get("notes") or "").strip()[:300]
        result.append(
            {
                "foodId": None,
                "foodName": name[:100],
                "amount": amount,
                "unit": unit,
                "calories": calories,
                "proteinG": protein_g,
                "fatG": fat_g,
                "carbsG": carbs_g,
                "notes": notes,
                "source": default_source,
                "libraryFood": None,
            }
        )
    return result


def estimate_meal_from_image(
    image_bytes: bytes,
    mime_type: str,
    settings: Settings,
    hint_text: str = "",
) -> dict[str, Any]:
    """Use configured multimodal LLM to estimate dishes and macros from a meal photo."""
    cfg = load_ai_config(settings)
    compact_bytes, compact_mime = shrink_image_for_vision(image_bytes, mime_type)
    image_b64 = base64.b64encode(compact_bytes).decode("ascii")
    clean_hint = hint_text.strip()
    user_prompt = (
        f"请识别照片中的食物并估算热量与营养素。用户补充说明：「{clean_hint}」。"
        if clean_hint
        else "请识别照片中的食物并估算热量与宏量营养素。"
    )

    if cfg.provider == "gemini":
        raw_text = _call_gemini_vision(
            image_b64,
            compact_mime,
            user_prompt,
            cfg,
            system_prompt=MEAL_IMAGE_ESTIMATE_PROMPT,
        )
    else:
        raw_text = _call_openai_vision(
            image_b64,
            compact_mime,
            user_prompt,
            cfg,
            system_prompt=MEAL_IMAGE_ESTIMATE_PROMPT,
        )

    parsed = json.loads(_strip_json_fences(raw_text))
    raw_items = parsed.get("items") if isinstance(parsed, dict) else parsed
    items = _normalize_estimated_items(raw_items, "ai_image")
    if not items:
        raise ValueError("未能从图片中识别出有效食物，请尝试补充文字说明或换一张清晰照片")
    summary_notes = (
        str(parsed.get("summaryNotes") or "").strip() if isinstance(parsed, dict) else ""
    )
    return {
        "items": items,
        "summaryNotes": summary_notes[:300],
    }


def _find_library_fallback(
    food_name: str, rows_by_id: dict[int, sqlite3.Row]
) -> Optional[sqlite3.Row]:
    clean = food_name.strip().lower()
    if not clean:
        return None
    for row in rows_by_id.values():
        lib_name = str(row["name"]).strip().lower()
        if lib_name == clean:
            return row
    for row in rows_by_id.values():
        lib_name = str(row["name"]).strip().lower()
        if len(clean) >= 2 and (clean in lib_name or lib_name in clean):
            return row
    return None


def parse_diet_text_with_library(
    text: str,
    db: sqlite3.Connection,
    settings: Settings,
) -> dict[str, Any]:
    """Parse natural-language diet input, prioritizing foods in the user's library."""
    clean_text = text.strip()
    if not clean_text:
        raise ValueError("请输入食物描述，例如：燕麦120g 火腿200g")

    cfg = load_ai_config(settings)
    rows = db.execute(
        """
        SELECT * FROM foods
        WHERE user_id = 1
        ORDER BY COALESCE(last_eaten_at, created_at) DESC, id DESC
        LIMIT 200
        """
    ).fetchall()
    rows_by_id: dict[int, sqlite3.Row] = {int(r["id"]): r for r in rows}

    if rows:
        catalog_lines = []
        for r in rows:
            serving_info = (
                f", 单份{r['serving_size']}{r['serving_unit']}"
                if r["serving_size"]
                else ""
            )
            brand_info = f" ({r['brand']})" if r["brand"] else ""
            catalog_lines.append(
                f"- id={r['id']} | {r['name']}{brand_info} | 基准:每{r['basis_amount']}{r['basis_unit']}{serving_info} | {r['calories']}kcal P{r['protein_g']}g F{r['fat_g']}g C{r['carbs_g']}g"
            )
        catalog_text = "\n".join(catalog_lines)
    else:
        catalog_text = "（当前个人食品库为空，请全部按营养学标准数值估算）"

    user_prompt = (
        f"【个人食品库】：\n{catalog_text}\n\n"
        f"【用户输入】：\n{clean_text}"
    )
    raw_text = _call_llm_text(
        user_prompt, cfg, system_prompt=NATURAL_LANGUAGE_DIET_PROMPT
    )
    parsed = json.loads(_strip_json_fences(raw_text))
    raw_items = parsed.get("items") if isinstance(parsed, dict) else parsed
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("未能从输入中解析出有效食物，请尝试写明食物名称与份量")

    resolved_items: list[dict[str, Any]] = []
    for raw in raw_items:
        if not isinstance(raw, dict):
            continue
        name = str(raw.get("foodName") or raw.get("name") or "").strip()
        if not name:
            continue
        amount = _non_neg(raw.get("amount"), default=100.0, digits=2)
        if not amount or amount <= 0:
            amount = 100.0
        unit = str(raw.get("unit") or "g").strip()[:16] or "g"

        matched_id_raw = raw.get("matchedFoodId")
        matched_row: Optional[sqlite3.Row] = None
        if isinstance(matched_id_raw, int) and matched_id_raw in rows_by_id:
            matched_row = rows_by_id[matched_id_raw]
        elif matched_id_raw is None:
            matched_row = _find_library_fallback(name, rows_by_id)

        if matched_row is not None:
            macros = compute_intake_nutrition(matched_row, amount, unit)
            resolved_items.append(
                {
                    "foodId": int(matched_row["id"]),
                    "foodName": matched_row["name"],
                    "amount": amount,
                    "unit": unit,
                    "calories": macros["calories"],
                    "proteinG": macros["proteinG"],
                    "fatG": macros["fatG"],
                    "carbsG": macros["carbsG"],
                    "notes": f"优先匹配食品库：{matched_row['name']}",
                    "source": "library",
                    "libraryFood": row_to_food(matched_row),
                }
            )
        else:
            resolved_items.append(
                {
                    "foodId": None,
                    "foodName": name[:100],
                    "amount": amount,
                    "unit": unit,
                    "calories": _non_neg(raw.get("calories"), default=0.0, digits=1) or 0.0,
                    "proteinG": _non_neg(raw.get("proteinG"), default=0.0, digits=1) or 0.0,
                    "fatG": _non_neg(raw.get("fatG"), default=0.0, digits=1) or 0.0,
                    "carbsG": _non_neg(raw.get("carbsG"), default=0.0, digits=1) or 0.0,
                    "notes": str(raw.get("notes") or "库内未找到，由 AI 检索营养数据估算").strip()[:300],
                    "source": "ai_estimate",
                    "libraryFood": None,
                }
            )

    if not resolved_items:
        raise ValueError("未能解析出有效食物条目")
    return {"items": resolved_items}
