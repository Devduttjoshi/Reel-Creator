"""Comment intent classifier, language detector, and CSV/JSON engagement importer."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from social_agent.config import BrandConfig
from social_agent.engine.base import ContentBackend
from social_agent.store.models import CommentIntent, EngagementItem, Platform

HINGLISH_MARKERS = {
    "bahut", "accha", "acha", "badiya", "badhiya", "mast", "kahani", "agli",
    "bhai", "yaar", "kripya", "banao", "batao", "hai", "hain", "tha", "kya",
    "kaise", "kab", "bahot", "shandar", "zabardast", "pyari", "sundar", "dil",
    "nahi", "aur", "liye", "wala", "wali",
}

REQUEST_MARKERS = ("next", "make a", "please make", "part 2", "agli", "banao", "banana", "laao", "अगली", "बनाओ", "चाहिए")
QUESTION_MARKERS = ("?", "when", "how", "why", "which", "kab", "kaise", "kyu", "kaun", "कब", "कैसे", "क्यों", "कौन")
SPAM_MARKERS = ("free money", "telegram", "dm me to promote", "check my profile", "crypto", "whatsapp +")
CRITIQUE_MARKERS = ("boring", "slow", "bad", "too long", "audio", "noise", "bekar", "लंबा", "तेज", "आवाज")


def detect_language(text: str) -> str:
    if any("\u0900" <= ch <= "\u097F" for ch in text):
        return "hi"
    words = set(re.findall(r"[a-zA-Z]+", text.lower()))
    if len(words & HINGLISH_MARKERS) >= 1:
        return "hinglish"
    return "en"


def classify_intent(text: str) -> CommentIntent:
    low = text.lower()
    if any(m in low for m in SPAM_MARKERS):
        return CommentIntent.SPAM
    if any(m in low for m in REQUEST_MARKERS):
        return CommentIntent.STORY_REQUEST
    if any(m in low for m in CRITIQUE_MARKERS):
        return CommentIntent.CRITIQUE
    if any(m in low for m in QUESTION_MARKERS):
        return CommentIntent.QUESTION
    return CommentIntent.PRAISE


def build_engagement_item(
    platform: Platform,
    comment_text: str,
    backend: ContentBackend,
    brand: BrandConfig,
    author: str = "",
    video_id: int | None = None,
) -> EngagementItem:
    lang = detect_language(comment_text)
    intent = classify_intent(comment_text)
    reply = backend.draft_reply(
        comment_text=comment_text,
        intent=intent,
        language=lang,
        brand=brand,
        author=author,
    )
    return EngagementItem(
        platform=platform,
        video_id=video_id,
        author=author,
        comment_text=comment_text.strip(),
        detected_language=lang,
        intent=intent,
        suggested_reply=reply,
    )


def load_comments_from_file(path: Path) -> list[dict[str, str]]:
    """Load comments from CSV (platform,author,comment_text) or JSON list."""
    if path.suffix.lower() == ".json":
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, list):
            raise ValueError("JSON comments file must contain a list of objects.")
        return [
            {
                "platform": str(r.get("platform", "instagram")).lower(),
                "author": str(r.get("author", "")),
                "comment_text": str(r.get("comment_text") or r.get("text") or ""),
            }
            for r in raw
            if str(r.get("comment_text") or r.get("text") or "").strip()
        ]

    rows: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            text = (row.get("comment_text") or row.get("comment") or row.get("text") or "").strip()
            if not text:
                continue
            rows.append(
                {
                    "platform": (row.get("platform") or "instagram").strip().lower(),
                    "author": (row.get("author") or row.get("user") or "").strip(),
                    "comment_text": text,
                }
            )
    return rows
