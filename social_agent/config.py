"""Configuration loader merging config/brand.yaml, env overrides, and repo paths."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

LLMBackendName = Literal["template", "prompt_bridge", "ollama"]


class OllamaConfig(BaseModel):
    base_url: str = "http://localhost:11434"
    model: str = "qwen2.5:7b"
    timeout_seconds: int = 120


class PostingWindow(BaseModel):
    day: str  # lowercase weekday name, e.g. "tuesday"
    time: str  # 24h HH:MM in configured timezone


class PlatformConfig(BaseModel):
    enabled: bool = True
    caption_max: int = 2200
    title_max: int = 100
    description_max: int = 5000
    max_chars: int = 280
    max_hashtags: int = 15
    max_duration_seconds: int = 180
    review_made_for_kids: bool = False
    scheduler_url: str = ""
    upload_url: str = ""


class BrandConfig(BaseModel):
    brand_name: str = "Reel Creator Stories"
    handle: str = "@reelcreator"
    niche: str = "Indian folklore & Panchatantra moral storytelling reels"
    llm_backend: LLMBackendName = "template"
    ollama: OllamaConfig = Field(default_factory=OllamaConfig)
    languages: list[str] = Field(default_factory=lambda: ["hi", "hinglish", "en"])
    tone: str = "Warm, cinematic, family-friendly storyteller"
    timezone: str = "Asia/Kolkata"
    posting_windows: list[PostingWindow] = Field(default_factory=list)
    platforms: dict[str, PlatformConfig] = Field(default_factory=dict)
    hashtag_pools: dict[str, list[str]] = Field(default_factory=dict)
    hook_templates: dict[str, list[str]] = Field(default_factory=dict)
    cta_templates: dict[str, str] = Field(default_factory=dict)
    banned_phrases: list[str] = Field(default_factory=list)


class AppPaths(BaseModel):
    repo_root: Path
    export_dir: Path
    raw_video_dir: Path
    style_ref_dir: Path
    packages_dir: Path
    data_dir: Path
    frames_dir: Path
    db_path: Path
    ics_path: Path
    brand_config_path: Path


def find_repo_root(start: Path | None = None) -> Path:
    """Resolve the Reel-Creator repository root."""
    env_root = os.environ.get("REEL_AGENT_ROOT")
    if env_root:
        return Path(env_root).expanduser().resolve()

    candidate = (start or Path.cwd()).resolve()
    for path in [candidate, *candidate.parents]:
        if (path / "config" / "brand.yaml").exists() or (path / "Export").is_dir():
            return path
    return candidate


def get_paths(repo_root: Path | None = None) -> AppPaths:
    root = (repo_root or find_repo_root()).resolve()
    data_dir = root / "data"
    export_dir = root / "Export"
    return AppPaths(
        repo_root=root,
        export_dir=export_dir,
        raw_video_dir=root / "Raw video",
        style_ref_dir=root / "Style reference",
        packages_dir=export_dir / "packages",
        data_dir=data_dir,
        frames_dir=data_dir / "frames",
        db_path=data_dir / "social_agent.db",
        ics_path=data_dir / "content_calendar.ics",
        brand_config_path=root / "config" / "brand.yaml",
    )


def ensure_dirs(paths: AppPaths) -> None:
    for directory in (paths.data_dir, paths.frames_dir, paths.packages_dir):
        directory.mkdir(parents=True, exist_ok=True)


def load_brand_config(config_path: Path | None = None) -> BrandConfig:
    path = config_path or get_paths().brand_config_path
    data: dict[str, Any] = {}
    if path.exists():
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
        if isinstance(loaded, dict):
            data = loaded

    config = BrandConfig.model_validate(data)

    # Lightweight env overrides (still zero API keys needed)
    env_backend = os.environ.get("LLM_BACKEND")
    if env_backend in ("template", "prompt_bridge", "ollama"):
        config.llm_backend = env_backend  # type: ignore[assignment]

    env_ollama_url = os.environ.get("OLLAMA_BASE_URL")
    if env_ollama_url:
        config.ollama.base_url = env_ollama_url

    env_ollama_model = os.environ.get("OLLAMA_MODEL")
    if env_ollama_model:
        config.ollama.model = env_ollama_model

    return config
