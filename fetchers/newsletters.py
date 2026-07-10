"""Curated AI newsletter RSS feeds (Substack and friends)."""
from .rss import RssFetcher

NEWSLETTERS = [
    ("import-ai",       "https://jack-clark.net/feed",                          "Jack Clark"),
    ("interconnects",   "https://www.interconnects.ai/feed",                    "Nathan Lambert"),
    ("last-week-in-ai", "https://lastweekin.ai/feed",                           "Last Week in AI"),
    ("the-batch",       "https://www.deeplearning.ai/the-batch/feed/index.xml", "DeepLearning.AI"),
    ("ai-snake-oil",    "https://www.aisnakeoil.com/feed",                      "AI Snake Oil"),
    ("simon-willison",  "https://simonwillison.net/atom/everything/",           "Simon Willison"),
    ("latent-space",    "https://www.latent.space/feed",                        "Latent Space"),
]


def newsletter_fetchers(lookback_hours: int = 336) -> list[RssFetcher]:
    return [
        RssFetcher(source=name, url=url, org=org, source_kind="news", lookback_hours=lookback_hours)
        for name, url, org in NEWSLETTERS
    ]
