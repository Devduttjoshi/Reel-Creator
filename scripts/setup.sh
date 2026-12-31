#!/usr/bin/env bash
# Repeatable, idempotent environment setup for Reel-Creator.
# Installs system tools and Python dev dependencies on any fresh VM or Debian/Ubuntu machine.
# Usage:
#   bash scripts/setup.sh                  # Core tools (ffmpeg, Noto fonts, Python deps)
#   bash scripts/setup.sh --with-whisper   # Include optional local faster-whisper
#   bash scripts/setup.sh --with-blender   # Include optional headless Blender (for bpy rendering)
set -euo pipefail

WITH_WHISPER=0
WITH_BLENDER=0

for arg in "$@"; do
  case "$arg" in
    --with-whisper) WITH_WHISPER=1 ;;
    --with-blender) WITH_BLENDER=1 ;;
    *)
      echo "Unknown flag: $arg" >&2
      echo "Usage: bash scripts/setup.sh [--with-whisper] [--with-blender]" >&2
      exit 1
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "==> Setting up Reel-Creator at $REPO_ROOT"

# 1. System packages (Debian/Ubuntu)
if command -v apt-get >/dev/null 2>&1; then
  PKGS=()
  command -v ffmpeg >/dev/null 2>&1 || PKGS+=(ffmpeg)
  dpkg -s fonts-noto-core >/dev/null 2>&1 || PKGS+=(fonts-noto-core)
  if [ "$WITH_BLENDER" -eq 1 ] && ! command -v blender >/dev/null 2>&1; then
    PKGS+=(blender)
  fi

  if [ "${#PKGS[@]}" -gt 0 ]; then
    echo "==> Installing system packages: ${PKGS[*]}"
    sudo apt-get update -qq
    sudo apt-get install -y --no-install-recommends "${PKGS[@]}"
  else
    echo "==> System packages already present."
  fi
else
  echo "==> Non-apt OS detected; ensure ffmpeg, fonts-noto-core (Devanagari/Latin fonts), and optionally blender are installed."
fi

# 2. Python dependencies via uv
if command -v uv >/dev/null 2>&1; then
  cd "$REPO_ROOT"
  if [ "$WITH_WHISPER" -eq 1 ]; then
    echo "==> Syncing Python dependencies (dev + whisper)"
    uv sync --dev --extra whisper
  else
    echo "==> Syncing Python dependencies (dev)"
    uv sync --dev
  fi
else
  echo "WARNING: uv not found. Install from https://docs.astral.sh/uv/getting-started/installation/" >&2
fi

# 3. Mirror repo skills to ~/.gemini/config/skills only if explicitly desired (workspace .agents/skills/ is auto-discovered)
echo "==> Shared skills present in .agents/skills/: $(ls -1 "$REPO_ROOT/.agents/skills" 2>/dev/null | wc -l)"

# 4. Report tool readiness
echo "==> Tool check:"
for tool in ffmpeg ffprobe node uv uvx playwright python3 blender; do
  if command -v "$tool" >/dev/null 2>&1; then
    echo "    [ok]      $tool -> $(command -v "$tool")"
  else
    echo "    [missing] $tool"
  fi
done

echo ""
echo "Note: Live Blender MCP (ahujasid/mcp-for-blender) requires a desktop Blender GUI."
echo "      Run 'uvx mcp-for-blender setup' on your local machine, not a headless remote VM."
echo "==> Done."
