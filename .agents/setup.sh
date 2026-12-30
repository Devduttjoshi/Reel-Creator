#!/usr/bin/env bash
set -euo pipefail

export DEBIAN_FRONTEND=noninteractive

# Strip non-interactive early-return guard from ~/.bashrc so bash subshells inherit PATH cleanly
sed -i '/case \$- in/,/esac/d' "$HOME/.bashrc" 2>/dev/null || true

# 1. System packages: FFmpeg, Devanagari fonts (Noto & Lohit), curl/jq
if ! command -v ffmpeg >/dev/null 2>&1 || ! fc-list :lang=hi | grep -qi "NotoSansDevanagari\|Noto Sans Devanagari"; then
  sudo apt-get update -qq
  sudo apt-get install -y -qq ffmpeg fonts-noto-core fonts-lohit-deva curl jq
fi

# 2. Node global: HyperFrames CLI + headless Chrome + core agent skills (+ remotion-to-hyperframes)
if ! command -v hyperframes >/dev/null 2>&1; then
  npm install -g hyperframes
fi
hyperframes browser ensure
hyperframes skills update
hyperframes skills update remotion-to-hyperframes

# 3. Python media, TTS, download, and Whisper stack
# Pin av>=12,<17 (binary wheel) because PyAV 19 removed metadata_errors used by faster-whisper 1.2.1.
# Pin click<8.2 to match gTTS requirement.
python3 -m pip install --quiet \
  "faster-whisper>=1.2.1" \
  "av>=12,<17" \
  "click<8.2" \
  --only-binary=av \
  piper-tts \
  "edge-tts>=7.4" \
  gTTS \
  yt-dlp \
  numpy \
  scipy \
  pillow

# Ensure ~/.local/bin is persisted on PATH if pip/tools write user binaries there
if ! grep -qxF 'export PATH="$HOME/.local/bin:$PATH"' "$HOME/.bashrc" 2>/dev/null; then
  echo 'export PATH="$HOME/.local/bin:$PATH"' >> "$HOME/.bashrc"
fi

# 4. Rhubarb Lip Sync v1.14.0 (offline phonetic viseme JSON A-H, X for Hindi/English 2D lip sync)
if ! command -v rhubarb >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/rhubarb" ]; then
  mkdir -p "$HOME/.local/opt/rhubarb" "$HOME/.local/bin"
  curl -fsSL "https://github.com/DanielSWolf/rhubarb-lip-sync/releases/download/v1.14.0/Rhubarb-Lip-Sync-1.14.0-Linux.zip" -o /tmp/rhubarb.zip
  unzip -qo /tmp/rhubarb.zip -d "$HOME/.local/opt/rhubarb"
  rm -f /tmp/rhubarb.zip
  RHUBARB_BIN=$(find "$HOME/.local/opt/rhubarb" -type f -name rhubarb | head -n 1)
  chmod +x "$RHUBARB_BIN"
  ln -sfn "$RHUBARB_BIN" "$HOME/.local/bin/rhubarb"
fi

# 5. Pre-cache faster-whisper multilingual 'small' model (supports Hindi + word timestamps)
python3 -c 'from faster_whisper import WhisperModel; WhisperModel("small", device="cpu", compute_type="int8")'

# 6. Pre-cache offline Hindi Piper neural voices
PIPER_DIR="$HOME/.local/share/piper-models"
mkdir -p "$PIPER_DIR"
for v in hi_IN-rohan-medium hi_IN-pratham-medium hi_IN-priyamvada-medium; do
  spk=$(echo "$v" | cut -d- -f2)
  qual=$(echo "$v" | cut -d- -f3)
  base_url="https://huggingface.co/rhasspy/piper-voices/resolve/main/hi/hi_IN/${spk}/${qual}/${v}"
  if [ ! -s "$PIPER_DIR/${v}.onnx" ]; then
    curl -fsSL "${base_url}.onnx" -o "$PIPER_DIR/${v}.onnx"
  fi
  if [ ! -s "$PIPER_DIR/${v}.onnx.json" ]; then
    curl -fsSL "${base_url}.onnx.json" -o "$PIPER_DIR/${v}.onnx.json"
  fi
done

echo "Reel-Creator environment setup complete!"
