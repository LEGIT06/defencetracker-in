"""Build one validated, self-contained dashboard snapshot for GitHub Pages."""
import json
import logging
import os
import re
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

from matching import accept, date_of, normal
from sources import IST, NAMES, collect, trusted

DATA, UPDATES, STATE = map(Path, ("data.json", "updates.json", "sync_state.json"))
TIME_FMT = "%d %b %Y, %I:%M %p IST"
USABLE = ("direct", "index", "archive")
READ = (*USABLE, "no_matches")


def migrate(item, now):
    """Revalidate legacy queue entries. Never promote a collection timestamp to a release date."""
    sid, stamp = item.get("source_id"), item.get("published_raw")
    if sid not in NAMES or not stamp:
        return
    via = item.get("via") or ("index" if trusted(item["url"], "news.google.com") else "direct")
    title = item["title"]
    if "via" not in item:
        if sid in ("drdo", "pib") and via == "direct":
            return  # Previous collector invented dates for untimed releases.
        if via == "index":
            title = title.rsplit(" - ", 1)[0]
    r = accept(sid, title, item["url"], stamp, via, now)
    if r:
        r["fetched_at"] = item.get("fetched_at") or datetime.strptime(item["fetched_at_ist"], TIME_FMT).replace(tzinfo=IST).isoformat()
        return r


def topic(item):
    text = normal(item["title"])
    # Cluster syndications across midnight. Do not conflate different kinds of announcements.
    for event, pattern in (
        ("pinaka-trial", r"\bpinaka\b.*\b(test\w*|psqr|target|trial|chandipur)\b|\b(test\w*|trial)\b.*\bpinaka\b"),
        ("heauv-trial", r"\b(deep dive|deep sea|sea trials)\b.*\b(autonomous underwater|heauv)\b|heauv.*trials"),
        ("amca-engine-company", r"reliance.*rolls royce.*amca"),
        ("shakti-order", r"shakti.*(440|contract)|(?:440|contract).*shakti"),
        ("ankur-induction", r"(?:induct|induction).*htt ?40|htt ?40.*induct"),
        ("hughes-ammo", r"hughes precision.*sniper ammunition"),
        ("amca-selection", r"\b(bharat forge|l1 bidder)\b.*\b(amca|advanced medium combat aircraft)\b|\bamca\b.*\b(bharat forge|l1 bidder)\b"),
        ("sagar-drone", r"sagar defence.*(drone|unmanned)"),
        ("eyerov", r"eyerov.*navy.*order"),
        ("airlift", r"iaf.*(?:relief|airlift|task force|evacuate).*ladakh|(?:iaf|air force).*(?:avalanche|ladakh).*(?:rescue|relief)|(?:iaf|air force).*(?:rescue|relief|hadr).*avalanche"),
    ):
        if re.search(pattern, text):
            return event
    return text.removeprefix("exclusive ")


def grouped(records):
    groups = defaultdict(list)
    for item in sorted(records, key=lambda r: r["published_raw"]):
        batches = groups[topic(item)]
        if not batches or date_of(item["published_raw"]) - date_of(batches[-1][0]["published_raw"]) > timedelta(hours=90 if topic(item) in ("heauv-trial","amca-selection","ankur-induction") else 48):
            batches.append([])
        batches[-1].append(item)
    def priority(r):
        return (r["verification"] == "OFFICIAL", r["via"] == "direct", bool(r.get("project")), r["published_raw"])
    for batches in groups.values():
        for batch in batches:
            # Keep every publisher in the source archive, one representative per story in the timeline.
            yield sorted(batch, key=priority, reverse=True)


