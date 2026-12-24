import json
import os
import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx

from app.config import Settings
from app.modules.exercises.service import (
    EQUIPMENT_TYPES,
    EXERCISE_CATEGORIES,
    METRIC_TYPES,
    MUSCLE_GROUPS,
)
from app.modules.imports.asr import format_transcript_timeline
from app.utils.ai_http import post_ai_json

CATEGORY_ALIASES: dict[str, str] = {
    "warmup": "warmup",
    "热身": "warmup",
    "activation": "activation",
    "激活": "activation",
    "strength": "strength",
    "力量": "strength",
    "stretch": "stretch",
    "拉伸": "stretch",
}

SYSTEM_PROMPT = f"""你是一个专业的健身动作整理助手。
下面会给你一段从健身教学视频中提取的「中文语音讲解时间轴（纯文本）」，格式为 `[开始秒 - 结束秒] 讲解内容`。
请根据讲解内容与时间轴，识别出视频里讲解的所有独立健身动作，并按时间顺序输出结构化 JSON。

返回格式必须是纯 JSON 对象，结构如下：
{{
  "exercises": [
    {{
      "name": "动作中文名称（简洁标准，如：高位下拉）",
      "category": "必须从以下枚举选一（warmup=热身, activation=激活, strength=力量, stretch=拉伸）: {', '.join(EXERCISE_CATEGORIES)}",
      "muscleGroup": "必须从以下枚举选一: {', '.join(MUSCLE_GROUPS)}",
      "equipment": "必须从以下枚举选一: {', '.join(EQUIPMENT_TYPES)}",
      "metricType": "必须从以下枚举选一: {', '.join(METRIC_TYPES)}",
      "cues": ["动作要点1", "动作要点2"],
      "commonMistakes": ["常见错误1"],
      "notes": "补充说明或组数建议（可为空字符串）",
      "startSec": 0.0,
      "endSec": 12.5
    }}
  ]
}}

要求：
1. 仅输出合法 JSON，不要输出 Markdown 代码块或任何额外解释文字。
2. **只保留“动作演示与动作技术讲解”的有效片段，坚决剔除一切废话！**
   - 必须排除的内容：片头开场白（如“哈喽大家好”“今天讲第几期”）、模特/嘉宾介绍、求点赞/关注/投币/三连、赞助广告、插科打诨的玩笑闲聊、换器械时的走动过渡、以及片尾总结/告别废话。
   - **不要把上一个动作的结束时间直接连到下一个动作的开始时间**；动作与动作之间的闲聊和转场应当跳过留白。
   - 每个动作的 `startSec` 必须卡在**真正开始演示或切入该动作要点讲解**的那一刻，`endSec` 必须卡在**该动作讲解/演示结束**的那一刻（例如片头前 25 秒都在寒暄，第 25 秒才开始讲泡沫轴怎么滚，那 `startSec` 就应该从 `25.0` 左右开始，而不是 `0.0`）。
3. **完整覆盖从头到尾的所有训练动作**，并准确标注 `category`：
   - `warmup`（热身）：开场热身、泡沫轴滚动、筋膜松解、动态预热；
   - `activation`（激活）：肌肉激活、弹力带激活、稳定唤醒练习；
   - `strength`（力量）：正式负重或自重力量训练动作；
   - `stretch`（拉伸）：练后静态拉伸、放松伸展。
4. 如果语音中有口误或同音错别字（如把“肱三头肌”识别成同音词），请按健身专业术语自动纠偏。"""


RANGE_SYSTEM_PROMPT = f"""你是一个专业的健身动作整理助手。
用户正在视频的某个特定时间段内手动补录或微调「单个健身动作」。
请结合提供的「时间段语音字幕」和「用户提示的动作名称（若有）」，整理出这一个动作的标准结构化信息。

返回格式必须是纯 JSON 对象，结构如下：
{{
  "exercises": [
    {{
      "name": "动作中文名称（简洁标准，若用户已提供提示名称则优先参考并规范化）",
      "category": "必须从以下枚举选一（warmup=热身, activation=激活, strength=力量, stretch=拉伸）: {', '.join(EXERCISE_CATEGORIES)}",
      "muscleGroup": "必须从以下枚举选一: {', '.join(MUSCLE_GROUPS)}",
      "equipment": "必须从以下枚举选一: {', '.join(EQUIPMENT_TYPES)}",
      "metricType": "必须从以下枚举选一: {', '.join(METRIC_TYPES)}",
      "cues": ["动作要点1", "动作要点2", "动作要点3"],
      "commonMistakes": ["常见错误1", "常见错误2"],
      "notes": "补充说明或组数建议（可为空字符串）"
    }}
  ]
}}

要求：
1. 仅输出合法 JSON，不要输出 Markdown 代码块或任何额外解释文字。
2. 只输出这 1 个最核心的动作。
3. 如果语音中有口误或同音错别字，请按健身专业术语纠偏；若语音信息较少但用户提供了动作名称，请结合标准健身知识补全动作要点与常见错误。"""


