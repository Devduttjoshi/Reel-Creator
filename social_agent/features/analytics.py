"""Local analytics logging, CSV import, and performance insight summary."""

from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from social_agent.store.models import AnalyticsSnapshot, Platform, PostDraft, VideoAsset


def import_metrics_csv(path: Path, default_video_id: int) -> list[AnalyticsSnapshot]:
    """Import manually exported metrics CSV (platform,video_id,views,likes,comments,shares,saves,avg_watch_seconds)."""
    snaps: list[AnalyticsSnapshot] = []
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            plat_raw = (row.get("platform") or "instagram").strip().lower()
            platform = Platform(plat_raw) if plat_raw in {p.value for p in Platform} else Platform.INSTAGRAM
            vid = int(row["video_id"]) if row.get("video_id") else default_video_id
            snaps.append(
                AnalyticsSnapshot(
                    video_id=vid,
                    platform=platform,
                    views=int(row.get("views") or 0),
                    likes=int(row.get("likes") or 0),
                    comments=int(row.get("comments") or 0),
                    shares=int(row.get("shares") or 0),
                    saves=int(row.get("saves") or 0),
                    avg_watch_seconds=float(row.get("avg_watch_seconds") or 0.0),
                    notes=(row.get("notes") or "").strip(),
                )
            )
    return snaps


def summarize_analytics(
    snapshots: list[AnalyticsSnapshot],
    videos_by_id: dict[int, VideoAsset],
    drafts: list[PostDraft],
) -> dict[str, object]:
    """Compute totals, engagement rate, top platform, and a short prompt insight hint."""
    if not snapshots:
        return {
            "total_snapshots": 0,
            "total_views": 0,
            "total_likes": 0,
            "total_comments": 0,
            "total_shares": 0,
            "total_saves": 0,
            "avg_engagement_rate": 0.0,
            "by_platform": {},
            "top_video": None,
            "hint": "",
        }

    # Use latest snapshot per (video_id, platform) so repeated logs don't double-count
    latest: dict[tuple[int, str], AnalyticsSnapshot] = {}
    for snap in sorted(snapshots, key=lambda s: s.recorded_at):
        latest[(snap.video_id, snap.platform.value)] = snap

    items = list(latest.values())
    total_views = sum(s.views for s in items)
    total_likes = sum(s.likes for s in items)
    total_comments = sum(s.comments for s in items)
    total_shares = sum(s.shares for s in items)
    total_saves = sum(s.saves for s in items)
    total_eng = total_likes + total_comments + total_shares + total_saves
    eng_rate = round((total_eng / total_views) * 100, 2) if total_views > 0 else 0.0

    by_plat: dict[str, dict[str, float | int]] = defaultdict(
        lambda: {"posts": 0, "views": 0, "likes": 0, "shares": 0, "saves": 0, "comments": 0}
    )
    for s in items:
        bucket = by_plat[s.platform.value]
        bucket["posts"] = int(bucket["posts"]) + 1
        bucket["views"] = int(bucket["views"]) + s.views
        bucket["likes"] = int(bucket["likes"]) + s.likes
        bucket["comments"] = int(bucket["comments"]) + s.comments
        bucket["shares"] = int(bucket["shares"]) + s.shares
        bucket["saves"] = int(bucket["saves"]) + s.saves

    top = max(items, key=lambda s: (s.views, s.shares + s.saves))
    top_video_obj = videos_by_id.get(top.video_id)
    top_title = top_video_obj.title_hint if top_video_obj else f"Video #{top.video_id}"

    # Check if top draft has a scheduled IST window
    top_draft = next(
        (d for d in drafts if d.video_id == top.video_id and d.platform == top.platform), None
    )
    slot_note = f" (slot {top_draft.scheduled_at_ist} IST)" if top_draft and top_draft.scheduled_at_ist else ""
    hint = (
        f"Top performer so far: '{top_title}' on {top.platform.value} with {top.views:,} views "
        f"and {top.shares + top.saves:,} shares+saves{slot_note}."
    )

    return {
        "total_snapshots": len(items),
        "total_views": total_views,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "total_shares": total_shares,
        "total_saves": total_saves,
        "avg_engagement_rate": eng_rate,
        "by_platform": dict(by_plat),
        "top_video": {"video_id": top.video_id, "title": top_title, "platform": top.platform.value, "views": top.views},
        "hint": hint,
    }
