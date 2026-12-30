"""Instant offline template backend (zero API keys, zero GPU, works out of the box)."""

from __future__ import annotations

from social_agent.config import BrandConfig
from social_agent.engine.base import select_rotated_hashtags, validate_draft
from social_agent.store.models import (
    CaptionVariants,
    CommentIntent,
    Platform,
    PostDraft,
    PostStatus,
    StyleReferenceItem,
    VideoAsset,
)

# Small offline dictionary of common folklore words -> natural Devanagari display
TRANSLITERATION_HINTS: dict[str, str] = {
    "panchatantra": "पंचतंत्र",
    "sher": "शेर",
    "aur": "और",
    "khargosh": "खरगोश",
    "lomdi": "लोमड़ी",
    "kauwa": "कौआ",
    "bandar": "बंदर",
    "magarmach": "मगरमच्छ",
    "hathi": "हाथी",
    "chiti": "चींटी",
    "kachhua": "कछुआ",
    "kisan": "किसान",
    "raja": "राजा",
    "birbal": "बीरबल",
    "akbar": "अकबर",
    "tenali": "तेनाली",
    "rama": "रामा",
    "buddhi": "बुद्धि",
    "kahani": "कहानी",
}


def _to_devanagari_hint(text: str) -> str:
    words = text.split()
    mapped = [TRANSLITERATION_HINTS.get(w.lower(), w) for w in words]
    return " ".join(mapped)


def _format_duration_label(seconds: float) -> str:
    if seconds <= 0:
        return "short"
    total = int(round(seconds))
    if total < 60:
        return f"{total}s"
    return f"{total // 60}m {total % 60}s"


