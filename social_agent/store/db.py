"""SQLite repository (WAL mode) for videos, drafts, engagement, analytics, and ideas."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from social_agent.store.models import (
    AnalyticsSnapshot,
    CaptionVariants,
    CommentIntent,
    CoverCandidate,
    EngagementItem,
    Platform,
    PostDraft,
    PostStatus,
    StoryIdea,
    StyleReferenceItem,
    ValidationIssue,
    VideoAsset,
    VideoSpecs,
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256 TEXT NOT NULL UNIQUE,
    filename TEXT NOT NULL,
    rel_path TEXT NOT NULL,
    folder TEXT NOT NULL,
    slug TEXT NOT NULL,
    series_hint TEXT DEFAULT '',
    title_hint TEXT DEFAULT '',
    language_hint TEXT DEFAULT 'hi',
    status TEXT NOT NULL DEFAULT 'discovered',
    specs_json TEXT NOT NULL DEFAULT '{}',
    issues_json TEXT NOT NULL DEFAULT '[]',
    cover_candidates_json TEXT NOT NULL DEFAULT '[]',
    cover_path TEXT,
    transcript TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS style_references (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    filename TEXT NOT NULL,
    rel_path TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL,
    notes TEXT DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS drafts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    platform TEXT NOT NULL,
    backend_used TEXT NOT NULL DEFAULT 'template',
    title TEXT DEFAULT '',
    hooks_json TEXT NOT NULL DEFAULT '[]',
    captions_json TEXT NOT NULL DEFAULT '{}',
    active_language TEXT NOT NULL DEFAULT 'hi',
    hashtags_json TEXT NOT NULL DEFAULT '[]',
    first_comment TEXT DEFAULT '',
    cover_text TEXT DEFAULT '',
    cover_subtitle TEXT DEFAULT '',
    suggested_frame_index INTEGER DEFAULT 1,
    made_for_kids_review_needed INTEGER DEFAULT 0,
    made_for_kids INTEGER,
    validation_notes_json TEXT NOT NULL DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'drafted',
    scheduled_at_ist TEXT,
    published_at_ist TEXT,
    published_url TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(video_id, platform)
);

CREATE TABLE IF NOT EXISTS hashtag_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL,
    platform TEXT NOT NULL,
    hashtag TEXT NOT NULL,
    used_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS engagement_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    platform TEXT NOT NULL,
    video_id INTEGER REFERENCES videos(id) ON DELETE SET NULL,
    author TEXT DEFAULT '',
    comment_text TEXT NOT NULL,
    detected_language TEXT DEFAULT 'en',
    intent TEXT NOT NULL DEFAULT 'praise',
    suggested_reply TEXT DEFAULT '',
    replied INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analytics_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    draft_id INTEGER REFERENCES drafts(id) ON DELETE SET NULL,
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    platform TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    views INTEGER DEFAULT 0,
    likes INTEGER DEFAULT 0,
    comments INTEGER DEFAULT 0,
    shares INTEGER DEFAULT 0,
    saves INTEGER DEFAULT 0,
    avg_watch_seconds REAL DEFAULT 0.0,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS story_ideas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    series TEXT DEFAULT 'Panchatantra',
    moral TEXT DEFAULT '',
    language TEXT DEFAULT 'hi',
    status TEXT DEFAULT 'backlog',
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
"""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Database:
    """Thin SQLite repository with WAL mode enabled."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            existing = conn.execute("SELECT COUNT(*) FROM schema_version").fetchone()[0]
            if existing == 0:
                conn.execute("INSERT INTO schema_version (version) VALUES (1)")

    # ── Videos ───────────────────────────────────────────────────────────────

    def _row_to_video(self, row: sqlite3.Row) -> VideoAsset:
        return VideoAsset(
            id=row["id"],
            sha256=row["sha256"],
            filename=row["filename"],
            rel_path=row["rel_path"],
            folder=row["folder"],
            slug=row["slug"],
            series_hint=row["series_hint"] or "",
            title_hint=row["title_hint"] or "",
            language_hint=row["language_hint"] or "hi",
            status=PostStatus(row["status"]),
            specs=VideoSpecs.model_validate_json(row["specs_json"] or "{}"),
            issues=[ValidationIssue.model_validate(i) for i in json.loads(row["issues_json"] or "[]")],
            cover_candidates=[
                CoverCandidate.model_validate(c)
                for c in json.loads(row["cover_candidates_json"] or "[]")
            ],
            cover_path=row["cover_path"],
            transcript=row["transcript"] or "",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def upsert_video(self, video: VideoAsset) -> VideoAsset:
        now = _now_iso()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT id, created_at, cover_path, transcript, status FROM videos WHERE sha256 = ?",
                (video.sha256,),
            ).fetchone()
            if existing:
                cover_path = video.cover_path if video.cover_path is not None else existing["cover_path"]
                transcript = video.transcript if video.transcript else (existing["transcript"] or "")
                # Preserve higher workflow statuses unless explicitly changed elsewhere
                status = existing["status"]
                if status == PostStatus.DISCOVERED.value and video.status != PostStatus.DISCOVERED:
                    status = video.status.value
                conn.execute(
                    """
                    UPDATE videos SET
                        filename=?, rel_path=?, folder=?, slug=?,
                        series_hint=?, title_hint=?, language_hint=?,
                        status=?, specs_json=?, issues_json=?,
                        cover_candidates_json=?, cover_path=?, transcript=?, updated_at=?
                    WHERE id=?
                    """,
                    (
                        video.filename,
                        video.rel_path,
                        video.folder,
                        video.slug,
                        video.series_hint,
                        video.title_hint,
                        video.language_hint,
                        status,
                        video.specs.model_dump_json(),
                        json.dumps([i.model_dump() for i in video.issues], ensure_ascii=False),
                        json.dumps([c.model_dump() for c in video.cover_candidates], ensure_ascii=False),
                        cover_path,
                        transcript,
                        now,
                        existing["id"],
                    ),
                )
                row = conn.execute("SELECT * FROM videos WHERE id = ?", (existing["id"],)).fetchone()
                return self._row_to_video(row)

            cur = conn.execute(
                """
                INSERT INTO videos (
                    sha256, filename, rel_path, folder, slug,
                    series_hint, title_hint, language_hint, status,
                    specs_json, issues_json, cover_candidates_json,
                    cover_path, transcript, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    video.sha256,
                    video.filename,
                    video.rel_path,
                    video.folder,
                    video.slug,
                    video.series_hint,
                    video.title_hint,
                    video.language_hint,
                    video.status.value,
                    video.specs.model_dump_json(),
                    json.dumps([i.model_dump() for i in video.issues], ensure_ascii=False),
                    json.dumps([c.model_dump() for c in video.cover_candidates], ensure_ascii=False),
                    video.cover_path,
                    video.transcript,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM videos WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_video(row)

    def get_video(self, video_id: int) -> VideoAsset | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM videos WHERE id = ?", (video_id,)).fetchone()
            return self._row_to_video(row) if row else None

    def get_video_by_slug(self, slug: str) -> VideoAsset | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM videos WHERE slug = ?", (slug,)).fetchone()
            return self._row_to_video(row) if row else None

    def list_videos(self, folder: str | None = None) -> list[VideoAsset]:
        with self.connect() as conn:
            if folder:
                rows = conn.execute(
                    "SELECT * FROM videos WHERE folder = ? ORDER BY id DESC", (folder,)
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM videos ORDER BY folder ASC, id DESC").fetchall()
            return [self._row_to_video(r) for r in rows]

    def update_video_cover(self, video_id: int, cover_path: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE videos SET cover_path = ?, updated_at = ? WHERE id = ?",
                (cover_path, _now_iso(), video_id),
            )

    def update_video_transcript(self, video_id: int, transcript: str) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE videos SET transcript = ?, updated_at = ? WHERE id = ?",
                (transcript, _now_iso(), video_id),
            )

    def update_video_status(self, video_id: int, status: PostStatus) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE videos SET status = ?, updated_at = ? WHERE id = ?",
                (status.value, _now_iso(), video_id),
            )

    # ── Style references ─────────────────────────────────────────────────────

    def upsert_style_reference(self, item: StyleReferenceItem) -> StyleReferenceItem:
        now = _now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO style_references (filename, rel_path, kind, notes, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(rel_path) DO UPDATE SET
                    filename=excluded.filename,
                    kind=excluded.kind,
                    notes=excluded.notes,
                    updated_at=excluded.updated_at
                """,
                (item.filename, item.rel_path, item.kind, item.notes, now),
            )
            row = conn.execute(
                "SELECT * FROM style_references WHERE rel_path = ?", (item.rel_path,)
            ).fetchone()
            return StyleReferenceItem(
                id=row["id"],
                filename=row["filename"],
                rel_path=row["rel_path"],
                kind=row["kind"],
                notes=row["notes"] or "",
                updated_at=row["updated_at"],
            )

    def list_style_references(self) -> list[StyleReferenceItem]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM style_references ORDER BY filename ASC").fetchall()
            return [
                StyleReferenceItem(
                    id=r["id"],
                    filename=r["filename"],
                    rel_path=r["rel_path"],
                    kind=r["kind"],
                    notes=r["notes"] or "",
                    updated_at=r["updated_at"],
                )
                for r in rows
            ]

    # ── Drafts ───────────────────────────────────────────────────────────────

    def _row_to_draft(self, row: sqlite3.Row) -> PostDraft:
        mfk_val = row["made_for_kids"]
        return PostDraft(
            id=row["id"],
            video_id=row["video_id"],
            platform=Platform(row["platform"]),
            backend_used=row["backend_used"],
            title=row["title"] or "",
            hooks=json.loads(row["hooks_json"] or "[]"),
            captions=CaptionVariants.model_validate_json(row["captions_json"] or "{}"),
            active_language=row["active_language"] or "hi",
            hashtags=json.loads(row["hashtags_json"] or "[]"),
            first_comment=row["first_comment"] or "",
            cover_text=row["cover_text"] or "",
            cover_subtitle=row["cover_subtitle"] or "",
            suggested_frame_index=row["suggested_frame_index"] or 1,
            made_for_kids_review_needed=bool(row["made_for_kids_review_needed"]),
            made_for_kids=None if mfk_val is None else bool(mfk_val),
            validation_notes=json.loads(row["validation_notes_json"] or "[]"),
            status=PostStatus(row["status"]),
            scheduled_at_ist=row["scheduled_at_ist"],
            published_at_ist=row["published_at_ist"],
            published_url=row["published_url"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    def upsert_draft(self, draft: PostDraft) -> PostDraft:
        now = _now_iso()
        mfk = None if draft.made_for_kids is None else int(draft.made_for_kids)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO drafts (
                    video_id, platform, backend_used, title, hooks_json,
                    captions_json, active_language, hashtags_json, first_comment,
                    cover_text, cover_subtitle, suggested_frame_index,
                    made_for_kids_review_needed, made_for_kids,
                    validation_notes_json, status, scheduled_at_ist,
                    published_at_ist, published_url, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(video_id, platform) DO UPDATE SET
                    backend_used=excluded.backend_used,
                    title=excluded.title,
                    hooks_json=excluded.hooks_json,
                    captions_json=excluded.captions_json,
                    active_language=excluded.active_language,
                    hashtags_json=excluded.hashtags_json,
                    first_comment=excluded.first_comment,
                    cover_text=excluded.cover_text,
                    cover_subtitle=excluded.cover_subtitle,
                    suggested_frame_index=excluded.suggested_frame_index,
                    made_for_kids_review_needed=excluded.made_for_kids_review_needed,
                    made_for_kids=COALESCE(excluded.made_for_kids, drafts.made_for_kids),
                    validation_notes_json=excluded.validation_notes_json,
                    status=CASE
                        WHEN drafts.status IN ('published', 'scheduled_natively') THEN drafts.status
                        ELSE excluded.status
                    END,
                    updated_at=excluded.updated_at
                """,
                (
                    draft.video_id,
                    draft.platform.value,
                    draft.backend_used,
                    draft.title,
                    json.dumps(draft.hooks, ensure_ascii=False),
                    draft.captions.model_dump_json(),
                    draft.active_language,
                    json.dumps(draft.hashtags, ensure_ascii=False),
                    draft.first_comment,
                    draft.cover_text,
                    draft.cover_subtitle,
                    draft.suggested_frame_index,
                    int(draft.made_for_kids_review_needed),
                    mfk,
                    json.dumps(draft.validation_notes, ensure_ascii=False),
                    draft.status.value,
                    draft.scheduled_at_ist,
                    draft.published_at_ist,
                    draft.published_url,
                    now,
                    now,
                ),
            )
            # Track hashtag usage for rotation
            for tag in draft.hashtags:
                conn.execute(
                    "INSERT INTO hashtag_history (video_id, platform, hashtag, used_at) VALUES (?, ?, ?, ?)",
                    (draft.video_id, draft.platform.value, tag.lower(), now),
                )
            conn.execute(
                """
                UPDATE videos SET status = CASE
                    WHEN status IN ('discovered', 'inspected') THEN 'drafted'
                    ELSE status
                END, updated_at = ?
                WHERE id = ?
                """,
                (now, draft.video_id),
            )
            row = conn.execute(
                "SELECT * FROM drafts WHERE video_id = ? AND platform = ?",
                (draft.video_id, draft.platform.value),
            ).fetchone()
            return self._row_to_draft(row)

    def get_draft(self, draft_id: int) -> PostDraft | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            return self._row_to_draft(row) if row else None

    def list_drafts(
        self,
        video_id: int | None = None,
        status: PostStatus | None = None,
    ) -> list[PostDraft]:
        clauses: list[str] = []
        params: list[object] = []
        if video_id is not None:
            clauses.append("video_id = ?")
            params.append(video_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM drafts {where} ORDER BY COALESCE(scheduled_at_ist, '9999'), id ASC",
                params,
            ).fetchall()
            return [self._row_to_draft(r) for r in rows]

    def update_draft_fields(self, draft_id: int, **fields: object) -> PostDraft | None:
        allowed = {
            "title",
            "active_language",
            "first_comment",
            "cover_text",
            "cover_subtitle",
            "status",
            "scheduled_at_ist",
            "published_at_ist",
            "published_url",
            "made_for_kids",
            "suggested_frame_index",
        }
        updates: dict[str, object] = {}
        for key, value in fields.items():
            if key in allowed:
                if key == "status" and isinstance(value, PostStatus):
                    updates[key] = value.value
                elif key == "made_for_kids" and value is not None:
                    updates[key] = int(bool(value))
                else:
                    updates[key] = value
            elif key == "captions" and isinstance(value, (CaptionVariants, dict)):
                cap = value if isinstance(value, CaptionVariants) else CaptionVariants.model_validate(value)
                updates["captions_json"] = cap.model_dump_json()
            elif key == "hashtags" and isinstance(value, list):
                updates["hashtags_json"] = json.dumps(value, ensure_ascii=False)
            elif key == "hooks" and isinstance(value, list):
                updates["hooks_json"] = json.dumps(value, ensure_ascii=False)
            elif key == "validation_notes" and isinstance(value, list):
                updates["validation_notes_json"] = json.dumps(value, ensure_ascii=False)

        if not updates:
            return self.get_draft(draft_id)

        updates["updated_at"] = _now_iso()
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        with self.connect() as conn:
            conn.execute(
                f"UPDATE drafts SET {set_clause} WHERE id = ?",
                [*updates.values(), draft_id],
            )
            row = conn.execute("SELECT * FROM drafts WHERE id = ?", (draft_id,)).fetchone()
            return self._row_to_draft(row) if row else None

    def get_recent_hashtags(self, platform: str, exclude_video_id: int | None = None, limit: int = 30) -> set[str]:
        with self.connect() as conn:
            if exclude_video_id is not None:
                rows = conn.execute(
                    """
                    SELECT DISTINCT hashtag FROM hashtag_history
                    WHERE platform = ? AND video_id != ?
                    ORDER BY id DESC LIMIT ?
                    """,
                    (platform, exclude_video_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT DISTINCT hashtag FROM hashtag_history WHERE platform = ? ORDER BY id DESC LIMIT ?",
                    (platform, limit),
                ).fetchall()
            return {r["hashtag"].lower() for r in rows}

    def list_scheduled_slots(self, exclude_draft_id: int | None = None) -> set[str]:
        with self.connect() as conn:
            if exclude_draft_id is not None:
                rows = conn.execute(
                    "SELECT scheduled_at_ist FROM drafts WHERE scheduled_at_ist IS NOT NULL AND id != ?",
                    (exclude_draft_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT scheduled_at_ist FROM drafts WHERE scheduled_at_ist IS NOT NULL"
                ).fetchall()
            return {r["scheduled_at_ist"] for r in rows if r["scheduled_at_ist"]}

    # ── Engagement ───────────────────────────────────────────────────────────

    def add_engagement_item(self, item: EngagementItem) -> EngagementItem:
        now = _now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO engagement_items (
                    platform, video_id, author, comment_text,
                    detected_language, intent, suggested_reply, replied, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.platform.value,
                    item.video_id,
                    item.author,
                    item.comment_text,
                    item.detected_language,
                    item.intent.value,
                    item.suggested_reply,
                    int(item.replied),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM engagement_items WHERE id = ?", (cur.lastrowid,)).fetchone()
            return self._row_to_engagement(row)

    def _row_to_engagement(self, row: sqlite3.Row) -> EngagementItem:
        return EngagementItem(
            id=row["id"],
            platform=Platform(row["platform"]),
            video_id=row["video_id"],
            author=row["author"] or "",
            comment_text=row["comment_text"],
            detected_language=row["detected_language"] or "en",
            intent=CommentIntent(row["intent"]),
            suggested_reply=row["suggested_reply"] or "",
            replied=bool(row["replied"]),
            created_at=row["created_at"],
        )

    def list_engagement_items(self, only_pending: bool = False) -> list[EngagementItem]:
        with self.connect() as conn:
            if only_pending:
                rows = conn.execute(
                    "SELECT * FROM engagement_items WHERE replied = 0 ORDER BY id DESC"
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM engagement_items ORDER BY id DESC").fetchall()
            return [self._row_to_engagement(r) for r in rows]

    def mark_engagement_replied(self, item_id: int, reply_text: str | None = None) -> EngagementItem | None:
        with self.connect() as conn:
            if reply_text is not None:
                conn.execute(
                    "UPDATE engagement_items SET replied = 1, suggested_reply = ? WHERE id = ?",
                    (reply_text, item_id),
                )
            else:
                conn.execute("UPDATE engagement_items SET replied = 1 WHERE id = ?", (item_id,))
            row = conn.execute("SELECT * FROM engagement_items WHERE id = ?", (item_id,)).fetchone()
            return self._row_to_engagement(row) if row else None

    # ── Analytics ────────────────────────────────────────────────────────────

    def add_analytics(self, snap: AnalyticsSnapshot) -> AnalyticsSnapshot:
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO analytics_snapshots (
                    draft_id, video_id, platform, recorded_at,
                    views, likes, comments, shares, saves, avg_watch_seconds, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snap.draft_id,
                    snap.video_id,
                    snap.platform.value,
                    snap.recorded_at,
                    snap.views,
                    snap.likes,
                    snap.comments,
                    snap.shares,
                    snap.saves,
                    snap.avg_watch_seconds,
                    snap.notes,
                ),
            )
            row = conn.execute(
                "SELECT * FROM analytics_snapshots WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return self._row_to_analytics(row)

    def _row_to_analytics(self, row: sqlite3.Row) -> AnalyticsSnapshot:
        return AnalyticsSnapshot(
            id=row["id"],
            draft_id=row["draft_id"],
            video_id=row["video_id"],
            platform=Platform(row["platform"]),
            recorded_at=row["recorded_at"],
            views=row["views"] or 0,
            likes=row["likes"] or 0,
            comments=row["comments"] or 0,
            shares=row["shares"] or 0,
            saves=row["saves"] or 0,
            avg_watch_seconds=row["avg_watch_seconds"] or 0.0,
            notes=row["notes"] or "",
        )

    def list_analytics(self, video_id: int | None = None) -> list[AnalyticsSnapshot]:
        with self.connect() as conn:
            if video_id is not None:
                rows = conn.execute(
                    "SELECT * FROM analytics_snapshots WHERE video_id = ? ORDER BY recorded_at DESC",
                    (video_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM analytics_snapshots ORDER BY recorded_at DESC"
                ).fetchall()
            return [self._row_to_analytics(r) for r in rows]

    # ── Story ideas backlog ──────────────────────────────────────────────────

    def add_idea(self, idea: StoryIdea) -> StoryIdea:
        now = _now_iso()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO story_ideas (title, series, moral, language, status, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (idea.title, idea.series, idea.moral, idea.language, idea.status, idea.notes, now),
            )
            row = conn.execute("SELECT * FROM story_ideas WHERE id = ?", (cur.lastrowid,)).fetchone()
            return StoryIdea(
                id=row["id"],
                title=row["title"],
                series=row["series"] or "",
                moral=row["moral"] or "",
                language=row["language"] or "hi",
                status=row["status"] or "backlog",
                notes=row["notes"] or "",
                created_at=row["created_at"],
            )

    def list_ideas(self) -> list[StoryIdea]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM story_ideas ORDER BY id DESC").fetchall()
            return [
                StoryIdea(
                    id=r["id"],
                    title=r["title"],
                    series=r["series"] or "",
                    moral=r["moral"] or "",
                    language=r["language"] or "hi",
                    status=r["status"] or "backlog",
                    notes=r["notes"] or "",
                    created_at=r["created_at"],
                )
                for r in rows
            ]
