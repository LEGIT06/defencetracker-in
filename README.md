# Defence Tracker India

[Dashboard](https://legit06.github.io/defencetracker-in/) · [Updates](https://legit06.github.io/defencetracker-in/#updates) · [Sources](https://legit06.github.io/defencetracker-in/#sources) · [Sync history](https://github.com/LEGIT06/defencetracker-in/actions/workflows/sync-defence.yml)

GitHub Pages serves the root of main. Every six hours, a push of official-feed.json starts a full sync on main. An independent hourly GitHub Actions check looks for missed archive pushes, overdue publications and failed feeds. Changes to the generated data files cannot trigger another scan. Scheduled runs can be delayed. Run **Sync Defence Sources** manually from Actions to start an extra scan.

The browser reads one published data.json on load, every five minutes while visible, on reconnect, on returning to the tab and on Reload. A failed request leaves the current view intact. The browser saves the latest validated public data locally when storage is available. A check older than seven hours is marked overdue. Browser Reload never requests a privileged write.

* scripts/sources.py holds the direct feeds, ministry releases, press archive and publisher domains. Indexed results use Google News, must identify the configured publisher, and are marked Reported. A feed with no matches differs from an unavailable feed.
* PIB and DRDO use dated official archives only. If the GitHub runner cannot reach them, it accepts independent reads in official-feed.json up to three hours old. The site reports the actual archive check time. Older reads never advance the check time. To refresh the public archive from another machine, install requirements.txt and run python scripts/official.py from the root, then commit just official-feed.json before the next scan. The independent check is separate from the GitHub schedule.
* scripts/matching.py filters undated, future and unrelated records and maps explicit names and variants to projects. Ambiguous stories stay in general coverage. Names and dates can still require review.
* scripts/sync_sources.py builds data.json, the rolling updates.json archive (45 days, up to 600 records), and sync_state.json. The main timeline includes up to 400 automated reports. The briefing groups related coverage separately. Checks show up to 12 links per publisher.
* Reviewed events have no auto flag. Keep event IDs stable and use the canonical publisher URL. Only reviewed events set phase and contract totals. To promote a report, verify the evidence, remove auto, set its actual stage and add any verified contract fields. The next sync suppresses matching copies.
* Add projects in data.json, include a reviewed event and update the alias rules. Keep photo attribution in the project dossier. Browser watchlists stay on-device.

Run from the repo root with Python 3.12 in a virtual environment. Install with `python -m pip install -r requirements.txt`, run `python -m unittest discover -s scripts -v`, then run `python scripts/sync_sources.py`. Inspect the diff before publishing. For local preview run `python -m http.server 8000`. No browser secrets are required.
