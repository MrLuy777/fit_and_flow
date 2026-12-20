import json
import mimetypes
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, Request, status
from fastapi.responses import FileResponse, StreamingResponse


def safe_remove_file(directory: Path, filename: str | None) -> None:
    """Safely remove a file inside a controlled directory without path traversal."""
    if not filename:
        return
    clean_name = Path(filename).name
    target = (directory / clean_name).resolve()
    if target.parent == directory.resolve() and target.is_file():
        target.unlink(missing_ok=True)


def probe_video(video_path: Path) -> dict[str, Any]:
    """Inspect video duration, resolution, and byte size using ffprobe."""
    size_bytes = video_path.stat().st_size if video_path.is_file() else 0
    result: dict[str, Any] = {
        "duration_sec": None,
        "width": None,
        "height": None,
        "file_size_bytes": size_bytes,
    }
    if not video_path.is_file():
        return result

    try:
        proc = subprocess.run(
            [
                "ffprobe",
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(video_path),
            ],
            capture_output=True,
            text=True,
            timeout=20,
        )
        if proc.returncode != 0 or not proc.stdout:
            return result

        data = json.loads(proc.stdout)
        fmt = data.get("format") or {}
        if fmt.get("duration") is not None:
            result["duration_sec"] = round(float(fmt["duration"]), 2)

        for stream in data.get("streams") or []:
            if stream.get("codec_type") == "video":
                if stream.get("width"):
                    result["width"] = int(stream["width"])
                if stream.get("height"):
                    result["height"] = int(stream["height"])
                if result["duration_sec"] is None and stream.get("duration") is not None:
                    result["duration_sec"] = round(float(stream["duration"]), 2)
                break
    except (subprocess.SubprocessError, ValueError, json.JSONDecodeError):
        pass

    return result


def generate_thumbnail(video_path: Path, thumb_path: Path) -> bool:
    """Extract a single JPEG preview frame from the video via ffmpeg."""
    for seek in ("0.5", "0"):
        try:
            proc = subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    seek,
                    "-i",
                    str(video_path),
                    "-vframes",
                    "1",
                    "-q:v",
                    "3",
                    str(thumb_path),
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if proc.returncode == 0 and thumb_path.is_file() and thumb_path.stat().st_size > 0:
                return True
        except subprocess.SubprocessError:
            continue
    thumb_path.unlink(missing_ok=True)
    return False


def trim_or_copy_video(
    source_video: Path,
    dest_video: Path,
    start_sec: Optional[float] = None,
    end_sec: Optional[float] = None,
) -> None:
    """Copy full video or trim [start_sec, end_sec] into dest_video via ffmpeg."""
    if start_sec is None and end_sec is None:
        shutil.copy2(source_video, dest_video)
        return

    cmd = ["ffmpeg", "-y"]
    if start_sec is not None and start_sec > 0:
        cmd.extend(["-ss", f"{start_sec:.2f}"])
    cmd.extend(["-i", str(source_video)])
    if end_sec is not None:
        duration = end_sec - (start_sec or 0.0)
        if duration <= 0:
            raise ValueError("结束时间必须大于开始时间")
        cmd.extend(["-t", f"{duration:.2f}"])
    cmd.extend(
        [
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(dest_video),
        ]
    )

    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0 or not dest_video.is_file() or dest_video.stat().st_size == 0:
        dest_video.unlink(missing_ok=True)
        err_tail = (proc.stderr or "").strip().splitlines()[-1:] or ["ffmpeg 裁切失败"]
        raise RuntimeError(f"视频裁切失败: {err_tail[0]}")


CROP_LINE_RE = re.compile(r"crop=(\d+):(\d+):(\d+):(\d+)")


