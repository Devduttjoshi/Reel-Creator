"""Local 9:16 cover thumbnail generator using Pillow (+ Devanagari font detection)."""

from __future__ import annotations

import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

TARGET_W = 1080
TARGET_H = 1920

DEVA_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
]

LATIN_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]


def has_devanagari(text: str) -> bool:
    return any("\u0900" <= ch <= "\u097F" for ch in text)


def find_font_path(prefer_devanagari: bool = False) -> str | None:
    candidates = DEVA_FONT_CANDIDATES + LATIN_FONT_CANDIDATES if prefer_devanagari else LATIN_FONT_CANDIDATES + DEVA_FONT_CANDIDATES
    for path in candidates:
        if Path(path).exists():
            return path
    return None


def font_status() -> dict[str, object]:
    deva_path = find_font_path(prefer_devanagari=True)
    return {
        "devanagari_font": deva_path,
        "raqm_shaping": bool(features.check("raqm")),
    }


def _load_font(size: int, text: str) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    font_path = find_font_path(prefer_devanagari=has_devanagari(text))
    if font_path:
        try:
            return ImageFont.truetype(font_path, size=size)
        except OSError:
            pass
    return ImageFont.load_default()


def _center_crop_vertical(img: Image.Image, target_w: int = TARGET_W, target_h: int = TARGET_H) -> Image.Image:
    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h

    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        cropped = img.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        cropped = img.crop((0, top, src_w, top + new_h))

    return cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)


def _apply_gradient_scrim(base: Image.Image, position: str = "bottom") -> Image.Image:
    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    w, h = base.size

    if position == "top":
        band_h = int(h * 0.42)
        for y in range(band_h):
            alpha = int(205 * (1 - y / band_h) ** 1.4)
            draw.line([(0, y), (w, y)], fill=(12, 10, 18, alpha))
    else:
        band_start = int(h * 0.48)
        band_h = h - band_start
        for i in range(band_h):
            alpha = int(220 * (i / band_h) ** 1.35)
            y = band_start + i
            draw.line([(0, y), (w, y)], fill=(12, 10, 18, alpha))

    return Image.alpha_composite(base.convert("RGBA"), overlay)


def generate_cover_image(
    frame_path: Path,
    output_path: Path,
    title: str,
    subtitle: str = "",
    badge: str = "",
    position: str = "top",
    accent_color: str = "#FFB703",
) -> Path:
    """Create a 1080x1920 vertical cover PNG from an extracted keyframe with styled text."""
    with Image.open(frame_path) as raw_img:
        canvas = _center_crop_vertical(raw_img.convert("RGB"))

    composed = _apply_gradient_scrim(canvas, position=position)
    draw = ImageDraw.Draw(composed)

    margin_x = 76
    max_text_width = TARGET_W - (margin_x * 2)

    title_text = title.strip().replace("•", "|")
    subtitle_text = subtitle.strip().replace("•", "|")
    badge_text = badge.strip().upper().replace("•", "|")

    title_font = _load_font(84 if len(title_text) <= 22 else 68, title_text)
    sub_font = _load_font(44, subtitle_text)
    badge_font = _load_font(30, badge_text)

    title_lines = textwrap.wrap(title_text, width=18 if len(title_text) <= 26 else 22)[:3]
    sub_lines = textwrap.wrap(subtitle_text, width=30)[:2] if subtitle_text else []

    line_gap = 18
    title_h = len(title_lines) * 96
    sub_h = len(sub_lines) * 56 if sub_lines else 0
    badge_h = 62 if badge_text else 0
    total_h = badge_h + title_h + sub_h + (24 if sub_lines else 0)

    y = 140 if position == "top" else max(160, TARGET_H - total_h - 190)

    if badge_text:
        bbox = draw.textbbox((0, 0), badge_text, font=badge_font)
        bw = bbox[2] - bbox[0] + 44
        draw.rounded_rectangle(
            [margin_x, y, margin_x + bw, y + 48],
            radius=24,
            fill=accent_color,
        )
        draw.text((margin_x + 22, y + 8), badge_text, font=badge_font, fill="#111111")
        y += 72

    for line in title_lines:
        bbox = draw.textbbox((0, 0), line, font=title_font)
        # Keep centered-left visual weight inside safe margins
        x = margin_x
        if bbox[2] - bbox[0] > max_text_width:
            x = max(32, margin_x - 24)
        # Subtle shadow for legibility
        draw.text((x + 3, y + 4), line, font=title_font, fill=(0, 0, 0, 190))
        draw.text((x, y), line, font=title_font, fill="#FFFFFF")
        y += 88 + line_gap // 2

    if sub_lines:
        y += 16
        # Accent divider bar
        draw.rounded_rectangle([margin_x, y, margin_x + 120, y + 6], radius=3, fill=accent_color)
        y += 22
        for line in sub_lines:
            draw.text((margin_x + 2, y + 2), line, font=sub_font, fill=(0, 0, 0, 180))
            draw.text((margin_x, y), line, font=sub_font, fill="#F3F4F6")
            y += 54

    output_path.parent.mkdir(parents=True, exist_ok=True)
    composed.convert("RGB").save(output_path, format="PNG", optimize=True)
    return output_path
