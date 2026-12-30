"""Archive pushes always sync. Scheduled checks recover failed or missed runs."""
import json
import os
import time
from datetime import datetime
from pathlib import Path


def due(event, data, archive, now):
    if event != "schedule":
        return True
    last = data.get("saved", 0) / 1000
    age = now - last
    if age >= 6 * 3600 or age < 0:
        return True
    if any(last < datetime.fromisoformat(v["checked"]).timestamp() <= now
           for v in archive.values() if v.get("checked")):
        return True
    # Retry a partial result once the runner has had time to recover.
    return age >= 3600 and bool(data.get("scans") and data["scans"][0].get("failed"))


if __name__ == "__main__":
    try:
        saved = json.loads(Path("data.json").read_text())
        backup = json.loads(Path("official-feed.json").read_text())
        needed = due(os.getenv("GITHUB_EVENT_NAME"), saved, backup, time.time())
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        needed = True
    print("due=yes" if needed else "due=no")
