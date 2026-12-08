from __future__ import annotations

import time
import urllib.request
import xml.etree.ElementTree as ET

MYFXBOOK_RSS_URL = "https://www.myfxbook.com/rss/latest-forex-news"

_cache_ts: float = 0.0
_cache_items: list[dict] = []


def fetch_myfxbook_news(limit: int = 12) -> list[dict]:
    global _cache_ts, _cache_items
    now = time.time()
    if _cache_items and (now - _cache_ts) < 90:
        return _cache_items[:limit]

    try:
        req = urllib.request.Request(
            MYFXBOOK_RSS_URL,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
        )
        raw = urllib.request.urlopen(req, timeout=8).read()
        root = ET.fromstring(raw)
        items: list[dict] = []
        for item in root.findall(".//item")[:20]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            desc = (item.findtext("description") or "").strip()
            if title:
                items.append(
                    {
                        "title": title,
                        "link": link,
                        "pub_date": pub_date,
                        "summary": desc[:180],
                        "source": "Myfxbook",
                    }
                )
        if items:
            _cache_items = items
            _cache_ts = now
    except Exception:
        pass

    return _cache_items[:limit]
