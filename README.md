# Reel-Creator — ₹0 Social Media Agent

A **100% free, zero-API-key** local social media agent for managing your reels in `Export/`, `Raw video/`, and `Style reference/`.

No API keys, no credit cards, no cloud bills, and no account-risky scraping bots.

## Features

- **Media Scanner & Inspector (`ffmpeg` / `ffprobe`)**: Indexes `Export/` reels, validates 9:16 aspect ratio, duration, codecs, audio, and extracts 5 candidate keyframes per reel.
- **Hindi / English Cover Generator (`Pillow`)**: Builds crisp `1080×1920` cover thumbnails (`cover.png`) with Devanagari & English text overlays using local Noto fonts.
- **3 Free Zero-API Content Modes**:
  1. **`template` (default, instant)**: Offline Hindi (Devanagari), Hinglish, and English hooks, captions, rotated hashtags, CTAs, and SEO YouTube titles.
  2. **`prompt_bridge` (free Web AI)**: Exports a copy-ready `ai_prompt.md` you paste into free Gemini Web / ChatGPT / Claude Web; paste the JSON reply back into the dashboard or `reel-agent import-ai` to update drafts.
  3. **`ollama` (optional, 100% offline local LLM)**: Point `config/brand.yaml` at your local Ollama server (`http://localhost:11434`) to generate captions and comment replies automatically.
- **Publish Studio Web Dashboard (`reel-agent serve`)**: Video player, keyframe & cover studio, 1-click Copy buttons, quick links to **Meta Business Suite** & **YouTube Studio** (free native schedulers), IST content calendar, engagement reply inbox, analytics tracker, and story-idea backlog.
- **Free Phone Reminders (`.ics`)**: Export your `Asia/Kolkata` (IST) posting schedule directly to Google Calendar / Apple Calendar.
- **Optional Local Whisper Transcription**: Run `uv sync --extra whisper` to transcribe reel audio locally to `captions.srt`.

## Folder Structure

- `Raw video/` — Source footage clips (indexed for reference)
- `Style reference/` — Optional tone notes (`.md`/`.txt`), sample videos, or images
- `Export/` — Finished `.mp4` reels ready to package & schedule
- `Export/packages/<slug>/` — Generated copy-ready markdown, `ai_prompt.md`, `cover.png`, `metadata.json` *(gitignored)*
- `config/brand.yaml` — Editable brand voice, Hindi/Hinglish/English templates, hashtag pools, and IST posting windows

## Quickstart

```bash
# 1. Install system tools (Ubuntu/Debian)
sudo apt-get update && sudo apt-get install -y ffmpeg fonts-noto-core

# 2. Install Python dependencies with uv
uv sync --dev

# 3. Initialize DB, scan your Export/ reels, and generate copy-ready packages
uv run reel-agent init
uv run reel-agent scan
uv run reel-agent draft all

# 4. Launch the local Publish Studio dashboard
uv run reel-agent serve
```

## Common CLI Commands

```bash
uv run reel-agent queue
uv run reel-agent cover 1 --title "शेर और खरगोश" --subtitle "पंचतंत्र की सीख" --frame 2
uv run reel-agent schedule 1 --ics
uv run reel-agent import-ai 1 response.json
uv run reel-agent engage --comment "Bahut mast kahani thi! Agli kahani Tenali Rama ki banao."
uv run reel-agent metrics --video-id 1 --platform instagram --views 1500 --likes 120 --shares 25
uv run reel-agent metrics --report
uv run reel-agent mark-posted 1 --url "https://www.instagram.com/reel/..."
```

## Optional Local AI (Still ₹0)

- **Ollama**: Install Ollama locally, run `ollama pull qwen2.5:7b`, then run `uv run reel-agent draft all --backend ollama` (or set `llm_backend: "ollama"` in `config/brand.yaml`).
- **Whisper STT**: Run `uv sync --extra whisper`, then `uv run reel-agent draft 1 --transcribe`.

## Tests & Lint

```bash
uv run ruff check social_agent tests
uv run pytest -v
```