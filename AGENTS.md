# Reel-Creator — Agent Guidelines

## Shared Skills Policy (Every Conversation Benefits)
Each remote Antigravity conversation runs in its own isolated VM — files placed only in `~/.gemini/config/skills/` or packages installed via `apt`/`pip` are **not** shared with other conversations.

Whenever a conversation discovers, creates, or updates a useful skill or tool:
1. **Store the skill in `.agents/skills/<skill-name>/`** inside this repository (not only `~/.gemini/config/skills/`), keeping it lean (skip large demo videos or heavy stock media).
2. **Update `scripts/setup.sh`** if new system packages or dependencies are needed.
3. **Commit and push** to `Devduttjoshi/Reel-Creator` so every future conversation automatically gets the update.
4. **Never blindly pull skills from unverified `skills.sh` leaderboard entries** — prefer official/upstream GitHub repos and inspect scripts before committing (note: Dec 2026 supply-chain infostealer alert hit `3d-web-experience` on `skills.sh`).

## Project Ethos
- **₹0 / zero-paid-video-API** local workflow by default (`template`, `prompt_bridge`, optional local `ollama`).
- Niche: Indian folklore, Panchatantra & timeless moral storytelling reels (`hi`, `hinglish`, `en`).
- For Devanagari/Hindi typography and deterministic timing, prefer **code-rendered overlays/scenes** over generative video pixels; use static plates + `still-to-film` / `collage-25d` parallax for cinematic hero beats when desired.

## Shared Video & Animation Skills (`.agents/skills/` — 37 skills)
- **Omni Animate Studio (MIT, 13 skills):** `kinetic-story-director` (Canvas2D engine, `rig2d.js`, `maps.js`, `props.js`, `animal-story` template), `character-acting-2d`, `multi-style-motion-gfx`, `elevenlabs-sound-director` (also supports `--input-audio`, `--fallback-tts`, `aistudio`, `pockettts`), `visual-motion-critic`, `motion-doctrine`, `cut-the-curve`, `seam-craft`, `oversized-cursor`, `captions-overlay`, `brief2mp4`, `algorithmic-art`, `frontend-design`.
- **Official Remotion (14 skills):** `remotion-*` (React programmatic video rendering, captions, maps, studio, multimedia).
- **Faceless Shorts (MIT, 5 skills):** `make-short`, `make-ai-short`, `make-vox`, `vidtsx-2d-generator`, `suggest-sfx`.
- **Launch / Film / 3D / UI (5 skills):** `brag` (music MP3s trimmed from `assets/music/` to keep repo lean), `lemo-opuscar` (launcher for 66 code-film styles), `blender-mcp` (companion skill for `ahujasid/mcp-for-blender`; live MCP requires a local desktop Blender GUI), `emil-design-eng`, `apple-design`.

## Environment Setup
Run once on any fresh VM or Linux/Debian machine:
```bash
bash scripts/setup.sh
```
Optional headless Blender for `bpy` rendering:
```bash
bash scripts/setup.sh --with-blender
```
