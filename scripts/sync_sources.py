import hashlib
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List
from urllib.parse import urlparse

import feedparser
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("DefenceTrackerSync")

IST = timezone(timedelta(hours=5, minutes=30))

# Root par save hoga taaki existing data.json safe rahe
OUTPUT_FILE = Path("updates.json")
STATE_FILE = Path("sync_state.json")

SOURCES = [
    {"id": "pib", "name": "PIB", "tier": "OFFICIAL", "type": "rss", "url": "https://pib.gov.in/RssMain.aspx?ModId=6&Lang=1&Regid=3"},
    {"id": "drdo", "name": "DRDO press archive", "tier": "OFFICIAL", "type": "html_check", "url": "https://www.drdo.gov.in/drdo/press-release"},
    {"id": "et_defence", "name": "ET Defence", "tier": "REPORTED", "type": "rss", "url": "https://economictimes.indiatimes.com/news/defence/rssfeeds/49982493.cms"},
    {"id": "theprint", "name": "ThePrint", "tier": "REPORTED", "type": "rss", "url": "https://theprint.in/category/defence/feed/"},
    {"id": "indian_express", "name": "Indian Express", "tier": "REPORTED", "type": "rss", "url": "https://indianexpress.com/section/india/feed/"},
    {"id": "hindustan_times", "name": "Hindustan Times", "tier": "REPORTED", "type": "rss", "url": "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml"},
    {"id": "india_today", "name": "India Today", "tier": "REPORTED", "type": "rss", "url": "https://www.indiatoday.in/rss/1206578"},
    {"id": "toi", "name": "Times of India", "tier": "REPORTED", "type": "rss", "url": "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms"},
    {"id": "tribune", "name": "The Tribune", "tier": "REPORTED", "type": "rss", "url": "https://www.tribuneindia.com/rss/feed?catId=12"},
    {"id": "raksha_anirveda", "name": "Raksha Anirveda", "tier": "REPORTED", "type": "rss", "url": "https://raksha-anirveda.com/feed/"},
]

DEFENCE_KEYWORDS = [
    r"\bDRDO\b", r"\bHAL\b", r"\bTejas\b", r"\bAMCA\b", r"\bRafale\b",
    r"\bBrahMos\b", r"\bAkash\b", r"\bQRSAM\b", r"\bAgni\b", r"\bPrithvi\b",
    r"\bK-4\b", r"\bK-5\b", r"\bArihant\b", r"\bScorpene\b", r"\bProject 75\b",
    r"\bINS\s+[A-Z][a-z]+", r"\bIAF\b", r"\bIndian Navy\b", r"\bIndian Army\b",
    r"\bMoD\b", r"\bDAC\b", r"\bAoN\b", r"\bMDL\b", r"\bGRSE\b", r"\bBEL\b",
    r"\bBDL\b", r"\bL&T Defence\b", r"\bGhatak\b", r"\bUttam\b", r"\bAESA\b",
    r"\bsubmarines?\b", r"\bmissiles?\b", r"\bprocurement\b", r"\bdefenc?e\b",
]
KEYWORD_REGEX = re.compile("|".join(DEFENCE_KEYWORDS), re.IGNORECASE)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}


def compute_fingerprint(title: str, url: str) -> str:
    normalized_title = re.sub(r"\W+", "", title.lower())
    domain = urlparse(url).netloc.replace("www.", "")
    return hashlib.sha256(f"{normalized_title}|{domain}".encode("utf-8")).hexdigest()[:16]


def is_defence_relevant(text: str, source_id: str) -> bool:
    if source_id in {"pib", "drdo", "et_defence", "theprint", "raksha_anirveda"}:
        return True
    return bool(KEYWORD_REGEX.search(text))


def fetch_rss_source(source: Dict) -> List[Dict]:
    items = []
    try:
        resp = requests.get(source["url"], headers=HEADERS, timeout=20)
        resp.raise_for_status()
        feed = feedparser.parse(resp.content)

        for entry in feed.entries[:25]:
            title = entry.get("title", "").strip()
            link = entry.get("link", "").strip()
            summary = entry.get("summary", "").strip()
            published = entry.get("published", datetime.now(IST).isoformat())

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
        logger.info(f"[{source['name']}] Fetched {len(items)} relevant items.")
    except Exception as exc:
        logger.warning(f"[{source['name']}] Failed to sync: {exc}")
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
    logger.info("Starting Defence Tracker India automated sync...")
    now_ist = datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")

    existing_data = load_json(OUTPUT_FILE, {"last_sync_ist": None, "records": []})
    seen_ids = {rec["id"] for rec in existing_data.get("records", [])}

    new_records = []
    source_stats = {}

    for src in SOURCES:
        if src["type"] == "rss":
            fetched = fetch_rss_source(src)
            added = 0
            for item in fetched:
                if item["id"] not in seen_ids:
                    seen_ids.add(item["id"])
                    new_records.append(item)
                    added += 1
            source_stats[src["id"]] = {"status": "ok", "new_items": added}
        else:
            source_stats[src["id"]] = {"status": "manual_check_required", "new_items": 0}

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
    logger.info(f"Sync complete! Added {len(new_records)} new items.")


if __name__ == "__main__":
    main()
