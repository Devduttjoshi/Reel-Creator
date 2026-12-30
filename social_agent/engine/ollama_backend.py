"""Optional 100% free local LLM backend powered by Ollama (http://localhost:11434)."""

from __future__ import annotations

import httpx

from social_agent.config import BrandConfig
from social_agent.engine.prompt_bridge import build_web_ai_prompt, parse_ai_response_to_drafts
from social_agent.store.models import (
    CommentIntent,
    Platform,
    PostDraft,
    StyleReferenceItem,
    VideoAsset,
)


class OllamaUnavailableError(RuntimeError):
    """Raised when local Ollama daemon is not reachable."""


class OllamaBackend:
    """Talks directly to a local Ollama server — zero API keys, zero cloud cost."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_seconds: int = 120) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout_seconds

    def is_available(self) -> bool:
        try:
            resp = httpx.get(f"{self.base_url}/api/tags", timeout=3.0)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def _chat(self, prompt: str, json_mode: bool = True) -> str:
        payload: dict[str, object] = {
            "model": self.model,
            "stream": False,
            "messages": [{"role": "user", "content": prompt}],
        }
        if json_mode:
            payload["format"] = "json"
        try:
            resp = httpx.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return str(data.get("message", {}).get("content", ""))
        except httpx.HTTPError as exc:
            raise OllamaUnavailableError(
                f"Local Ollama server not reachable at {self.base_url}. "
                f"Start it free with: ollama serve && ollama pull {self.model}"
            ) from exc

    def generate_drafts(
        self,
        video: VideoAsset,
        brand: BrandConfig,
        platforms: list[Platform],
        recent_hashtags: dict[str, set[str]],
        style_refs: list[StyleReferenceItem],
        analytics_hint: str = "",
    ) -> list[PostDraft]:
        prompt = build_web_ai_prompt(
            video=video,
            brand=brand,
            platforms=platforms,
            style_refs=style_refs,
            recent_hashtags=recent_hashtags,
            analytics_hint=analytics_hint,
        )
        raw = self._chat(prompt, json_mode=True)
        return parse_ai_response_to_drafts(raw, video, brand, backend_label=f"ollama:{self.model}")

    def draft_reply(
        self,
        comment_text: str,
        intent: CommentIntent,
        language: str,
        brand: BrandConfig,
        author: str = "",
    ) -> str:
        if intent == CommentIntent.SPAM:
            return ""
        prompt = (
            f"Write ONE short, warm social media comment reply (under 25 words) for {brand.brand_name}.\n"
            f"Tone: {brand.tone}\n"
            f"Reply language: {language} (hi=Hindi Devanagari, hinglish=Roman Hindi, en=English)\n"
            f"Comment intent: {intent.value}\n"
            f"Author: {author or 'viewer'}\n"
            f"Comment: {comment_text}\n"
            "Return ONLY the reply text."
        )
        return self._chat(prompt, json_mode=False).strip().strip('"')
