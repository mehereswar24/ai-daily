"""Fetch trending / recent models from HuggingFace Hub.

Uses the public REST API directly. The `huggingface_hub` SDK shape varies
between versions; raw HTTP is simpler and stable.
"""
from datetime import datetime, timedelta, timezone

import requests

from config import HTTP_TIMEOUT, USER_AGENT
from .base import Fetcher, Item

API = "https://huggingface.co/api/models"

# Sweep these pipeline tags individually so every modality (audio, vision,
# robotics, 3D, …) gets fresh releases — a global recency sweep is otherwise
# dominated by text-generation and starves the niche categories.
PIPELINE_TAGS = [
    "text-generation", "text-to-speech", "automatic-speech-recognition",
    "audio-to-audio", "text-to-audio", "text-to-image", "image-to-image",
    "text-to-video", "image-to-video", "image-text-to-text",
    "visual-question-answering", "video-text-to-text", "any-to-any",
    "feature-extraction", "sentence-similarity", "translation", "summarization",
    "object-detection", "image-segmentation", "depth-estimation",
    "zero-shot-image-classification", "text-to-3d", "image-to-3d", "robotics",
    "fill-mask", "time-series-forecasting", "text-ranking", "mask-generation",
    # Broader coverage — pull more models across more task types.
    "text-classification", "token-classification", "question-answering",
    "zero-shot-classification", "text2text-generation", "image-classification",
    "image-to-text", "image-feature-extraction", "video-classification",
    "audio-classification", "table-question-answering",
    "document-question-answering", "unconditional-image-generation",
    "reinforcement-learning", "keypoint-detection",
]


class HuggingFaceFetcher(Fetcher):
    source = "huggingface"
    source_kind = "model"

    def __init__(self, top_n: int = 500, lookback_hours: int = 336,
                 recent_pages: int = 30, per_tag: int = 200, per_org: int = 150):
        self.top_n = top_n
        self.lookback_hours = lookback_hours
        self.recent_pages = recent_pages
        self.per_tag = per_tag
        self.per_org = per_org

    def fetch(self) -> list[Item]:
        items: dict[str, Item] = {}
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.lookback_hours)

        # Trending — most-buzzed-about right now (always kept).
        for m in self._call(sort="trendingScore", limit=self.top_n):
            items.setdefault(m["id"], self._to_item(m))

        def add_recent(rows: list[dict]) -> None:
            for m in rows:
                mid = m["id"]
                if mid in items:
                    continue
                created = _parse_dt(m.get("createdAt"))
                if created and created < cutoff:
                    continue
                if not _has_signal(m):
                    continue
                items[mid] = self._to_item(m)

        # Recently created across several pages — catch fresh drops.
        add_recent(self._call_paged(sort="createdAt", limit=self.top_n, pages=self.recent_pages))

        # Per-pipeline-tag recency sweep so niche modalities are represented.
        for tag in PIPELINE_TAGS:
            try:
                add_recent(self._call(sort="createdAt", limit=self.per_tag, pipeline_tag=tag))
            except Exception:
                continue  # one bad tag shouldn't sink the whole fetch

        # Org sweep — each major lab's top models by downloads, kept regardless
        # of recency. Flagship models (Kimi, DeepSeek, Qwen, …) are evergreen
        # references the user expects to always find, even if released months ago.
        for org in sorted(KNOWN_ORGS):
            try:
                for m in self._call(sort="downloads", limit=self.per_org, author=org):
                    items.setdefault(m["id"], self._to_item(m))
            except Exception:
                continue

        return list(items.values())

    def _call(self, sort: str, limit: int, pipeline_tag: str | None = None,
              author: str | None = None) -> list[dict]:
        params = {"sort": sort, "direction": "-1", "limit": limit, "full": "true"}
        if pipeline_tag:
            params["pipeline_tag"] = pipeline_tag
        if author:
            params["author"] = author
        r = requests.get(
            API, params=params,
            headers={"User-Agent": USER_AGENT}, timeout=HTTP_TIMEOUT,
        )
        r.raise_for_status()
        return r.json()

    def _call_paged(self, sort: str, limit: int, pages: int) -> list[dict]:
        """Follow HF cursor pagination (Link: rel=next) for up to `pages` pages."""
        out: list[dict] = []
        url = API
        params: dict | None = {"sort": sort, "direction": "-1", "limit": limit, "full": "true"}
        for _ in range(pages):
            r = requests.get(
                url, params=params,
                headers={"User-Agent": USER_AGENT}, timeout=HTTP_TIMEOUT,
            )
            r.raise_for_status()
            out.extend(r.json())
            nxt = _next_link(r.headers.get("Link"))
            if not nxt:
                break
            url, params = nxt, None  # next link already carries the cursor
        return out

    def iter_by_downloads(self, max_models: int, page_limit: int = 1000):
        """Stream the top `max_models` models by all-time downloads via cursor
        pagination. Yields Items. Used by scripts/backfill_models.py for the
        deep bulk sweep — bypasses the junk filter on purpose (we're explicitly
        grabbing breadth, ranked by real usage). Retries transient errors."""
        import time
        url = API
        params: dict | None = {"sort": "downloads", "direction": "-1",
                               "limit": page_limit, "full": "true"}
        seen = 0
        while seen < max_models:
            for attempt in range(4):
                try:
                    r = requests.get(url, params=params,
                                     headers={"User-Agent": USER_AGENT}, timeout=HTTP_TIMEOUT)
                    if r.status_code == 429:
                        time.sleep(2 * (attempt + 1))
                        continue
                    r.raise_for_status()
                    break
                except Exception:
                    if attempt == 3:
                        return
                    time.sleep(1.5 * (attempt + 1))
            rows = r.json()
            if not rows:
                return
            for m in rows:
                yield self._to_item(m)
                seen += 1
                if seen >= max_models:
                    return
            nxt = _next_link(r.headers.get("Link"))
            if not nxt:
                return
            url, params = nxt, None

    @staticmethod
    def _to_item(m: dict) -> Item:
        mid = m["id"]
        org = mid.split("/")[0] if "/" in mid else None
        created = _parse_dt(m.get("createdAt"))
        return Item(
            source="huggingface",
            source_kind="model",
            url=f"https://huggingface.co/{mid}",
            title=mid,
            author=org,
            org=org,
            published_at=created.isoformat() if created else None,
            raw_text=None,
            metadata={
                "pipeline_tag": m.get("pipeline_tag"),
                "tags": m.get("tags") or [],
                "downloads": m.get("downloads"),
                "likes": m.get("likes"),
                "trending_score": m.get("trendingScore"),
                "library_name": m.get("library_name"),
            },
        )


