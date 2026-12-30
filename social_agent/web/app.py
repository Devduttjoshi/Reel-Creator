"""FastAPI local Publish Studio dashboard (100% free, zero-API-key)."""

from __future__ import annotations

import mimetypes
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from social_agent.config import AppPaths, BrandConfig, ensure_dirs, get_paths, load_brand_config
from social_agent.engine.bundler import get_backend, write_export_bundle
from social_agent.engine.ollama_backend import OllamaUnavailableError
from social_agent.engine.prompt_bridge import build_web_ai_prompt, parse_ai_response_to_drafts
from social_agent.features.analytics import summarize_analytics
from social_agent.features.engagement import build_engagement_item
from social_agent.features.scheduler import (
    build_ics_calendar,
    next_available_slot,
    normalize_slot_string,
)
from social_agent.media.cover import font_status, generate_cover_image
from social_agent.media.inspector import check_ffmpeg
from social_agent.media.scanner import scan_repository
from social_agent.store.db import Database
from social_agent.store.models import (
    AnalyticsSnapshot,
    CaptionVariants,
    Platform,
    PostStatus,
    StoryIdea,
)

STATIC_DIR = Path(__file__).parent / "static"


class DraftGenerateRequest(BaseModel):
    platforms: list[str] | None = None
    backend: str | None = None


class DraftUpdateRequest(BaseModel):
    title: str | None = None
    active_language: str | None = None
    captions: dict[str, str] | None = None
    hashtags: list[str] | None = None
    first_comment: str | None = None
    cover_text: str | None = None
    cover_subtitle: str | None = None
    made_for_kids: bool | None = None
    status: str | None = None
    scheduled_at_ist: str | None = None
    published_url: str | None = None


class CoverGenerateRequest(BaseModel):
    frame_index: int = 2
    title: str
    subtitle: str = ""
    badge: str = ""
    position: str = "top"


class PromptImportRequest(BaseModel):
    raw_text: str


class ScheduleRequest(BaseModel):
    scheduled_at_ist: str | None = None


class EngagementCreateRequest(BaseModel):
    platform: str = "instagram"
    author: str = ""
    comment_text: str
    video_id: int | None = None


class MetricsCreateRequest(BaseModel):
    video_id: int
    platform: str = "instagram"
    views: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    saves: int = 0
    avg_watch_seconds: float = 0.0
    notes: str = ""


class IdeaCreateRequest(BaseModel):
    title: str
    series: str = "Panchatantra"
    moral: str = ""
    language: str = "hi"
    notes: str = ""


def _ctx() -> tuple[AppPaths, Database, BrandConfig]:
    paths = get_paths()
    ensure_dirs(paths)
    db = Database(paths.db_path)
    brand = load_brand_config(paths.brand_config_path)
    return paths, db, brand


def _stream_file_with_range(file_path: Path, request: Request):
    file_size = file_path.stat().st_size
    content_type = mimetypes.guess_type(str(file_path))[0] or "video/mp4"
    range_header = request.headers.get("range")

    if not range_header:
        return FileResponse(file_path, media_type=content_type)

    bytes_unit, _, range_spec = range_header.partition("=")
    if bytes_unit.strip().lower() != "bytes":
        return FileResponse(file_path, media_type=content_type)

    start_str, _, end_str = range_spec.strip().partition("-")
    start = int(start_str) if start_str else 0
    end = int(end_str) if end_str else file_size - 1
    end = min(end, file_size - 1)
    if start > end or start >= file_size:
        raise HTTPException(status_code=416, detail="Requested Range Not Satisfiable")

    chunk_size = 1024 * 512
    length = end - start + 1

    def iter_bytes():
        remaining = length
        with file_path.open("rb") as fh:
            fh.seek(start)
            while remaining > 0:
                data = fh.read(min(chunk_size, remaining))
                if not data:
                    break
                remaining -= len(data)
                yield data

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(length),
    }
    return StreamingResponse(iter_bytes(), status_code=206, media_type=content_type, headers=headers)


