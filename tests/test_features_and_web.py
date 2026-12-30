"""Tests for IST scheduler, .ics export, engagement classifier, analytics, and FastAPI studio."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

from social_agent.config import load_brand_config
from social_agent.engine.template_backend import TemplateBackend
from social_agent.features.analytics import summarize_analytics
from social_agent.features.engagement import build_engagement_item, classify_intent, detect_language
from social_agent.features.scheduler import build_ics_calendar, next_available_slot
from social_agent.store.models import (
    AnalyticsSnapshot,
    CommentIntent,
    Platform,
    PostDraft,
    PostStatus,
    VideoAsset,
)
from social_agent.web.app import create_app


def test_ist_scheduler_and_ics_export() -> None:
    brand = load_brand_config()
    now = datetime(2026, 12, 30, 12, 0, tzinfo=ZoneInfo("Asia/Kolkata"))  # Wednesday
    slot1 = next_available_slot(brand, set(), now=now)
    assert slot1 == "2026-12-31 19:30"  # Thursday 19:30 IST
    slot2 = next_available_slot(brand, {slot1}, now=now)
    assert slot2 == "2027-01-02 19:30"  # Saturday 19:30 IST

    draft = PostDraft(
        id=1,
        video_id=1,
        platform=Platform.INSTAGRAM,
        title="Sher Aur Khargosh",
        status=PostStatus.SCHEDULED_NATIVELY,
        scheduled_at_ist=slot1,
    )
    video = VideoAsset(
        id=1,
        sha256="x1",
        filename="a.mp4",
        rel_path="Export/a.mp4",
        folder="export",
        slug="a",
        title_hint="Sher Aur Khargosh",
    )
    ics = build_ics_calendar([draft], {1: video}, brand)
    assert "BEGIN:VCALENDAR" in ics
    assert "BEGIN:VEVENT" in ics
    assert "Sher Aur Khargosh" in ics


def test_engagement_language_and_intent() -> None:
    brand = load_brand_config()
    backend = TemplateBackend()
    assert detect_language("बहुत सुंदर कहानी थी!") == "hi"
    assert detect_language("Bahut mast kahani thi bhai!") == "hinglish"
    assert detect_language("Loved the animation!") == "en"

    assert classify_intent("Agli kahani Tenali Rama ki banao please") == CommentIntent.STORY_REQUEST
    assert classify_intent("Check my profile for free money crypto") == CommentIntent.SPAM

    item = build_engagement_item(
        Platform.INSTAGRAM,
        "Bahut acchi kahani thi, agli kahani banao!",
        backend,
        brand,
        author="@reader",
    )
    assert item.detected_language == "hinglish"
    assert item.intent == CommentIntent.STORY_REQUEST
    assert "@reader" in item.suggested_reply


def test_analytics_summary() -> None:
    video = VideoAsset(
        id=1,
        sha256="a",
        filename="a.mp4",
        rel_path="Export/a.mp4",
        folder="export",
        slug="a",
        title_hint="Sher Aur Khargosh",
    )
    snaps = [
        AnalyticsSnapshot(video_id=1, platform=Platform.INSTAGRAM, views=1000, likes=100, comments=10, shares=20, saves=30),
    ]
    summary = summarize_analytics(snaps, {1: video}, [])
    assert summary["total_views"] == 1000
    assert summary["avg_engagement_rate"] == 16.0
    assert "Sher Aur Khargosh" in str(summary["hint"])


def test_web_api_flow(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("REEL_AGENT_ROOT", str(tmp_path))
    (tmp_path / "Export").mkdir()
    (tmp_path / "Raw video").mkdir()
    (tmp_path / "Style reference").mkdir()
    (tmp_path / "Export" / "Panchatantra_Sher_Aur_Khargosh_Hindi.mp4").write_bytes(b"fake-mp4-bytes")

    client = TestClient(create_app())
    assert client.get("/").status_code == 200
    scan_res = client.post("/api/scan")
    assert scan_res.status_code == 200
    assert scan_res.json()["counts"]["export_videos"] == 1

    videos = client.get("/api/videos?folder=export").json()
    vid_id = videos[0]["id"]

    drafts_res = client.post(f"/api/videos/{vid_id}/drafts", json={})
    assert drafts_res.status_code == 200
    draft_id = drafts_res.json()["drafts"][0]["id"]

    sched_res = client.post(f"/api/drafts/{draft_id}/schedule", json={})
    assert sched_res.status_code == 200
    assert sched_res.json()["status"] == "scheduled_natively"

    ics_res = client.get("/api/calendar.ics")
    assert ics_res.status_code == 200
    assert "BEGIN:VCALENDAR" in ics_res.text

    eng_res = client.post("/api/engagement", json={"comment_text": "Loved it!", "platform": "instagram"})
    assert eng_res.status_code == 200

    idea_res = client.post("/api/ideas", json={"title": "चालाक लोमड़ी"})
    assert idea_res.status_code == 200

    m_res = client.post("/api/analytics", json={"video_id": vid_id, "views": 500, "likes": 50})
    assert m_res.status_code == 200
    assert client.get("/api/analytics").json()["summary"]["total_views"] == 500
