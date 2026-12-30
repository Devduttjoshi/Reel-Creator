---
name: reel-production
description: Fast, high-quality vertical reel production workflow for Reel-Creator combining HyperFrames (HTML/GSAP to MP4), faster-whisper (Hindi/English word-level timestamps), multi-voice Hindi TTS (Piper + edge-tts), and FFmpeg audio mastering.
---
# Reel-Creator Video Production Workflow

Use this workflow to build vertical 9:16 reels (especially Hindi storytelling/Panchatantra reels) faster and with cleaner animation than raw FFmpeg `zoompan`.

## Installed Stack

- **HyperFrames (`hyperframes`)**: HTML/CSS/SVG/GSAP → MP4 via cached `chrome-headless-shell`.
  - Core skills installed in `~/.agents/skills/`: `hyperframes`, `hyperframes-cli`, `hyperframes-registry`, `media-use`, `reverse-any-video`, `style-sampling`.
  - ~10× faster rendering than per-frame FFmpeg `scale+zoompan` on CPU (e.g., 2s 1080×1920 @ 30fps renders in ~6s).
- **Whisper (`faster-whisper`)**: Multilingual `small` model pre-cached (`int8` CPU) with `av>=12,<17` pinned (avoids PyAV 19 `metadata_errors` incompatibility).
- **Offline Hindi neural voices (`piper-tts`)**: Cached in `~/.local/share/piper-models/`:
  - `hi_IN-pratham-medium.onnx` — warm male narrator
  - `hi_IN-rohan-medium.onnx` — male character voice (pitch-shift deeper via `aresample=48000,asetrate=48000*0.82,aresample=48000,atempo=1.16` + bass EQ + subtle `aecho` for lion/king/villain roles)
  - `hi_IN-priyamvada-medium.onnx` — gentle female / chorus fallback
- **Expressive Hindi character voice (`edge-tts`)**: `hi-IN-SwaraNeural` works cleanly for witty/lively characters (note: `hi-IN-MadhurNeural` may disconnect with WS close 1006 on cloud IPs; always keep Piper as fallback).
- **Fonts & Media**: `ffmpeg`/`ffprobe`, `NotoSansDevanagari-Bold.ttf`, `NotoSansDevanagari-Regular.ttf`, `Lohit-Devanagari.ttf`, Pillow with `raqm` (HarfBuzz shaping), `numpy`, `scipy`.

## Mandatory Pre-Render Gate

Before continuing with a full render of any reel, **always ask the user** to confirm these four preferences (unless already specified for the current video):

1. **Language** (e.g., Hindi, Hinglish, English, or bilingual captions)
2. **Font style** (e.g., bold modern Devanagari sans, classic storybook serif, playful/rounded display, or custom font)
3. **Animation style** (e.g., subtle Ken Burns pan/zoom, dynamic comic pop/shake, kinetic word-by-word karaoke captions, parallax/layered motion)
4. **Transition styles** (e.g., soft cross-dissolve, cinematic zoom cut, directional whip/slide wipe, ink/radial wipe, or hard story cuts)

## Recommended Fast Production Pipeline

1. **Inspect reference reels** (**Google Drive first**: `Reel-Creator` folder ID `1lzCsTPUb3WjL7k_bB7Ui9Nydc60ngzfn` → `Raw Video` folder ID `10uGZwA-XrdrjVXYVk64PGfJR7n873FmB` and `Style descriptions` folder ID `16vT6JIhknTFpIXDClikVcevjlk2M9nHa` via `gdrive readonly ls` / `gdrive readonly download`, plus any local `Raw video/` or `Style reference/`):
   - Probe resolution, fps, duration, and loudness with `ffprobe` / `ffmpeg -af volumedetect`.
   - Extract a 4×3 contact sheet (`tile=4x3`) and short audio sample to match pacing, art direction, and volume.
2. **Generate consistent visual assets**:
   - Create 9:16 hero character/style frames first, then pass them as image references for subsequent scenes so characters and ink/cel-shading stay consistent. Keep images free of text and watermarks.
3. **Generate multi-voice Hindi audio & word timestamps**:
   - Synthesize narration & dialogue with Piper (and `edge-tts` for expressive lines with Piper fallback).
   - Run `faster-whisper` (`compute_type="int8"`, `language="hi"`, `word_timestamps=True`) for karaoke / word-by-word caption timing:
     ```python
     from faster_whisper import WhisperModel
     model = WhisperModel("small", device="cpu", compute_type="int8")
     segments, info = model.transcribe("audio.mp3", language="hi", word_timestamps=True)
     ```
   - Layer soft Raga-inspired drone/melody + story SFX and mix with FFmpeg sidechain ducking (`loudnorm=I=-14:TP=-1.5:LRA=11` or matching reference `-18 dB` mean).
