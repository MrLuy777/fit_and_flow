import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from app.config import Settings

WORKER_PATH = Path(__file__).resolve().with_name("whisper_worker.py")


class ASRError(RuntimeError):
    """Raised when local audio extraction or speech recognition fails."""


def extract_audio_wav(video_path: Path, wav_path: Path) -> None:
    """Extract 16kHz mono PCM WAV from a video file using ffmpeg."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "wav",
            str(wav_path),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0 or not wav_path.is_file() or wav_path.stat().st_size <= 44:
        raise ASRError("视频中未检测到有效音轨，无法提取语音时间轴")


def _resolve_asr_model(settings: Settings) -> str:
    if settings.ai_config_path.is_file():
        try:
            data = json.loads(settings.ai_config_path.read_text(encoding="utf-8"))
            val = str(data.get("asrModel") or "").strip()
            if val:
                return val
        except (OSError, json.JSONDecodeError):
            pass
    return settings.asr_model_name


def transcribe_video_local(video_path: Path, settings: Settings) -> list[dict[str, Any]]:
    """Extract audio and transcribe timestamped segments using local faster-whisper."""
    if not video_path.is_file():
        raise ASRError("本地视频文件不存在")

    with tempfile.TemporaryDirectory() as tmpdir:
        wav_path = Path(tmpdir) / "audio.wav"
        extract_audio_wav(video_path, wav_path)
        asr_model = _resolve_asr_model(settings)

        cmd = [
            settings.asr_python_bin,
            str(WORKER_PATH),
            "--audio",
            str(wav_path),
            "--model",
            asr_model,
            "--device",
            settings.asr_device,
            "--language",
            "zh",
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise ASRError("本地语音转写超时（超过 180 秒）") from exc

        if proc.returncode != 0:
            tail = (proc.stderr or proc.stdout or "").strip().splitlines()[-1:] or ["未知错误"]
            raise ASRError(f"本地 Whisper 转写失败：{tail[0][:200]}")

        try:
            segments = json.loads(proc.stdout.strip() or "[]")
        except json.JSONDecodeError as exc:
            raise ASRError("本地 Whisper 输出解析失败") from exc

        if not isinstance(segments, list) or len(segments) == 0:
            raise ASRError("未在视频音频中识别到语音讲解内容（可能是纯音乐视频）")

        return [
            {
                "start": round(float(s["start"]), 2),
                "end": round(float(s["end"]), 2),
                "text": str(s["text"]).strip(),
            }
            for s in segments
            if str(s.get("text", "")).strip()
        ]


def format_transcript_timeline(segments: list[dict[str, Any]]) -> str:
    """Format ASR segments into compact timestamped text for pure-text LLM input."""
    lines = []
    for seg in segments:
        start = float(seg.get("start", 0.0))
        end = float(seg.get("end", 0.0))
        text = str(seg.get("text", "")).strip()
        if text:
            lines.append(f"[{start:.1f}s - {end:.1f}s] {text}")
    return "\n".join(lines)
