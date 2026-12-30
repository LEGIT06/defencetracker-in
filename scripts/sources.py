"""Public, dated sources for the India programme tracker. No API keys required."""
import calendar
import html
import json
import logging
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urljoin, urlsplit

import feedparser
import requests
from bs4 import BeautifulSoup

IST = timezone(timedelta(hours=5, minutes=30))
# Source ID, display name, publisher domain, direct feed or archive
SOURCES = [
    ("pib", "PIB", "pib.gov.in", "https://www.pib.gov.in/AllRelease.aspx?lang=1&reg=3"),
    ("drdo", "DRDO press archive", "drdo.gov.in", "https://www.drdo.gov.in/drdo/en/documents/press-release/archive"),
    ("et_defence", "ET Defence", "economictimes.indiatimes.com", "https://defence.economictimes.indiatimes.com/rss/recentstories"),
    ("theprint", "ThePrint", "theprint.in", "https://theprint.in/category/defence/feed/"),
    ("raksha_anirveda", "Raksha Anirveda", "raksha-anirveda.com", "https://raksha-anirveda.com/"),
    ("indian_express", "Indian Express", "indianexpress.com", "https://indianexpress.com/section/india/feed/"),
    ("hindustan_times", "Hindustan Times", "hindustantimes.com", "https://www.hindustantimes.com/feeds/rss/india-news/rssfeed.xml"),
    ("india_today", "India Today", "indiatoday.in", "https://www.indiatoday.in/rss/1206578"),
    ("toi", "Times of India", "timesofindia.indiatimes.com", "https://timesofindia.indiatimes.com/rssfeeds/-2128936835.cms"),
    ("tribune", "The Tribune", "tribuneindia.com", "https://www.tribuneindia.com/rss/feed?catId=12"),
    ("ani_search", "ANI", "aninews.in", None),
    ("bharat_rakshak", "Livefist Defence", "livefistdefence.com", "https://www.livefistdefence.com/feed/"),
    ("hal", "HAL", "hal-india.co.in", None),
    ("bel", "BEL", "bel-india.in", None),
    ("mdl", "Mazagon Dock", "mazagondock.in", None),
    ("grse", "GRSE", "grse.in", None),
    ("bdl", "BDL", "bdl-india.in", None),
    ("mod", "Ministry of Defence", "mod.gov.in", None),
]
NAMES = {sid: name for sid, name, *_ in SOURCES}
DOMAINS = {sid: domain for sid, _, domain, _ in SOURCES}
OFFICIAL = {"pib", "drdo"}
ALTERNATE_ARCHIVES = {
    "pib": "https://pib.gov.in/AllRelease.aspx?lang=1&reg=3",
    "drdo": "https://drdo.gov.in/drdo/en/documents/press-release/archive",
}


def trusted(url, *domains):
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").lower()
        return (parsed.scheme in ("https", "http") and not parsed.username and not parsed.password
                and parsed.port in (None, 80, 443) and "\\" not in url
                and any(host == d or host.endswith("." + d) for d in domains))
    except (ValueError, TypeError):
        return False


def clean(text):
    return " ".join(html.unescape(str(text or "")).split())


def key(text):
    return sha256(text.encode()).hexdigest()[:20]


def download(url, domain):
    for attempt in range(2):
        try:
            with requests.get(url, timeout=(5, 12), stream=True,
                              headers={"User-Agent": "DefenceTrackerIndia/1.0 (+https://legit06.github.io/defencetracker-in/)"}) as resp:
                resp.raise_for_status()
                if not trusted(resp.url, domain):
                    raise ValueError("Unexpected feed host")
                data = bytearray()
                for chunk in resp.iter_content(65536):
                    data.extend(chunk)
                    if len(data) > 6_000_000:
                        raise ValueError("Response too large")
                return bytes(data)
        except requests.RequestException as exc:
            if attempt or (exc.response is not None and exc.response.status_code < 500):
                raise
            time.sleep(1)


def archive(sid, raw, url):
    soup = BeautifulSoup(raw, "html.parser")
    if sid == "pib":
        # Read the ministry heading and actual release date, not the fetch time.
        active = False
        for el in soup.select("ul.num h3, ul.num li"):
            if el.name == "h3":
                active = clean(el.text).casefold() == "ministry of defence"
            elif active and (a := el.select_one("a[href]")) and (date := el.select_one(".publishdatesmall")):
                release = parse_qs(urlsplit(a["href"]).query).get("PRID", [""])[0]
                if release.isdigit():
                    yield a.text, "https://www.pib.gov.in/PressReleasePage.aspx?PRID=" + release, date.text.split(":")[-1].strip()
    elif sid == "drdo":
        for row in soup.select("table tr"):
            cells = row.select("td")
            if len(cells) >= 4 and (a := cells[-1].select_one("a[href]")):
                yield cells[1].text, urljoin(url, a["href"]), clean(cells[2].text)
    else:
        for article in soup.select(".td_module_wrap, .td_module_slide, article, .td_module_flex"):
            a = article.select_one("h3 a[href], h2 a[href]")
            date = article.select_one("time[datetime]")
            if a and date:
                yield a.text, urljoin(url, a["href"]), date["datetime"]


