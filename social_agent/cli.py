"""reel-agent CLI — 100% free, zero-API-key social media manager for Reel-Creator."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from social_agent.config import BrandConfig, ensure_dirs, get_paths, load_brand_config
from social_agent.engine.bundler import get_backend, write_export_bundle
from social_agent.engine.ollama_backend import OllamaUnavailableError
from social_agent.engine.prompt_bridge import parse_ai_response_to_drafts
from social_agent.features.analytics import import_metrics_csv, summarize_analytics
from social_agent.features.engagement import build_engagement_item, load_comments_from_file
from social_agent.features.scheduler import (
    export_ics_file,
    next_available_slot,
    normalize_slot_string,
)
from social_agent.media.cover import font_status, generate_cover_image
from social_agent.media.inspector import check_ffmpeg
from social_agent.media.scanner import scan_repository
from social_agent.media.transcriber import TranscriberUnavailableError, transcribe_video_local
from social_agent.store.db import Database
from social_agent.store.models import (
    AnalyticsSnapshot,
    Platform,
    PostStatus,
    StoryIdea,
    VideoAsset,
)

app = typer.Typer(
    name="reel-agent",
    help="100% free, zero-API-key Social Media Agent for Reel-Creator.",
    no_args_is_help=True,
)
console = Console()


def _bootstrap() -> tuple[Database, BrandConfig]:
    paths = get_paths()
    ensure_dirs(paths)
    db = Database(paths.db_path)
    brand = load_brand_config(paths.brand_config_path)
    return db, brand


def _enabled_platforms(brand: BrandConfig, override: str | None = None) -> list[Platform]:
    if override:
        names = [x.strip().lower() for x in override.split(",") if x.strip()]
        return [Platform(n) for n in names if n in {p.value for p in Platform}]
    enabled = [
        Platform(name)
        for name, cfg in brand.platforms.items()
        if cfg.enabled and name in {p.value for p in Platform}
    ]
    return enabled or [Platform.INSTAGRAM, Platform.YOUTUBE]


def _analytics_hint(db: Database) -> str:
    videos = {v.id: v for v in db.list_videos() if v.id is not None}
    summary = summarize_analytics(db.list_analytics(), videos, db.list_drafts())
    return str(summary.get("hint", ""))


def _create_drafts_for_video(
    db: Database,
    brand: BrandConfig,
    video: VideoAsset,
    platforms: list[Platform],
    backend_override: str | None = None,
    transcribe: bool = False,
) -> Path:
    paths = get_paths()
    if transcribe:
        srt_path = paths.packages_dir / video.slug / "captions.srt"
        wav_path = paths.data_dir / "tmp" / f"{video.sha256[:12]}.wav"
        try:
            transcript = transcribe_video_local(paths.repo_root / video.rel_path, srt_path, wav_path)
            db.update_video_transcript(video.id or 0, transcript)
            video.transcript = transcript
            console.print(f"[green]Transcribed locally →[/green] {srt_path}")
        except TranscriberUnavailableError as exc:
            console.print(f"[yellow]{exc}[/yellow]")

    backend = get_backend(brand, override=backend_override)
    recent_tags = {
        p.value: db.get_recent_hashtags(p.value, exclude_video_id=video.id) for p in platforms
    }
    style_refs = db.list_style_references()
    hint = _analytics_hint(db)

    try:
        drafts = backend.generate_drafts(
            video=video,
            brand=brand,
            platforms=platforms,
            recent_hashtags=recent_tags,
            style_refs=style_refs,
            analytics_hint=hint,
        )
    except OllamaUnavailableError as exc:
        console.print(f"[yellow]{exc}[/yellow]\nFalling back to offline template backend.")
        fallback = get_backend(brand, override="template")
        drafts = fallback.generate_drafts(
            video=video,
            brand=brand,
            platforms=platforms,
            recent_hashtags=recent_tags,
            style_refs=style_refs,
            analytics_hint=hint,
        )

    saved_drafts = [db.upsert_draft(d) for d in drafts]
    bundle_dir = write_export_bundle(
        packages_dir=paths.packages_dir,
        video=video,
        drafts=saved_drafts,
        brand=brand,
        style_refs=style_refs,
        recent_hashtags=recent_tags,
        analytics_hint=hint,
    )

    # Auto-generate an initial 9:16 cover PNG if we have extracted frames and no cover yet
    if not video.cover_path and video.cover_candidates and saved_drafts:
        pick_idx = saved_drafts[0].suggested_frame_index
        chosen = next(
            (c for c in video.cover_candidates if c.index == pick_idx),
            video.cover_candidates[0],
        )
        cover_out = bundle_dir / "cover.png"
        generate_cover_image(
            frame_path=Path(chosen.path),
            output_path=cover_out,
            title=saved_drafts[0].cover_text or video.title_hint,
            subtitle=saved_drafts[0].cover_subtitle or video.series_hint,
            badge=video.series_hint or "",
        )
        db.update_video_cover(video.id or 0, cover_out.as_posix())
        video.cover_path = cover_out.as_posix()

    return bundle_dir


@app.command()
def init() -> None:
    """Initialize SQLite store and check local free tooling (ffmpeg, Devanagari fonts)."""
    paths = get_paths()
    _bootstrap()
    ff = check_ffmpeg()
    fonts = font_status()
    panel_text = (
        f"[bold]Repo root:[/bold] {paths.repo_root}\n"
        f"[bold]Database:[/bold] {paths.db_path}\n"
        f"[bold]Brand config:[/bold] {paths.brand_config_path}\n"
        f"[bold]ffmpeg:[/bold] {'✅' if ff['ffmpeg'] else '❌ missing'} | "
        f"[bold]ffprobe:[/bold] {'✅' if ff['ffprobe'] else '❌ missing'}\n"
        f"[bold]Devanagari font:[/bold] {fonts['devanagari_font'] or '⚠️ fallback'}\n"
        f"[bold]API Keys required:[/bold] None (₹0 local mode)"
    )
    console.print(Panel(panel_text, title="Reel-Creator Social Agent Ready", border_style="green"))


@app.command()
def scan(
    no_frames: Annotated[bool, typer.Option("--no-frames", help="Skip keyframe extraction.")] = False,
) -> None:
    """Scan Export/, Raw video/, and Style reference/ folders."""
    paths = get_paths()
    db, brand = _bootstrap()
    counts = scan_repository(paths, db, brand, extract_frames=not no_frames)
    console.print(
        f"[green]Scan complete:[/green] {counts['export_videos']} export reel(s), "
        f"{counts['raw_videos']} raw clip(s), {counts['style_refs']} style reference(s)."
    )

    table = Table(title="Indexed Videos")
    table.add_column("ID", style="cyan", justify="right")
    table.add_column("Folder")
    table.add_column("Filename")
    table.add_column("Duration")
    table.add_column("Size / Ratio")
    table.add_column("Frames")
    table.add_column("Status")

    for v in db.list_videos():
        dims = f"{v.specs.width}x{v.specs.height} ({v.specs.aspect_ratio or '?'})"
        dur = f"{v.specs.duration_seconds:.1f}s" if v.specs.duration_seconds else "?"
        table.add_row(
            str(v.id),
            v.folder,
            v.filename[:42],
            dur,
            dims,
            str(len(v.cover_candidates)),
            v.status.value,
        )
    console.print(table)


@app.command()
def draft(
    target: Annotated[str, typer.Argument(help="Video ID or 'all' (export reels).")],
    platforms: Annotated[str | None, typer.Option("--platforms", help="Comma-separated e.g. instagram,youtube")] = None,
    backend: Annotated[str | None, typer.Option("--backend", help="template | prompt_bridge | ollama")] = None,
    transcribe: Annotated[bool, typer.Option("--transcribe", help="Run optional local faster-whisper STT.")] = False,
) -> None:
    """Generate copy-ready post packages, hashtags, ai_prompt.md, and cover.png."""
    db, brand = _bootstrap()
    selected_platforms = _enabled_platforms(brand, platforms)

    if target.lower() == "all":
        videos = db.list_videos(folder="export")
    else:
        vid = db.get_video(int(target))
        if not vid:
            console.print(f"[red]Video #{target} not found. Run 'reel-agent scan' first.[/red]")
            raise typer.Exit(1)
        videos = [vid]

    if not videos:
        console.print("[yellow]No export videos found. Drop .mp4 files into Export/ and run scan.[/yellow]")
        return

    for video in videos:
        bundle_dir = _create_drafts_for_video(
            db, brand, video, selected_platforms, backend_override=backend, transcribe=transcribe
        )
        console.print(f"[green]✓ Drafted[/green] {video.filename} → [bold]{bundle_dir}[/bold]")


@app.command()
def cover(
    video_id: Annotated[int, typer.Argument(help="Video ID")],
    title: Annotated[str, typer.Option("--title", help="Main cover headline (Hindi or English)")],
    subtitle: Annotated[str, typer.Option("--subtitle", help="Secondary tagline")] = "",
    badge: Annotated[str, typer.Option("--badge", help="Top pill badge text")] = "",
    frame: Annotated[int, typer.Option("--frame", help="Keyframe index (1-5)")] = 2,
    position: Annotated[str, typer.Option("--position", help="bottom | top")] = "top",
) -> None:
    """Generate a custom 1080x1920 cover thumbnail PNG from an extracted keyframe."""
    paths = get_paths()
    db, _brand = _bootstrap()
    video = db.get_video(video_id)
    if not video or not video.cover_candidates:
        console.print("[red]Video or keyframes not found. Run 'reel-agent scan' first.[/red]")
        raise typer.Exit(1)
    chosen = next((c for c in video.cover_candidates if c.index == frame), video.cover_candidates[0])
    out_path = paths.packages_dir / video.slug / "cover.png"
    generate_cover_image(
        frame_path=Path(chosen.path),
        output_path=out_path,
        title=title,
        subtitle=subtitle,
        badge=badge or video.series_hint,
        position=position,
    )
    db.update_video_cover(video_id, out_path.as_posix())
    console.print(f"[green]Saved cover thumbnail →[/green] {out_path}")


@app.command("import-ai")
def import_ai(
    video_id: Annotated[int, typer.Argument(help="Video ID")],
    response_file: Annotated[Path, typer.Argument(help="Text or JSON file pasted from Gemini/ChatGPT/Claude web.")],
) -> None:
    """Import a pasted free Web-AI JSON response into drafts and refresh Export/packages."""
    paths = get_paths()
    db, brand = _bootstrap()
    video = db.get_video(video_id)
    if not video:
        console.print(f"[red]Video #{video_id} not found.[/red]")
        raise typer.Exit(1)
    raw = response_file.read_text(encoding="utf-8")
    drafts = parse_ai_response_to_drafts(raw, video, brand, backend_label="prompt_bridge")
    saved = [db.upsert_draft(d) for d in drafts]
    recent_tags = {d.platform.value: db.get_recent_hashtags(d.platform.value, exclude_video_id=video.id) for d in saved}
    bundle_dir = write_export_bundle(
        paths.packages_dir, video, saved, brand, db.list_style_references(), recent_tags, _analytics_hint(db)
    )
    console.print(f"[green]Imported {len(saved)} platform draft(s) →[/green] {bundle_dir}")


@app.command()
def queue() -> None:
    """Show all drafted, scheduled, and published posts."""
    db, _brand = _bootstrap()
    videos = {v.id: v for v in db.list_videos() if v.id is not None}
    drafts = db.list_drafts()
    table = Table(title="Social Media Queue")
    table.add_column("Draft", style="cyan", justify="right")
    table.add_column("Platform")
    table.add_column("Reel")
    table.add_column("Lang")
    table.add_column("Status")
    table.add_column("IST Slot")
    table.add_column("Backend")
    for d in drafts:
        v = videos.get(d.video_id)
        table.add_row(
            str(d.id),
            d.platform.value,
            (v.title_hint if v else f"#{d.video_id}")[:30],
            d.active_language,
            d.status.value,
            d.scheduled_at_ist or "—",
            d.backend_used,
        )
    console.print(table)


@app.command()
def schedule(
    draft_id: Annotated[int, typer.Argument(help="Draft ID")],
    at: Annotated[str | None, typer.Option("--at", help="IST slot 'YYYY-MM-DD HH:MM' (auto-picked if omitted)")] = None,
    ics: Annotated[bool, typer.Option("--ics", help="Export .ics calendar file for free phone reminders.")] = True,
) -> None:
    """Assign an IST posting slot to a draft and optionally export content_calendar.ics."""
    paths = get_paths()
    db, brand = _bootstrap()
    draft_obj = db.get_draft(draft_id)
    if not draft_obj:
        console.print(f"[red]Draft #{draft_id} not found.[/red]")
        raise typer.Exit(1)

    slot = normalize_slot_string(at) if at else next_available_slot(brand, db.list_scheduled_slots(exclude_draft_id=draft_id))
    updated = db.update_draft_fields(
        draft_id,
        scheduled_at_ist=slot,
        status=PostStatus.SCHEDULED_NATIVELY,
    )
    console.print(f"[green]Scheduled draft #{draft_id} ({draft_obj.platform.value}) for[/green] [bold]{slot} IST[/bold]")
    if updated:
        video = db.get_video(updated.video_id)
        if video:
            siblings = db.list_drafts(video_id=video.id)
            recent = {d.platform.value: db.get_recent_hashtags(d.platform.value, exclude_video_id=video.id) for d in siblings}
            write_export_bundle(paths.packages_dir, video, siblings, brand, db.list_style_references(), recent, _analytics_hint(db))
    if ics and updated:
        videos = {v.id: v for v in db.list_videos() if v.id is not None}
        ics_file = export_ics_file(paths.ics_path, db.list_drafts(), videos, brand)
        console.print(f"[cyan]Exported calendar →[/cyan] {ics_file}")


@app.command("mark-posted")
def mark_posted(
    draft_id: Annotated[int, typer.Argument(help="Draft ID")],
    url: Annotated[str | None, typer.Option("--url", help="Optional live post URL")] = None,
) -> None:
    """Mark a draft as published after uploading via Meta Business Suite / YouTube Studio."""
    paths = get_paths()
    db, brand = _bootstrap()
    from datetime import datetime
    from zoneinfo import ZoneInfo

    now_ist = datetime.now(ZoneInfo(brand.timezone)).strftime("%Y-%m-%d %H:%M")
    updated = db.update_draft_fields(
        draft_id,
        status=PostStatus.PUBLISHED,
        published_at_ist=now_ist,
        published_url=url,
    )
    if not updated:
        console.print(f"[red]Draft #{draft_id} not found.[/red]")
        raise typer.Exit(1)
    video = db.get_video(updated.video_id)
    if video:
        siblings = db.list_drafts(video_id=video.id)
        recent = {d.platform.value: db.get_recent_hashtags(d.platform.value, exclude_video_id=video.id) for d in siblings}
        write_export_bundle(paths.packages_dir, video, siblings, brand, db.list_style_references(), recent, _analytics_hint(db))
    console.print(f"[green]Marked draft #{draft_id} as published ({now_ist} IST).[/green]")


@app.command()
def engage(
    import_file: Annotated[Path | None, typer.Option("--import", help="CSV or JSON file with comments.")] = None,
    comment: Annotated[str | None, typer.Option("--comment", help="Single comment text to classify & reply.")] = None,
    platform: Annotated[str, typer.Option("--platform")] = "instagram",
    author: Annotated[str, typer.Option("--author")] = "",
) -> None:
    """Classify viewer comments and draft Hindi/Hinglish/English replies."""
    db, brand = _bootstrap()
    backend = get_backend(brand)
    plat_enum = Platform(platform.lower()) if platform.lower() in {p.value for p in Platform} else Platform.INSTAGRAM

    items = []
    if import_file:
        for row in load_comments_from_file(import_file):
            p = Platform(row["platform"]) if row["platform"] in {x.value for x in Platform} else plat_enum
            items.append(db.add_engagement_item(build_engagement_item(p, row["comment_text"], backend, brand, row["author"])))
    elif comment:
        items.append(db.add_engagement_item(build_engagement_item(plat_enum, comment, backend, brand, author)))
    else:
        items = db.list_engagement_items()

    table = Table(title="Engagement Inbox")
    table.add_column("ID", style="cyan", justify="right")
    table.add_column("Platform")
    table.add_column("Lang")
    table.add_column("Intent")
    table.add_column("Comment")
    table.add_column("Suggested Reply")
    for it in items:
        table.add_row(str(it.id), it.platform.value, it.detected_language, it.intent.value, it.comment_text[:35], it.suggested_reply[:55])
    console.print(table)


@app.command()
def metrics(
    import_csv: Annotated[Path | None, typer.Option("--import", help="Import metrics CSV.")] = None,
    video_id: Annotated[int | None, typer.Option("--video-id", help="Video ID")] = None,
    platform: Annotated[str, typer.Option("--platform")] = "instagram",
    views: Annotated[int, typer.Option("--views")] = 0,
    likes: Annotated[int, typer.Option("--likes")] = 0,
    comments: Annotated[int, typer.Option("--comments")] = 0,
    shares: Annotated[int, typer.Option("--shares")] = 0,
    saves: Annotated[int, typer.Option("--saves")] = 0,
    report: Annotated[bool, typer.Option("--report", help="Show summary report.")] = False,
) -> None:
    """Log or import performance metrics and view local insights."""
    db, _brand = _bootstrap()
    if import_csv:
        default_vid = video_id or (db.list_videos(folder="export")[0].id or 1)
        snaps = import_metrics_csv(import_csv, default_vid)
        for s in snaps:
            db.add_analytics(s)
        console.print(f"[green]Imported {len(snaps)} metrics row(s).[/green]")
    elif video_id is not None and not report:
        plat_enum = Platform(platform.lower()) if platform.lower() in {p.value for p in Platform} else Platform.INSTAGRAM
        db.add_analytics(
            AnalyticsSnapshot(
                video_id=video_id,
                platform=plat_enum,
                views=views,
                likes=likes,
                comments=comments,
                shares=shares,
                saves=saves,
            )
        )
        console.print(f"[green]Logged metrics for video #{video_id} ({plat_enum.value}).[/green]")

    videos = {v.id: v for v in db.list_videos() if v.id is not None}
    summary = summarize_analytics(db.list_analytics(), videos, db.list_drafts())
    console.print(
        Panel(
            f"[bold]Tracked posts:[/bold] {summary['total_snapshots']}\n"
            f"[bold]Views:[/bold] {summary['total_views']:,} | "
            f"[bold]Likes:[/bold] {summary['total_likes']:,} | "
            f"[bold]Comments:[/bold] {summary['total_comments']:,} | "
            f"[bold]Shares:[/bold] {summary['total_shares']:,} | "
            f"[bold]Saves:[/bold] {summary['total_saves']:,}\n"
            f"[bold]Engagement rate:[/bold] {summary['avg_engagement_rate']}%\n"
            f"[bold]Insight:[/bold] {summary['hint'] or 'Log metrics after posting to unlock insights.'}",
            title="Analytics Summary",
            border_style="cyan",
        )
    )


@app.command("idea-add")
def idea_add(
    title: Annotated[str, typer.Argument(help="Story / reel idea title")],
    series: Annotated[str, typer.Option("--series")] = "Panchatantra",
    moral: Annotated[str, typer.Option("--moral")] = "",
) -> None:
    """Add a story idea to the content backlog."""
    db, _brand = _bootstrap()
    idea = db.add_idea(StoryIdea(title=title, series=series, moral=moral))
    console.print(f"[green]Added idea #{idea.id}:[/green] {idea.title}")


@app.command()
def serve(
    host: Annotated[str, typer.Option("--host")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port")] = 8000,
) -> None:
    """Launch the local FastAPI Publish Studio web dashboard."""
    import uvicorn

    console.print(f"[bold green]Starting Reel-Creator Publish Studio →[/bold green] http://{host}:{port}")
    uvicorn.run("social_agent.web.app:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    app()
