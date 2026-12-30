"""Optional 100% free local audio transcription via faster-whisper."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class TranscriberUnavailableError(RuntimeError):
    """Raised when faster-whisper is not installed."""


def _format_srt_timestamp(seconds: float) -> str:
    ms = int(round((seconds - int(seconds)) * 1000))
    total = int(seconds)
    s = total % 60
    m = (total // 60) % 60
    h = total // 3600
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def extract_audio_wav(video_path: Path, wav_path: Path) -> Path:
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required to extract audio for transcription.")
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        str(wav_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"Audio extraction failed: {proc.stderr[-300:]}")
    return wav_path


def transcribe_video_local(
    video_path: Path,
    srt_output_path: Path,
    tmp_wav_path: Path,
    model_size: str = "small",
    language: str | None = None,
) -> str:
    """Transcribe a reel offline with faster-whisper and save captions.srt."""
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
    except ImportError as exc:
        raise TranscriberUnavailableError(
            "Optional package 'faster-whisper' is not installed. "
            "Install it free with: uv sync --extra whisper"
        ) from exc

    wav_path = extract_audio_wav(video_path, tmp_wav_path)
    model = WhisperModel(model_size, device="cpu", compute_type="int8")
    segments_iter, _info = model.transcribe(str(wav_path), language=language)
    segments = list(segments_iter)

    srt_lines: list[str] = []
    plain_parts: list[str] = []
    for idx, seg in enumerate(segments, start=1):
        text = seg.text.strip()
        if not text:
            continue
        plain_parts.append(text)
        srt_lines.append(
            f"{idx}\n{_format_srt_timestamp(seg.start)} --> {_format_srt_timestamp(seg.end)}\n{text}\n"
        )

    srt_output_path.parent.mkdir(parents=True, exist_ok=True)
    srt_output_path.write_text("\n".join(srt_lines), encoding="utf-8")
    return " ".join(plain_parts)
