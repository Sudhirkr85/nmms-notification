import os
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

os.environ["DRY_RUN"] = "1"
os.environ["TEST_MODE"] = "1"

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import data.storage as storage
import main
from scrapers import central_scraper, portal_scraper


class TestPipelineFixes(unittest.TestCase):
    def setUp(self):
        storage._memory_store.clear()
        with main._news_candidates_lock:
            main._news_candidates_by_event.clear()

    def tearDown(self):
        storage._memory_store.clear()
        with main._news_candidates_lock:
            main._news_candidates_by_event.clear()

    # 1. Undated non-doc portal links rejected vs undated official .pdf releases accepted without compute_event_key collision
    def test_undated_non_doc_portal_rejected_vs_official_pdf_accepted_and_unique_keys(self):
        non_doc_notice = {
            "state": "Bihar",
            "title": "NMMS Result",
            "source_url": "https://scert.bihar.gov.in/nmms-result",
            "pdf_link": "",
            "content_context": "",
            "origin": "portal",
            "is_fallback": False,
        }
        ok, reason = main.verify_notice_freshness(
            non_doc_notice,
            {"summary_hi": "", "summary_en": ""},
            "RESULT",
            [],
        )
        self.assertFalse(ok)
        self.assertIn("no verifiable fresh date", reason)

        # Undated official .pdf WITHOUT any cycle year must be rejected (prevents old undated PDFs leaking)
        undated_yearless_pdf = {
            "state": "Bihar",
            "title": "NMMS Provisional Answer Key",
            "source_url": "https://scert.bihar.gov.in/docs/nmms_answer_key.pdf",
            "pdf_link": "https://scert.bihar.gov.in/docs/nmms_answer_key.pdf",
            "content_context": "",
            "origin": "portal",
            "is_fallback": False,
        }
        ok_yearless, reason_yearless = main.verify_notice_freshness(
            undated_yearless_pdf,
            {"summary_hi": "", "summary_en": ""},
            "ANSWER_KEY",
            [],
        )
        self.assertFalse(ok_yearless)
        self.assertIn("no verifiable fresh date", reason_yearless)

        # Undated official .pdf WITH current cycle year must be accepted
        curr_year = main.get_ist_today().year
        official_pdf_notice = {
            "state": "Bihar",
            "title": f"NMMS Provisional Answer Key {curr_year}",
            "source_url": "https://scert.bihar.gov.in/docs/nmms_answer_key.pdf",
            "pdf_link": "https://scert.bihar.gov.in/docs/nmms_answer_key.pdf",
            "content_context": "",
            "origin": "portal",
            "is_fallback": False,
        }
        ok_pdf, reason_pdf = main.verify_notice_freshness(
            official_pdf_notice,
            {"summary_hi": "", "summary_en": ""},
            "ANSWER_KEY",
            [],
        )
        self.assertTrue(ok_pdf, f"Expected undated official PDF with current cycle year to be accepted, got: {reason_pdf}")

        # Undated notices with different titles must not collide on compute_event_key
        k1 = storage.compute_event_key("Bihar", "ANSWER_KEY", "", title="NMMS Provisional Answer Key")
        k2 = storage.compute_event_key("Bihar", "ANSWER_KEY", "", title="NMMS Final Answer Key")
        self.assertNotEqual(k1, k2)

        # Dated notices still key purely on state + event_type + normalized_date
        d1 = storage.compute_event_key("Bihar", "ANSWER_KEY", "2026-12-20", title="Title A")
        d2 = storage.compute_event_key("Bihar", "ANSWER_KEY", "2026-12-20", title="Title B")
        self.assertEqual(d1, d2)

    # 2. is_central_event local board guard
    def test_is_central_event_local_board_and_state_exam_guard(self):
        # Even if AI tags state as Central/NSP or mentions scholarships.gov.in, local board markers must block CENTRAL
        self.assertFalse(
            main.is_central_event(
                state="Haryana",
                title="BSEH NMMS Notification 2026-27",
                text="Apply via scholarships.gov.in and bseh.org.in",
                url="https://bseh.org.in/nmms",
                ai_result={"state": "Central (NSP)"},
            )
        )
        self.assertFalse(
            main.is_central_event(
                state="Rajasthan",
                title="Shala Darpan NMMS Scholarship Circular",
                text="State level circular",
                url="https://rajshaladarpan.nic.in/nmms",
                ai_result={"state": "CENTRAL"},
            )
        )
        self.assertFalse(
            main.is_central_event(
                state="Delhi",
                title="NMMS Admit Card 2026-27 Released",
                text="Download from scholarships.gov.in",
                url="https://edudel.nic.in/nmms",
                ai_result={"state": "Central (NSP)"},
            )
        )
        # Genuine national NSP extension without local board markers or state exam words
        self.assertTrue(
            main.is_central_event(
                state="Delhi",
                title="NSP NMMS National Scholarship Last Date Extended",
                text="Ministry of Education extended national deadline on scholarships.gov.in",
                url="https://scholarships.gov.in/notice",
                ai_result={"state": "Central (NSP)"},
            )
        )

    # 3. is_junk_notice hard-junk priority & is_outdated_archive past-cycle checks
    def test_is_junk_notice_hard_junk_priority_and_outdated_archive(self):
        # Hard junk beats actionable whitelist words (exam/result/answer key)
        self.assertTrue(portal_scraper.is_junk_notice("NMMS Quiz Exam Result 2026"))
        self.assertTrue(portal_scraper.is_junk_notice("NMMS Syllabus and Exam Date 2026"))
        self.assertTrue(portal_scraper.is_junk_notice("NMMS Mock Test Answer Key"))
        self.assertTrue(portal_scraper.is_junk_notice("DEO Meeting Notice for NMMS Exam"))
        self.assertTrue(portal_scraper.is_junk_notice("DEOs Circular for NMMS Admit Card"))

        # Word boundary prevents false positive on 'video', and clean notices pass
        self.assertFalse(portal_scraper.is_junk_notice("NMMS Provisional Answer Key 2026-27"))
        self.assertFalse(portal_scraper.is_junk_notice("NMMS Video Guide 2026-27"))

        # Outdated archive checks (mock IST today to 2026-12-18)
        with patch("scrapers.portal_scraper.get_ist_today", return_value=date(2026, 12, 18)):
            self.assertTrue(portal_scraper.is_outdated_archive("NMMS Result 2024-25", "https://scert.bihar.gov.in/r.pdf"))
            self.assertTrue(portal_scraper.is_outdated_archive("NMMSS Answer Key 2025-2026", "https://scert.bihar.gov.in/ak.pdf"))
            self.assertTrue(portal_scraper.is_outdated_archive("NMMS Circular 2023", "https://scert.bihar.gov.in/c.pdf"))
            self.assertFalse(portal_scraper.is_outdated_archive("NMMS Result 2026-27", "https://scert.bihar.gov.in/r26.pdf"))
            self.assertFalse(portal_scraper.is_outdated_archive("NMMSS Exam Form Portal 2027", "https://scert.bihar.gov.in/p27"))

    # 4. central_scraper._parse_rss_pubdate_ist freshness
    def test_central_scraper_parse_rss_pubdate_ist_and_freshness(self):
        # 20:00 UTC on Dec 17 is 01:30 IST on Dec 18
        parsed = central_scraper._parse_rss_pubdate_ist("Thu, 17 Dec 2026 20:00:00 GMT")
        self.assertEqual(parsed, date(2026, 12, 18))

        # Invalid or empty pubDate returns None
        self.assertIsNone(central_scraper._parse_rss_pubdate_ist(""))
        self.assertIsNone(central_scraper._parse_rss_pubdate_ist("not-a-date"))

        # Integration check on scrape_central_nsp: drops missing/stale RSS pubDate, keeps fresh (<=2 days), always scrapes direct portal
        rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
        <rss><channel>
            <item>
                <title>NMMS Fresh National Scholarship Notice</title>
                <link>https://scholarships.gov.in/fresh</link>
                <description>scholarships.gov.in</description>
                <pubDate>Thu, 17 Dec 2026 12:00:00 GMT</pubDate>
            </item>
            <item>
                <title>NMMS Stale National Scholarship Notice</title>
                <link>https://scholarships.gov.in/stale</link>
                <description>scholarships.gov.in</description>
                <pubDate>Mon, 14 Dec 2026 12:00:00 GMT</pubDate>
            </item>
            <item>
                <title>NMMS Undated RSS Notice</title>
                <link>https://scholarships.gov.in/nodate</link>
                <description>scholarships.gov.in</description>
            </item>
        </channel></rss>"""

        direct_html = "<html><body><p>National Means-Cum-Merit Scholarship Portal 2026-27 Announcement</p></body></html>"

        def fake_get(url, *args, **kwargs):
            resp = MagicMock()
            resp.status_code = 200
            if "news.google.com" in url:
                resp.content = rss_xml.encode("utf-8")
            else:
                resp.text = direct_html
            return resp

        with patch("scrapers.central_scraper.get_ist_today", return_value=date(2026, 12, 18)), \
             patch("scrapers.central_scraper.requests.get", side_effect=fake_get):
            items = central_scraper.scrape_central_nsp()

        titles = [i["title"] for i in items]
        self.assertIn("NMMS Fresh National Scholarship Notice", titles)
        self.assertNotIn("NMMS Stale National Scholarship Notice", titles)
        self.assertNotIn("NMMS Undated RSS Notice", titles)
        self.assertTrue(any("National Means-Cum-Merit Scholarship Portal 2026-27 Announcement" in t for t in titles))

    # 5. process_corroborated_news_events non-permanent rejection on 1st untrusted source and marking all group hashes on accept
    def test_corroborated_news_non_permanent_rejection_and_group_hash_marking(self):
        event_key = storage.compute_event_key("Rajasthan", "EXTENSION", "2026-12-30", title="Rajasthan NMMS Extended")
        h1 = storage.compute_content_hash("Rajasthan", "Rajasthan NMMS Extended", "https://blogone.example.com/1")
        h2 = storage.compute_content_hash("Rajasthan", "Rajasthan NMMS Date Extended", "https://blogtwo.example.com/2")

        # Case A: 1st untrusted source -> rejected for this run, NOT permanently marked in storage
        with main._news_candidates_lock:
            main._news_candidates_by_event[event_key] = [{
                "notice": {"state": "Rajasthan", "title": "Rajasthan NMMS Extended"},
                "ai_result": {"summary_hi": "सारांश", "summary_en": "Summary", "title_hi": "शीर्षक"},
                "state": "Rajasthan",
                "event_type": "EXTENSION",
                "title": "Rajasthan NMMS Extended",
                "dates": [{"label": "अंतिम तिथि", "date": "2026-12-30"}],
                "canonical_iso_date": "2026-12-30",
                "content_hash": h1,
                "publisher_domain": "blogone.example.com",
                "publisher_url": "https://blogone.example.com/1",
                "target_url": "https://blogone.example.com/1",
            }]

        accepted_single = main.process_corroborated_news_events()
        self.assertEqual(accepted_single, 0)
        self.assertFalse(storage.is_content_hash_seen(h1))

        # Case B: 2 different untrusted sources -> accepted, and BOTH content_hashes marked POSTED
        with main._news_candidates_lock:
            main._news_candidates_by_event[event_key] = [
                {
                    "notice": {"state": "Rajasthan", "title": "Rajasthan NMMS Extended"},
                    "ai_result": {"summary_hi": "सारांश", "summary_en": "Summary", "title_hi": "शीर्षक"},
                    "state": "Rajasthan",
                    "event_type": "EXTENSION",
                    "title": "Rajasthan NMMS Extended",
                    "dates": [{"label": "अंतिम तिथि", "date": "2026-12-30"}],
                    "canonical_iso_date": "2026-12-30",
                    "content_hash": h1,
                    "publisher_domain": "blogone.example.com",
                    "publisher_url": "https://blogone.example.com/1",
                    "target_url": "https://blogone.example.com/1",
                },
                {
                    "notice": {"state": "Rajasthan", "title": "Rajasthan NMMS Date Extended"},
                    "ai_result": {"summary_hi": "सारांश", "summary_en": "Summary", "title_hi": "शीर्षक"},
                    "state": "Rajasthan",
                    "event_type": "EXTENSION",
                    "title": "Rajasthan NMMS Date Extended",
                    "dates": [{"label": "अंतिम तिथि", "date": "2026-12-30"}],
                    "canonical_iso_date": "2026-12-30",
                    "content_hash": h2,
                    "publisher_domain": "blogtwo.example.com",
                    "publisher_url": "https://blogtwo.example.com/2",
                    "target_url": "https://blogtwo.example.com/2",
                },
            ]

        with patch("data.storage.is_dry_run", return_value=False), \
             patch("main.send_telegram_message", return_value=777):
            accepted_corrob = main.process_corroborated_news_events()

        self.assertEqual(accepted_corrob, 1)
        self.assertTrue(storage.is_content_hash_seen(h1))
        self.assertTrue(storage.is_content_hash_seen(h2))


if __name__ == "__main__":
    unittest.main()
