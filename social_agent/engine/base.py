"""Content backend protocol, hashtag rotation, and deterministic draft validator."""

from __future__ import annotations

from typing import Protocol

from social_agent.config import BrandConfig
from social_agent.store.models import (
    CommentIntent,
    Platform,
    PostDraft,
    StyleReferenceItem,
    VideoAsset,
)


class ContentBackend(Protocol):
    name: str

    def generate_drafts(
        self,
        video: VideoAsset,
        brand: BrandConfig,
        platforms: list[Platform],
        recent_hashtags: dict[str, set[str]],
        style_refs: list[StyleReferenceItem],
        analytics_hint: str = "",
    ) -> list[PostDraft]: ...

    def draft_reply(
        self,
        comment_text: str,
        intent: CommentIntent,
        language: str,
        brand: BrandConfig,
        author: str = "",
    ) -> str: ...


def select_rotated_hashtags(
    brand: BrandConfig,
    platform: Platform,
    recent: set[str],
    seed_key: str,
) -> list[str]:
    """Build a balanced, non-repetitive hashtag set across configured pools."""
    plat_cfg = brand.platforms.get(platform.value)
    max_tags = plat_cfg.max_hashtags if plat_cfg else 10

    if platform == Platform.YOUTUBE:
        # YouTube Shorts works best with a tight set + #Shorts
        target = min(max_tags, 6)
        chosen: list[str] = ["#Shorts"]
    elif platform in (Platform.X, Platform.LINKEDIN):
        target = min(max_tags, 4)
        chosen = []
    else:
        target = min(max_tags, 12)
        chosen = []

    pool_order = ["niche", "hindi", "storytelling", "broad"]
    # Deterministic per-video rotation offset so consecutive reels vary naturally
    offset = sum(ord(ch) for ch in seed_key) % 7

    fresh_candidates: list[str] = []
    fallback_candidates: list[str] = []
    for pool_name in pool_order:
        tags = brand.hashtag_pools.get(pool_name, [])
        if not tags:
            continue
        rotated = tags[offset % len(tags) :] + tags[: offset % len(tags)]
        for tag in rotated:
            clean = tag if tag.startswith("#") else f"#{tag}"
            if clean.lower() in {c.lower() for c in chosen}:
                continue
            if clean.lower() in recent:
                fallback_candidates.append(clean)
            else:
                fresh_candidates.append(clean)

    for tag in [*fresh_candidates, *fallback_candidates]:
        if len(chosen) >= target:
            break
        if tag.lower() not in {c.lower() for c in chosen}:
            chosen.append(tag)
    return chosen


def validate_draft(draft: PostDraft, brand: BrandConfig) -> list[str]:
    """Deterministic zero-API quality and compliance checks on a generated draft."""
    notes: list[str] = []
    plat_cfg = brand.platforms.get(draft.platform.value)
    caption = draft.active_caption()
    full_text = f"{draft.title}\n{caption}\n{' '.join(draft.hashtags)}".lower()

    for phrase in brand.banned_phrases:
        if phrase.lower() in full_text:
            notes.append(f"Contains banned phrase: '{phrase}'.")

    if draft.platform == Platform.INSTAGRAM and plat_cfg:
        if len(caption) > plat_cfg.caption_max:
            notes.append(f"Caption length ({len(caption)}) exceeds Instagram max ({plat_cfg.caption_max}).")
        if len(draft.hashtags) > plat_cfg.max_hashtags:
            notes.append(f"Too many hashtags ({len(draft.hashtags)} > {plat_cfg.max_hashtags}).")

    if draft.platform == Platform.YOUTUBE and plat_cfg:
        if len(draft.title) > plat_cfg.title_max:
            notes.append(f"YouTube title ({len(draft.title)}) exceeds {plat_cfg.title_max} chars.")
        if "#shorts" not in (draft.title + " " + caption + " " + " ".join(draft.hashtags)).lower():
            notes.append("Consider including #Shorts in title, description, or hashtags.")
        if plat_cfg.review_made_for_kids and draft.made_for_kids is None:
            notes.append("Review YouTube 'Made for Kids' (COPPA) setting before posting.")

    if draft.platform == Platform.X and plat_cfg:
        if len(caption) > plat_cfg.max_chars:
            notes.append(f"X post ({len(caption)}) exceeds {plat_cfg.max_chars} chars.")

    return notes
