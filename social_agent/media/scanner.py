"""Scans Export/, Raw video/, and Style reference/ folders for media assets."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from social_agent.config import AppPaths, BrandConfig, ensure_dirs
from social_agent.media.inspector import (
    extract_keyframes,
    inspect_video,
    validate_video_for_platforms,
)
from social_agent.store.db import Database
from social_agent.store.models import PostStatus, StyleReferenceItem, VideoAsset

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
TEXT_EXTENSIONS = {".md", ".txt", ".yaml", ".yml", ".json"}

LANGUAGE_TOKENS = {
    "hindi": "hi",
    "hi": "hi",
    "hinglish": "hinglish",
    "english": "en",
    "en": "en",
}

KNOWN_SERIES = {
    "panchatantra": "Panchatantra",
    "panchtantra": "Panchatantra",
    "akbar": "Akbar Birbal",
    "tenali": "Tenali Rama",
    "jataka": "Jataka Tales",
    "hitopadesha": "Hitopadesha",
    "vikram": "Vikram Betal",
}


def compute_sha256(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def slugify(text: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    return clean[:64] or "reel"


def parse_filename_hints(filename: str) -> tuple[str, str, str]:
    """Extract (series_hint, title_hint, language_hint) from a reel filename."""
    stem = Path(filename).stem
    tokens = [t for t in re.split(r"[_\-\s]+", stem) if t]

    language_hint = "hi"
    remaining: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in LANGUAGE_TOKENS:
            language_hint = LANGUAGE_TOKENS[low]
        else:
            remaining.append(tok)

    series_hint = ""
    if remaining and remaining[0].lower() in KNOWN_SERIES:
        series_hint = KNOWN_SERIES[remaining[0].lower()]
        title_tokens = remaining[1:]
    else:
        title_tokens = remaining

    # Friendly fallback for opaque uploaded filenames (e.g., long alphanumeric IDs)
    joined_title = " ".join(title_tokens).strip()
    if len(joined_title) > 40 and " " not in joined_title:
        title_hint = f"Clip {joined_title[:8]}"
    else:
        title_hint = joined_title or stem

    return series_hint, title_hint, language_hint


def scan_repository(
    paths: AppPaths,
    db: Database,
    brand: BrandConfig,
    *,
    extract_frames: bool = True,
    inspect_raw: bool = False,
) -> dict[str, int]:
    """Scan Export/, Raw video/, and Style reference/ and sync metadata into SQLite."""
    ensure_dirs(paths)
    counts = {"export_videos": 0, "raw_videos": 0, "style_refs": 0}

    # 1. Finished reels in Export/
    if paths.export_dir.is_dir():
        for file_path in sorted(paths.export_dir.iterdir()):
            if not file_path.is_file() or file_path.suffix.lower() not in VIDEO_EXTENSIONS:
                continue
            sha = compute_sha256(file_path)
            series_hint, title_hint, lang_hint = parse_filename_hints(file_path.name)
            specs = inspect_video(file_path)
            issues = validate_video_for_platforms(specs, brand)
            candidates = (
                extract_keyframes(file_path, paths.frames_dir / sha[:12], specs.duration_seconds)
                if extract_frames
                else []
            )
            asset = VideoAsset(
                sha256=sha,
                filename=file_path.name,
                rel_path=file_path.relative_to(paths.repo_root).as_posix(),
                folder="export",
                slug=slugify(file_path.stem),
                series_hint=series_hint,
                title_hint=title_hint,
                language_hint=lang_hint,
                status=PostStatus.INSPECTED if specs.duration_seconds > 0 else PostStatus.DISCOVERED,
                specs=specs,
                issues=issues,
                cover_candidates=candidates,
            )
            db.upsert_video(asset)
            counts["export_videos"] += 1

    # 2. Raw source clips in Raw video/
    if paths.raw_video_dir.is_dir():
        for file_path in sorted(paths.raw_video_dir.iterdir()):
            if not file_path.is_file() or file_path.suffix.lower() not in VIDEO_EXTENSIONS:
                continue
            sha = compute_sha256(file_path)
            series_hint, title_hint, lang_hint = parse_filename_hints(file_path.name)
            specs = inspect_video(file_path) if inspect_raw else inspect_video(file_path)
            asset = VideoAsset(
                sha256=sha,
                filename=file_path.name,
                rel_path=file_path.relative_to(paths.repo_root).as_posix(),
                folder="raw",
                slug=slugify(title_hint or file_path.stem),
                series_hint=series_hint,
                title_hint=title_hint,
                language_hint=lang_hint,
                status=PostStatus.INSPECTED if specs.duration_seconds > 0 else PostStatus.DISCOVERED,
                specs=specs,
                issues=[],
                cover_candidates=[],
            )
            db.upsert_video(asset)
            counts["raw_videos"] += 1

    # 3. Style references in Style reference/
    if paths.style_ref_dir.is_dir():
        for file_path in sorted(paths.style_ref_dir.iterdir()):
            if not file_path.is_file() or file_path.name.startswith("."):
                continue
            ext = file_path.suffix.lower()
            notes = ""
            if ext in TEXT_EXTENSIONS:
                kind = "text"
                try:
                    notes = file_path.read_text(encoding="utf-8")[:2000]
                except OSError:
                    notes = ""
            elif ext in IMAGE_EXTENSIONS:
                kind = "image"
            elif ext in VIDEO_EXTENSIONS:
                kind = "video"
            else:
                kind = "other"

            db.upsert_style_reference(
                StyleReferenceItem(
                    filename=file_path.name,
                    rel_path=file_path.relative_to(paths.repo_root).as_posix(),
                    kind=kind,
                    notes=notes,
                )
            )
            counts["style_refs"] += 1

    return counts
