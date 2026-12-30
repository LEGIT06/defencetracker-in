import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List
from urllib.parse import quote_plus, urljoin, urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("DefenceTrackerSync")

IST = timezone(timedelta(hours=5, minutes=30))
OUTPUT_FILE = Path("updates.json")
STATE_FILE = Path("sync_state.json")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}

# 1. Direct RSS & Official/Dedicated Defence Feeds
SOURCES = [
    {"id": "pib", "name": "PIB", "tier": "OFFICIAL", "type": "rss", "url": "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"},
    {"id": "drdo", "name": "DRDO press archive", "tier": "OFFICIAL", "type": "html_drdo", "url": "https://www.drdo.gov.in/drdo/press-release"},
    {"id": "et_defence", "name": "ET Defence", "tier": "REPORTED", "type": "rss", "url": "https://economictimes.indiatimes.com/news/defence/rssfeeds/49982493.cms"},
    {"id": "theprint", "name": "ThePrint", "tier": "REPORTED", "type": "rss", "url": "https://theprint.in/category/defence/feed/"},
    {"id": "raksha_anirveda", "name": "Raksha Anirveda", "tier": "REPORTED", "type": "rss", "url": "https://raksha-anirveda.com/feed/"},
    {"id": "indian_express", "name": "Indian Express", "tier": "REPORTED", "type": "rss", "url": "https://indianexpress.com/section/india/feed/"},
    {"id": "hindustan_times", "name": "Hindustan Times", "tier": "REPORTED", "type": "rss", "url": "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml"},
    {"id": "india_today", "name": "India Today", "tier": "REPORTED", "type": "rss", "url": "https://www.indiatoday.in/rss/1206578"},
    {"id": "toi", "name": "Times of India", "tier": "REPORTED", "type": "rss", "url": "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms"},
    {"id": "tribune", "name": "The Tribune", "tier": "REPORTED", "type": "rss", "url": "https://www.tribuneindia.com/rss/feed?catId=12"},
    {"id": "bharat_rakshak", "name": "Livefist Defence", "tier": "REPORTED", "type": "rss", "url": "https://www.livefistdefence.com/feed/"},
]

# Search-index fallback for feeds that are unavailable or return no matching records.
# Indexed results remain reported leads and retain their actual source label.
FALLBACK_DOMAINS = {
    "pib": ("PIB", "pib.gov.in"),
    "drdo": ("DRDO", "drdo.gov.in"),
    "et_defence": ("ET Defence", "economictimes.indiatimes.com"),
    "theprint": ("ThePrint", "theprint.in"),
    "raksha_anirveda": ("Raksha Anirveda", "raksha-anirveda.com"),
    "indian_express": ("Indian Express", "indianexpress.com"),
    "hindustan_times": ("Hindustan Times", "hindustantimes.com"),
    "india_today": ("India Today", "indiatoday.in"),
    "toi": ("Times of India", "timesofindia.indiatimes.com"),
    "tribune": ("The Tribune", "tribuneindia.com"),
}

# 2. Google News RSS Catch-All (catches breaking news from sites without direct RSS:
#    The Hindu, Janes, ANI, PTI, HAL, MDL, MoD, etc.)
GNEWS_QUERIES = [
    ("gnews_drdo", "DRDO OR HAL OR Tejas OR AMCA OR BrahMos India", "REPORTED"),
    ("gnews_mod", "Ministry of Defence India DAC AoN procurement contract", "REPORTED"),
    ("gnews_navy_iaf", "Indian Navy OR IAF OR Indian Army missile submarine radar", "REPORTED"),
    ("ani_search", "site:aninews.in (defence OR DRDO OR army OR navy OR airforce) when:7d", "REPORTED"),
]

DEFENCE_KEYWORDS = [
    r"\bDRDO\b", r"\bHAL\b", r"\bTejas\b", r"\bAMCA\b", r"\bRafale\b",
    r"\bBrahMos\b", r"\bAkash\b", r"\bQRSAM\b", r"\bAgni\b", r"\bPrithvi\b",
    r"\bK-4\b", r"\bK-5\b", r"\bK-6\b", r"\bArihant\b", r"\bScorpene\b",
    r"\bProject 75\b", r"\bINS\s+[A-Z][a-z]+", r"\bIAF\b", r"\bIndian Navy\b",
    r"\bIndian Army\b", r"\bMoD\b", r"\bDAC\b", r"\bAoN\b", r"\bMDL\b",
    r"\bGRSE\b", r"\bBEL\b", r"\bBDL\b", r"\bL&T\b", r"\bGhatak\b",
    r"\bUttam\b", r"\bAESA\b", r"\bsubmarines?\b", r"\bmissiles?\b",
    r"\bprocurement\b", r"\bdefenc?e\b", r"\bartillery\b", r"\bdrone\b",
    r"रक्षा", r"सेना", r"मिसाइल", r"नौसेना", r"वायुसेना", r"पनडुब्बी", r"डीआरडीओ",
]
KEYWORD_REGEX = re.compile("|".join(DEFENCE_KEYWORDS), re.IGNORECASE)

DIRECT_PASS_IDS = {
    "drdo", "et_defence", "theprint", "raksha_anirveda",
    "bharat_rakshak", "gnews_drdo", "gnews_mod", "gnews_navy_iaf",
}


