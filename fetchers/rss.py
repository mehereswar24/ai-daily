"""Generic RSS/Atom fetcher. Used for lab blogs and newsletters."""
from datetime import datetime, timedelta, timezone
from time import mktime

import feedparser
import requests

from config import HTTP_TIMEOUT, USER_AGENT
from .base import Fetcher, Item


class RssFetcher(Fetcher):
    """Configure with a name, feed URL, and optional org/source_kind."""

    source_kind = "blog"

    def __init__(
        self,
        source: str,
        url: str,
        org: str | None = None,
        source_kind: str = "blog",
        lookback_hours: int = 36,
    ):
        self.source = source
        self.url = url
        self.org = org
        self.source_kind = source_kind
        self.lookback_hours = lookback_hours

    def fetch(self) -> list[Item]:
        try:
            r = requests.get(self.url, headers={"User-Agent": USER_AGENT}, timeout=HTTP_TIMEOUT)
            r.raise_for_status()
        except Exception as e:
            print(f"  [{self.source}] fetch failed: {e}")
            return []

        feed = feedparser.parse(r.content)
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.lookback_hours)
        items: list[Item] = []
        for e in feed.entries:
            published = _entry_published(e)
            if published and published < cutoff:
                continue
            summary = (e.get("summary") or e.get("description") or "").strip()
            items.append(
                Item(
                    source=self.source,
                    source_kind=self.source_kind,
                    url=e.get("link", ""),
                    title=(e.get("title") or "").strip(),
                    author=e.get("author"),
                    org=self.org,
                    published_at=published.isoformat() if published else None,
                    raw_text=summary,
                    metadata={"feed_url": self.url},
                )
            )
        return [i for i in items if i.url and i.title]


# Curated list of lab blogs. Used by run_daily.
# Note: Anthropic has no public RSS feed — handled by a scraper in step 5.
LAB_BLOGS = [
    ("openai", "https://openai.com/news/rss.xml", "OpenAI"),
    ("deepmind", "https://deepmind.google/blog/rss.xml", "Google DeepMind"),
    ("google-research", "https://blog.google/technology/google-deepmind/rss/", "Google DeepMind"),
]


def lab_blog_fetchers(lookback_hours: int = 96) -> list[RssFetcher]:
    return [
        RssFetcher(source=name, url=url, org=org, source_kind="blog", lookback_hours=lookback_hours)
        for name, url, org in LAB_BLOGS
    ]


def _entry_published(e) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        st = e.get(key)
        if st:
            try:
                return datetime.fromtimestamp(mktime(st), tz=timezone.utc)
            except Exception:
                pass
    return None