def detect_black_borders(video_path: Path) -> Optional[tuple[int, int, int, int]]:
    """Detect encoded black pillarbox/letterbox borders via ffmpeg cropdetect."""
    meta = probe_video(video_path)
    orig_w = meta.get("width")
    orig_h = meta.get("height")
    if not orig_w or not orig_h:
        return None

    dur = float(meta.get("duration_sec") or 2.0)
    seek_points = [round(dur * r, 2) for r in (0.15, 0.5, 0.8)] if dur > 3.0 else [0.0]
    crops: list[tuple[int, int, int, int]] = []

    for seek in seek_points:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-ss",
                f"{seek:.2f}",
                "-i",
                str(video_path),
                "-vframes",
                "8",
                "-vf",
                "cropdetect=limit=24:round=2:reset=0",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            timeout=25,
        )
        for m in CROP_LINE_RE.finditer(proc.stderr or ""):
            w, h, x, y = (int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)))
            if w >= 120 and h >= 120:
                crops.append((w, h, x, y))

    if not crops:
        return None

    best_w, best_h, best_x, best_y = Counter(crops).most_common(1)[0][0]
    # Only report black borders if at least 6% width or height is trimmed
    if best_w >= orig_w * 0.94 and best_h >= orig_h * 0.94:
        return None
    if best_w >= orig_w and best_h >= orig_h:
        return None

    return (best_w, best_h, best_x, best_y)


def crop_video_black_bars(source_video: Path, dest_video: Path) -> tuple[bool, Optional[tuple[int, int, int, int]]]:
    """Detect and crop black borders into dest_video. Returns (cropped, crop_rect)."""
    rect = detect_black_borders(source_video)
    if not rect:
        return False, None

    w, h, x, y = rect
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(source_video),
            "-vf",
            f"crop={w}:{h}:{x}:{y}",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "22",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(dest_video),
        ],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if proc.returncode != 0 or not dest_video.is_file() or dest_video.stat().st_size == 0:
        dest_video.unlink(missing_ok=True)
        err_tail = (proc.stderr or "").strip().splitlines()[-1:] or ["ffmpeg 去黑边失败"]
        raise RuntimeError(f"去黑边失败: {err_tail[0]}")

    return True, rect


def stream_media_file(
    directory: Path,
    filename: str,
    request: Request,
    default_mime: str = "video/mp4",
):
    """Serve a local media file with HTTP Range (206 Partial Content) support."""
    if Path(filename).name != filename:
        raise HTTPException(status_code=400, detail="非法文件名")

    resolved_dir = directory.resolve()
    file_path = (resolved_dir / filename).resolve()
    if file_path.parent != resolved_dir or not file_path.is_file():
        raise HTTPException(status_code=404, detail="媒体文件不存在")

    file_size = file_path.stat().st_size
    media_type, _ = mimetypes.guess_type(str(file_path))
    content_type = media_type or default_mime

    range_header = request.headers.get("range")
    if not range_header:
        return FileResponse(
            path=file_path,
            media_type=content_type,
            headers={"Accept-Ranges": "bytes"},
        )

    match = re.match(r"^bytes=(\d*)-(\d*)$", range_header.strip())
    if not match:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="无效的 Range 请求头",
        )

    start_str, end_str = match.groups()
    if not start_str and not end_str:
        raise HTTPException(
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            detail="无效的 Range 范围",
        )

    if start_str:
        start = int(start_str)
        end = int(end_str) if end_str else file_size - 1
    else:
        suffix_len = int(end_str)
        start = max(file_size - suffix_len, 0)
        end = file_size - 1

    if start >= file_size or end < start:
        return StreamingResponse(
            iter(()),
            status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE,
            headers={"Content-Range": f"bytes */{file_size}"},
        )

    end = min(end, file_size - 1)
    content_length = end - start + 1

    def file_iterator(chunk_size: int = 256 * 1024):
        with open(file_path, "rb") as f:
            f.seek(start)
            remaining = content_length
            while remaining > 0:
                chunk = f.read(min(chunk_size, remaining))
                if not chunk:
                    break
                remaining -= len(chunk)
                yield chunk

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(content_length),
    }
    return StreamingResponse(
        file_iterator(),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type=content_type,
        headers=headers,
    )
