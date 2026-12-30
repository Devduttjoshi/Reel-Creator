"""IST (Asia/Kolkata) posting slot allocation and free .ics calendar export."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from social_agent.config import BrandConfig
from social_agent.store.models import PostDraft, VideoAsset

WEEKDAY_MAP = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


def next_available_slot(
    brand: BrandConfig,
    taken_slots: set[str],
    now: datetime | None = None,
) -> str:
    """Find the next open posting window in the configured timezone (YYYY-MM-DD HH:MM)."""
    tz = ZoneInfo(brand.timezone or "Asia/Kolkata")
    ref = (now or datetime.now(tz)).astimezone(tz)
    windows = brand.posting_windows

    if not windows:
        candidate = (ref + timedelta(days=1)).replace(hour=19, minute=30, second=0, microsecond=0)
        return candidate.strftime("%Y-%m-%d %H:%M")

    # Search forward up to 90 days
    for day_offset in range(0, 90):
        day_dt = ref + timedelta(days=day_offset)
        day_name = day_dt.weekday()
        matching = [
            w for w in windows if WEEKDAY_MAP.get(w.day.strip().lower()) == day_name
        ]
        for window in sorted(matching, key=lambda w: w.time):
            hh, mm = (int(part) for part in window.time.split(":", 1))
            slot_dt = day_dt.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if slot_dt <= ref + timedelta(minutes=15):
                continue
            formatted = slot_dt.strftime("%Y-%m-%d %H:%M")
            if formatted not in taken_slots:
                return formatted

    fallback = (ref + timedelta(days=1)).replace(hour=19, minute=30, second=0, microsecond=0)
    return fallback.strftime("%Y-%m-%d %H:%M")


def normalize_slot_string(slot: str) -> str:
    """Validate and normalize YYYY-MM-DD HH:MM."""
    parsed = datetime.strptime(slot.strip(), "%Y-%m-%d %H:%M")
    return parsed.strftime("%Y-%m-%d %H:%M")


def _ics_escape(text: str) -> str:
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def build_ics_calendar(
    drafts: list[PostDraft],
    videos_by_id: dict[int, VideoAsset],
    brand: BrandConfig,
) -> str:
    """Build an RFC 5545 .ics calendar file for free phone/Google Calendar reminders."""
    tz_name = brand.timezone or "Asia/Kolkata"
    tz = ZoneInfo(tz_name)
    now_utc = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Reel-Creator//Social Media Agent//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{_ics_escape(brand.brand_name)} Content Calendar",
        f"X-WR-TIMEZONE:{tz_name}",
    ]

    for draft in drafts:
        if not draft.scheduled_at_ist:
            continue
        try:
            local_start = datetime.strptime(draft.scheduled_at_ist, "%Y-%m-%d %H:%M").replace(tzinfo=tz)
        except ValueError:
            continue
        start_utc = local_start.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        end_utc = (local_start + timedelta(minutes=20)).astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
        video = videos_by_id.get(draft.video_id)
        vid_label = video.rel_path if video else f"video_id={draft.video_id}"
        summary = f"Post {draft.platform.value.upper()}: {draft.title or (video.title_hint if video else 'Reel')}"
        desc = (
            f"File: {vid_label}\\n"
            f"Status: {draft.status.value}\\n"
            f"Caption ({draft.active_language}): {draft.active_caption()[:400]}"
        )
        uid = f"reel-agent-draft-{draft.id}-{draft.platform.value}@reel-creator.local"
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{now_utc}",
                f"DTSTART:{start_utc}",
                f"DTEND:{end_utc}",
                f"SUMMARY:{_ics_escape(summary)}",
                f"DESCRIPTION:{_ics_escape(desc).replace('\\\\n', '\\n')}",
                "BEGIN:VALARM",
                "TRIGGER:-PT30M",
                "ACTION:DISPLAY",
                f"DESCRIPTION:Ready to post {_ics_escape(summary)}",
                "END:VALARM",
                "END:VEVENT",
            ]
        )

    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def export_ics_file(
    output_path: Path,
    drafts: list[PostDraft],
    videos_by_id: dict[int, VideoAsset],
    brand: BrandConfig,
) -> Path:
    content = build_ics_calendar(drafts, videos_by_id, brand)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")
    return output_path
