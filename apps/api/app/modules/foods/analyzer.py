import base64
import json
import re
from typing import Any, Optional

from app.config import Settings
from app.modules.foods.service import (
    BASIS_TYPES,
    FOOD_CATEGORIES,
    TRAFFIC_LIGHTS,
    infer_traffic_light,
    kcal_to_kj,
    kj_to_kcal,
)
from app.modules.imports.analyzer import AIConfig, _strip_json_fences, load_ai_config
from app.utils.ai_http import post_ai_json, shrink_image_for_vision

NUTRITION_LABEL_SYSTEM_PROMPT = f"""你是一个专业的食品营养成分表识别与食品入库助手。
用户会上传一张照片（通常是预包装食品背面的「营养成分表」、配料表、食品外包装，或食物照片）。
请你仔细读取图片中的文字与数值，输出结构化的纯 JSON 对象，用于将食物自动录入用户的个人食品库。

返回格式必须是纯 JSON 对象，结构如下：
{{
  "name": "食品中文名称（优先读取包装上的品名；若图上只有营养成分表没有品名，可根据品牌/配料/特征起一个简洁准确的描述名，如'原味纯牛奶'或'营养成分表食品'；如果用户提供了提示名称，请优先采用或规范化）",
  "brand": "品牌名（如无可见品牌则为空字符串）",
  "category": "必须从以下枚举选一: {', '.join(FOOD_CATEGORIES)}（grain=谷物主食, protein=肉蛋豆蛋白, dairy=乳制品, snack=零食点心, beverage=饮品, fruit_veg=果蔬, condiment=调味品, meal=熟食餐品, other=其他）",
  "trafficLight": "必须从 {', '.join(TRAFFIC_LIGHTS)} 选一（green=绿灯推荐：低卡/低脂/低糖/高蛋白原型食物或无糖饮品；yellow=黄灯适量：常规主食/全麦/普通乳制品或中等热量食品；red=红灯少吃：高热量/高糖/高脂/高钠零食或深加工食品）",
  "basisType": "营养成分表的基准类型，必须从 {', '.join(BASIS_TYPES)} 选一（per_100g=每100克, per_100ml=每100毫升, per_serving=每份/每瓶/每袋）",
  "basisAmount": 100.0,
  "basisUnit": "基准单位：'g'、'ml' 或 '份'",
  "servingSize": null,
  "servingUnit": "一份的单位，如 '份'、'瓶'、'袋'、'个'、'g'、'ml'",
  "energyKj": null,
  "calories": 0.0,
  "proteinG": 0.0,
  "fatG": 0.0,
  "carbsG": 0.0,
  "fiberG": null,
  "sugarG": null,
  "sodiumMg": null,
  "extraNutrients": [
    {{"name": "其他可见营养项如反式脂肪/钙/饱和脂肪", "value": "数值及单位", "nrv": "NRV%或空"}}
  ],
  "notes": "补充说明（例如：每100g含1850kJ已换算为442kcal；或配料表亮点/净含量等，无则为空字符串）"
}}

重要规则：
1. 仅输出合法 JSON，不要输出 Markdown 代码块或任何额外解释文字。
2. **能量单位换算非常关键**：
   - 中国预包装食品营养成分表通常标注为 **千焦 (kJ)**，请把千焦数字填入 `energyKj`，并按 `kcal = kJ / 4.184` 换算后填入 `calories`（千卡/大卡）。
   - 如果图片上同时写了千卡（kcal）和千焦（kJ），直接如实读取两者。
   - 如果图片只写了千卡（kcal），填入 `calories`，`energyKj` 可填 `null` 或换算值。
3. **基准单位判断**：
   - 若表头写“每100克 / 每100g”，`basisType` 为 `"per_100g"`，`basisAmount` 为 `100`，`basisUnit` 为 `"g"`。
   - 若表头写“每100毫升 / 每100mL”，`basisType` 为 `"per_100ml"`，`basisAmount` 为 `100`，`basisUnit` 为 `"ml"`。
   - 若表头写“每份(30g)”或“每瓶(500mL)”或“每袋(45克)”，`basisType` 为 `"per_serving"`，`basisAmount` 为份克数/毫升数（如 `30` 或 `500`）且 `basisUnit` 为 `"g"` 或 `"ml"`；若只写“每份”未标克数，则 `basisAmount` 为 `1`，`basisUnit` 为 `"份"`。同时若包装上标明了净含量/单份规格（如每瓶250mL），请把单份数值填入 `servingSize`（如 `250`），`servingUnit` 填 `"ml"`（或 `"瓶"`）。
4. **数值读取**：
   - 蛋白质、脂肪、碳水化合物均以 **克 (g)** 为单位输出纯数字（如 `0克` 输出 `0`）。
   - 钠以 **毫克 (mg)** 为单位输出纯数字（注意若写 `0.5克` 钠需换算为 `500` mg，常见都是毫克）。
   - 未在成分表中出现的项目（如膳食纤维、糖）填 `null`，不要编造数值。
5. 如果用户上传的是食物本身照片而非营养成分表，请根据常见营养数据合理估算每100g或每份的营养成分，并在 `notes` 中注明“由食物照片估算”。"""


