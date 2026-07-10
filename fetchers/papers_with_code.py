"""Papers With Code — uses the public RSS for the trending papers list."""
from .rss import RssFetcher


def papers_with_code_fetcher(lookback_hours: int = 336) -> RssFetcher:
    return RssFetcher(
        source="papers-with-code",
        url="https://paperswithcode.com/latest.xml",
        org="Papers With Code",
        source_kind="paper",
        lookback_hours=lookback_hours,
    )
