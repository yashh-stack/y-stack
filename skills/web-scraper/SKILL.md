---
name: web-scraper
description: 4-tier universal web scraping & media extraction router (Tier 0 Jina/Reddit JSON -> Tier 1 yt-dlp + faster-whisper -> Tier 2 Crawl4AI -> Tier 3 Camoufox + XHR capture).
---

# web-scraper v3.0

Deterministic 4-tier scraping router:
- **Tier 0**: Managed / Jina Reader (`r.jina.ai`) / Reddit `.json` for static pages and threads.
- **Tier 1**: `yt-dlp` + `faster-whisper` for video/audio URLs (YouTube, reels, podcasts).
- **Tier 2**: `Crawl4AI` for JS-rendered pages and shadow DOM flattening.
- **Tier 3**: `Camoufox` / Playwright + XHR response interception for anti-bot / authenticated SPAs.
