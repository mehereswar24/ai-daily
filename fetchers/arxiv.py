"""Fetch recent AI/ML papers from arXiv via the public Atom API."""
import time
from datetime import datetime, timedelta, timezone
from time import mktime

import feedparser
import requests

from config import HTTP_TIMEOUT, USER_AGENT
from .base import Fetcher, Item

CATEGORIES = ["cs.AI", "cs.LG", "cs.CL", "cs.CV", "cs.RO", "stat.ML"]
API = "http://export.arxiv.org/api/query"


class ArxivFetcher(Fetcher):
    source = "arxiv"
    source_kind = "paper"

    def __init__(self, max_results: int = 100, lookback_hours: int = 336):
        self.max_results = max_results
        self.lookback_hours = lookback_hours

    def fetch(self) -> list[Item]:
        # arXiv intermittently returns 0 entries; arxiv API requests >=3s
        # between calls. Retry up to 3 times with a delay between attempts.
        feed = None
        for attempt, n in enumerate((self.max_results, self.max_results, 50)):
            if attempt > 0:
                time.sleep(4)
            feed = self._query(n)
            if feed.entries:
                break

        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.lookback_hours)
        items: list[Item] = []
        for e in feed.entries:
            published = _entry_dt(e)
            if published and published < cutoff:
                continue
            authors = ", ".join(a.name for a in e.get("authors", [])) or None
            primary_cat = (e.get("arxiv_primary_category") or {}).get("term")
            items.append(
                Item(
                    source="arxiv",
                    source_kind="paper",
                    url=e.link,
                    title=e.title.strip().replace("\n", " "),
                    author=authors,
                    published_at=published.isoformat() if published else None,
                    raw_text=(e.get("summary") or "").strip(),
                    metadata={
                        "arxiv_id": e.get("id", "").split("/")[-1],
                        "primary_category": primary_cat,
                        "categories": [t.term for t in e.get("tags", [])],
                    },
                )
            )
        return items

    def _query(self, n: int):
        query = "+OR+".join(f"cat:{c}" for c in CATEGORIES)
        url = (
            f"{API}?search_query={query}"
            f"&sortBy=submittedDate&sortOrder=descending"
            f"&max_results={n}"
        )
        r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
        return feedparser.parse(r.content)


def _entry_dt(e) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        st = e.get(key)
        if st:
            try:
                return datetime.fromtimestamp(mktime(st), tz=timezone.utc)
            except Exception:
                pass
    s = e.get("published") or e.get("updated")
    if s:
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
        except Exception:
            pass
    return None
