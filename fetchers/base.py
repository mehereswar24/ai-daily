from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Optional


@dataclass
class Item:
    source: str
    source_kind: str            # model | paper | blog | news | benchmark | repo | post
    url: str
    title: str
    author: Optional[str] = None
    published_at: Optional[str] = None      # ISO8601 UTC
    raw_text: Optional[str] = None
    org: Optional[str] = None
    metadata: dict = field(default_factory=dict)

    def to_row(self) -> dict:
        d = asdict(self)
        d["fetched_at"] = datetime.now(timezone.utc).isoformat()
        return d


class Fetcher:
    """Base class. Subclasses set `source` and `source_kind` and implement fetch()."""

    source: str = "unknown"
    source_kind: str = "post"

    def fetch(self) -> list[Item]:
        raise NotImplementedError