def feed(raw, site=None):
    parsed = feedparser.parse(raw)
    for item in parsed.entries[:100]:
        link = item.get("link", "")
        title = clean(item.get("title"))
        if site:
            # Google News source href must identify the requested publisher.
            origin = item.get("source", {}).get("href", "")
            if not trusted(origin, site) or not trusted(link, "news.google.com"):
                continue
            title = title.rsplit(" - ", 1)[0]
        pub = item.get("published_parsed")
        yield title, link, datetime.fromtimestamp(calendar.timegm(pub), IST).isoformat() if pub else None


def indexed(domain):
    search = 'site:' + domain + ' (DRDO OR "Indian Navy" OR "Indian Army" OR "Indian Air Force" OR defence OR Tejas OR missile OR warship) when:10d'
    url = "https://news.google.com/rss/search?" + urlencode(dict(q=search, hl="en-IN", gl="IN", ceid="IN:en"))
    return feed(download(url, "news.google.com"), domain)


def backup_archive(sid, now, path=Path("official-feed.json")):
    """Read a separate collector's output only when recent and from the official list."""
    try:
        saved = json.loads(path.read_text(encoding="utf8"))[sid]
        checked = datetime.fromisoformat(saved["checked"])
        if not timedelta(0) <= now - checked <= timedelta(hours=3):
            return None
        if saved["url"] not in {url for key, _, _, url in SOURCES if key == sid} | {ALTERNATE_ARCHIVES[sid]}:
            return None
        entries = saved["entries"]
        if not isinstance(entries, list) or not 0 < len(entries) <= 400 or not all(
                isinstance(row, list) and len(row) == 3 and all(isinstance(v, str) and v for v in row) for row in entries):
            return None
        return checked, entries
    except (OSError, KeyError, ValueError, TypeError):
        return None


def collect_one(source, now, accept):
    sid, name, domain, url = source
    rows, routes = {}, {}
    routes_to_try = ("direct", "alternate") if sid in OFFICIAL else ("direct", "index")
    for route in routes_to_try:
        via = "index" if route == "index" else "direct"
        if route == "direct" and not url:
            continue
        if route == "alternate" and routes.get("direct") == "read":
            break
        if via == "index" and any((now - datetime.fromisoformat(r["published_raw"])).days < 2 for r in rows.values()):
            break
        try:
            if via == "direct":
                endpoint = ALTERNATE_ARCHIVES[sid] if route == "alternate" else url
                raw = download(endpoint, domain)
                entries = archive(sid, raw, endpoint) if sid in ("pib", "drdo", "raksha_anirveda") else feed(raw)
            else:
                entries = indexed(domain)
            read = 0
            for title, link, stamp in entries:
                read += 1
                record = accept(sid, title, link, stamp, via, now)
                if record:
                    rows[record["id"]] = record
            routes[route] = "read" if read else "empty"
        except Exception as exc:
            routes[route] = "failed"
            logging.warning("%s %s: %s", name, route, str(exc)[:150])
    archive_time = None
    if sid in OFFICIAL and not rows and "read" not in routes.values():
        fallback = backup_archive(sid, now)
        if fallback:
            archive_time, entries = fallback
            for title, link, stamp in entries:
                record = accept(sid, title, link, stamp, "direct", archive_time)
                if record:
                    rows[record["id"]] = record
            routes["backup"] = "read"
    status = ("direct" if any(r["via"] == "direct" for r in rows.values()) else "index") if rows else (
        "no_matches" if "read" in routes.values() else "empty" if "empty" in routes.values() else "unavailable")
    if archive_time and rows:
        status = "archive"
    logging.info("%s: %s, %s eligible, %s", name, status, len(rows), routes)
    info = {"name": name, "status": status, "read": len(rows), "routes": routes}
    if archive_time:
        info["collected"] = int(archive_time.timestamp()*1000)
    return sid, list(rows.values()), info


def collect(now, accept):
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(lambda src: collect_one(src, now, accept), SOURCES))
