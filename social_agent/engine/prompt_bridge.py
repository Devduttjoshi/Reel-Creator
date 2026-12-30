"""Zero-API Web-AI Prompt Bridge: export a structured prompt, paste back free AI JSON."""

from __future__ import annotations

import json
import re

from social_agent.config import BrandConfig
from social_agent.engine.base import validate_draft
from social_agent.store.models import (
    CaptionVariants,
    Platform,
    PostDraft,
    PostStatus,
    StyleReferenceItem,
    VideoAsset,
)

RESPONSE_JSON_SCHEMA = {
    "instagram": {
        "title": "Short title",
        "hooks": ["hook 1 (Hindi)", "hook 2 (Hinglish)", "hook 3 (English)"],
        "captions": {
            "hi": "Hindi Devanagari caption without hashtags",
            "hinglish": "Hinglish caption without hashtags",
            "en": "English caption without hashtags",
        },
        "hashtags": ["#Panchatantra", "#ReelsIndia"],
        "first_comment": "Question to spark comments",
        "cover_text": "3-5 punchy words for cover thumbnail",
        "cover_subtitle": "Short series tagline",
    },
    "youtube": {
        "title": "High-CTR SEO title under 100 chars #Shorts",
        "hooks": ["opening hook line"],
        "captions": {
            "hi": "Hindi description",
            "hinglish": "Hinglish description",
            "en": "English description",
        },
        "hashtags": ["#Shorts", "#Panchatantra"],
        "first_comment": "Pinned comment prompt",
        "cover_text": "Cover headline",
        "cover_subtitle": "Cover tagline",
    },
}


def build_web_ai_prompt(
    video: VideoAsset,
    brand: BrandConfig,
    platforms: list[Platform],
    style_refs: list[StyleReferenceItem],
    recent_hashtags: dict[str, set[str]],
    analytics_hint: str = "",
) -> str:
    """Create a rich, copy-ready prompt for free Gemini Web / ChatGPT / Claude Web."""
    platform_names = [p.value for p in platforms]
    schema_subset = {p: RESPONSE_JSON_SCHEMA.get(p, RESPONSE_JSON_SCHEMA["instagram"]) for p in platform_names}

    style_block = "\n".join(
        f"- {r.filename} ({r.kind}): {r.notes[:300]}" for r in style_refs
    ) or "- (None yet — drop tone guides or notes into Style reference/)"

    recent_tags_str = ", ".join(
        sorted({t for tags in recent_hashtags.values() for t in tags})[:20]
    ) or "none"

    transcript_block = video.transcript[:2500] if video.transcript else "(No local transcript yet — rely on title/series hints below)"

    return (
        f"# Social Media Copywriting Task — {brand.brand_name}\n\n"
        "You are an expert Indian short-form video strategist. "
        "Generate ready-to-post social media copy as **STRICT JSON ONLY** (no extra commentary).\n\n"
        "## Brand Voice\n"
        f"- **Brand:** {brand.brand_name} ({brand.handle})\n"
        f"- **Niche:** {brand.niche}\n"
        f"- **Tone:** {brand.tone}\n"
        f"- **Target Languages:** {', '.join(brand.languages)} (include natural Hindi Devanagari, Hinglish, and English)\n"
        f"- **Timezone:** {brand.timezone}\n"
        f"- **Avoid banned phrases:** {', '.join(brand.banned_phrases) or 'none'}\n"
        f"- **Avoid repeating these recent hashtags verbatim:** {recent_tags_str}\n\n"
        "## Reel Metadata\n"
        f"- **Filename:** `{video.filename}`\n"
        f"- **Series hint:** {video.series_hint or 'General'}\n"
        f"- **Title hint:** {video.title_hint}\n"
        f"- **Duration:** {video.specs.duration_seconds}s | **Resolution:** {video.specs.width}x{video.specs.height} ({video.specs.aspect_ratio})\n"
        f"- **Audio present:** {video.specs.has_audio}\n\n"
        "## Transcript\n"
        f"{transcript_block}\n\n"
        "## Style References\n"
        f"{style_block}\n\n"
        "## Performance Insights\n"
        f"{analytics_hint or 'No logged metrics yet — optimize for high 3-second hook retention and shares.'}\n\n"
        "## Required JSON Output Schema\n"
        f"Return a single JSON object containing keys: {platform_names}.\n"
        "```json\n"
        f"{json.dumps(schema_subset, ensure_ascii=False, indent=2)}\n"
        "```\n"
    )


def extract_json_object(raw_text: str) -> dict:
    """Robustly extract a JSON object from raw text or markdown code fences."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        return json.loads(fence_match.group(1))
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError("No valid JSON object found in pasted AI response.")


def parse_ai_response_to_drafts(
    raw_text: str,
    video: VideoAsset,
    brand: BrandConfig,
    backend_label: str = "prompt_bridge",
) -> list[PostDraft]:
    """Validate pasted Web-AI (or Ollama) JSON output and convert to PostDraft list."""
    payload = extract_json_object(raw_text)
    drafts: list[PostDraft] = []

    for key, value in payload.items():
        if key.lower() not in {p.value for p in Platform} or not isinstance(value, dict):
            continue
        platform = Platform(key.lower())
        raw_caps = value.get("captions") or {}
        if isinstance(raw_caps, str):
            captions = CaptionVariants(hi=raw_caps, hinglish=raw_caps, en=raw_caps)
        else:
            captions = CaptionVariants(
                hi=str(raw_caps.get("hi", "")),
                hinglish=str(raw_caps.get("hinglish", "")),
                en=str(raw_caps.get("en", "")),
            )

        hashtags = [
            t if str(t).startswith("#") else f"#{t}"
            for t in (value.get("hashtags") or [])
            if str(t).strip()
        ]
        hooks = [str(h) for h in (value.get("hooks") or []) if str(h).strip()]
        review_mfk = (
            platform == Platform.YOUTUBE
            and bool(brand.platforms.get("youtube") and brand.platforms["youtube"].review_made_for_kids)
        )
        active_lang = video.language_hint if video.language_hint in ("hi", "hinglish", "en") else "hi"
        if not getattr(captions, active_lang):
            active_lang = "en" if captions.en else ("hinglish" if captions.hinglish else "hi")

        draft = PostDraft(
            video_id=video.id or 0,
            platform=platform,
            backend_used=backend_label,
            title=str(value.get("title") or video.title_hint),
            hooks=hooks,
            captions=captions,
            active_language=active_lang,
            hashtags=hashtags,
            first_comment=str(value.get("first_comment") or ""),
            cover_text=str(value.get("cover_text") or video.title_hint),
            cover_subtitle=str(value.get("cover_subtitle") or video.series_hint),
            suggested_frame_index=int(value.get("suggested_frame_index") or 1),
            made_for_kids_review_needed=review_mfk,
            status=PostStatus.DRAFTED,
        )
        draft.validation_notes = validate_draft(draft, brand)
        drafts.append(draft)

    if not drafts:
        raise ValueError("JSON parsed successfully, but no platform keys (instagram/youtube/x/linkedin) were found.")
    return drafts
