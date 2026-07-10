"""Fetch top posts from AI-related subreddits via the public JSON API."""
from datetime import datetime, timezone

import requests

from config import HTTP_TIMEOUT
from .base import Fetcher, Item

# Reddit requires a specific UA format (else returns 429/empty).
UA = "python:ai-daily:v0.1 (by u/ai-daily-bot)"

SUBREDDITS = [
    ("LocalLLaMA", "day"),
    ("MachineLearning", "day"),
    ("StableDiffusion", "day"),
    ("singularity", "day"),
]


class RedditFetcher(Fetcher):
    source_kind = "post"

    def __init__(self, subreddit: str, time_window: str = "day", limit: int = 25):
        self.source = f"reddit/r/{subreddit}"
        self.subreddit = subreddit
        self.time_window = time_window
        self.limit = limit

    def fetch(self) -> list[Item]:
        url = f"https://www.reddit.com/r/{self.subreddit}/top.json"
        params = {"t": self.time_window, "limit": self.limit}
        r = requests.get(
            url, params=params,
            headers={"User-Agent": UA},
            timeout=HTTP_TIMEOUT,
        )
        if r.status_code != 200:
            return []
        try:
            payload = r.json()
        except Exception:
            return []
        items: list[Item] = []
        for child in payload.get("data", {}).get("children", []):
            d = child.get("data", {})
            score = d.get("score") or 0
            if score < 30:
                continue
            created = datetime.fromtimestamp(d.get("created_utc", 0), tz=timezone.utc)
            items.append(
                Item(
                    source=self.source,
                    source_kind="post",
                    url=f"https://reddit.com{d.get('permalink','')}",
                    title=d.get("title", "").strip(),
                    author=d.get("author"),
                    org=None,
                    published_at=created.isoformat(),
                    raw_text=(d.get("selftext") or "")[:2000],
                    metadata={
                        "score": score,
                        "num_comments": d.get("num_comments"),
                        "subreddit": self.subreddit,
                        "external_url": d.get("url"),
                    },
                )
            )
        return items


def reddit_fetchers() -> list[RedditFetcher]:
    return [RedditFetcher(sub, win) for sub, win in SUBREDDITS]
