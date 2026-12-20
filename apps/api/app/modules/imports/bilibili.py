import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import parse_qs, urlencode, urlparse

BILIBILI_URL_RE = re.compile(
    r"https?://(?:(?:www\.|m\.)?bilibili\.com/video/(?:BV[0-9A-Za-z]+|av\d+)|b23\.tv/[0-9A-Za-z]+)[^\s\"'<>]*"
)
TRAILING_PUNCT = ".,。，！!？?）)】]；;：:'\"”’"

# Fixed 480p-720p H.264 (avc) + AAC -> MP4 for fast downloads & universal browser playback
BILIBILI_FORMAT_SELECTOR = (
    "bv*[height<=720][height>=480][vcodec^=avc]+ba[ext=m4a]/"
    "bv*[height<=720][vcodec^=avc]+ba/"
    "b[height<=720][ext=mp4]/b[ext=mp4]/b"
)

PROGRESS_TEMPLATE = (
    "download:PROG|%(progress._percent_str)s|%(progress._downloaded_bytes_str)s|"
    "%(progress._total_bytes_str)s|%(progress._speed_str)s|%(progress._eta_str)s"
)


class BilibiliDownloadError(RuntimeError):
    """Raised when downloading a Bilibili video fails in both proxy and direct modes."""


def extract_bilibili_url(raw_text: str) -> Optional[str]:
    """Extract and normalize a Bilibili video URL (BV/av/b23.tv, preserving ?p=)."""
    if not raw_text:
        return None
    match = BILIBILI_URL_RE.search(raw_text.strip())
    if not match:
        return None

    url = match.group(0).rstrip(TRAILING_PUNCT)
    if not url:
        return None

    parsed = urlparse(url)
    host = (parsed.netloc or "").lower()
    if "b23.tv" in host:
        return url

    qs = parse_qs(parsed.query)
    clean_query = ""
    if "p" in qs and qs["p"] and qs["p"][0].isdigit():
        clean_query = urlencode({"p": qs["p"][0]})

    clean_path = parsed.path.rstrip("/")
    base = f"https://www.bilibili.com{clean_path}"
    return f"{base}?{clean_query}" if clean_query else base


def format_yt_dlp_progress_line(line: str) -> Optional[str]:
    """Parse yt-dlp PROG|... line into a concise Chinese live progress string."""
    stripped = line.strip()
    if not stripped.startswith("PROG|"):
        if "[Merger]" in stripped or "Merging formats" in stripped:
            return "音视频流下载完成，正在封装为 MP4..."
        return None

    parts = [p.strip() for p in stripped.split("|")]
    if len(parts) < 6:
        return None

    pct, downloaded, total, speed, eta = parts[1:6]
    details = []
    if pct and pct != "N/A":
        details.append(pct)
    if downloaded and downloaded != "N/A":
        if total and total != "N/A":
            details.append(f"{downloaded} / {total}")
        else:
            details.append(downloaded)
    if speed and speed != "N/A":
        details.append(speed)

    msg = "正在拉取 B站视频：" + (" · ".join(details) if details else "下载中...")
    if eta and eta not in ("N/A", "Unknown"):
        msg += f"（预计剩余 {eta}）"
    return msg


def _clean_partial_files(imports_dir: Path, import_id: int) -> None:
    for p in imports_dir.glob(f"imp_{import_id}.*"):
        p.unlink(missing_ok=True)


def _run_yt_dlp(
    cmd: list[str],
    env: dict[str, str],
    on_live_progress: Optional[Callable[[str], None]] = None,
) -> subprocess.CompletedProcess[str]:
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
        bufsize=1,
    )
    tail_lines: list[str] = []
    last_emit = 0.0
    deadline = time.monotonic() + 240.0

    try:
        assert proc.stdout is not None
        for raw_line in proc.stdout:
            if time.monotonic() > deadline:
                proc.kill()
                proc.wait()
                raise subprocess.TimeoutExpired(cmd=cmd, timeout=240)

            formatted = format_yt_dlp_progress_line(raw_line)
            if formatted:
                now = time.monotonic()
                if on_live_progress and (
                    formatted.startswith("音视频流") or now - last_emit >= 0.8
                ):
                    last_emit = now
                    on_live_progress(formatted)
            else:
                clean = raw_line.strip()
                if clean:
                    tail_lines.append(clean)
                    if len(tail_lines) > 30:
                        tail_lines.pop(0)

        returncode = proc.wait(timeout=30)
    except Exception:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        raise

    return subprocess.CompletedProcess(
        args=cmd,
        returncode=returncode,
        stdout="",
        stderr="\n".join(tail_lines),
    )