class TemplateBackend:
    """Zero-dependency smart template engine producing Hindi/Hinglish/English packages."""

    name = "template"

    def generate_drafts(
        self,
        video: VideoAsset,
        brand: BrandConfig,
        platforms: list[Platform],
        recent_hashtags: dict[str, set[str]],
        style_refs: list[StyleReferenceItem],
        analytics_hint: str = "",
    ) -> list[PostDraft]:
        title_en = video.title_hint or video.slug.replace("_", " ").title()
        series_en = video.series_hint or "Classic"
        title_hi = _to_devanagari_hint(title_en)
        series_hi = _to_devanagari_hint(series_en)

        hi_hooks = [
            t.format(title=title_hi, series=series_hi)
            for t in brand.hook_templates.get("hi", [f"सुनिए '{title_hi}' की अनोखी कहानी।"])
        ]
        hinglish_hooks = [
            t.format(title=title_en, series=series_en)
            for t in brand.hook_templates.get("hinglish", [f"'{title_en}' ki kahani end tak dekho!"])
        ]
        en_hooks = [
            t.format(title=title_en, series=series_en)
            for t in brand.hook_templates.get("en", [f"A timeless {series_en} story: {title_en}."])
        ]

        cta_hi = brand.cta_templates.get(
            "hi", "कमेंट में बताएं अगली कहानी कौन-सी हो!"
        ).format(title=title_hi, series=series_hi)
        cta_hinglish = brand.cta_templates.get(
            "hinglish", "Comment mein batao agli kahani kaunsi laayein!"
        ).format(title=title_en, series=series_en)
        cta_en = brand.cta_templates.get(
            "en", "Comment which story we should animate next!"
        ).format(title=title_en, series=series_en)

        excerpt = ""
        if video.transcript:
            trimmed = video.transcript.strip()[:220].rstrip()
            excerpt = f"\n\n✨ \"{trimmed}...\"" if len(video.transcript.strip()) > 220 else f"\n\n✨ \"{trimmed}\""

        dur_label = _format_duration_label(video.specs.duration_seconds)
        style_line = ""
        if style_refs:
            style_line = f"\n\n🎨 Style reference noted: {style_refs[0].filename}"

        drafts: list[PostDraft] = []
        for platform in platforms:
            recent = recent_hashtags.get(platform.value, set())
            hashtags = select_rotated_hashtags(brand, platform, recent, video.slug)
            tag_line = " ".join(hashtags)

            if platform == Platform.YOUTUBE:
                yt_title = f"{title_hi} | {series_hi} की सीख ({title_en}) #Shorts"
                if len(yt_title) > 100:
                    yt_title = f"{title_hi} | {series_hi} #Shorts"[:100]
                captions = CaptionVariants(
                    hi=(
                        f"{hi_hooks[0]}\n\n"
                        f"📖 कहानी: {series_hi} — {title_hi} ({dur_label}){excerpt}\n\n"
                        f"💡 इस कहानी से हमें सीख मिलती है कि धैर्य और समझदारी हर बड़ी मुश्किल का हल है।\n\n"
                        f"{cta_hi}\n\n{tag_line}"
                    ),
                    hinglish=(
                        f"{hinglish_hooks[0]}\n\n"
                        f"📖 Story: {series_en} — {title_en} ({dur_label}){excerpt}\n\n"
                        f"💡 Seekh: Smart thinking aur patience hamesha brute strength se jeet jaate hain.\n\n"
                        f"{cta_hinglish}\n\n{tag_line}"
                    ),
                    en=(
                        f"{en_hooks[0]}\n\n"
                        f"📖 {series_en} Tale: {title_en} ({dur_label}){excerpt}\n\n"
                        f"💡 Moral: Calm wisdom overcomes even the toughest challenge.\n\n"
                        f"{cta_en}\n\n{tag_line}"
                    ),
                )
                first_comment = f"आपकी पसंदीदा {series_hi} कहानी कौन-सी है? नीचे कमेंट करें — अगली रील उस पर बनाएँगे! 👇"
                review_mfk = bool(brand.platforms.get("youtube") and brand.platforms["youtube"].review_made_for_kids)
                draft = PostDraft(
                    video_id=video.id or 0,
                    platform=platform,
                    backend_used=self.name,
                    title=yt_title,
                    hooks=[*hi_hooks[:1], *hinglish_hooks[:1], *en_hooks[:1]],
                    captions=captions,
                    active_language=video.language_hint if video.language_hint in ("hi", "hinglish", "en") else "hi",
                    hashtags=hashtags,
                    first_comment=first_comment,
                    cover_text=title_hi,
                    cover_subtitle=f"{series_hi} की सीख",
                    suggested_frame_index=2 if len(video.cover_candidates) >= 2 else 1,
                    made_for_kids_review_needed=review_mfk,
                    status=PostStatus.DRAFTED,
                )
            elif platform == Platform.INSTAGRAM:
                captions = CaptionVariants(
                    hi=(
                        f"{hi_hooks[0]}\n\n"
                        f"एक छोटी-सी {series_hi} कहानी — {title_hi}, जो हर उम्र के लिए गहरी सीख छोड़ जाती है।{excerpt}\n\n"
                        f"👉 {cta_hi}{style_line}\n\n"
                        f"•\n•\n{tag_line}"
                    ),
                    hinglish=(
                        f"{hinglish_hooks[0]}\n\n"
                        f"Ek classic {series_en} tale — {title_en}, jo aaj bhi sabse bada life lesson deti hai.{excerpt}\n\n"
                        f"👉 {cta_hinglish}\n\n"
                        f"•\n•\n{tag_line}"
                    ),
                    en=(
                        f"{en_hooks[0]}\n\n"
                        f"A {dur_label} {series_en} retelling of '{title_en}' — timeless wisdom for all ages.{excerpt}\n\n"
                        f"👉 {cta_en}\n\n"
                        f"•\n•\n{tag_line}"
                    ),
                )
                first_comment = f"अगर आपको यह कहानी पसंद आई, तो ❤️ लिखें और बताएं: {title_hi} में सबसे अच्छा हिस्सा कौन-सा लगा?"
                draft = PostDraft(
                    video_id=video.id or 0,
                    platform=platform,
                    backend_used=self.name,
                    title=f"{title_hi} ({title_en})",
                    hooks=hi_hooks + hinglish_hooks[:1] + en_hooks[:1],
                    captions=captions,
                    active_language=video.language_hint if video.language_hint in ("hi", "hinglish", "en") else "hi",
                    hashtags=hashtags,
                    first_comment=first_comment,
                    cover_text=title_hi,
                    cover_subtitle=f"{series_hi} | नैतिक कहानी",
                    suggested_frame_index=2 if len(video.cover_candidates) >= 2 else 1,
                    status=PostStatus.DRAFTED,
                )
            elif platform == Platform.X:
                short_hi = f"{hi_hooks[0]}\n\n{title_hi} ({series_hi}) ✨\n{cta_hi}\n\n{tag_line}"[:275]
                short_hinglish = f"{hinglish_hooks[0]}\n\n{series_en}: {title_en} ✨\n\n{tag_line}"[:275]
                short_en = f"{en_hooks[0]}\n\n{series_en}: {title_en} ({dur_label}).\n\n{tag_line}"[:275]
                draft = PostDraft(
                    video_id=video.id or 0,
                    platform=platform,
                    backend_used=self.name,
                    title=f"{title_en} — {series_en}",
                    hooks=en_hooks[:2],
                    captions=CaptionVariants(hi=short_hi, hinglish=short_hinglish, en=short_en),
                    active_language="hinglish",
                    hashtags=hashtags,
                    cover_text=title_hi,
                    cover_subtitle=series_hi,
                    status=PostStatus.DRAFTED,
                )
            else:  # LinkedIn
                draft = PostDraft(
                    video_id=video.id or 0,
                    platform=platform,
                    backend_used=self.name,
                    title=f"Storytelling Lesson from {series_en}: {title_en}",
                    hooks=en_hooks,
                    captions=CaptionVariants(
                        hi=f"{hi_hooks[0]}\n\n{series_hi} की कहानियां सिखाती हैं कि रणनीति और शांत दिमाग बड़ी से बड़ी चुनौती को हल कर सकते हैं।\n\n{tag_line}",
                        hinglish=f"{hinglish_hooks[0]}\n\nLeadership aur smart thinking sirf textbooks mein nahi — {series_en} jaisi stories mein bhi chhupi hai.\n\n{tag_line}",
                        en=(
                            f"{en_hooks[0]}\n\n"
                            f"Sometimes the sharpest strategy lessons come from ancient storytelling like {series_en}. "
                            f"In '{title_en}', calm presence of mind outperforms raw power.\n\n"
                            f"What's your favorite classic tale with a modern lesson?\n\n{tag_line}"
                        ),
                    ),
                    active_language="en",
                    hashtags=hashtags,
                    cover_text=title_en,
                    cover_subtitle=f"{series_en} Leadership Lesson",
                    status=PostStatus.DRAFTED,
                )

            draft.validation_notes = validate_draft(draft, brand)
            if analytics_hint:
                draft.validation_notes.append(f"Insight: {analytics_hint}")
            drafts.append(draft)

        return drafts

    def draft_reply(
        self,
        comment_text: str,
        intent: CommentIntent,
        language: str,
        brand: BrandConfig,
        author: str = "",
    ) -> str:
        prefix = f"@{author.lstrip('@')} " if author else ""
        if intent == CommentIntent.SPAM:
            return ""
        if intent == CommentIntent.STORY_REQUEST:
            if language == "hi":
                return f"{prefix}बहुत अच्छा सुझाव! हमने आपकी कहानी का नाम नोट कर लिया है — अगली रील में लाने की पूरी कोशिश करेंगे 🙏✨"
            if language == "hinglish":
                return f"{prefix}Bahut badiya suggestion! Humne ye kahani apni list mein add kar li hai — jaldi laayenge 🙏✨"
            return f"{prefix}Awesome suggestion! We've added this story to our next-reel backlog. Stay tuned! 🙏✨"
        if intent == CommentIntent.QUESTION:
            if language == "hi":
                return f"{prefix}बढ़िया सवाल! हम ऐसे ही नए एनिमेटेड और मोरल स्टोरी रील्स हर हफ़्ते शेयर करते हैं। फॉलो करके जुड़े रहें 😊"
            if language == "hinglish":
                return f"{prefix}Great question! Hum har week nayi moral storytelling reels post karte hain. Judey rahiye 😊"
            return f"{prefix}Great question! We share fresh storytelling reels every week—let us know if you'd like a deeper breakdown! 😊"
        if intent == CommentIntent.CRITIQUE:
            if language == "hi":
                return f"{prefix}आपके फ़ीडबैक के लिए दिल से धन्यवाद! अगली कहानी को और बेहतर बनाने में यह जरूर मदद करेगा 🙏"
            if language == "hinglish":
                return f"{prefix}Honest feedback ke liye thank you! Agli reel mein isko aur better banane ki poori koshish karenge 🙏"
            return f"{prefix}Thank you for the honest feedback! We're constantly improving our pacing and visuals for the next reel. 🙏"
        # Praise default
        if language == "hi":
            return f"{prefix}बहुत-बहुत धन्यवाद! आपका प्यार देखकर बहुत अच्छा लगा। अगली कहानी जल्दी आएगी ❤️🙏"
        if language == "hinglish":
            return f"{prefix}Dil se thank you! Aise hi support karte rahiye, agli kahani jaldi aa rahi hai ❤️🙏"
        return f"{prefix}Thank you so much for watching! More timeless stories coming soon ❤️🙏"