class AIConfigMissingError(RuntimeError):
    """Raised when no LLM provider key is configured."""


@dataclass(frozen=True)
class AIConfig:
    provider: str  # "openai" | "gemini"
    api_key: str
    model: str
    base_url: str


def _is_local_base_url(base_url: str) -> bool:
    lower = base_url.lower()
    return (
        lower.startswith("http://localhost")
        or lower.startswith("http://127.0.0.1")
        or lower.startswith("http://0.0.0.0")
    )


def load_ai_config(settings: Settings) -> AIConfig:
    file_cfg: dict[str, Any] = {}
    if settings.ai_config_path.is_file():
        try:
            file_cfg = json.loads(settings.ai_config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            file_cfg = {}

    provider = str(file_cfg.get("provider") or os.getenv("AI_PROVIDER") or "").strip().lower()
    api_key = str(file_cfg.get("apiKey") or "").strip()
    model = str(file_cfg.get("model") or os.getenv("AI_MODEL") or "").strip()
    base_url = str(file_cfg.get("baseUrl") or os.getenv("OPENAI_BASE_URL") or "").strip()

    if not api_key:
        if provider == "gemini":
            api_key = os.getenv("GEMINI_API_KEY", "").strip()
        elif provider == "openai":
            api_key = os.getenv("OPENAI_API_KEY", "").strip()
        else:
            openai_env = os.getenv("OPENAI_API_KEY", "").strip()
            gemini_env = os.getenv("GEMINI_API_KEY", "").strip()
            if openai_env:
                provider = "openai"
                api_key = openai_env
            elif gemini_env:
                provider = "gemini"
                api_key = gemini_env

    if not provider:
        provider = "openai"

    if provider == "openai" and not api_key and base_url and _is_local_base_url(base_url):
        api_key = "local-llm"

    if not api_key:
        raise AIConfigMissingError(
            "本地语音时间轴已提取完成，但尚未配置纯文本 LLM 的 API Key（支持 DeepSeek / 通义千问 / Gemini / 本地 Ollama）。请在右上角「AI 模型设置」中配置后点击「AI 重新拆解」。"
        )

    if provider == "gemini":
        model = model or "gemini-2.5-flash"
        base_url = (base_url or "https://generativelanguage.googleapis.com").rstrip("/")
    else:
        provider = "openai"
        model = model or "gpt-4o-mini"
        base_url = (base_url or "https://api.openai.com/v1").rstrip("/")

    return AIConfig(provider=provider, api_key=api_key, model=model, base_url=base_url)


def save_ai_config(
    settings: Settings,
    *,
    provider: str,
    api_key: Optional[str],
    model: str,
    base_url: str,
) -> dict[str, Any]:
    existing: dict[str, Any] = {}
    if settings.ai_config_path.is_file():
        try:
            existing = json.loads(settings.ai_config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            existing = {}

    next_key = existing.get("apiKey", "") if api_key is None else api_key.strip()
    data = {
        "provider": provider if provider in ("gemini", "openai") else "openai",
        "apiKey": next_key,
        "model": model.strip(),
        "baseUrl": base_url.strip(),
    }
    settings.ai_config_path.parent.mkdir(parents=True, exist_ok=True)
    settings.ai_config_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return get_public_ai_config(settings)


def get_public_ai_config(settings: Settings) -> dict[str, Any]:
    file_cfg: dict[str, Any] = {}
    if settings.ai_config_path.is_file():
        try:
            file_cfg = json.loads(settings.ai_config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            file_cfg = {}

    provider = str(file_cfg.get("provider") or os.getenv("AI_PROVIDER") or "openai").lower()
    if provider not in ("gemini", "openai"):
        provider = "openai"

    base_url = str(file_cfg.get("baseUrl") or os.getenv("OPENAI_BASE_URL") or "").strip()
    file_key = str(file_cfg.get("apiKey") or "").strip()
    env_key = os.getenv("GEMINI_API_KEY" if provider == "gemini" else "OPENAI_API_KEY", "").strip()
    has_key = bool(file_key or env_key or (provider == "openai" and base_url and _is_local_base_url(base_url)))

    return {
        "hasAiKey": has_key,
        "provider": provider,
        "model": str(file_cfg.get("model") or os.getenv("AI_MODEL") or ""),
        "baseUrl": base_url,
    }


def _strip_json_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


def normalize_analyzed_exercises(
    raw_text: str, duration_sec: Optional[float]
) -> list[dict[str, Any]]:
    parsed = json.loads(_strip_json_fences(raw_text))
    items = parsed.get("exercises") if isinstance(parsed, dict) else parsed
    if not isinstance(items, list) or len(items) == 0:
        raise ValueError("LLM 未能从时间轴中识别出有效的健身动作")

    normalized: list[dict[str, Any]] = []
    for idx, item in enumerate(items, start=1):
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            continue

        raw_cat = str(item.get("category") or "strength").strip().lower()
        cat = CATEGORY_ALIASES.get(raw_cat, "strength")
        if cat not in EXERCISE_CATEGORIES:
            cat = "strength"

        mg = str(item.get("muscleGroup") or "full_body").strip()
        if mg not in MUSCLE_GROUPS:
            mg = "full_body"

        eq = str(item.get("equipment") or "其他").strip()
        if eq not in EQUIPMENT_TYPES:
            eq = "其他"

        mt = str(item.get("metricType") or "weighted_reps").strip()
        if mt not in METRIC_TYPES:
            mt = "weighted_reps"

        cues = [str(c).strip() for c in (item.get("cues") or []) if str(c).strip()]
        mistakes = [
            str(m).strip() for m in (item.get("commonMistakes") or []) if str(m).strip()
        ]
        notes = str(item.get("notes") or "").strip()

        start_val = item.get("startSec")
        end_val = item.get("endSec")
        start_sec = float(start_val) if isinstance(start_val, (int, float)) else None
        end_sec = float(end_val) if isinstance(end_val, (int, float)) else None

        if start_sec is not None:
            start_sec = max(0.0, round(start_sec, 2))
        if end_sec is not None:
            if duration_sec is not None:
                end_sec = min(float(duration_sec), round(end_sec, 2))
            else:
                end_sec = round(end_sec, 2)
        if start_sec is not None and end_sec is not None and end_sec <= start_sec:
            start_sec = None
            end_sec = None

        normalized.append(
            {
                "sortOrder": idx,
                "name": name[:100],
                "category": cat,
                "muscleGroup": mg,
                "equipment": eq,
                "metricType": mt,
                "cues": cues,
                "commonMistakes": mistakes,
                "notes": notes[:2000],
                "startSec": start_sec,
                "endSec": end_sec,
            }
        )

    if not normalized:
        raise ValueError("LLM 返回结果中不包含有效动作")
    return normalized


def _build_user_prompt(
    transcript_segments: list[dict[str, Any]],
    title: str,
    duration_sec: Optional[float],
    metadata: Optional[dict[str, Any]] = None,
) -> str:
    timeline_text = format_transcript_timeline(transcript_segments)
    parts = [
        f"视频标题/文案：{title or '无'}",
        f"视频总时长：{duration_sec or '未知'} 秒",
    ]
    if metadata:
        chapters = metadata.get("chapters") or []
        if chapters:
            ch_lines = [
                f"- [{float(c.get('start', 0)):.1f}s - {float(c.get('end', 0)):.1f}s] {c.get('title', '')}"
                for c in chapters
            ]
            parts.append("视频章节标记：\n" + "\n".join(ch_lines))
        desc = str(metadata.get("description") or "").strip()
        if desc:
            parts.append(f"视频简介：\n{desc[:800]}")

    parts.append(f"本地语音识别时间轴：\n{timeline_text}")
    return "\n\n".join(parts)


def _call_openai_text(
    user_prompt: str, cfg: AIConfig, system_prompt: str = SYSTEM_PROMPT
) -> str:
    data = post_ai_json(
        f"{cfg.base_url}/chat/completions",
        headers={"Authorization": f"Bearer {cfg.api_key}"},
        json_body={
            "model": cfg.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
        },
        timeout_sec=180.0,
        client_factory=httpx.Client,
    )
    choices = data.get("choices") or []
    return str((choices[0].get("message") or {}).get("content") or "")


def _call_gemini_text(
    user_prompt: str, cfg: AIConfig, system_prompt: str = SYSTEM_PROMPT
) -> str:
    data = post_ai_json(
        f"{cfg.base_url}/v1beta/models/{cfg.model}:generateContent?key={cfg.api_key}",
        json_body={
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"parts": [{"text": user_prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        },
        timeout_sec=180.0,
        client_factory=httpx.Client,
    )
    candidates = data.get("candidates") or []
    parts = (candidates[0].get("content") or {}).get("parts") or []
    return str(parts[0].get("text") or "")


def test_ai_connection(
    settings: Settings,
    *,
    provider: Optional[str] = None,
    api_key: Optional[str] = None,
    model: Optional[str] = None,
    base_url: Optional[str] = None,
) -> dict[str, Any]:
    """Run a tiny connectivity check against the configured or overridden AI provider."""
    base_cfg = None
    try:
        base_cfg = load_ai_config(settings)
    except AIConfigMissingError:
        if not api_key and not (provider == "openai" and base_url and _is_local_base_url(base_url)):
            raise

    eff_provider = (provider or (base_cfg.provider if base_cfg else "openai")).strip().lower()
    if eff_provider not in ("gemini", "openai"):
        eff_provider = "openai"

    eff_key = (api_key.strip() if api_key else "") or (base_cfg.api_key if base_cfg else "")
    eff_base_url = (base_url.strip() if base_url is not None else (base_cfg.base_url if base_cfg else ""))
    eff_model = (model.strip() if model is not None else (base_cfg.model if base_cfg else ""))

    if eff_provider == "openai" and not eff_key and eff_base_url and _is_local_base_url(eff_base_url):
        eff_key = "local-llm"
    if not eff_key:
        raise AIConfigMissingError("请先填写 API Key 再测试连接")

    if eff_provider == "gemini":
        eff_model = eff_model or "gemini-2.5-flash"
        eff_base_url = (eff_base_url or "https://generativelanguage.googleapis.com").rstrip("/")
    else:
        eff_model = eff_model or "gpt-4o-mini"
        eff_base_url = (eff_base_url or "https://api.openai.com/v1").rstrip("/")

    cfg = AIConfig(
        provider=eff_provider,
        api_key=eff_key,
        model=eff_model,
        base_url=eff_base_url,
    )
    t0 = time.monotonic()
    reply = _call_llm_text(
        "请返回JSON：{\"status\":\"ok\"}",
        cfg,
        system_prompt="你是一个连通性测试接口，仅输出 JSON：{\"status\":\"ok\"}",
    )
    latency_ms = int((time.monotonic() - t0) * 1000)
    return {
        "provider": cfg.provider,
        "model": cfg.model,
        "baseUrl": cfg.base_url,
        "latencyMs": latency_ms,
        "reply": reply.strip()[:120],
    }


def _call_llm_text(
    user_prompt: str, cfg: AIConfig, system_prompt: str = SYSTEM_PROMPT
) -> str:
    if cfg.provider == "gemini":
        return _call_gemini_text(user_prompt, cfg, system_prompt=system_prompt)
    return _call_openai_text(user_prompt, cfg, system_prompt=system_prompt)


def analyze_transcript_to_drafts(
    transcript_segments: list[dict[str, Any]],
    title: str,
    duration_sec: Optional[float],
    settings: Settings,
    metadata: Optional[dict[str, Any]] = None,
) -> list[dict[str, Any]]:
    """Send pure-text prompt + ASR timeline to LLM (no video bytes sent) and normalize drafts."""
    if not transcript_segments:
        raise ValueError("语音时间轴为空，无法进行纯文本动作拆解")

    cfg = load_ai_config(settings)
    user_prompt = _build_user_prompt(transcript_segments, title, duration_sec, metadata)
    raw_text = _call_llm_text(user_prompt, cfg, system_prompt=SYSTEM_PROMPT)
    return normalize_analyzed_exercises(raw_text, duration_sec)


def analyze_range_to_single_exercise(
    transcript_segments: list[dict[str, Any]],
    *,
    title: str,
    duration_sec: Optional[float],
    start_sec: Optional[float],
    end_sec: Optional[float],
    hint_name: str,
    settings: Settings,
) -> dict[str, Any]:
    """Use configured pure-text LLM to populate one exercise from a time-range transcript slice."""
    lo = start_sec if start_sec is not None else 0.0
    hi = end_sec if end_sec is not None else (duration_sec if duration_sec is not None else float("inf"))
    sliced = [
        seg
        for seg in transcript_segments
        if float(seg.get("end", 0.0)) >= lo and float(seg.get("start", 0.0)) <= hi
    ]
    clean_hint = hint_name.strip()

    if not sliced and not clean_hint:
        raise ValueError("当前时间段内没有匹配到语音字幕，请先扩大时间范围或填写动作名称")

    cfg = load_ai_config(settings)
    timeline_text = format_transcript_timeline(sliced) if sliced else "（该时间段无语音讲解）"
    prompt_parts = [
        f"来源视频标题：{title or '无'}",
        f"选定片段时间：{lo:.1f}s - {('末' if hi == float('inf') else f'{hi:.1f}s')}",
        f"用户提示的动作名称：{clean_hint or '未填写，请从字幕中识别'}",
        f"该时段语音字幕：\n{timeline_text}",
    ]
    raw_text = _call_llm_text(
        "\n\n".join(prompt_parts), cfg, system_prompt=RANGE_SYSTEM_PROMPT
    )
    items = normalize_analyzed_exercises(raw_text, duration_sec)
    item = items[0]
    return {
        "name": item["name"],
        "category": item["category"],
        "muscleGroup": item["muscleGroup"],
        "equipment": item["equipment"],
        "metricType": item["metricType"],
        "cues": item["cues"],
        "commonMistakes": item["commonMistakes"],
        "notes": item["notes"],
    }
