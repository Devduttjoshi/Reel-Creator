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

## Shared Video & Animation Skills (`.agents/skills/` — 41 skills)
- **Omni Animate Studio (MIT, 13 skills):** `kinetic-story-director` (Canvas2D engine, `rig2d.js`, `maps.js`, `props.js`, `animal-story` template), `character-acting-2d`, `multi-style-motion-gfx`, `elevenlabs-sound-director` (also supports `--input-audio`, `--fallback-tts`, `aistudio`, `pockettts`), `visual-motion-critic`, `motion-doctrine`, `cut-the-curve`, `seam-craft`, `oversized-cursor`, `captions-overlay`, `brief2mp4`, `algorithmic-art`, `frontend-design`.
- **Official Remotion (14 skills):** `remotion-*` (React programmatic video rendering, captions, maps, studio, multimedia).
- **Faceless Shorts (MIT, 5 skills):** `make-short`, `make-ai-short`, `make-vox`, `vidtsx-2d-generator`, `suggest-sfx`.
- **Motion Canvas & Spline (4 skills):** `motion-canvas` + `motion-canvas-agent` + `animation-basics` (Apache-2.0, `VideoZero/skills`; pair with MIT **Revideo** if you need headless CLI MP4 export), `spline` (official `splinetool/spline-skills`, MIT; hosted MCP at `https://mcp.spline.design/mcp` — note Free plan allows 20 calls/day with watermarked web exports, no video/GLTF export; Pro is $25/seat/mo annual).
- **Launch / Film / 3D / UI (5 skills):** `brag` (music MP3s trimmed from `assets/music/` to keep repo lean), `lemo-opuscar` (launcher for 66 code-film styles), `blender-mcp` (companion skill for `ahujasid/mcp-for-blender`; live MCP requires a local desktop Blender GUI), `emil-design-eng`, `apple-design`.

## Alternative Free Browser Animation Engines (if Three.js isn't enough)
- **3D:** `Babylon.js` (Apache-2.0, full WebGL/WebGPU engine), `PlayCanvas` (MIT engine + browser visual editor + SuperSplat), `Theatre.js` (visual keyframe timeline on top of Three.js/DOM).
- **2D / Programmatic Video:** `Motion Canvas` / `Revideo` (MIT, headless `renderVideo()`), `HyperFrames` (Apache-2.0, HTML/CSS/GSAP → MP4). *(Avoid Rive/Spline free tiers for clean MP4 exports — Rive adds a splash screen and requires paid plans for MP4; Spline requires Pro for video/GLTF export.)*

## Environment Setup
Run once on any fresh VM or Linux/Debian machine:
```bash
bash scripts/setup.sh
```
Optional headless Blender for `bpy` rendering:
```bash
bash scripts/setup.sh --with-blender
```