def build(data, old, checks, now):
    stamp = int(now.timestamp()*1000)
    known = {}
    for item in old.get("records", []):
        rec = migrate(item, now)
        if rec:
            known[rec["id"]] = rec
    rows = dict(known)
    health = {}
    for sid, fresh, info in checks:
        prior = old.get("source_health", {}).get(sid, {})
        info["last_good"] = info.get("collected", stamp) if info["status"] in READ else prior.get("last_good")
        info["latest"] = max((r["published_raw"][:10] for r in fresh), default=None)
        info["new_items"] = 0
        for r in fresh:
            if r["id"] in rows:
                prev = rows[r["id"]]
                if prev["title"] == r["title"]:
                    r["fetched_at"] = prev["fetched_at"]
            else:
                info["new_items"] += 1
            rows[r["id"]] = r
        health[sid] = info
    if not any(i["status"] in USABLE for i in health.values()):
        raise RuntimeError("No usable sources. Preserving the previous publication.")
    ordered = sorted(rows.values(), key=lambda x: x["published_raw"], reverse=True)[:600]
    base = [e for e in data["events"] if not e.get("auto")]
    projects = {p["id"] for p in data["projects"]}
    def canonical(url):
        return url.split("?")[0].rstrip("/") if "PRID=" not in url else url.split("PRID=")[-1].split("&")[0]
    links = {canonical(e["url"]) for e in base}
    old_events = {e["id"]: e for e in data["events"] if e.get("auto")}
    recent, matched, coverage = [], [], []
    for batch in grouped(ordered):
        r = batch[0]
        pub, project = r["published_raw"][:10], r["project"]
        if project and project not in projects:
            raise ValueError("Unknown project " + project)
        if any(canonical(x["url"]) in links for x in batch) or any(
            e["project"] == project and e["published"] == pub
            and len(set(normal(r["title"]).split()) & set(normal(e["title"]).split())) >= 3 for e in base
        ) or any(
            e["project"] == project and topic(e) == topic(r) and abs((date_of(e["published"]) - date_of(pub)).days) <= 3 for e in base
        ):
            followups = [x for x in batch if canonical(x["url"]) not in links]
            if followups:
                last = max(followups, key=lambda x:x["published_raw"])
                coverage.append(dict(id="news-" + last["id"], title=last["title"], source=last["publisher"],
                                     published=last["published_raw"][:10], published_at=last["published_raw"],
                                     url=last["url"], via=last["via"], confidence=last["verification"].title(),
                                     fetched_at=last["fetched_at"], related=True))
            continue
        published = dict(id="news-" + r["id"], title=r["title"], source=r["publisher"], url=r["url"],
                         published=pub, published_at=r["published_raw"], fetched_at=r["fetched_at"],
                         confidence=r["verification"].title(), via=r["via"])
        if project:
            detail = ("Official release" if r["verification"] == "OFFICIAL" else "Media report") + " from " + r["publisher"]
            if r["via"] == "index":
                detail = "Report from " + r["publisher"] + " via Google News"
            extra = {x["publisher"]: x["url"] for x in batch[1:] if x["publisher"] != r["publisher"]}
            published.update(auto=True, project=project, status="Source report", detail=detail + ". Follow the source for the full report.",
                             extra=list(extra.values())[:4], date_origin="Source publication date")
            matched.append(published)
        else:
            recent.append(published)
    matched.sort(key=lambda r: r["published_at"], reverse=True)
    recent.extend(coverage)
    recent.sort(key=lambda r: (r["published"], r["confidence"]=="Official", r["published_at"]), reverse=True)
    # Preserve previously published report links beyond the working feed window.
    oldest = now - timedelta(days=45)
    if len(ordered) == 600:
        oldest = max(oldest, date_of(ordered[-1]["published_raw"]))
    active_ids = {x["id"] for x in ordered}
    retained = [e for e in old_events.values() if e["id"].removeprefix("news-") not in active_ids
                and date_of(e["published_at"]) <= oldest
                and not (e.get("via") == "index" and e["source"] in (NAMES["pib"], NAMES["drdo"]))
                and canonical(e["url"]) not in links]
    reports = (matched + sorted(retained, key=lambda r: r["published_at"], reverse=True))[:400]
    data["events"] = base + reports
    prior_ids = {e["id"]:e for e in [*old_events.values(), *data.get("briefing", [])]}
    data["briefing"] = recent[:60]
    additions = []
    for e in sorted(reports + data["briefing"], key=lambda e:e["published_at"], reverse=True):
        prev = prior_ids.get(e["id"])
        if not prev or prev["title"] != e["title"]:
            additions.append(dict(kind="Revised" if prev else "Added", stamp=stamp, **{k:e[k] for k in ("id","title","url","source")}))
    changed = {e["id"] for e in additions}
    active = {e["id"] for e in reports + data["briefing"]}
    data["changes"] = (additions + [e for e in data.get("changes", []) if e.get("id") in active-changed])[:40]
    data["sourceItems"] = {sid: [dict(title=r["title"], url=r["url"], published=r["published_raw"][:10], via=r["via"])
                                       for r in ordered if r["source_id"] == sid][:12] for sid in health}
    data["pending"] = 0
    data["feeds"] = [dict(key=sid, name=i["name"], ok=i["status"] in READ,
                          count=i["read"], latest=i["latest"], lastGood=i["last_good"], status=i["status"], routes=i["routes"])
                     for sid,i in health.items()]
    unavailable = [f["name"] for f in data["feeds"] if not f["ok"]]
    readable = [f["name"] for f in data["feeds"] if f["ok"]]
    scan = dict(stamp=stamp, added=len(additions), sources=readable, failed=unavailable,
                summary=f"{len(readable)} of {len(health)} sources read. {len(matched)} project reports in the current feed.")
    data["scans"] = [scan, *data.get("scans", [])[:9]]
    data["saved"] = stamp
    updates = dict(last_sync_ist=now.strftime(TIME_FMT), total_records=len(ordered),
                   new_this_run=sum(i["new_items"] for i in health.values()), source_health=health, records=ordered)
    return data, updates, dict(last_successful_sync_ist=updates["last_sync_ist"], source_health=health)


def validate(data, updates):
    projects = {p["id"] for p in data["projects"]}
    assert len(projects) == len(data["projects"]) and projects
    events = data["events"]
    assert len({e["id"] for e in events}) == len(events)
    assert {e["project"] for e in events} == projects
    assert all(e["title"] and e.get("status") and date_of(e["published"]) for e in events)
    assert all(e.get("url", "").startswith(("https://","http://")) for e in events if e.get("auto"))
    assert len(updates["records"]) == updates["total_records"]
    assert data["scans"][0]["stamp"] == data["saved"]
    assert set(updates["source_health"]) == set(NAMES)


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf8")
    os.replace(temp, path)


def main():
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    now = datetime.now(IST).replace(microsecond=0)
    current = json.loads(DATA.read_text(encoding="utf8"))
    old = json.loads(UPDATES.read_text(encoding="utf8"))
    result, updates, state = build(current, old, collect(now, accept), now)
    validate(result, updates)
    for path, obj in [(DATA, result), (UPDATES, updates), (STATE, state)]:
        save(path, obj)
    logging.info("Published %s", result["scans"][0]["summary"])


if __name__ == "__main__":
    main()