def download_bilibili_video(
    url: str,
    imports_dir: Path,
    import_id: int,
    on_progress: Optional[Callable[[str], None]] = None,
    on_live_progress: Optional[Callable[[str], None]] = None,
) -> dict[str, Any]:
    """Download Bilibili video (480p-720p H.264 MP4), trying env proxy first then direct."""
    imports_dir.mkdir(parents=True, exist_ok=True)
    output_tpl = str(imports_dir / f"imp_{import_id}.%(ext)s")

    base_cmd = [
        "yt-dlp",
        "--newline",
        "--progress",
        "--progress-template",
        PROGRESS_TEMPLATE,
        "--no-playlist",
        "--write-info-json",
        "--merge-output-format",
        "mp4",
        "-f",
        BILIBILI_FORMAT_SELECTOR,
        "-o",
        output_tpl,
    ]

    # Attempt 1: default environment (with configured proxy if present)
    env_with_proxy = os.environ.copy()
    has_proxy_env = any(
        env_with_proxy.get(k)
        for k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy")
    )
    if on_progress:
        mode_label = "当前代理环境" if has_proxy_env else "默认网络"
        on_progress(f"正在通过{mode_label}拉取 B站视频（固定 480p-720p H.264 MP4）...")

    try:
        proc = _run_yt_dlp([*base_cmd, url], env_with_proxy, on_live_progress=on_live_progress)
    except subprocess.TimeoutExpired:
        proc = None

    # Attempt 2: explicit direct connection without proxy if Attempt 1 failed or timed out
    if proc is None or proc.returncode != 0:
        first_err = (
            "下载超时"
            if proc is None
            else ((proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or ["未知错误"])[0]
        )
        _clean_partial_files(imports_dir, import_id)
        if on_progress:
            on_progress(f"首次拉取未成功（{first_err[:80]}），正在切换无代理直连模式重试...")

        if has_proxy_env or proc is None or proc.returncode != 0:
            direct_env = {
                k: v
                for k, v in os.environ.items()
                if k.lower() not in {"http_proxy", "https_proxy", "all_proxy"}
            }
            try:
                proc = _run_yt_dlp(
                    [*base_cmd, "--proxy", "", url],
                    direct_env,
                    on_live_progress=on_live_progress,
                )
            except subprocess.TimeoutExpired as exc:
                _clean_partial_files(imports_dir, import_id)
                raise BilibiliDownloadError(
                    f"B站视频拉取超时（带代理与直连模式均超时，前次错误：{first_err[:120]}）"
                ) from exc

            if proc.returncode != 0:
                second_err_lines = [
                    ln.strip() for ln in (proc.stderr or proc.stdout or "").splitlines() if ln.strip()
                ]
                second_err = second_err_lines[-1] if second_err_lines else "未知错误"
                _clean_partial_files(imports_dir, import_id)
                raise BilibiliDownloadError(
                    f"B站视频拉取失败（已尝试代理与直连）：{second_err[:200]}"
                )

    info_json_path = imports_dir / f"imp_{import_id}.info.json"
    title = ""
    author = ""
    description = ""
    resolved_url = url
    chapters: list[dict[str, Any]] = []

    if info_json_path.is_file():
        try:
            info = json.loads(info_json_path.read_text(encoding="utf-8"))
            title = str(info.get("title") or "").strip()
            author = str(info.get("uploader") or info.get("channel") or "").strip()
            description = str(info.get("description") or "").strip()
            resolved_url = str(info.get("webpage_url") or url)
            raw_chapters = info.get("chapters") or []
            if isinstance(raw_chapters, list):
                for ch in raw_chapters:
                    if isinstance(ch, dict) and ch.get("title"):
                        chapters.append(
                            {
                                "start": round(float(ch.get("start_time") or 0.0), 2),
                                "end": round(float(ch.get("end_time") or 0.0), 2),
                                "title": str(ch["title"]).strip(),
                            }
                        )
        except (OSError, json.JSONDecodeError, ValueError):
            pass
        finally:
            info_json_path.unlink(missing_ok=True)

    downloaded_video: Optional[Path] = None
    for candidate in sorted(imports_dir.glob(f"imp_{import_id}.*")):
        if candidate.suffix.lower() in {".mp4", ".mov", ".webm", ".mkv", ".m4v"}:
            downloaded_video = candidate
            break

    if not downloaded_video or not downloaded_video.is_file():
        raise BilibiliDownloadError("yt-dlp 执行完成但未生成本地视频文件")

    return {
        "videoPath": downloaded_video,
        "title": title[:200],
        "author": author[:100],
        "description": description[:1500],
        "chapters": chapters,
        "resolvedUrl": resolved_url,
    }
