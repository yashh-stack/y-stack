"""4-tier universal web scraping router."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import urlparse


@dataclass(frozen=True)
class ScrapeRoute:
    tier: int
    engine: str
    target_url: str


def select_tier(url: str, *, requires_js: bool = False, anti_bot: bool = False) -> ScrapeRoute:
    """Route a URL deterministically to Tier 0-3."""
    parsed = urlparse(url)
    host = parsed.netloc.lower()

    if any(d in host for d in ("youtube.com", "youtu.be", "vimeo.com")):
        return ScrapeRoute(tier=1, engine="yt-dlp+faster-whisper", target_url=url)
    if anti_bot:
        return ScrapeRoute(tier=3, engine="camoufox+xhr", target_url=url)
    if requires_js:
        return ScrapeRoute(tier=2, engine="crawl4ai", target_url=url)
    if "reddit.com" in host and not url.endswith(".json"):
        return ScrapeRoute(tier=0, engine="reddit-json", target_url=f"{url.rstrip('/')}.json")
    return ScrapeRoute(tier=0, engine="jina-reader", target_url=f"https://r.jina.ai/{url}")
