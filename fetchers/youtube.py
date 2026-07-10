"""YouTube channel fetcher.

Two discovery paths, both emitting `source_kind="video"` Items (URL dedup in
`save_items` handles the overlap):

1. RSS feed — the latest ~15 uploads, cheap and fast (no extra deps beyond
   feedparser, same as the other RSS fetchers).
2. Full back-catalog — `yt-dlp` flat-playlist enumerates *every* video on the
   channel (one network call, no media download). This is what makes "every
   single video" possible; the deep topic/tech breakdown is filled in later by
   `pipeline/video_topics.py`.

The full-catalog path is wrapped in try/except so an RSS-only run still works if
yt-dlp is missing or YouTube changes its markup.
"""
import re
from datetime import datetime, timedelta, timezone
from time import mktime

import feedparser
import requests

from config import HTTP_TIMEOUT, USER_AGENT
from .base import Fetcher, Item


# Channels to track. Add more dicts here — no other code change needed.
CHANNELS = [
    {"handle": "@ManuAGI", "channel_id": "UC1weYqfDgX0ALlNOSzcyblQ", "org": "ManuAGI"},
]

_RSS = "https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
_VIDEOS_URL = "https://www.youtube.com/{handle}/videos"
_WATCH = "https://www.youtube.com/watch?v={vid}"


def resolve_channel_id(handle: str) -> str | None:
    """Resolve an @handle to its UC… channel id by scraping the channel page.

    The CONSENT cookie skips the EU consent interstitial. Only needed when a
    channel is added without a known id.
    """
    url = _VIDEOS_URL.format(handle=handle.lstrip("/"))
    try:
        r = requests.get(url, headers={"User-Agent": USER_AGENT},
                         cookies={"CONSENT": "YES+1"}, timeout=HTTP_TIMEOUT)
        r.raise_for_status()
    except Exception:
        return None
    m = re.search(r'"(?:externalId|channelId)":"(UC[\w-]{22})"', r.text)
    return m.group(1) if m else None


class YouTubeChannelFetcher(Fetcher):
    source = "youtube"
    source_kind = "video"

    def __init__(self, channels: list[dict] | None = None, lookback_hours: int = 336,
                 backfill: bool = True):
        self.channels = channels or CHANNELS
        self.lookback_hours = lookback_hours
        # When True, enumerate the whole catalog via yt-dlp (not just RSS).
        self.backfill = backfill

    def fetch(self) -> list[Item]:
        items: dict[str, Item] = {}
        for ch in self.channels:
            cid = ch.get("channel_id") or resolve_channel_id(ch["handle"])
            if not cid:
                print(f"  [youtube] could not resolve {ch['handle']}")
                continue
            for it in self._from_rss(ch, cid):
                items[it.url] = it
            if self.backfill:
                try:
                    for it in self._from_catalog(ch):
                        # Don't clobber the richer RSS entry (it has a description).
                        items.setdefault(it.url, it)
                except Exception as e:
                    print(f"  [youtube] catalog backfill skipped for {ch['handle']}: {e}")
        return list(items.values())

    # ── RSS: latest ~15, with descriptions ────────────────────────────
    def _from_rss(self, ch: dict, cid: str) -> list[Item]:
        url = _RSS.format(cid=cid)
        try:
            r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=HTTP_TIMEOUT)
            r.raise_for_status()
        except Exception as e:
            print(f"  [youtube] RSS failed for {ch['handle']}: {e}")
            return []
        feed = feedparser.parse(r.content)
        out = []
        for e in feed.entries:
            vid = e.get("yt_videoid") or _vid_from_url(e.get("link", ""))
            if not vid:
                continue
            published = _entry_published(e)
            desc = ""
            if e.get("media_description"):
                desc = e["media_description"]
            elif e.get("summary"):
                desc = e["summary"]
            out.append(Item(
                source=self.source,
                source_kind=self.source_kind,
                url=_WATCH.format(vid=vid),
                title=(e.get("title") or "").strip(),
                author=e.get("author"),
                org=ch.get("org"),
                published_at=published.isoformat() if published else None,
                raw_text=desc.strip(),
                metadata={"video_id": vid, "channel": ch.get("org"),
                          "handle": ch.get("handle"),
                          "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"},
            ))
        return out

    # ── Full catalog via yt-dlp (ids/titles/dates only) ───────────────
    def _from_catalog(self, ch: dict) -> list[Item]:
        from yt_dlp import YoutubeDL  # imported lazily so RSS works without it

        url = _VIDEOS_URL.format(handle=ch["handle"].lstrip("/"))
        opts = {
            "quiet": True, "no_warnings": True, "skip_download": True,
            "extract_flat": "in_playlist", "playlistend": 2000,
            "extractor_args": {"youtubetab": {"approximate_date": ["true"]}},
        }
        out = []
        with YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
        for entry in (info or {}).get("entries", []) or []:
            vid = entry.get("id")
            if not vid:
                continue
            published = _ts_to_iso(entry.get("timestamp")) or _yyyymmdd_to_iso(entry.get("upload_date"))
            out.append(Item(
                source=self.source,
                source_kind=self.source_kind,
                url=_WATCH.format(vid=vid),
                title=(entry.get("title") or "").strip(),
                org=ch.get("org"),
                published_at=published,
                raw_text=(entry.get("description") or "").strip(),
                metadata={"video_id": vid, "channel": ch.get("org"),
                          "handle": ch.get("handle"),
                          "thumbnail": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg"},
            ))
        return out


# ── helpers ───────────────────────────────────────────────────────────
def _vid_from_url(u: str) -> str | None:
    m = re.search(r"[?&]v=([\w-]{11})", u or "")
    return m.group(1) if m else None


def _entry_published(e) -> datetime | None:
    for key in ("published_parsed", "updated_parsed"):
        st = e.get(key)
        if st:
            try:
                return datetime.fromtimestamp(mktime(st), tz=timezone.utc)
            except Exception:
                pass
    return None


def _ts_to_iso(ts) -> str | None:
    if not ts:
        return None
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return None


def _yyyymmdd_to_iso(s) -> str | None:
    if not s or len(str(s)) != 8:
        return None
    try:
        return datetime.strptime(str(s), "%Y%m%d").replace(tzinfo=timezone.utc).isoformat()
    except ValueError:
        return None
