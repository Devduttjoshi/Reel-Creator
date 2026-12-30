"""Factory and copy-ready bundle writer exporting markdown + JSON packages per reel."""

from __future__ import annotations

import json
from pathlib import Path

from social_agent.config import BrandConfig
from social_agent.engine.base import ContentBackend
from social_agent.engine.ollama_backend import OllamaBackend
from social_agent.engine.prompt_bridge import build_web_ai_prompt
from social_agent.engine.template_backend import TemplateBackend
from social_agent.store.models import Platform, PostDraft, StyleReferenceItem, VideoAsset


def get_backend(brand: BrandConfig, override: str | None = None) -> ContentBackend:
    choice = (override or brand.llm_backend or "template").lower()
    if choice == "ollama":
        return OllamaBackend(
            base_url=brand.ollama.base_url,
            model=brand.ollama.model,
            timeout_seconds=brand.ollama.timeout_seconds,
        )
    # prompt_bridge uses template drafts initially + exports ai_prompt.md for free web AI
    return TemplateBackend()


def _format_platform_markdown(
    draft: PostDraft,
    video: VideoAsset,
    brand: BrandConfig,
) -> str:
    plat_cfg = brand.platforms.get(draft.platform.value)
    tags = " ".join(draft.hashtags)
    hooks_md = "\n".join(f"{i}. {h}" for i, h in enumerate(draft.hooks, start=1)) or "- (none)"
    notes_md = "\n".join(f"- {n}" for n in draft.validation_notes) or "- All checks passed ✅"

    scheduler_link = plat_cfg.scheduler_url if plat_cfg else ""
    lines = [
        f"# {draft.platform.value.upper()} Post Package — {video.title_hint or video.filename}",
        "",
        f"- **Video file:** `{video.rel_path}` ({video.specs.duration_seconds}s, {video.specs.width}x{video.specs.height})",
        f"- **Status:** `{draft.status.value}`",
        f"- **Backend:** `{draft.backend_used}`",
        f"- **Scheduled (IST):** {draft.scheduled_at_ist or 'Not scheduled yet'}",
    ]
    if scheduler_link:
        lines.append(f"- **Free Native Scheduler:** {scheduler_link}")
    if draft.platform == Platform.YOUTUBE and draft.made_for_kids_review_needed:
        lines.append(f"- **Made for Kids (COPPA):** {'Yes' if draft.made_for_kids else ('No' if draft.made_for_kids is False else 'REVIEW REQUIRED')}")

    lines.extend(
        [
            "",
            "## Title / Headline",
            draft.title,
            "",
            "## Scroll-Stopping Hooks",
            hooks_md,
            "",
            "## Caption — Hindi (Devanagari)",
            draft.captions.hi or "(empty)",
            "",
            "## Caption — Hinglish",
            draft.captions.hinglish or "(empty)",
            "",
            "## Caption — English",
            draft.captions.en or "(empty)",
            "",
            "## Hashtags",
            tags or "(none)",
            "",
            "## First / Pinned Comment",
            draft.first_comment or "(none)",
            "",
            "## Cover Thumbnail Text",
            f"- **Title:** {draft.cover_text}",
            f"- **Subtitle:** {draft.cover_subtitle}",
            f"- **Suggested keyframe:** #{draft.suggested_frame_index}",
            "",
            "## Checks & Notes",
            notes_md,
            "",
        ]
    )
    return "\n".join(lines)


def write_export_bundle(
    packages_dir: Path,
    video: VideoAsset,
    drafts: list[PostDraft],
    brand: BrandConfig,
    style_refs: list[StyleReferenceItem],
    recent_hashtags: dict[str, set[str]],
    analytics_hint: str = "",
) -> Path:
    """Write copy-ready markdown files, ai_prompt.md, and metadata.json for a reel."""
    bundle_dir = packages_dir / video.slug
    bundle_dir.mkdir(parents=True, exist_ok=True)

    for draft in drafts:
        filename = {
            Platform.INSTAGRAM: "instagram.md",
            Platform.YOUTUBE: "youtube.md",
            Platform.X: "x_post.md",
            Platform.LINKEDIN: "linkedin.md",
        }.get(draft.platform, f"{draft.platform.value}.md")
        (bundle_dir / filename).write_text(
            _format_platform_markdown(draft, video, brand), encoding="utf-8"
        )

    # Always write the zero-API Web-AI Prompt Bridge file so user can upgrade copy anytime
    platforms = [d.platform for d in drafts] or [Platform.INSTAGRAM, Platform.YOUTUBE]
    prompt_text = build_web_ai_prompt(
        video=video,
        brand=brand,
        platforms=platforms,
        style_refs=style_refs,
        recent_hashtags=recent_hashtags,
        analytics_hint=analytics_hint,
    )
    (bundle_dir / "ai_prompt.md").write_text(prompt_text, encoding="utf-8")

    meta = {
        "video": video.model_dump(mode="json"),
        "drafts": [d.model_dump(mode="json") for d in drafts],
    }
    (bundle_dir / "metadata.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return bundle_dir
