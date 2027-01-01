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

## Reel Generation Rules (Mandatory for All Reels)
Apply this ruleset whenever scripting, storyboarding, editing, reviewing, generating, or rendering any vertical reel, Short, or TikTok:

1. **The First 3 Seconds**
   - **Start mid-action or mid-thought.** Cut greetings, logos, fades, and "Hey guys" intros. Open on movement, a strong reaction, or the core claim immediately.
   - **Stack three hooks at once.** Pair a visual change, a short on-screen headline (typically 5–8 words), and a spoken line or sound cue in the first second.
   - **Lead with tension or stakes.** Frame the opening around a problem, mistake, surprising fact, or result rather than announcing the topic.
2. **Pacing & Retention**
   - **Cut all dead air.** Trim pauses, breaths, filler words, and slow transitions between sentences. Aim for zero wasted frames.
   - **Reset attention every 2–4 seconds.** Introduce a pattern interrupt—a slight zoom-in, angle change, B-roll cutaway, graphic, or sound effect—so the frame rarely stays static for long.
   - **Stick to one core idea.** Trying to cram three unrelated lessons into one reel usually hurts both completion and clarity.
   - **Match length to value.** Cut everything that doesn't earn its second. A tight 18-second reel generally outperforms a padded 45-second one.
3. **Visuals & Framing**
   - **Keep text inside the safe zone.** Place captions and headlines in the center-upper or middle third so platform icons, usernames, and progress bars don't cover them.
   - **Prioritize contrast over perfection.** Good lighting, a clear subject, and high-contrast text matter more than cinema-grade camera gear.
   - **Use show-don't-tell frames.** Whenever you mention an object, step, comparison, or result, cut to a visual of it instead of only talking to the camera.
4. **Audio & Captions**
   - **Design for mute first.** Most scrolling starts silently, so captions should be legible, concise, and timed accurately to your speech.
   - **Keep voice crisp and upfront.** If you use background music or sound effects, mix them low enough that speech stays effortless to hear.
   - **Use audio cues sparingly.** A subtle whoosh, pop, or beat drop works well to mark transitions—overusing them makes edits feel frantic.
5. **Story & Value**
   - **Open a loop early, close it late.** Hint at the outcome, reveal, or best tip near the start so viewers have a reason to stay.
   - **Engineer for one primary action.** Decide before shooting whether the reel is meant to earn shares (relatable, funny, polarizing), saves (step-by-step, reference, checklist), or comments (specific opinion or question).
   - **Write like you speak.** Short, direct sentences with everyday words outperform scripted, formal narration.
6. **Ending & Loop**
   - **Skip the long outro.** Phrases like "Thanks for watching" or "So in conclusion" signal viewers to swipe away immediately.
   - **End on the payoff or loop it back.** Cut right after the final insight—or phrase the closing line so it flows smoothly into the opening sentence.
   - **Keep your CTA light.** If you ask viewers to do something, tie it to the content (e.g., "Save this before your next edit") rather than stacking follow, like, share, and comment requests.

## Shared Video & Animation Skills (`.agents/skills/` — 15 streamlined core skills, 1.51 MB)
- **Omni Animate Studio core (MIT, 9 skills):** `kinetic-story-director` (local Canvas2D engine, `rig2d.js`, `maps.js`, `props.js`, `animal-story` template), `character-acting-2d`, `multi-style-motion-gfx`, `elevenlabs-sound-director` (also supports `--input-audio`, `--fallback-tts`, `aistudio`, `pockettts`), `visual-motion-critic`, `motion-doctrine`, `cut-the-curve`, `seam-craft`, `captions-overlay`.
- **Remotion consolidated router (1 skill, replaces 14 duplicated folders):** `remotion-best-practices` (covers create, markup, captions, maps, render, studio, multimedia, interactivity).
- **Creative / 3D / Code-Film (5 skills):** `vidtsx-2d-generator` (self-contained 2D Remotion TSX rules), `animation-basics` (12 principles of animation), `algorithmic-art` (generative Canvas/p5.js art), `lemo-opuscar` (launcher for 66 code-film styles), `blender-mcp` (companion guide for `ahujasid/mcp-for-blender`; live MCP requires a local desktop Blender GUI).

*(Plus 17 built-in skills: `shot-director`, `still-to-film`, `rea-video`, `watch`, `ffmpeg-skill`, and 13 `threejs-*` skills.)*

## Alternative Free Browser Animation Engines (if Three.js isn't enough)
- **3D:** `Babylon.js` (Apache-2.0, full WebGL/WebGPU engine), `PlayCanvas` (MIT engine + browser visual editor + SuperSplat), `Theatre.js` (visual keyframe timeline on top of Three.js/DOM).
- **2D / Programmatic Video:** `Motion Canvas` / `Revideo` (MIT, headless `renderVideo()`), `HyperFrames` (Apache-2.0, HTML/CSS/GSAP → MP4). *(Avoid Rive/Spline free tiers for clean MP4 exports — Rive adds a splash screen and requires paid plans for MP4; Spline requires Pro for video/GLTF export.)*

## Layered Frame Supervision (On-Demand Only — Save Tokens)
Do **not** generate or rebuild HTML pages (like `supervisor.html`) for every render. Only build/open an HTML supervisor page when the user **explicitly asks to edit or visually supervise** a reel:
1. Default render path: emit/edit `frame_spec.json` directly and render via CLI (`scripts/frame_supervisor.py --check` / render script) — zero HTML generation.
2. When the user explicitly asks to edit/supervise visually: open the existing **`docs/supervisor.html`** (`python3 scripts/frame_supervisor.py --serve` or GitHub Pages) and load the `frame_spec.json` instead of regenerating new HTML.
3. Diff edits back with `python3 scripts/frame_supervisor.py --diff orig.json supervised.json` (or **Copy Agent Changes**).

## Audio Engine Preference (Natural Voiceover)
Default fallback/robotic TTS sounds forced. Prefer natural-sounding Hindi/Hinglish/English voices:
- **Best natural quality (free tiers/local):** **Google AI Studio TTS** (`aistudio` / Gemini TTS), **ElevenLabs** (`eleven_multilingual_v2`, low stability `0.38–0.46`, style `0.28–0.40`), or **local voice cloning via Kyutai Pocket-TTS / XTTS-v2** with a warm 10s human reference sample.
- **Zero-key free fallback (much better than robotic `espeak`/`pyttsx3`):** **`edge-tts`** (e.g., `hi-IN-SwaraNeural`, `hi-IN-MadhurNeural`, `en-IN-NeerjaNeural`) or a **user-recorded `.mp3`/`.wav`** passed via `--input-audio`.

## Environment Setup
Run once on any fresh VM or Linux/Debian machine:
```bash
bash scripts/setup.sh
```
Optional headless Blender for `bpy` rendering:
```bash
bash scripts/setup.sh --with-blender
```
