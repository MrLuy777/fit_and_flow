import logging
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}


class AIConnectionError(RuntimeError):
    """Raised when an AI HTTP call fails after automatic retries."""


def _parse_retry_after(res: httpx.Response, default_delay: float) -> float:
    raw = res.headers.get("retry-after")
    if not raw:
        return default_delay
    try:
        return min(10.0, max(0.5, float(raw)))
    except ValueError:
        return default_delay


def post_ai_json(
    url: str,
    *,
    json_body: dict[str, Any],
    headers: Optional[dict[str, str]] = None,
    max_attempts: int = 3,
    timeout_sec: float = 120.0,
    client_factory: Optional[Any] = None,
) -> dict[str, Any]:
    """POST JSON to an LLM endpoint with proxy-safe HTTP/1.1, Connection: close, and backoff retries."""
    req_headers = {
        "Connection": "close",
        **(headers or {}),
    }
    last_exc: Optional[Exception] = None
    timeout = httpx.Timeout(timeout_sec, connect=20.0)
    make_client = client_factory or httpx.Client

    for attempt in range(1, max_attempts + 1):
        try:
            # Fresh HTTP/1.1 client per attempt prevents stale proxy keep-alive disconnects
            with make_client(
                timeout=timeout,
                http2=False,
                follow_redirects=True,
            ) as client:
                res = client.post(url, headers=req_headers, json=json_body)

            status_code = getattr(res, "status_code", 200)
            if status_code in RETRYABLE_STATUS_CODES and attempt < max_attempts:
                delay = _parse_retry_after(res, 1.0 * (2 ** (attempt - 1)))
                logger.warning(
                    "AI HTTP %s on attempt %d/%d (%s), retrying in %.1fs",
                    status_code,
                    attempt,
                    max_attempts,
                    url.split("?")[0],
                    delay,
                )
                time.sleep(delay)
                continue

            res.raise_for_status()
            return res.json()

        except (
            httpx.RemoteProtocolError,
            httpx.ConnectError,
            httpx.ConnectTimeout,
            httpx.ReadTimeout,
            httpx.WriteTimeout,
            httpx.PoolTimeout,
            httpx.ProxyError,
        ) as exc:
            last_exc = exc
            if attempt < max_attempts:
                delay = 1.0 * (2 ** (attempt - 1))
                logger.warning(
                    "AI network error on attempt %d/%d (%s): %s; retrying in %.1fs",
                    attempt,
                    max_attempts,
                    url.split("?")[0],
                    exc,
                    delay,
                )
                time.sleep(delay)
                continue
            raise AIConnectionError(
                f"连接 AI 服务中断或超时（已自动重试 {max_attempts} 次）：{exc}。"
                "请检查「AI 模型设置」中的代理 / Base URL / API Key 后点击重试。"
            ) from exc

    if last_exc is not None:
        raise AIConnectionError(str(last_exc)) from last_exc
    raise AIConnectionError("AI 请求失败")


def shrink_image_for_vision(
    image_bytes: bytes,
    mime_type: str,
    *,
    max_bytes: int = 1_200_000,
) -> tuple[bytes, str]:
    """Downscale/re-encode oversized images to JPEG via ffmpeg to prevent proxy/gateway drops."""
    supported_direct = {"image/jpeg", "image/png", "image/webp"}
    if len(image_bytes) <= max_bytes and mime_type in supported_direct:
        return image_bytes, mime_type

    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            src_path = Path(tmpdir) / "input.img"
            dst_path = Path(tmpdir) / "output.jpg"
            src_path.write_bytes(image_bytes)
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-i",
                    str(src_path),
                    "-vf",
                    "scale='if(gt(iw,ih),min(1600,iw),-2)':'if(gt(iw,ih),-2,min(1600,ih))'",
                    "-q:v",
                    "4",
                    str(dst_path),
                ],
                capture_output=True,
                timeout=20,
            )
            if proc.returncode == 0 and dst_path.is_file() and dst_path.stat().st_size > 0:
                compressed = dst_path.read_bytes()
                if len(compressed) < len(image_bytes) or mime_type not in supported_direct:
                    return compressed, "image/jpeg"
    except (OSError, subprocess.SubprocessError):
        pass

    return image_bytes, mime_type
