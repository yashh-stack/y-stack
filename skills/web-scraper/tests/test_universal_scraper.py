import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from universal_scraper import select_tier


def test_tier0_static_and_reddit():
    r1 = select_tier("https://example.com/docs")
    assert r1.tier == 0 and r1.engine == "jina-reader"

    r2 = select_tier("https://www.reddit.com/r/MachineLearning/comments/abc")
    assert r2.tier == 0 and r2.engine == "reddit-json"
    assert r2.target_url.endswith(".json")


def test_tier1_video():
    r = select_tier("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert r.tier == 1 and r.engine == "yt-dlp+faster-whisper"


def test_tier2_js_and_tier3_antibot():
    r2 = select_tier("https://spa.example.com", requires_js=True)
    assert r2.tier == 2 and r2.engine == "crawl4ai"

    r3 = select_tier("https://protected.example.com", anti_bot=True)
    assert r3.tier == 3 and r3.engine == "camoufox+xhr"
