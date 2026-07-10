"""HuggingFace's curated daily AI papers feed. Editorial picks, higher signal than raw arxiv."""
from datetime import datetime, timedelta, timezone

import requests

from config import HTTP_TIMEOUT, USER_AGENT
from .base import Fetcher, Item


class HuggingFacePapersFetcher(Fetcher):
    source = "hf-papers"
    source_kind = "paper"

    def __init__(self, lookback_hours: int = 168):
        self.lookback_hours = lookback_hours

    def fetch(self) -> list[Item]:
        cutoff = datetime.now(timezone.utc) - timedelta(hours=self.lookback_hours)
        items: list[Item] = []
        for offset in range(0, 60, 30):
            r = requests.get(
                "https://huggingface.co/api/daily_papers",
                params={"limit": 30, "skip": offset},
                headers={"User-Agent": USER_AGENT},
                timeout=HTTP_TIMEOUT,
            )
            if r.status_code != 200:
                break
            try:
                payload = r.json()
            except Exception:
                break
            if not payload:
                break
            for entry in payload:
                paper = entry.get("paper") or {}
                pub = paper.get("publishedAt") or entry.get("publishedAt")
                try:
                    pub_dt = datetime.fromisoformat(pub.replace("Z", "+00:00")) if pub else None
                except Exception:
                    pub_dt = None
                if pub_dt and pub_dt < cutoff:
                    continue
                title = paper.get("title") or entry.get("title") or ""
                pid = paper.get("id") or ""
                url = f"https://huggingface.co/papers/{pid}" if pid else paper.get("url") or ""
                if not url:
                    continue
                items.append(
                    Item(
                        source="hf-papers",
                        source_kind="paper",
                        url=url,
                        title=title.strip(),
                        author=", ".join(a.get("name","") for a in (paper.get("authors") or []))[:300] or None,
                        published_at=pub_dt.isoformat() if pub_dt else None,
                        raw_text=(paper.get("summary") or "").strip(),
                        metadata={
                            "upvotes": paper.get("upvotes") or entry.get("upvotes"),
                            "paper_id": pid,
                        },
                    )
                )
        return items
