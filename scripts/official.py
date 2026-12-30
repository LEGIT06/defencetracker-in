"""Fetch publication metadata for the two public government archives.

Run independently of the GitHub runner. This collector has no Git or API credentials.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

from sources import ALTERNATE_ARCHIVES, IST, OFFICIAL, SOURCES, archive, clean, download, trusted

OUTPUT = Path("official-feed.json")


def read_archive(sid, domain, primary):
    for url in (primary, ALTERNATE_ARCHIVES[sid]):
        try:
            raw = download(url, domain)
            entries = []
            for title, link, date in archive(sid, raw, url):
                if clean(title) and clean(date) and trusted(link.strip(), domain, "pib.gov.in"):
                    entries.append([clean(title), link.strip(), clean(date)])
            if entries:
                return {"checked": datetime.now(IST).replace(microsecond=0).isoformat(),
                        "url": url, "entries": entries[:400]}
        except Exception as exc:
            logging.warning("%s: %s", sid, str(exc)[:160])
    return None


def main():
    prior = json.loads(OUTPUT.read_text(encoding="utf8")) if OUTPUT.exists() else {}
    result = {}
    count = 0
    for sid, _, domain, primary in SOURCES:
        if sid not in OFFICIAL:
            continue
        current = read_archive(sid, domain, primary)
        if current:
            result[sid] = current
            count += 1
            print(sid, current["checked"], len(current["entries"]))
        elif sid in prior:
            result[sid] = prior[sid]
            print(sid, "unavailable, retained previous archive")
    if not count:
        raise SystemExit("No government archive could be read")
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf8")
    temporary.replace(OUTPUT)


if __name__ == "__main__":
    main()
