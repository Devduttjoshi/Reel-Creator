"""ffprobe video inspection, platform compatibility checks, and ffmpeg keyframe extraction."""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

from social_agent.config import BrandConfig
from social_agent.store.models import CoverCandidate, ValidationIssue, VideoSpecs


def check_ffmpeg() -> dict[str, bool]:
    return {
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
    }


def _parse_fps(rate_str: str) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            den_f = float(den)
            return round(float(num) / den_f, 2) if den_f else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(rate_str), 2)
    except ValueError:
        return 0.0


def _aspect_label(width: int, height: int) -> tuple[str, bool]:
    if width <= 0 or height <= 0:
        return "", False
    divisor = math.gcd(width, height)
    rw, rh = width // divisor, height // divisor
    ratio = width / height
    if abs(ratio - (9 / 16)) < 0.04:
        return "9:16", True
    if abs(ratio - (16 / 9)) < 0.04:
        return "16:9", False
    if abs(ratio - (4 / 5)) < 0.04:
        return "4:5", True
    if abs(ratio - 1.0) < 0.04:
        return "1:1", True
    return f"{rw}:{rh}", height >= width


def inspect_video(video_path: Path) -> VideoSpecs:
    """Inspect a video file using ffprobe (falls back to file size if unavailable)."""
    file_size = video_path.stat().st_size if video_path.exists() else 0
    if not shutil.which("ffprobe"):
        return VideoSpecs(file_size_bytes=file_size)

    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        return VideoSpecs(file_size_bytes=file_size)

    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        return VideoSpecs(file_size_bytes=file_size)

    fmt = data.get("format", {})
    streams = data.get("streams", [])
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    duration = float(fmt.get("duration") or 0.0)
    width = int(v_stream.get("width") or 0) if v_stream else 0
    height = int(v_stream.get("height") or 0) if v_stream else 0
    fps = _parse_fps(str(v_stream.get("r_frame_rate", ""))) if v_stream else 0.0
    aspect, is_vertical = _aspect_label(width, height)

    return VideoSpecs(
        duration_seconds=round(duration, 2),
        width=width,
        height=height,
        fps=fps,
        video_codec=str(v_stream.get("codec_name") or "") if v_stream else "",
        audio_codec=str(a_stream.get("codec_name") or "") if a_stream else "",
        has_audio=a_stream is not None,
        file_size_bytes=int(fmt.get("size") or file_size),
        aspect_ratio=aspect,
        is_vertical=is_vertical,
    )


def validate_video_for_platforms(specs: VideoSpecs, brand: BrandConfig) -> list[ValidationIssue]:
    """Check aspect ratio, duration, codecs, and audio against platform limits."""
    issues: list[ValidationIssue] = []

    if specs.duration_seconds <= 0:
        issues.append(
            ValidationIssue(
                platform="general",
                severity="warning",
                message="Could not determine video duration (install ffmpeg/ffprobe).",
            )
        )
        return issues

    if not specs.has_audio:
        issues.append(
            ValidationIssue(
                platform="general",
                severity="warning",
                message="No audio track detected; storytelling reels perform better with narration/music.",
            )
        )

    if specs.video_codec and specs.video_codec not in {"h264", "hevc"}:
        issues.append(
            ValidationIssue(
                platform="general",
                severity="info",
                message=f"Video codec '{specs.video_codec}' detected; H.264 MP4 is safest for uploads.",
            )
        )

    if specs.audio_codec and specs.audio_codec != "aac":
        issues.append(
            ValidationIssue(
                platform="general",
                severity="info",
                message=f"Audio codec '{specs.audio_codec}' detected; AAC audio is recommended.",
            )
        )

    ig_cfg = brand.platforms.get("instagram")
    if ig_cfg and ig_cfg.enabled:
        if not specs.is_vertical:
            issues.append(
                ValidationIssue(
                    platform="instagram",
                    severity="warning",
                    message=f"Aspect ratio {specs.aspect_ratio or 'unknown'} is not vertical; 9:16 is ideal for Reels.",
                )
            )
        if specs.duration_seconds > ig_cfg.max_duration_seconds:
            issues.append(
                ValidationIssue(
                    platform="instagram",
                    severity="warning",
                    message=(
                        f"Duration {specs.duration_seconds:.1f}s exceeds classic {ig_cfg.max_duration_seconds}s "
                        "Reel guidance (trim or post as longer Reel)."
                    ),
                )
            )

    yt_cfg = brand.platforms.get("youtube")
    if yt_cfg and yt_cfg.enabled:
        if not specs.is_vertical:
            issues.append(
                ValidationIssue(
                    platform="youtube",
                    severity="warning",
                    message="YouTube Shorts require square (1:1) or vertical (e.g., 9:16) video.",
                )
            )
        if specs.duration_seconds > yt_cfg.max_duration_seconds:
            issues.append(
                ValidationIssue(
                    platform="youtube",
                    severity="warning",
                    message=(
                        f"Duration {specs.duration_seconds:.1f}s exceeds {yt_cfg.max_duration_seconds}s "
                        "YouTube Shorts limit."
                    ),
                )
            )

    return issues


def extract_keyframes(
    video_path: Path,
    output_dir: Path,
    duration_seconds: float,
    count: int = 5,
) -> list[CoverCandidate]:
    """Extract evenly spaced candidate keyframes via ffmpeg."""
    if not shutil.which("ffmpeg") or duration_seconds <= 0.5:
        return []

    output_dir.mkdir(parents=True, exist_ok=True)
    candidates: list[CoverCandidate] = []
    # Sample between 10% and 88% to avoid black intros/outros
    fractions = [0.10 + (0.78 * i / max(count - 1, 1)) for i in range(count)]

    for idx, frac in enumerate(fractions, start=1):
        ts = round(duration_seconds * frac, 2)
        out_file = output_dir / f"frame_{idx}.jpg"
        if not out_file.exists():
            cmd = [
                "ffmpeg",
                "-y",
                "-ss",
                str(ts),
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(out_file),
            ]
            subprocess.run(cmd, capture_output=True, check=False)
        if out_file.exists() and out_file.stat().st_size > 0:
            candidates.append(
                CoverCandidate(index=idx, timestamp_seconds=ts, path=out_file.as_posix())
            )
    return candidates
