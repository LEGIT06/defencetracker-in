import unittest
from unittest.mock import patch
from datetime import datetime, timedelta

from sources import IST, SOURCES, archive, backup_archive, collect_one, feed
from matching import accept, match
from sync_sources import build

NOW = datetime(2026, 12, 30, 8, tzinfo=IST)


class PipelineTest(unittest.TestCase):
    def test_release_sections(self):
        page = b'<ul class="num"><h3>Ministry of Defence</h3><li><a href="?PRID=1">Test</a><span class="publishdatesmall">Posted on: 29 Dec 2026</span></li><h3>Other</h3><li><a href="?PRID=2">Other</a><span class="publishdatesmall">Posted on: 30 Dec 2026</span></li></ul>'
        self.assertEqual(list(archive("pib", page, "")), [("Test", "https://www.pib.gov.in/PressReleasePage.aspx?PRID=1", "29 Dec 2026")])

    def test_relevance_and_variants(self):
        self.assertIsNone(match("Tejas Networks delivers BharatNet equipment to India"))
        self.assertIsNone(match("India's chess defence against challenger"))
        self.assertEqual(match("HAL starts flight trials of Tejas Mk2 jet"), "mk2")
        self.assertEqual(match("Indian Navy approves Project 75I submarines"), "p75i")
        self.assertEqual(match("Indian Army successfully tests Akash-NG missile"), "akash-ng")
        self.assertEqual(match("HAL to build Tejas Mk1A and Tejas Mk2 jets"), "")

    def test_feed_boundaries(self):
        self.assertIsNone(accept("pib","AMCA contract signed by Indian Air Force","https://news.google.com/rss/articles/test","29 Dec 2026","index",NOW))
        for date, link in [(None,"https://pib.gov.in/test"),("31 Dec 2026","https://pib.gov.in/test"),
                           ("29 Dec 2026","https://pib.gov.in.fake.io/x"),("29 Dec 2026","javascript:alert(1)")]:
            self.assertIsNone(accept("pib","DRDO successfully tests advanced Pinaka",link,date,"direct",NOW))
        xml = b'<rss><channel><item><title>DRDO tests Pinaka missile</title><source url="https://fake.org/">ANI</source><link>https://news.google.com/rss/articles/test</link></item></channel></rss>'
        self.assertEqual(list(feed(xml, "aninews.in")), [])

    def test_official_archive_fallback(self):
        html = b'<ul class="num"><h3>Ministry of Defence</h3><li><a href="?PRID=23">Indian Navy inducts INS Amini</a><span class="publishdatesmall">Posted on: 28 Dec 2026</span></li></ul>'
        with patch("sources.download", side_effect=[TimeoutError(),html]) as read, self.assertLogs(level="WARNING"):
            _, rows, state = collect_one(next(x for x in SOURCES if x[0]=="pib"), NOW, accept)
        self.assertEqual(read.call_count, 2)
        self.assertEqual(state["routes"], {"direct":"failed","alternate":"read"})
        self.assertEqual(rows[0]["verification"], "OFFICIAL")
        self.assertEqual(rows[0]["published_raw"][:10], "2026-12-28")

    def test_backup_age_and_provenance(self):
        import json
        from unittest.mock import Mock
        source = next(x for x in SOURCES if x[0]=="pib")
        check = NOW - timedelta(minutes=15)
        cache = {"pib": {"url":source[-1], "checked":check.isoformat(), "entries":[
            ["Indian Navy inducts INS Amini", "https://www.pib.gov.in/press?PRID=1", "28 Dec 2026"],
            ["Indian Navy inducts INS Amini", "https://fake.org/1", "29 Dec 2026"]]}}
        path = Mock()
        path.read_text.return_value = json.dumps(cache)
        self.assertIsNone(backup_archive("pib", NOW + timedelta(hours=4), path))
        self.assertIsNone(backup_archive("pib", NOW - timedelta(hours=1), path))
        saved = backup_archive("pib", NOW, path)
        with patch("sources.download", side_effect=TimeoutError()), patch("sources.backup_archive", return_value=saved), self.assertLogs(level="WARNING"):
            _, rows, info = collect_one(source, NOW, accept)
        self.assertEqual(info["status"], "archive")
        self.assertEqual(info["collected"], int(check.timestamp()*1000))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["published_raw"][:10], "2026-12-28")

    def test_repeat_and_outage(self):
        d = {"projects":[{"id":"amca"}],"events":[{"id":"prev","project":"amca","url":"https://www.pib.gov.in/old","title":"AMCA prototype","published":"2026-12-02","status":"Development"}]}
        a = accept("theprint","HAL wins AMCA prototype contract","https://theprint.in/defence/1","28 Dec 2026","direct",NOW)
        b = accept("ani_search","HAL wins AMCA prototype contract","https://news.google.com/rss/articles/1","29 Dec 2026","index",NOW)
        def run(one, two, day):
            checks = [(x["source_id"], [x], dict(name=x["publisher"],status=x["via"],read=1,routes={})) for x in (one,two)]
            return build(d, prior, checks, day)
        prior = {}
        d, prior, _ = run(a,b,NOW)
        self.assertEqual(len(d["events"]),2)
        self.assertEqual(d["events"][0]["status"],"Development")
        self.assertEqual(d["events"][1]["extra"],[b["url"]])
        d, prior, _ = run(a,b,NOW+timedelta(hours=6))
        self.assertEqual(d["scans"][0]["added"],0)
        self.assertEqual(prior["new_this_run"],0)
        self.assertEqual(len(d["events"]),2)
        with self.assertRaises(RuntimeError):
            build(d,prior,[("theprint",[],dict(status="unavailable"))],NOW)
        self.assertEqual(len(d["events"]),2)


if __name__ == "__main__":
    unittest.main()
