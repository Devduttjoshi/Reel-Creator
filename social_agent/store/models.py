"""Pydantic domain models for videos, drafts, engagement, and analytics."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class PostStatus(StrEnum):
    DISCOVERED = "discovered"
    INSPECTED = "inspected"
    DRAFTED = "drafted"
    READY_TO_POST = "ready_to_post"
    SCHEDULED_NATIVELY = "scheduled_natively"
    PUBLISHED = "published"


class Platform(StrEnum):
    INSTAGRAM = "instagram"
    YOUTUBE = "youtube"
    X = "x"
    LINKEDIN = "linkedin"


class CommentIntent(StrEnum):
    PRAISE = "praise"
    QUESTION = "question"
    STORY_REQUEST = "story_request"
    CRITIQUE = "critique"
    SPAM = "spam"


class ValidationIssue(BaseModel):
    platform: str
    severity: str  # "info", "warning", "error"
    message: str


class VideoSpecs(BaseModel):
    duration_seconds: float = 0.0
    width: int = 0
    height: int = 0
    fps: float = 0.0
    video_codec: str = ""
    audio_codec: str = ""
    has_audio: bool = False
    file_size_bytes: int = 0
    aspect_ratio: str = ""
    is_vertical: bool = False


class CoverCandidate(BaseModel):
    index: int
    timestamp_seconds: float
    path: str


class VideoAsset(BaseModel):
    id: int | None = None
    sha256: str
    filename: str
    rel_path: str
    folder: str  # "export" | "raw"
    slug: str
    series_hint: str = ""
    title_hint: str = ""
    language_hint: str = "hi"
    status: PostStatus = PostStatus.DISCOVERED
    specs: VideoSpecs = Field(default_factory=VideoSpecs)
    issues: list[ValidationIssue] = Field(default_factory=list)
    cover_candidates: list[CoverCandidate] = Field(default_factory=list)
    cover_path: str | None = None
    transcript: str = ""
    created_at: str = ""
    updated_at: str = ""


class StyleReferenceItem(BaseModel):
    id: int | None = None
    filename: str
    rel_path: str
    kind: str  # "text" | "image" | "video" | "other"
    notes: str = ""
    updated_at: str = ""


class CaptionVariants(BaseModel):
    hi: str = ""
    hinglish: str = ""
    en: str = ""


class PostDraft(BaseModel):
    id: int | None = None
    video_id: int
    platform: Platform
    backend_used: str = "template"
    title: str = ""
    hooks: list[str] = Field(default_factory=list)
    captions: CaptionVariants = Field(default_factory=CaptionVariants)
    active_language: str = "hi"
    hashtags: list[str] = Field(default_factory=list)
    first_comment: str = ""
    cover_text: str = ""
    cover_subtitle: str = ""
    suggested_frame_index: int = 1
    made_for_kids_review_needed: bool = False
    made_for_kids: bool | None = None
    validation_notes: list[str] = Field(default_factory=list)
    status: PostStatus = PostStatus.DRAFTED
    scheduled_at_ist: str | None = None
    published_at_ist: str | None = None
    published_url: str | None = None
    created_at: str = ""
    updated_at: str = ""

    def active_caption(self) -> str:
        text = getattr(self.captions, self.active_language, "") or self.captions.hi
        return text or self.captions.hinglish or self.captions.en


class EngagementItem(BaseModel):
    id: int | None = None
    platform: Platform
    video_id: int | None = None
    author: str = ""
    comment_text: str
    detected_language: str = "en"
    intent: CommentIntent = CommentIntent.PRAISE
    suggested_reply: str = ""
    replied: bool = False
    created_at: str = ""


class AnalyticsSnapshot(BaseModel):
    id: int | None = None
    draft_id: int | None = None
    video_id: int
    platform: Platform
    recorded_at: str = Field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    avg_watch_seconds: float = 0.0
    notes: str = ""


class StoryIdea(BaseModel):
    id: int | None = None
    title: str
    series: str = "Panchatantra"
    moral: str = ""
    language: str = "hi"
    status: str = "backlog"  # backlog | scripting | exported
    notes: str = ""
    created_at: str = ""
