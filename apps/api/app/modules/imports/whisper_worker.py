"""Standalone local ASR subprocess worker using faster-whisper.

Running in a short-lived subprocess keeps GPU memory isolated from the FastAPI
server process and guarantees CUDA VRAM is fully released after transcription.
Only pre-downloaded local HuggingFace Hub caches are loaded (`local_files_only=True`).
"""

import argparse
import ctypes
import glob
import json
import site
import sys
from pathlib import Path


def _preload_uv_cuda_libs() -> None:
    """Preload pip-installed CUDA 12 / cuDNN 9 shared libs inside the uv venv."""
    patterns = (
        "nvidia/cuda_nvrtc/lib/libnvrtc*.so*",
        "nvidia/cublas/lib/libcublas*.so*",
        "nvidia/cudnn/lib/libcudnn*.so*",
    )
    for sp in site.getsitepackages():
        base = Path(sp)
        for pattern in patterns:
            for lib in sorted(glob.glob(str(base / pattern))):
                try:
                    ctypes.CDLL(lib, mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", required=True)
    parser.add_argument("--model", default="large-v3-turbo")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--language", default="zh")
    args = parser.parse_args()

    if args.device != "cpu":
        _preload_uv_cuda_libs()

    from faster_whisper import WhisperModel

    compute_type = "float16" if args.device == "cuda" else "int8"

    try:
        model = WhisperModel(
            args.model,
            device=args.device,
            compute_type=compute_type,
            local_files_only=True,
        )
    except Exception as first_err:
        if args.device != "cpu":
            try:
                model = WhisperModel(
                    args.model,
                    device="cpu",
                    compute_type="int8",
                    local_files_only=True,
                )
            except Exception:
                print(
                    f"未在本地 HuggingFace 缓存 (~/.cache/huggingface/hub) 找到模型 '{args.model}'。"
                    "本仓仅支持手动预先下载语音模型，请先按 docs/guides/06-ai-import.md 中的命令下载后重试。"
                    f"（原始错误: {first_err}）",
                    file=sys.stderr,
                )
                return 2
        else:
            print(
                f"未在本地 HuggingFace 缓存 (~/.cache/huggingface/hub) 找到模型 '{args.model}'。"
                "本仓仅支持手动预先下载语音模型，请先按 docs/guides/06-ai-import.md 中的命令下载后重试。"
                f"（原始错误: {first_err}）",
                file=sys.stderr,
            )
            return 2

    segments, _info = model.transcribe(
        args.audio,
        language=args.language,
        vad_filter=True,
        beam_size=5,
        initial_prompt="以下是健身动作教学视频的中文讲解，包含动作名称、目标肌群、器械、动作要点和常见错误。",
    )

    out = []
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        out.append(
            {
                "start": round(float(seg.start), 2),
                "end": round(float(seg.end), 2),
                "text": text,
            }
        )

    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