def create_app() -> FastAPI:
    api = FastAPI(title="Reel-Creator Publish Studio", version="0.1.0")
    if STATIC_DIR.is_dir():
        api.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    @api.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    @api.get("/api/overview")
    def overview():
        paths, db, brand = _ctx()
        videos = db.list_videos()
        export_videos = [v for v in videos if v.folder == "export"]
        drafts = db.list_drafts()
        videos_by_id = {v.id: v for v in videos if v.id is not None}
        analytics = summarize_analytics(db.list_analytics(), videos_by_id, drafts)
        return {
            "brand": brand.model_dump(),
            "tools": {**check_ffmpeg(), **font_status()},
            "counts": {
                "export_videos": len(export_videos),
                "raw_videos": len([v for v in videos if v.folder == "raw"]),
                "drafts": len(drafts),
                "scheduled": len([d for d in drafts if d.status == PostStatus.SCHEDULED_NATIVELY]),
                "published": len([d for d in drafts if d.status == PostStatus.PUBLISHED]),
                "pending_replies": len(db.list_engagement_items(only_pending=True)),
            },
            "analytics": analytics,
            "paths": {
                "repo_root": paths.repo_root.as_posix(),
                "packages_dir": paths.packages_dir.as_posix(),
            },
        }

    @api.post("/api/scan")
    def run_scan():
        paths, db, brand = _ctx()
        counts = scan_repository(paths, db, brand, extract_frames=True)
        return {"ok": True, "counts": counts}

    @api.get("/api/videos")
    def list_videos(folder: str | None = None):
        _paths, db, _brand = _ctx()
        return [v.model_dump(mode="json") for v in db.list_videos(folder=folder)]

    @api.get("/api/videos/{video_id}/stream")
    def stream_video(video_id: int, request: Request):
        paths, db, _brand = _ctx()
        video = db.get_video(video_id)
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        file_path = (paths.repo_root / video.rel_path).resolve()
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="Video file missing on disk")
        return _stream_file_with_range(file_path, request)

    @api.get("/api/videos/{video_id}/frame/{frame_index}")
    def get_frame(video_id: int, frame_index: int):
        _paths, db, _brand = _ctx()
        video = db.get_video(video_id)
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        cand = next((c for c in video.cover_candidates if c.index == frame_index), None)
        if not cand or not Path(cand.path).exists():
            raise HTTPException(status_code=404, detail="Frame not found")
        return FileResponse(cand.path, media_type="image/jpeg")

    @api.get("/api/videos/{video_id}/cover")
    def get_cover(video_id: int):
        _paths, db, _brand = _ctx()
        video = db.get_video(video_id)
        if not video or not video.cover_path or not Path(video.cover_path).exists():
            raise HTTPException(status_code=404, detail="Cover not generated yet")
        return FileResponse(video.cover_path, media_type="image/png")

    @api.post("/api/videos/{video_id}/cover")
    def make_cover(video_id: int, body: CoverGenerateRequest):
        paths, db, _brand = _ctx()
        video = db.get_video(video_id)
        if not video or not video.cover_candidates:
            raise HTTPException(status_code=404, detail="Video or extracted keyframes not found")
        cand = next((c for c in video.cover_candidates if c.index == body.frame_index), video.cover_candidates[0])
        out_path = paths.packages_dir / video.slug / "cover.png"
        generate_cover_image(
            frame_path=Path(cand.path),
            output_path=out_path,
            title=body.title,
            subtitle=body.subtitle,
            badge=body.badge or video.series_hint,
            position=body.position,
        )
        db.update_video_cover(video_id, out_path.as_posix())
        return {"ok": True, "cover_url": f"/api/videos/{video_id}/cover?v={int(datetime.now().timestamp())}"}

    @api.post("/api/videos/{video_id}/drafts")
    def generate_drafts(video_id: int, body: DraftGenerateRequest):
        paths, db, brand = _ctx()
        video = db.get_video(video_id)
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")

        if body.platforms:
            platforms = [Platform(p.lower()) for p in body.platforms if p.lower() in {x.value for x in Platform}]
        else:
            platforms = [
                Platform(name)
                for name, cfg in brand.platforms.items()
                if cfg.enabled and name in {x.value for x in Platform}
            ] or [Platform.INSTAGRAM, Platform.YOUTUBE]

        backend = get_backend(brand, override=body.backend)
        recent = {p.value: db.get_recent_hashtags(p.value, exclude_video_id=video.id) for p in platforms}
        style_refs = db.list_style_references()
        videos_map = {v.id: v for v in db.list_videos() if v.id is not None}
        hint = str(summarize_analytics(db.list_analytics(), videos_map, db.list_drafts()).get("hint", ""))
        warning = None

        try:
            drafts = backend.generate_drafts(video, brand, platforms, recent, style_refs, hint)
        except OllamaUnavailableError as exc:
            warning = str(exc)
            drafts = get_backend(brand, override="template").generate_drafts(
                video, brand, platforms, recent, style_refs, hint
            )

        saved = [db.upsert_draft(d) for d in drafts]
        bundle_dir = write_export_bundle(paths.packages_dir, video, saved, brand, style_refs, recent, hint)
        if not video.cover_path and video.cover_candidates and saved:
            chosen = next(
                (c for c in video.cover_candidates if c.index == saved[0].suggested_frame_index),
                video.cover_candidates[0],
            )
            cover_out = bundle_dir / "cover.png"
            generate_cover_image(
                Path(chosen.path),
                cover_out,
                saved[0].cover_text or video.title_hint,
                saved[0].cover_subtitle or video.series_hint,
                video.series_hint,
            )
            db.update_video_cover(video_id, cover_out.as_posix())

        return {
            "ok": True,
            "warning": warning,
            "bundle_dir": bundle_dir.as_posix(),
            "drafts": [d.model_dump(mode="json") for d in saved],
        }

    @api.get("/api/videos/{video_id}/prompt")
    def get_prompt_bridge(video_id: int):
        _paths, db, brand = _ctx()
        video = db.get_video(video_id)
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        platforms = [
            Platform(name)
            for name, cfg in brand.platforms.items()
            if cfg.enabled and name in {x.value for x in Platform}
        ] or [Platform.INSTAGRAM, Platform.YOUTUBE]
        recent = {p.value: db.get_recent_hashtags(p.value, exclude_video_id=video.id) for p in platforms}
        videos_map = {v.id: v for v in db.list_videos() if v.id is not None}
        hint = str(summarize_analytics(db.list_analytics(), videos_map, db.list_drafts()).get("hint", ""))
        prompt = build_web_ai_prompt(video, brand, platforms, db.list_style_references(), recent, hint)
        return {"prompt": prompt}

    @api.post("/api/videos/{video_id}/import-ai")
    def import_prompt_response(video_id: int, body: PromptImportRequest):
        paths, db, brand = _ctx()
        video = db.get_video(video_id)
        if not video:
            raise HTTPException(status_code=404, detail="Video not found")
        try:
            drafts = parse_ai_response_to_drafts(body.raw_text, video, brand, backend_label="prompt_bridge")
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not parse AI JSON: {exc}") from exc
        saved = [db.upsert_draft(d) for d in drafts]
        recent = {d.platform.value: db.get_recent_hashtags(d.platform.value, exclude_video_id=video.id) for d in saved}
        write_export_bundle(paths.packages_dir, video, saved, brand, db.list_style_references(), recent)
        return {"ok": True, "drafts": [d.model_dump(mode="json") for d in saved]}

    @api.get("/api/drafts")
    def list_drafts(video_id: int | None = None):
        _paths, db, _brand = _ctx()
        return [d.model_dump(mode="json") for d in db.list_drafts(video_id=video_id)]

    @api.patch("/api/drafts/{draft_id}")
    def update_draft(draft_id: int, body: DraftUpdateRequest):
        paths, db, brand = _ctx()
        updates = body.model_dump(exclude_unset=True)
        if "captions" in updates and isinstance(updates["captions"], dict):
            existing = db.get_draft(draft_id)
            if not existing:
                raise HTTPException(status_code=404, detail="Draft not found")
            merged = existing.captions.model_dump()
            merged.update(updates["captions"])
            updates["captions"] = CaptionVariants.model_validate(merged)
        if "status" in updates and updates["status"] is not None:
            updates["status"] = PostStatus(updates["status"])
        if updates.get("status") == PostStatus.PUBLISHED and not updates.get("published_at_ist"):
            updates["published_at_ist"] = datetime.now(ZoneInfo(brand.timezone)).strftime("%Y-%m-%d %H:%M")

        updated = db.update_draft_fields(draft_id, **updates)
        if not updated:
            raise HTTPException(status_code=404, detail="Draft not found")
        video = db.get_video(updated.video_id)
        if video:
            sibling_drafts = db.list_drafts(video_id=video.id)
            recent = {d.platform.value: db.get_recent_hashtags(d.platform.value, exclude_video_id=video.id) for d in sibling_drafts}
            write_export_bundle(paths.packages_dir, video, sibling_drafts, brand, db.list_style_references(), recent)
        return updated.model_dump(mode="json")

    @api.post("/api/drafts/{draft_id}/schedule")
    def schedule_draft(draft_id: int, body: ScheduleRequest):
        _paths, db, brand = _ctx()
        draft_obj = db.get_draft(draft_id)
        if not draft_obj:
            raise HTTPException(status_code=404, detail="Draft not found")
        try:
            slot = (
                normalize_slot_string(body.scheduled_at_ist)
                if body.scheduled_at_ist
                else next_available_slot(brand, db.list_scheduled_slots(exclude_draft_id=draft_id))
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Use YYYY-MM-DD HH:MM format.") from exc
        updated = db.update_draft_fields(
            draft_id,
            scheduled_at_ist=slot,
            status=PostStatus.SCHEDULED_NATIVELY,
        )
        return updated.model_dump(mode="json") if updated else JSONResponse({"ok": False}, status_code=404)

    @api.get("/api/calendar.ics")
    def download_ics():
        _paths, db, brand = _ctx()
        videos_map = {v.id: v for v in db.list_videos() if v.id is not None}
        content = build_ics_calendar(db.list_drafts(), videos_map, brand)
        return PlainTextResponse(
            content,
            media_type="text/calendar",
            headers={"Content-Disposition": 'attachment; filename="reel_creator_calendar.ics"'},
        )

    @api.get("/api/engagement")
    def list_engagement():
        _paths, db, _brand = _ctx()
        return [e.model_dump(mode="json") for e in db.list_engagement_items()]

    @api.post("/api/engagement")
    def add_engagement(body: EngagementCreateRequest):
        _paths, db, brand = _ctx()
        plat = Platform(body.platform.lower()) if body.platform.lower() in {p.value for p in Platform} else Platform.INSTAGRAM
        backend = get_backend(brand)
        try:
            item = build_engagement_item(plat, body.comment_text, backend, brand, body.author, body.video_id)
        except OllamaUnavailableError:
            item = build_engagement_item(
                plat, body.comment_text, get_backend(brand, override="template"), brand, body.author, body.video_id
            )
        saved = db.add_engagement_item(item)
        return saved.model_dump(mode="json")

    @api.post("/api/engagement/{item_id}/replied")
    def mark_replied(item_id: int):
        _paths, db, _brand = _ctx()
        updated = db.mark_engagement_replied(item_id)
        if not updated:
            raise HTTPException(status_code=404, detail="Comment not found")
        return updated.model_dump(mode="json")

    @api.get("/api/analytics")
    def get_analytics():
        _paths, db, _brand = _ctx()
        videos_map = {v.id: v for v in db.list_videos() if v.id is not None}
        snaps = db.list_analytics()
        return {
            "summary": summarize_analytics(snaps, videos_map, db.list_drafts()),
            "snapshots": [s.model_dump(mode="json") for s in snaps],
        }

    @api.post("/api/analytics")
    def log_analytics(body: MetricsCreateRequest):
        _paths, db, _brand = _ctx()
        plat = Platform(body.platform.lower()) if body.platform.lower() in {p.value for p in Platform} else Platform.INSTAGRAM
        saved = db.add_analytics(
            AnalyticsSnapshot(
                video_id=body.video_id,
                platform=plat,
                views=body.views,
                likes=body.likes,
                comments=body.comments,
                shares=body.shares,
                saves=body.saves,
                avg_watch_seconds=body.avg_watch_seconds,
                notes=body.notes,
            )
        )
        return saved.model_dump(mode="json")

    @api.get("/api/ideas")
    def list_ideas():
        _paths, db, _brand = _ctx()
        return [i.model_dump(mode="json") for i in db.list_ideas()]

    @api.post("/api/ideas")
    def create_idea(body: IdeaCreateRequest):
        _paths, db, _brand = _ctx()
        saved = db.add_idea(
            StoryIdea(
                title=body.title,
                series=body.series,
                moral=body.moral,
                language=body.language,
                notes=body.notes,
            )
        )
        return saved.model_dump(mode="json")

    return api


app = create_app()