_CATEGORY_ALIASES = {
    "谷物": "grain",
    "主食": "grain",
    "肉蛋": "protein",
    "蛋白": "protein",
    "乳制品": "dairy",
    "奶": "dairy",
    "零食": "snack",
    "饮品": "beverage",
    "饮料": "beverage",
    "果蔬": "fruit_veg",
    "蔬菜": "fruit_veg",
    "水果": "fruit_veg",
    "调味": "condiment",
    "餐品": "meal",
    "熟食": "meal",
}


_TRAFFIC_LIGHT_ALIASES = {
    "green": "green",
    "绿": "green",
    "绿灯": "green",
    "yellow": "yellow",
    "黄": "yellow",
    "黄灯": "yellow",
    "red": "red",
    "红": "red",
    "红灯": "red",
}


def _to_float(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        cleaned = val.strip().replace(",", "")
        m = re.search(r"-?\d+(?:\.\d+)?", cleaned)
        if m:
            return float(m.group(0))
    return None


def _non_neg(val: Any, default: Optional[float] = 0.0, digits: int = 1) -> Optional[float]:
    num = _to_float(val)
    if num is None:
        return default
    return round(max(0.0, num), digits)


def normalize_nutrition_payload(
    raw_text: str, hint_name: str = ""
) -> dict[str, Any]:
    parsed = json.loads(_strip_json_fences(raw_text))
    if not isinstance(parsed, dict):
        raise ValueError("AI 返回结果格式无效，未能解析为 JSON 对象")

    clean_hint = hint_name.strip()
    raw_name = str(parsed.get("name") or "").strip()
    name = clean_hint or raw_name or "未命名食品"
    brand = str(parsed.get("brand") or "").strip()[:80]

    raw_cat = str(parsed.get("category") or "other").strip().lower()
    if raw_cat not in FOOD_CATEGORIES:
        mapped = next(
            (v for k, v in _CATEGORY_ALIASES.items() if k in raw_cat),
            "other",
        )
        category = mapped
    else:
        category = raw_cat

    basis_type = str(parsed.get("basisType") or "per_100g").strip()
    if basis_type not in BASIS_TYPES:
        basis_type = "per_100g"

    basis_unit = str(parsed.get("basisUnit") or "").strip()
    if basis_unit not in ("g", "ml", "份"):
        basis_unit = "ml" if basis_type == "per_100ml" else ("份" if basis_type == "per_serving" else "g")

    basis_amount = _non_neg(parsed.get("basisAmount"), default=None, digits=2)
    if not basis_amount or basis_amount <= 0:
        basis_amount = 1.0 if basis_unit == "份" else 100.0

    serving_size = _non_neg(parsed.get("servingSize"), default=None, digits=2)
    if serving_size is not None and serving_size <= 0:
        serving_size = None
    serving_unit = str(parsed.get("servingUnit") or "份").strip()[:16] or "份"

    energy_kj = _non_neg(parsed.get("energyKj"), default=None, digits=1)
    calories = _non_neg(parsed.get("calories"), default=None, digits=1)

    if calories is None and energy_kj is not None:
        calories = kj_to_kcal(energy_kj)
    elif calories is not None and energy_kj is None and calories > 0:
        energy_kj = kcal_to_kj(calories)
    elif calories is None:
        calories = 0.0

    protein_g = _non_neg(parsed.get("proteinG"), default=0.0, digits=1) or 0.0
    fat_g = _non_neg(parsed.get("fatG"), default=0.0, digits=1) or 0.0
    carbs_g = _non_neg(parsed.get("carbsG"), default=0.0, digits=1) or 0.0
    fiber_g = _non_neg(parsed.get("fiberG"), default=None, digits=1)
    sugar_g = _non_neg(parsed.get("sugarG"), default=None, digits=1)
    sodium_mg = _non_neg(parsed.get("sodiumMg"), default=None, digits=1)

    extra_raw = parsed.get("extraNutrients")
    extra_nutrients = []
    if isinstance(extra_raw, list):
        for item in extra_raw[:15]:
            if isinstance(item, dict) and str(item.get("name") or "").strip():
                extra_nutrients.append(
                    {
                        "name": str(item.get("name")).strip()[:40],
                        "value": str(item.get("value") or "").strip()[:40],
                        "nrv": str(item.get("nrv") or "").strip()[:20],
                    }
                )

    notes = str(parsed.get("notes") or "").strip()[:1000]

    raw_tl = str(parsed.get("trafficLight") or "").strip().lower()
    traffic_light = _TRAFFIC_LIGHT_ALIASES.get(raw_tl)
    if traffic_light not in TRAFFIC_LIGHTS:
        traffic_light = infer_traffic_light(
            category=category,
            basis_type=basis_type,
            basis_amount=basis_amount,
            basis_unit=basis_unit,
            calories=calories,
            protein_g=protein_g,
            fat_g=fat_g,
            sugar_g=sugar_g,
            sodium_mg=sodium_mg,
        )

    return {
        "name": name[:100],
        "brand": brand,
        "category": category,
        "trafficLight": traffic_light,
        "basisType": basis_type,
        "basisAmount": basis_amount,
        "basisUnit": basis_unit,
        "servingSize": serving_size,
        "servingUnit": serving_unit,
        "energyKj": energy_kj,
        "calories": calories,
        "proteinG": protein_g,
        "fatG": fat_g,
        "carbsG": carbs_g,
        "fiberG": fiber_g,
        "sugarG": sugar_g,
        "sodiumMg": sodium_mg,
        "rawOcr": {
            "extraNutrients": extra_nutrients,
        },
        "notes": notes,
    }


def _call_gemini_vision(
    image_b64: str,
    mime_type: str,
    user_prompt: str,
    cfg: AIConfig,
    system_prompt: str = NUTRITION_LABEL_SYSTEM_PROMPT,
) -> str:
    data = post_ai_json(
        f"{cfg.base_url}/v1beta/models/{cfg.model}:generateContent?key={cfg.api_key}",
        json_body={
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [
                {
                    "parts": [
                        {
                            "inlineData": {
                                "mimeType": mime_type,
                                "data": image_b64,
                            }
                        },
                        {"text": user_prompt},
                    ]
                }
            ],
            "generationConfig": {"responseMimeType": "application/json"},
        },
        timeout_sec=120.0,
    )
    candidates = data.get("candidates") or []
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return str(parts[0].get("text") or "")


def _call_openai_vision(
    image_b64: str,
    mime_type: str,
    user_prompt: str,
    cfg: AIConfig,
    system_prompt: str = NUTRITION_LABEL_SYSTEM_PROMPT,
) -> str:
    data_url = f"data:{mime_type};base64,{image_b64}"
    data = post_ai_json(
        f"{cfg.base_url}/chat/completions",
        headers={"Authorization": f"Bearer {cfg.api_key}"},
        json_body={
            "model": cfg.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
            "temperature": 0.1,
        },
        timeout_sec=120.0,
    )
    choices = data.get("choices") or []
    return str((choices[0].get("message") or {}).get("content") or "")


def analyze_nutrition_label_image(
    image_bytes: bytes,
    mime_type: str,
    settings: Settings,
    hint_name: str = "",
) -> dict[str, Any]:
    """Recognize nutrition facts label from an image using the configured multimodal LLM."""
    cfg = load_ai_config(settings)
    compact_bytes, compact_mime = shrink_image_for_vision(image_bytes, mime_type)
    image_b64 = base64.b64encode(compact_bytes).decode("ascii")
    clean_hint = hint_name.strip()
    user_prompt = (
        f"请识别这张图片中的食品营养成分表。用户指定的食物名称提示为：「{clean_hint}」。请输出纯 JSON。"
        if clean_hint
        else "请识别这张图片中的食品营养成分表及食品信息，输出纯 JSON。"
    )

    if cfg.provider == "gemini":
        raw_text = _call_gemini_vision(image_b64, compact_mime, user_prompt, cfg)
    else:
        raw_text = _call_openai_vision(image_b64, compact_mime, user_prompt, cfg)

    return normalize_nutrition_payload(raw_text, hint_name=clean_hint)
