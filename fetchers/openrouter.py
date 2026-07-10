"""Fetch the OpenRouter model catalog — covers CLOSED-source frontier models
(OpenAI GPT, Anthropic Claude, Google Gemini, xAI Grok, …) that never appear on
HuggingFace, alongside hosted open models. Each entry carries context length,
pricing, and input/output modalities.
"""
from datetime import datetime, timezone

import requests

from config import HTTP_TIMEOUT, USER_AGENT
from .base import Fetcher, Item

API = "https://openrouter.ai/api/v1/models"

# Providers whose models are proprietary / closed-weight.
CLOSED_PROVIDERS = {
    "openai", "anthropic", "google", "x-ai", "xai", "perplexity",
    "cohere", "ai21", "amazon", "inflection",
}


def _pipeline_tag(arch: dict) -> str:
    """Map OpenRouter modality to an HF-style pipeline_tag so the existing
    classifier routes it to the right category. Frontier chat models accept
    images/audio as input but are still LLMs at the product level, so we key on
    OUTPUT modality and default everything else to text-generation (→ LLM)."""
    outs = set(arch.get("output_modalities") or [])
    if "image" in outs:
        return "text-to-image"
    if "audio" in outs:
        return "text-to-speech"
    return "text-generation"          # chat / multimodal LLM


class OpenRouterFetcher(Fetcher):
    source = "openrouter"
    source_kind = "model"

    def __init__(self, lookback_hours: int = 72):
        # Catalog is small (~350); we keep all of it regardless of lookback so
        # the frontier closed models are always browsable.
        self.lookback_hours = lookback_hours

    def fetch(self) -> list[Item]:
        r = requests.get(API, headers={"User-Agent": USER_AGENT}, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        data = r.json().get("data", [])

        items: list[Item] = []
        for m in data:
            mid = m.get("id") or ""
            if not mid:
                continue
            mid = mid.lstrip("~")  # OpenRouter prefixes some aliases with ~
            provider = mid.split("/")[0].lower()
            arch = m.get("architecture") or {}
            created = m.get("created")
            published = (
                datetime.fromtimestamp(created, tz=timezone.utc).isoformat()
                if created else None
            )
            items.append(Item(
                source="openrouter",
                source_kind="model",
                url=f"https://openrouter.ai/{mid}",
                title=m.get("name") or mid,
                author=provider,
                org=provider,
                published_at=published,
                raw_text=m.get("description"),
                metadata={
                    "pipeline_tag": _pipeline_tag(arch),
                    "tags": [],  # don't feed modality words to the keyword classifier
                    "input_modalities": list(arch.get("input_modalities") or []),
                    "context_length": m.get("context_length"),
                    "pricing": m.get("pricing"),
                    "modality": arch.get("modality"),
                    "closed_source": provider in CLOSED_PROVIDERS,
                    "provider": provider,
                    "openrouter_id": mid,
                },
            ))
        return items
