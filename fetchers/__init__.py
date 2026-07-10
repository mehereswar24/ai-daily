from .base import Fetcher, Item
from .huggingface import HuggingFaceFetcher
from .openrouter import OpenRouterFetcher
from .arxiv import ArxivFetcher
from .rss import RssFetcher, lab_blog_fetchers
from .reddit import RedditFetcher, reddit_fetchers
from .hackernews import HackerNewsFetcher
from .github_releases import GitHubReleasesFetcher
from .newsletters import newsletter_fetchers
from .hf_papers import HuggingFacePapersFetcher
from .papers_with_code import papers_with_code_fetcher
from .youtube import YouTubeChannelFetcher

__all__ = [
    "Fetcher",
    "Item",
    "HuggingFaceFetcher",
    "OpenRouterFetcher",
    "ArxivFetcher",
    "RssFetcher",
    "lab_blog_fetchers",
    "RedditFetcher",
    "reddit_fetchers",
    "HackerNewsFetcher",
    "GitHubReleasesFetcher",
    "newsletter_fetchers",
    "YouTubeChannelFetcher",
]


def all_fetchers(lookback_hours: int = 336) -> list[Fetcher]:
    """Default set of fetchers wired into the daily run.

    URL-based dedup (step 3) means a wide window doesn't cause re-processing.
    """
    return [
        # HuggingFaceFetcher(lookback_hours=lookback_hours),
        # OpenRouterFetcher(lookback_hours=lookback_hours),
        ArxivFetcher(max_results=100, lookback_hours=lookback_hours),
        HuggingFacePapersFetcher(lookback_hours=lookback_hours),
        papers_with_code_fetcher(lookback_hours=lookback_hours),
        *lab_blog_fetchers(lookback_hours=lookback_hours),
        *newsletter_fetchers(lookback_hours=lookback_hours),
        *reddit_fetchers(),
        HackerNewsFetcher(min_points=50, lookback_hours=48),
        GitHubReleasesFetcher(lookback_hours=lookback_hours),
        YouTubeChannelFetcher(lookback_hours=lookback_hours),
    ]
