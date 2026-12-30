"""Unit tests for SQLite store, deduplication, and hashtag rotation."""

from __future__ import annotations

from pathlib import Path

from social_agent.store.db import Database
from social_agent.store.models import (
    CaptionVariants,
    Platform,
    PostDraft,
    PostStatus,
    StoryIdea,
    VideoAsset,
)


def test_video_upsert_dedup_and_draft_lifecycle(tmp_path: Path) -> None:
    db = Database(tmp_path / "test.db")
    v1 = db.upsert_video(
        VideoAsset(
            sha256="abc123",
            filename="Panchatantra_Sher_Aur_Khargosh_Hindi.mp4",
            rel_path="Export/Panchatantra_Sher_Aur_Khargosh_Hindi.mp4",
            folder="export",
            slug="panchatantra_sher_aur_khargosh_hindi",
            series_hint="Panchatantra",
            title_hint="Sher Aur Khargosh",
            language_hint="hi",
            status=PostStatus.INSPECTED,
        )
    )
    assert v1.id is not None

    # Upserting same sha256 updates in place without creating duplicates
    v2 = db.upsert_video(
        VideoAsset(
            sha256="abc123",
            filename="Panchatantra_Sher_Aur_Khargosh_Hindi.mp4",
            rel_path="Export/Panchatantra_Sher_Aur_Khargosh_Hindi.mp4",
            folder="export",
            slug="panchatantra_sher_aur_khargosh_hindi",
            status=PostStatus.DISCOVERED,
        )
    )
    assert v2.id == v1.id
    assert v2.status == PostStatus.INSPECTED
    assert len(db.list_videos()) == 1

    draft = db.upsert_draft(
        PostDraft(
            video_id=v1.id,
            platform=Platform.INSTAGRAM,
            title="शेर और खरगोश",
            captions=CaptionVariants(hi="हिंदी कैप्शन", hinglish="Hinglish", en="English"),
            hashtags=["#Panchatantra", "#ReelsIndia"],
        )
    )
    assert draft.id is not None
    assert "#panchatantra" in db.get_recent_hashtags("instagram")

    updated = db.update_draft_fields(
        draft.id, status=PostStatus.SCHEDULED_NATIVELY, scheduled_at_ist="2026-12-31 19:30"
    )
    assert updated is not None
    assert updated.status == PostStatus.SCHEDULED_NATIVELY
    assert "2026-12-31 19:30" in db.list_scheduled_slots()

    idea = db.add_idea(StoryIdea(title="चालाक लोमड़ी", moral="Be wise"))
    assert idea.id is not None
    assert len(db.list_ideas()) == 1