4. **Animate & render with HyperFrames (instead of FFmpeg `zoompan`)**:
   - Start from `hyperframes init <project> --skip-skills`.
   - Search ~450 ready-made blocks/components first: `hyperframes catalog --query "<effect in English>" --json`, install with `hyperframes add <name> --json`.
   - Keep one scene per sub-composition under `compositions/` (avoids `nested_structure_needs_subcomposition` lint warnings and keeps Studio editing clean).
   - Load Devanagari fonts locally via `@font-face` pointing to `assets/fonts/NotoSansDevanagari-Bold.ttf` (never rely on system font names or missing glyphs like `•` U+2022; draw dots/dividers with CSS/SVG).
   - Follow the HyperFrames contract: `class="clip"`, `data-start`, `data-duration`, paused GSAP timeline registered on `window.__timelines["<composition-id>"]`, never tween `visibility`/`display` on `.clip`, never `repeat: -1`.
   - Gate with `hyperframes check --json` and inspect `hyperframes snapshot` PNGs before rendering.
   - Render: `hyperframes render --quality draft -o out.mp4` (iterate) → `--quality delivery` (final), then verify decoded frames (title card, mid-scene Devanagari captions, ending moral card) with `ffprobe` and visual frame checks.
   - **Always save finished reels to Google Drive:** Upload the final MP4 to `Reel-Creator` (`1lzCsTPUb3WjL7k_bB7Ui9Nydc60ngzfn`) via `gdrive mutate upload <out.mp4> --parent 1lzCsTPUb3WjL7k_bB7Ui9Nydc60ngzfn`.
5. **Other HyperFrames modes**:
   - **Remaking an existing video frame-by-frame**: use `reverse-any-video` (HyperFrames Pro feature; for painted/animated films follow its `references/animated.md`).
   - **New episode in a proven series style**: use `style-sampling` (HyperFrames Pro feature).
   - **Quick single-command cuts/joins/reframes/checks**: use `ffmpeg-skill`.
   - **Remotion status**: Not required for this repo — HyperFrames handles HTML/CSS/SVG/GSAP rendering faster on CPU, and the `remotion-to-hyperframes` skill is installed if a Remotion source ever needs converting.

## Lip Sync & Character Motion (from `Style reference/DeUXV1cocMr.mp4`)

Reference benchmark (`DeUXV1cocMr.mp4` — Hindi Fox & Goat fable, `720×1280`, `30 fps`, `58.91s`, `-18.8 dB` mean):

- **Pacing & Framing**: Tighter ~60s arc with **~24 hard cuts (~2.4s average shot length)** alternating wide establishing shots, vertical over-the-rim depth shots (looking up/down the well), and expressive close-ups.
- **Character Acting & Lip Sync Patterns**:
  - **Syllable-rate jaw cycle**: Mouth alternates open/closed every ~0.2–0.3s in sync with stressed syllables (not held open across sentences).
  - **Secondary face motion**: Raised/furrowed brows on emotion, natural blinks every ~2–4s (especially on pauses or sad/sly beats), subtle head dip/bob on stressed words.
  - **Limb & prop gestures**: Raised paw/hand moves rhythmically with dialogue; simultaneous reactions from listening characters in frame.
  - **Atmospheric motion**: Volumetric god-ray shafts, concentric water ripples, falling droplets, and clean unobstructed character framing.

### How to Produce Lip Sync & Motion Here

1. **Local / free 2D viseme lip sync (`Rhubarb Lip Sync v1.14.0` + HyperFrames)**:
   - Generate frame-accurate Preston Blair mouth cues (`A–H, X`) from any Hindi/English WAV offline:
     ```bash
     rhubarb -r phonetic -f json dialogue.wav -o mouth_cues.json
     ```
   - Inside a HyperFrames composition, swap layered mouth SVG/PNG shapes (`A` closed, `B–D` open vowels, `E–F` rounded `O/U`, `G–H` teeth/consonants, `X` rest) on the exact `start`/`end` cue times using a paused GSAP timeline (`tl.set`).
   - Layer secondary motion in GSAP: subtle head-bob (`rotation`/`y`), periodic blink swaps, brow tilt, parallax background drift, and animated CSS/SVG water ripples/sunbeam shafts/particles.
2. **Full organic AI character acting (closest match to `DeUXV1cocMr.mp4`)**:
   - Generate clean text-free start plates per ~2–4s shot, animate character speech/body motion with an image-to-video + lip-sync model (e.g., Gemini Omni, HeyGen, Kling), then cut, grade, mix audio, and add optional captions in HyperFrames (see `reverse-any-video/references/animated.md`).

## Common Pitfalls Avoided

- **Missing Devanagari glyphs**: `NotoSansDevanagari-Regular.ttf` lacks bullet `•` (U+2022) — use CSS/SVG circles or em-dash `—`.
- **Single-frame PNG fades in FFmpeg**: Always pass `-loop 1` and shift PTS when using `fade=alpha=1`, otherwise FFmpeg repeats the transparent frame `t=0` forever.
- **PyAV + faster-whisper**: Keep `av>=12,<17` pinned so `av.open(..., metadata_errors="ignore")` works without crashing.