def compute_fingerprint(title: str, url: str) -> str:
    normalized_title = re.sub(r"\W+", "", title.lower())
    domain = urlparse(url).netloc.replace("www.", "")
    return hashlib.sha256(f"{normalized_title}|{domain}".encode("utf-8")).hexdigest()[:16]


def is_defence_relevant(text: str, source_id: str) -> bool:
    if source_id in DIRECT_PASS_IDS:
        return True
    return bool(KEYWORD_REGEX.search(text))


def fetch_rss_source(source: Dict) -> List[Dict]:
    items = []
    try:
        resp = requests.get(source["url"], headers=HEADERS, timeout=20)
        resp.raise_for_status()
        feed = feedparser.parse(resp.content)

        for entry in feed.entries[:30]:
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()
            summary = entry.get("summary", "").strip()
            published = entry.get("published") or entry.get("updated")

            if not title or not link:
                continue
            if not is_defence_relevant(f"{title} {summary}", source["id"]):
                continue

            items.append({
                "id": compute_fingerprint(title, link),
                "title": title,
                "url": link,
                "publisher": source["name"],
                "source_id": source["id"],
                "verification": source["tier"],
                "published_raw": published,
                "fetched_at_ist": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
                "status": "review_queue",
            })
        logger.info(f"[{source['name']}] Fetched {len(items)} items.")
    except Exception as exc:
        logger.warning(f"[{source['name']}] Failed: {exc}")
    return items


def fetch_drdo_html(source: Dict) -> List[Dict]:
    """Scrapes latest press release links directly from DRDO's HTML archive."""
    items = []
    try:
        resp = requests.get(source["url"], headers=HEADERS, timeout=25)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        seen = set()

        for a in soup.select("a[href]"):
            text = a.get_text(" ", strip=True)
            href = a["href"].strip()
            if len(text) < 25 or href in seen:
                continue
            if not ("press" in href.lower() or "pdf" in href.lower() or KEYWORD_REGEX.search(text)):
                continue
            full_url = urljoin(source["url"], href)
            seen.add(href)
            items.append({
                "id": compute_fingerprint(text, full_url),
                "title": text,
                "url": full_url,
                "publisher": source["name"],
                "source_id": source["id"],
                "verification": source["tier"],
                "published_raw": None,
                "fetched_at_ist": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
                "status": "review_queue",
            })
            if len(items) >= 15:
                break
        logger.info(f"[{source['name']}] Scraped {len(items)} press releases.")
    except Exception as exc:
        logger.warning(f"[{source['name']}] HTML scrape failed: {exc}")
    return items


def load_json(path: Path, default):
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning(f"Could not read {path}: {exc}")
    return default


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    logger.info("Starting Defence Tracker India full multi-source sync...")
    now_ist = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")

    existing_data = load_json(OUTPUT_FILE, {"last_sync_ist": None, "records": []})
    seen_ids = {rec["id"] for rec in existing_data.get("records", [])}

    new_records = []
    source_stats = {}

    # Scan direct sources + DRDO HTML
    for src in SOURCES:
        if src["type"] == "rss":
            fetched = fetch_rss_source(src)
        elif src["type"] == "html_drdo":
            fetched = fetch_drdo_html(src)
        else:
            fetched = []

        fallback_used = False
        if not fetched and src["id"] in FALLBACK_DOMAINS:
            publisher, domain = FALLBACK_DOMAINS[src["id"]]
            query = f"site:{domain} (defence OR DRDO OR military OR navy OR airforce) when:7d"
            url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
            fetched = fetch_rss_source({"id": src["id"], "name": publisher + " via Google News", "tier": "REPORTED", "url": url})
            fallback_used = bool(fetched)

        added = 0
        for item in fetched:
            if item["id"] not in seen_ids:
                seen_ids.add(item["id"])
                new_records.append(item)
                added += 1
        source_stats[src["id"]] = {"status": ("fallback_ok" if fallback_used else "ok") if fetched else "empty_or_blocked", "new_items": added}

    # Scan Google News RSS catch-all queries (covers The Hindu, ANI, PTI, Janes, HAL, etc.)
    for qid, query, tier in GNEWS_QUERIES:
        url = f"https://news.google.com/rss/search?q={quote_plus(query)}&hl=en-IN&gl=IN&ceid=IN:en"
        fetched = fetch_rss_source({"id": qid, "name": "ANI via Google News" if qid == "ani_search" else "Google News (India)", "tier": tier, "url": url})
        added = 0
        for item in fetched:
            if item["id"] not in seen_ids:
                seen_ids.add(item["id"])
                new_records.append(item)
                added += 1
        source_stats[qid] = {"status": "ok" if fetched else "empty_or_blocked", "new_items": added}

    if not any(info["status"] in ("ok", "fallback_ok") for info in source_stats.values()):
        raise RuntimeError("All source checks failed or returned no relevant records; retaining the previous snapshot")

    merged_records = (new_records + existing_data.get("records", []))[:500]

    output_payload = {
        "last_sync_ist": now_ist,
        "total_records": len(merged_records),
        "new_this_run": len(new_records),
        "source_health": source_stats,
        "records": merged_records,
    }

    save_json(OUTPUT_FILE, output_payload)
    save_json(STATE_FILE, {"last_successful_sync_ist": now_ist, "source_health": source_stats})
    logger.info(f"Sync complete! Added {len(new_records)} new items ({len(merged_records)} total).")


if __name__ == "__main__":
    main()