# Orgs we always trust (recent drops are interesting even if zero downloads yet).
KNOWN_ORGS = {
    "openai", "anthropic", "meta-llama", "meta", "google", "google-research", "google-deepmind",
    "mistralai", "qwen", "Qwen", "deepseek-ai", "xai-org", "microsoft", "nvidia", "stabilityai",
    "stability-ai", "black-forest-labs", "BAAI", "tiiuae", "01-ai", "Snowflake", "Snowflake-Labs",
    "ibm-granite", "ibm", "cohere", "CohereLabs", "ai21labs", "moonshotai", "zhipuai",
    "bytedance-research", "ByteDance", "tencent", "alibaba", "Alibaba-NLP", "openbmb",
    "LiquidAI", "MiniMaxAI", "perplexity", "amazon", "apple", "huggingface", "AI-MO",
    "SakanaAI", "Salesforce", "facebook", "intel", "togethercomputer", "WhisperSpeech",
    "argilla", "HuggingFaceM4", "HuggingFaceTB", "Snowflake", "NousResearch",
    "meituan-longcat", "Skywork", "Tencent-Hunyuan",
    # Broader lab coverage.
    "allenai", "EleutherAI", "databricks", "upstage", "OpenGVLab", "internlm",
    "LG-AI-Research", "kakaobrain", "rinna", "sarvamai", "CohereForAI", "RekaAI",
    "inceptionai", "THUDM", "Wan-AI", "jinaai", "nomic-ai", "state-spaces",
    "AIDC-AI", "rhymes-ai", "PleIAs", "ServiceNow-AI", "bigcode", "bigscience",
    "Efficient-Large-Model", "OpenMOSS", "internlm", "OpenBMB", "Kwai-Keye",
    "tencent-Hunyuan", "XiaomiMiMo", "baidu", "JetBrains", "unsloth",
}


def _has_signal(m: dict) -> bool:
    """Drop obvious junk uploads from the recent-created sweep."""
    mid = m.get("id", "")
    org = mid.split("/")[0] if "/" in mid else ""
    if org in KNOWN_ORGS:
        return True
    if (m.get("downloads") or 0) >= 2:
        return True
    if (m.get("likes") or 0) >= 1:
        return True
    if m.get("pipeline_tag"):
        return True
    return False


def _next_link(link_header: str | None) -> str | None:
    """Extract the rel="next" URL from an RFC-5988 Link header."""
    if not link_header:
        return None
    for part in link_header.split(","):
        if 'rel="next"' in part:
            lo, hi = part.find("<"), part.find(">")
            if lo != -1 and hi != -1:
                return part[lo + 1:hi]
    return None


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
    except Exception:
        return None
