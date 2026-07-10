"""Hacker News via Algolia search API. Filters AI/ML stories from last 48h."""
from datetime import datetime, timedelta, timezone

import requests

from config import HTTP_TIMEOUT, USER_AGENT
from .base import Fetcher, Item

API = "https://hn.algolia.com/api/v1/search_by_date"
KEYWORDS = ["LLM", "GPT", "Claude", "Gemini", "open source AI", "diffusion model", "Anthropic", "OpenAI"]


class HackerNewsFetcher(Fetcher):
    source = "hackernews"
    source_kind = "post"

    def __init__(self, min_points: int = 50, lookback_hours: int = 48):
        self.min_points = min_points
        self.lookback_hours = lookback_hours

    def fetch(self) -> list[Item]:
        cutoff = int((datetime.now(timezone.utc) - timedelta(hours=self.lookback_hours)).timestamp())
        seen: dict[str, Item] = {}
        for kw in KEYWORDS:
            try:
                r = requests.get(
                    API,
                    params={
                        "query": kw,
                        "tags": "story",
                        "numericFilters": f"points>{self.min_points},created_at_i>{cutoff}",
                        "hitsPerPage": 25,
                    },
                    headers={"User-Agent": USER_AGENT},
                    timeout=HTTP_TIMEOUT,
                )
                r.raise_for_status()
            except Exception:
                continue
            for h in r.json().get("hits", []):
                url = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID')}"
                if url in seen:
                    continue
                created = datetime.fromtimestamp(h.get("created_at_i", 0), tz=timezone.utc)
                seen[url] = Item(
                    source="hackernews",
                    source_kind="post",
                    url=url,
                    title=h.get("title", "").strip(),
                    author=h.get("author"),
                    published_at=created.isoformat(),
                    raw_text=None,
                    metadata={
                        "points": h.get("points"),
                        "num_comments": h.get("num_comments"),
                        "hn_id": h.get("objectID"),
                        "matched_keyword": kw,
                    },
                )
        return list(seen.values())
