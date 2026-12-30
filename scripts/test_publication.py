import json
import unittest
from datetime import datetime
from pathlib import Path

from headlines import display_title
from matching import accept, match
from scan_due import due
from sources import IST
from sync_sources import build, remove_previews

NOW = datetime(2026, 12, 30, 19, tzinfo=IST)


class PublicationTests(unittest.TestCase):
    def test_trigger_and_recovery(self):
        workflow = Path(".github/workflows/sync-defence.yml").read_text()
        push = workflow.split("  push:\n", 1)[1].split("concurrency:",1)[0]
        self.assertIn('"official-feed.json"', push)
        for generated in ("data.json", "updates.json", "sync_state.json"):
            self.assertNotIn('"' + generated + '"', push)
        now = NOW.timestamp()
        saved = {"saved":(now - 3600)*1000, "scans":[{"failed":[]}]}
        self.assertTrue(due("push", saved, {}, now))
        self.assertTrue(due("workflow_dispatch", saved, {}, now))
        self.assertFalse(due("schedule", saved, {}, now))
        self.assertTrue(due("schedule", saved, {}, now+18000))
        self.assertTrue(due("schedule", saved, {"pib":{"checked":NOW.isoformat()}}, now))
        saved["scans"][0]["failed"] = ["PIB"]
        self.assertTrue(due("schedule", saved, {}, now))

    def test_filtered_even_on_migration(self):
        titles = [
            "make in india defence manufacturing",
            "BharatNet Phase-3: Tejas partners with Pratap Technocrats to supply routers",
            "Indian Army soldier removed from Battery Havildar Major post after Exercise Kavach incident in 2024",
            "Rajnath Singh lauds Sikh community’s contribution to defence",
            "Tejas bags orders for supply of fibre broadband routers in India",
            "India's defence minister to address graduation parade",
            "US launches precision strikes on Cuba to dismantle its offensive drone and missile programme - India Today",
        ]
        old, changes = [], []
        for i, title in enumerate(titles):
            url = "https://news.google.com/rss/articles/" + str(i)
            self.assertIsNone(accept("india_today",title,url,"28 Dec 2026","index",NOW), title)
            old.append(dict(title=title, url=url, source_id="india_today", via="index",
                            published_raw="28 Dec 2026", fetched_at=NOW.isoformat()))
            changes.append(dict(id=str(i), title=title))
        positive = accept("india_today", "IAF begins trials of Tejas Mk1A fighter jet",
                          "https://www.indiatoday.in/defence/story/1","29 Dec 2026","direct",NOW)
        self.assertEqual(positive["project"], "tejas")
        data = dict(events=[],projects=[dict(id="tejas")],briefing=changes,changes=changes)
        result = build(data, {"records":old}, [("india_today",[positive],dict(
            status="direct", name="India Today",read=1,routes={}))], NOW)
        for title in titles:
            self.assertNotIn(title, json.dumps(result, ensure_ascii=False))

    def test_category_links_and_valid_equipment_story(self):
        for path in ("tag/tejas", "topic/tejas", "category/defence", "search?q=Tejas"):
            self.assertIsNone(accept("theprint","HAL signs Tejas Mk1A production contract",
                                      "https://theprint.in/"+path,"28 Dec 2026","direct",NOW))
        self.assertEqual(match("Indian Navy signs new contract for underwater robots"), "")
        self.assertEqual(match("IAF starts flight trials of Tejas Mk2 jets"), "mk2")

    def test_separate_hulls_delivery_and_commissioning(self):
        def row(title):
            return dict(title=title, published_raw="2026-12-17T00:00:00+05:30")
        reviewed = [dict(title="DSC A22 enters service alongside INS Amini",
                         published="2026-12-19", date="2026-12-18", project="dsc")]
        preview = row("INDIAN NAVY TO COMMISSION ASW SHALLOW WATER CRAFT AMINI AND DIVING SUPPORT CRAFT DSC A22")
        delivery = row("DELIVERY OF DSC A22 TO THE INDIAN NAVY")
        other = row("Indian Navy to commission DSC A23")
        self.assertEqual(remove_previews([preview,delivery,other],reviewed), [delivery,other])
        self.assertEqual(remove_previews([preview],[]), [preview])

    def test_case(self):
        self.assertEqual(display_title("IAF LAUNCHES HADR OPERATIONS ACROSS AVALANCHE-AFFECTED AREAS OF KASHMIR AND LADAKH"),
                         "IAF launches HADR operations across avalanche-affected areas of Kashmir and Ladakh")
        self.assertEqual(display_title("INDIAN NAVY COMMISSIONS DSC A22"), "Indian Navy commissions DSC A22")
        self.assertEqual(display_title("DRDO tests BrahMos"), "DRDO tests BrahMos")
