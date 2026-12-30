"""Tests for TemplateBackend, Prompt Bridge, Ollama fallback, and cover generator."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from PIL import Image

from social_agent.config import load_brand_config
from social_agent.engine.ollama_backend import OllamaBackend, OllamaUnavailableError
from social_agent.engine.prompt_bridge import (
    build_web_ai_prompt,
    extract_json_object,
    parse_ai_response_to_drafts,
)
from social_agent.engine.template_backend import TemplateBackend
from social_agent.media.cover import generate_cover_image
from social_agent.media.scanner import parse_filename_hints
from social_agent.store.models import Platform, VideoAsset, VideoSpecs


def _sample_video() -> VideoAsset:
    return VideoAsset(
        id=1,
        sha256="deadbeef1234",
        filename="Panchatantra_Sher_Aur_Khargosh_Hindi.mp4",
        rel_path="Export/Panchatantra_Sher_Aur_Khargosh_Hindi.mp4",
        folder="export",
        slug="panchatantra_sher_aur_khargosh_hindi",
        series_hint="Panchatantra",
        title_hint="Sher Aur Khargosh",
        language_hint="hi",
        specs=VideoSpecs(duration_seconds=58.2, width=1080, height=1920, aspect_ratio="9:16", is_vertical=True, has_audio=True),
    )


def test_parse_filename_hints() -> None:
    series, title, lang = parse_filename_hints("Panchatantra_Sher_Aur_Khargosh_Hindi.mp4")
    assert series == "Panchatantra"
    assert title == "Sher Aur Khargosh"
    assert lang == "hi"


def test_template_backend_generates_multilingual_drafts() -> None:
    brand = load_brand_config()
    video = _sample_video()
    drafts = TemplateBackend().generate_drafts(
        video=video,
        brand=brand,
        platforms=[Platform.INSTAGRAM, Platform.YOUTUBE],
        recent_hashtags={},
        style_refs=[],
    )
    assert len(drafts) == 2
    ig = next(d for d in drafts if d.platform == Platform.INSTAGRAM)
    yt = next(d for d in drafts if d.platform == Platform.YOUTUBE)
    assert "शेर" in ig.cover_text
    assert ig.captions.hi and ig.captions.hinglish and ig.captions.en
    assert "#Shorts" in yt.hashtags
    assert len(yt.title) <= 100
    assert yt.made_for_kids_review_needed is True


def test_prompt_bridge_round_trip() -> None:
    brand = load_brand_config()
    video = _sample_video()
    prompt = build_web_ai_prompt(video, brand, [Platform.INSTAGRAM, Platform.YOUTUBE], [], {})
    assert "STRICT JSON ONLY" in prompt
    assert "Sher Aur Khargosh" in prompt

    fenced = """Here you go!
```json
{
  "instagram": {
    "title": "शेर और खरगोश",
    "hooks": ["ताकत या अक्ल?"],
    "captions": {"hi": "हिंदी", "hinglish": "Hinglish", "en": "English"},
    "hashtags": ["Panchatantra", "#ReelsIndia"],
    "first_comment": "कौन-सी कहानी अगली?",
    "cover_text": "शेर और खरगोश",
    "cover_subtitle": "पंचतंत्र"
  }
}
```"""
    parsed = extract_json_object(fenced)
    assert "instagram" in parsed
    drafts = parse_ai_response_to_drafts(fenced, video, brand)
    assert len(drafts) == 1
    assert drafts[0].hashtags[0] == "#Panchatantra"


def test_ollama_backend_handles_offline_and_mocked_response() -> None:
    brand = load_brand_config()
    video = _sample_video()
    ollama = OllamaBackend(base_url="http://127.0.0.1:9", model="qwen2.5:7b", timeout_seconds=1)
    assert ollama.is_available() is False
    try:
        ollama.generate_drafts(video, brand, [Platform.INSTAGRAM], {}, [])
        raise AssertionError("Expected OllamaUnavailableError")
    except OllamaUnavailableError:
        pass

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "message": {
            "content": '{"instagram":{"title":"Mock","captions":{"en":"Hi"},"hashtags":["#Test"]}}'
        }
    }
    with patch("social_agent.engine.ollama_backend.httpx.post", return_value=mock_resp):
        drafts = ollama.generate_drafts(video, brand, [Platform.INSTAGRAM], {}, [])
        assert len(drafts) == 1
        assert drafts[0].backend_used == "ollama:qwen2.5:7b"


def test_cover_generator_creates_vertical_png(tmp_path: Path) -> None:
    src = tmp_path / "frame.jpg"
    Image.new("RGB", (1280, 720), (45, 75, 110)).save(src)
    out = tmp_path / "cover.png"
    generate_cover_image(src, out, title="शेर और खरगोश", subtitle="पंचतंत्र की सीख", badge="Panchatantra")
    assert out.exists()
    with Image.open(out) as img:
        assert img.size == (1080, 1920)
