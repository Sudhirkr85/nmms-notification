"""
Verification Script for NMMS Scraper 3 Scenarios:
(a) Expired-date notice is rejected
(b) Same event twice results in one post
(c) With GROQ key removed, nothing is posted
"""

import os
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

# Explicitly declare test mode for storage isolation
os.environ["NMMS_TEST_MODE"] = "1"
os.environ["MONGO_URI"] = ""
os.environ["GROQ_API_KEY"] = "mock_key_for_test"

from unittest.mock import patch
from datetime import timedelta
from data.storage import get_ist_today

import main

# Dynamic future test dates to prevent hardcoded past dates
today_ist = get_ist_today()
future_date_str = (today_ist + timedelta(days=10)).strftime("%d %B %Y")
future_date_quote = future_date_str

# Mock external network extraction to prevent real HTTP delays during unit tests
patch("main.extract_content_from_source", return_value="NMMS scholarship test context").start()

print("=================================================================")
print("RUNNING 9 TEST SCENARIOS AS REQUIRED")
print("=================================================================\n")

# ----------------- Scenario (a): Expired-date notice is rejected ----------------- #
print("--- SCENARIO (a): Expired-Date Notice is Rejected ---")
expired_notice = {
    "state": "Bihar",
    "title": "Bihar NMMS Scholarship Online Application Form 2026",
    "update_type": "APPLICATION_FORM",
    "apply_link": "https://scert.bihar.gov.in",
    "pdf_link": "",
    "apply_start": "01 October 2026",
    "last_date": "15 October 2026", # Expired in IST relative to today (08 Nov 2026)
    "content_context": "Last date to apply was 15 October 2026."
}

# Mock AI accepting it to prove code-level check overrides AI:
mock_ai_accept = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "FORM_START",
    "dates": [{"label": "Last Date", "value": "15 October 2026", "evidence_quote": "15 October 2026"}],
    "summary_hi": "बिहार NMMS आवेदन अंतिम तिथि 15 अक्टूबर 2026 थी।",
    "summary_en": "Bihar NMMS application deadline was 15 October 2026.",
    "confidence": "high",
    "reason": "AI accepted notice mistakenly"
}

with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_accept), \
     patch("main.send_telegram_message") as mock_send:
    result_a = main.process_and_post_notice(expired_notice)
    print(f"Result (Msg ID): {result_a}")
    print(f"Telegram send called: {mock_send.called}")
    assert result_a == 0
    assert not mock_send.called
    print("-> PASS: Expired-date notice was rejected at code level before posting!\n")

# ----------------- Scenario (b): Same event twice results in one post ----------------- #
print("--- SCENARIO (b): Same Event Twice Results in Only One Post ---")
valid_event = {
    "state": "Uttar Pradesh",
    "title": "UP NMMS 2027-28 Provisional Answer Key Out",
    "update_type": "ANSWER_KEY",
    "apply_link": "https://scert.up.gov.in",
    "pdf_link": "https://scert.up.gov.in/Answer_Key.pdf",
    "apply_start": "Active Now",
    "last_date": future_date_str,
    "exam_date": "01 November 2026",
    "content_context": f"UP NMMS provisional answer key released on {future_date_str}."
}

mock_ai_key = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "ANSWER_KEY",
    "dates": [{"label": "Objection Date", "value": future_date_str, "evidence_quote": future_date_str}],
    "summary_hi": "उत्तर प्रदेश NMMS परीक्षा की उत्तर कुंजी जारी।",
    "summary_en": "UP NMMS Answer Key released.",
    "confidence": "high",
    "reason": "Official answer key"
}

with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_key), \
     patch("main.send_telegram_message", return_value=101) as mock_send_b, \
     patch("main.send_telegram_document", return_value=102):
    
    # 1st run: Should post
    first_post_id = main.process_and_post_notice(valid_event)
    print(f"1st Occurrence - Result (Msg ID): {first_post_id} (Post Count: {mock_send_b.call_count})")
    
    # 2nd run: Exact same event sent again
    second_post_id = main.process_and_post_notice(valid_event)
    print(f"2nd Occurrence - Result (Msg ID): {second_post_id} (Post Count: {mock_send_b.call_count})")
    
    assert first_post_id == 101
    assert second_post_id == 0
    assert mock_send_b.call_count == 1
    print("-> PASS: Same event twice resulted in exactly ONE post!\n")

# ----------------- Scenario (c): With GROQ key removed, nothing is posted ----------------- #
print("--- SCENARIO (c): With GROQ Key Removed, Nothing is Posted ---")
os.environ["GROQ_API_KEY"] = "" # Key removed

test_notice_c = {
    "state": "Rajasthan",
    "title": "Rajasthan NMMS 2026 Online Application Form Open",
    "update_type": "APPLICATION_FORM",
    "apply_link": "https://rajshaladarpan.nic.in",
    "pdf_link": "",
    "apply_start": "Active Now",
    "last_date": "25 November 2026",
    "content_context": "Rajasthan NMMS form active."
}

with patch("main.send_telegram_message") as mock_send_c:
    result_c = main.process_and_post_notice(test_notice_c)
    print(f"Result (Msg ID): {result_c}")
    print(f"Telegram send called: {mock_send_c.called}")
    assert result_c == 0
    assert not mock_send_c.called
    print("-> PASS: Fail-closed gatekeeper prevented any post without GROQ_API_KEY!\n")

# ----------------- Scenario (d): Central Nov 15 Extension via Delhi, Jharkhand, UK ----------------- #
print("--- SCENARIO (d): Same Nov 15 Extension via 3 States Produces Exactly ONE Post ---")
os.environ["GROQ_API_KEY"] = "mock_key_for_test"

ext_delhi = {
    "state": "Delhi",
    "title": "Union Education Ministry extends NMMSS scholarship application deadline till Nov 15",
    "update_type": "EXTENSION",
    "apply_link": "https://scholarships.gov.in",
    "pdf_link": "",
    "last_date": future_date_str,
    "content_context": f"Ministry of Education has extended the deadline to {future_date_str} on scholarships.gov.in."
}
ext_jharkhand = {
    "state": "Jharkhand",
    "title": "NMMS Scholarship 2026-27: Last Date Extended to November 15; Fresh Applications Still Below One Lakh",
    "update_type": "EXTENSION",
    "apply_link": "https://scholarships.gov.in",
    "pdf_link": "",
    "last_date": future_date_str,
    "content_context": f"Ministry of Education extends deadline to {future_date_str} on scholarships.gov.in."
}
ext_uk = {
    "state": "Uttarakhand",
    "title": "NMMSS 2026-27: Ministry of Education extends scholarship application deadline to November 15",
    "update_type": "EXTENSION",
    "apply_link": "https://scholarships.gov.in",
    "pdf_link": "",
    "last_date": future_date_str,
    "content_context": f"Ministry of Education extends NMMSS scholarship application to {future_date_str}."
}

mock_ai_ext = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "EXTENSION",
    "dates": [{"label": "Extended Last Date", "value": future_date_str, "evidence_quote": future_date_str}],
    "summary_hi": "NMMSS आवेदन की अंतिम तिथि 15 नवंबर 2026 तक बढ़ाई गई।",
    "summary_en": "NMMSS application deadline extended to 15 November 2026.",
    "confidence": "high",
    "reason": "National extension notice"
}

with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_ext), \
     patch("main.send_telegram_message", return_value=201) as mock_send_d:
    res_delhi = main.process_and_post_notice(ext_delhi)
    res_jharkhand = main.process_and_post_notice(ext_jharkhand)
    res_uk = main.process_and_post_notice(ext_uk)
    
    print(f"Delhi result: {res_delhi}")
    print(f"Jharkhand result: {res_jharkhand}")
    print(f"Uttarakhand result: {res_uk}")
    print(f"Total Telegram posts: {mock_send_d.call_count}")
    
    assert res_delhi == 201
    assert res_jharkhand == 0
    assert res_uk == 0
    assert mock_send_d.call_count == 1
    print("-> PASS: Same Nov 15 extension across 3 states produced exactly ONE post!\n")

# ----------------- Scenario (e): Bihar Outdated Result Rejected ----------------- #
print("--- SCENARIO (e): Bihar 'NMMSS_Result-2024-25' is Rejected ---")
bihar_outdated = {
    "state": "Bihar",
    "title": "NMMSS RESULT 2024-25",
    "update_type": "RESULT",
    "apply_link": "https://scert.bihar.gov.in",
    "pdf_link": "https://scert.bihar.gov.in/public/uploads/result/NMMSS_Result-2024-25_Website_Uploded.pdf",
    "content_context": "NMMSS Result 2024-25 has been uploaded on website."
}
mock_ai_bihar = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "RESULT",
    "dates": [{"label": "Result Date", "value": "2024-25", "evidence_quote": "2024-25"}],
    "summary_hi": "बिहार NMMSS रिजल्ट 2024-25",
    "summary_en": "Bihar NMMSS Result 2024-25",
    "confidence": "high",
    "reason": "Old result uploaded"
}
with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_bihar), \
     patch("main.send_telegram_message") as mock_send_e:
    res_bihar = main.process_and_post_notice(bihar_outdated)
    print(f"Bihar result: {res_bihar}")
    assert res_bihar == 0
    assert not mock_send_e.called
    print("-> PASS: Outdated Bihar 2024-25 result notice was rejected at code level!\n")

# ----------------- Scenario (f): HP Generic Blog With No Date Rejected ----------------- #
print("--- SCENARIO (f): HP Generic Blog 'राज्यवार आंसर की' with No Date Rejected ---")
hp_generic = {
    "state": "Himachal Pradesh",
    "title": "एनएमएमएस आंसर की 2026-27 (NMMS Answer Key 2026-27 in hindi) - राज्यवार आंसर की डाउनलोड करें",
    "update_type": "ANSWER_KEY",
    "apply_link": "https://himachalservices.nic.in/scert",
    "source_url": "https://genericblog.com/hp-nmms-key",
    "pdf_link": "",
    "content_context": "एनएमएमएस राज्यवार आंसर की डाउनलोड करने की जानकारी।"
}
mock_ai_hp = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "ANSWER_KEY",
    "dates": [], # No date
    "summary_hi": "HP NMMS Answer Key",
    "summary_en": "HP NMMS Answer Key",
    "confidence": "high",
    "reason": "Blog post"
}
with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_hp), \
     patch("main.send_telegram_message") as mock_send_f:
    res_hp = main.process_and_post_notice(hp_generic)
    print(f"HP result: {res_hp}")
    assert res_hp == 0
    assert not mock_send_f.called
    print("-> PASS: Generic HP blog notice with no date was rejected at code level!\n")

# ----------------- Scenario (g): Multi-Publisher Corroboration Accepted ----------------- #
print("--- SCENARIO (g): Same Nov 15 Extension from 2 Different Publishers -> Accepted Once with Disclaimer ---")
from data.storage import _memory_store, get_ist_today
from datetime import timedelta
_memory_store.clear()
today = get_ist_today()
fresh_pub_date = today  # Published TODAY

mock_ai_ext = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "EXTENSION",
    "dates": [{"label": "Extended Deadline", "value": future_date_str, "evidence_quote": future_date_str}],
    "summary_hi": f"NMMSS आवेदन की अंतिम तिथि {future_date_str} तक बढ़ा दी गई है।",
    "summary_en": f"NMMSS application deadline extended to {future_date_str}.",
    "confidence": "high",
    "title_hi": f"NMMSS 2026: आवेदन की अंतिम तिथि {future_date_str} तक बढ़ी",
    "reason": "Corroborated news item"
}

news_pub1 = {
    "state": "CENTRAL",
    "title": "NMMSS 2026-27 registration deadline extended to November 15",
    "update_type": "EXTENSION",
    "apply_link": "", # No official link in text
    "source_url": "https://news.google.com/rss/articles/CBMi111",
    "publisher_url": "https://www.educationtimes.com/articles/nmmss-ext",
    "publisher_domain": "www.educationtimes.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": fresh_pub_date.year,
    "content_context": f"The registration deadline for NMMSS 2026-27 has been extended to {future_date_str}.",
    "is_fallback": True,
    "origin": "news"
}

news_pub2 = {
    "state": "CENTRAL",
    "title": "National Means-cum-Merit Scholarship 2026-27 last date extended till 15 Nov",
    "update_type": "EXTENSION",
    "apply_link": "", # No official link in text
    "source_url": "https://news.google.com/rss/articles/CBMi222",
    "publisher_url": "https://www.anothersource.com/career/nmmss-date-ext",
    "publisher_domain": "www.anothersource.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": fresh_pub_date.year,
    "content_context": f"National Means-cum-Merit Scholarship 2026-27 last date extended to {future_date_str}.",
    "is_fallback": True,
    "origin": "news"
}

with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_ext), \
     patch("main.send_telegram_message", return_value=301) as mock_send_g:
    main.process_and_post_notice(news_pub1)
    main.process_and_post_notice(news_pub2)
    acc_count_g = main.process_corroborated_news_events()
    print(f"Accepted count: {acc_count_g}")
    print(f"Telegram send called: {mock_send_g.called}")
    assert acc_count_g == 1
    assert mock_send_g.call_count == 1
    sent_text = mock_send_g.call_args[1]["text"]
    assert "यह सूचना समाचार रिपोर्टों पर आधारित है, कृपया आधिकारिक पोर्टल पर पुष्टि करें।" in sent_text
    print("-> PASS: Multi-publisher corroborated notice posted once with Hindi disclaimer line!\n")

# ----------------- Scenario (h): Single Publisher News Event Rejected ----------------- #
print("--- SCENARIO (h): Same Event from Only 1 Publisher -> Rejected ---")
single_pub_notice = {
    "state": "CENTRAL",
    "title": "NMMSS exam schedule new update announced by single blog",
    "update_type": "EXAM_DATE",
    "apply_link": "",
    "source_url": "https://news.google.com/rss/articles/CBMi333",
    "publisher_url": "https://www.singleblog.com/news/1",
    "publisher_domain": "www.singleblog.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": fresh_pub_date.year,
    "content_context": "Exam date announced as 25 November 2026 for NMMSS 2026-27.",
    "is_fallback": True,
    "origin": "news"
}
mock_ai_single = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "EXAM_DATE",
    "dates": [{"label": "Exam Date", "value": "25 November 2026", "evidence_quote": "25 November 2026"}],
    "summary_hi": "NMMSS परीक्षा तिथि 25 नवंबर 2026 घोषित।",
    "summary_en": "NMMSS exam date announced as 25 November 2026.",
    "confidence": "high",
    "reason": "Single news source"
}
with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_single), \
     patch("main.send_telegram_message") as mock_send_h:
    main.process_and_post_notice(single_pub_notice)
    acc_count_h = main.process_corroborated_news_events()
    print(f"Accepted count: {acc_count_h}")
    assert acc_count_h == 0
    assert not mock_send_h.called
    print("-> PASS: Single-publisher news-only event was rejected without corroboration!\n")

# ----------------- Scenario (i): No Hardcoded Seeded Notice Exists ----------------- #
print("--- SCENARIO (i): Verify No Hardcoded Seeded Notice Exists in Pipeline ---")
import scrapers.portal_scraper as ps
assert not hasattr(ps, "ACTIVE_VERIFIED_ANNOUNCEMENTS"), "ACTIVE_VERIFIED_ANNOUNCEMENTS must be removed!"
with open(ps.__file__, "r", encoding="utf-8") as f:
    ps_content = f.read()
assert "ACTIVE_VERIFIED_ANNOUNCEMENTS" not in ps_content, "Found ACTIVE_VERIFIED_ANNOUNCEMENTS in portal_scraper.py!"
assert "UP NMMS 2027-28 Provisional Answer Key Out" not in ps_content, "Found hardcoded UP title in portal_scraper.py!"
print("-> PASS: Verified zero hardcoded or seeded notices exist in the pipeline!\n")

# ----------------- Scenario (j): Target States List Strict Verification ----------------- #
print("--- SCENARIO (j): Target States List Strict Verification ---")
REQUIRED_TARGET_STATES = {
    "Bihar", "Uttar Pradesh", "Madhya Pradesh", "Rajasthan", "Haryana",
    "Delhi", "Jharkhand", "Chhattisgarh", "Himachal Pradesh", "Uttarakhand"
}
assert set(main.STATE_CONFIG.keys()) == REQUIRED_TARGET_STATES, f"STATE_CONFIG mismatch: {set(main.STATE_CONFIG.keys())}"
assert set(main.ALL_STATES_IN_ORDER) == REQUIRED_TARGET_STATES | {"CENTRAL"}, f"ALL_STATES_IN_ORDER mismatch: {set(main.ALL_STATES_IN_ORDER)}"
print("-> PASS: Processed state list strictly matches the 10 target states + CENTRAL!\n")

# ----------------- Scenario (k): Stale Date Bug (2024 Article Rejected vs 2026 Accepted) ----------------- #
print("--- SCENARIO (k): Stale Date Bug (2024 Article Rejected vs 2026 Accepted) ---")
from data.storage import compute_event_key

# Case 1: 2024 article with "extended till November 15"
# It has pub_date in 2024 and 2024 in URL/title.
stale_2024_notice = {
    "state": "CENTRAL",
    "title": "Registration deadline for National Means-cum-Merit Scholarship Scheme 2024 extended till November 15",
    "update_type": "EXTENSION",
    "apply_link": "",
    "source_url": "https://www.educationtimes.com/articles/news/99719/scheme-2024-extended-till-november-15",
    "publisher_url": "https://www.educationtimes.com/articles/news/99719/scheme-2024-extended-till-november-15",
    "publisher_domain": "www.educationtimes.com",
    "pub_date": "2024-11-07",
    "pub_date_year": 2024,
    "content_context": "The registration deadline for NMMSS 2024 has been extended till 15 November 2024.",
    "is_fallback": True,
    "origin": "news"
}
mock_ai_2024 = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "EXTENSION",
    "dates": [{"label": "Extended Deadline", "value": "15 November 2024", "evidence_quote": "15 November 2024"}],
    "summary_hi": "NMMSS 2024 आवेदन की अंतिम तिथि 15 नवंबर 2024 तक बढ़ाई गई।",
    "summary_en": "NMMSS 2024 application deadline extended to 15 November 2024.",
    "confidence": "high",
    "title_hi": "NMMSS 2024: अंतिम तिथि 15 नवंबर तक बढ़ी",
    "reason": "AI mistakenly accepted 2024 notice"
}

with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_2024), \
     patch("main.send_telegram_message") as mock_send_k1:
    res_2024 = main.process_and_post_notice(stale_2024_notice)
    assert res_2024 == 0
    assert not mock_send_k1.called
    print("-> Case 1 PASS: 2024 article with 'extended till November 15' was strictly REJECTED!")

# Case 2: Same text with a fresh 2026 publish date and 2026-27 cycle
fresh_2026_notice_1 = {
    "state": "CENTRAL",
    "title": "NMMSS 2026-27 registration deadline extended to November 15",
    "update_type": "EXTENSION",
    "apply_link": "",
    "source_url": "https://www.educationtimes.com/articles/news/nmmss-2026-ext",
    "publisher_url": "https://www.educationtimes.com/articles/news/nmmss-2026-ext",
    "publisher_domain": "www.educationtimes.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": 2026,
    "content_context": f"The registration deadline for NMMSS 2026-27 has been extended till {future_date_str}.",
    "is_fallback": True,
    "origin": "news"
}
fresh_2026_notice_2 = {
    "state": "CENTRAL",
    "title": "National Means Merit Scholarship 2026-27 last date extended till 15 Nov",
    "update_type": "EXTENSION",
    "apply_link": "",
    "source_url": "https://www.anothersource.com/career/nmmss-2026-ext",
    "publisher_url": "https://www.anothersource.com/career/nmmss-2026-ext",
    "publisher_domain": "www.anothersource.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": 2026,
    "content_context": f"National Means Merit Scholarship 2026-27 last date extended to {future_date_str}.",
    "is_fallback": True,
    "origin": "news"
}
mock_ai_2026 = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "EXTENSION",
    "dates": [{"label": "Extended Deadline", "value": future_date_str, "evidence_quote": future_date_str}],
    "summary_hi": f"NMMSS 2026-27 आवेदन की अंतिम तिथि {future_date_str} तक बढ़ाई गई।",
    "summary_en": f"NMMSS 2026-27 application deadline extended to {future_date_str}.",
    "confidence": "high",
    "title_hi": f"NMMSS 2026: अंतिम तिथि {future_date_str} तक बढ़ी",
    "reason": "Corroborated 2026 notice"
}

_memory_store.clear()
with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_2026), \
     patch("main.send_telegram_message", return_value=401) as mock_send_k2:
    main.process_and_post_notice(fresh_2026_notice_1)
    main.process_and_post_notice(fresh_2026_notice_2)
    acc_count_k2 = main.process_corroborated_news_events()
    assert acc_count_k2 == 1
    assert mock_send_k2.call_count == 1
    
    # Verify message date, key date and expiry check agree on the SAME parsed date
    sent_text = mock_send_k2.call_args[1]["text"]
    assert future_date_str in sent_text
    from data.storage import parse_date_to_ist
    parsed_dt = parse_date_to_ist(future_date_str)
    expected_event_key = compute_event_key("CENTRAL", "EXTENSION", parsed_dt.strftime("%Y-%m-%d"))
    assert expected_event_key in _memory_store
    print("-> Case 2 PASS: Article was accepted! Message date, key date, and expiry check strictly agree!\n")

# ----------------- Scenario (l): Major Trusted News Publisher (e.g. TOI) Single Source Accepted ----------------- #
print("--- SCENARIO (l): Major Trusted News Publisher (TOI) Single Source Accepted ---")
_memory_store.clear()
toi_notice = {
    "state": "Haryana",
    "title": "Haryana NMMSS Admit Card 2026: Hall tickets to be released on portal",
    "update_type": "ADMIT_CARD",
    "apply_link": "",
    "source_url": "https://news.google.com/rss/articles/CBMiTOI123",
    "publisher_url": "https://timesofindia.indiatimes.com/education/haryana-nmmss-admit-card",
    "publisher_domain": "timesofindia.indiatimes.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": fresh_pub_date.year,
    "content_context": f"BSEH will release Haryana NMMSS admit card on {future_date_str}.",
    "is_fallback": True,
    "origin": "news"
}
mock_ai_toi = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "ADMIT_CARD",
    "dates": [{"label": "Admit Card Date", "value": future_date_str, "evidence_quote": future_date_str}],
    "summary_hi": f"हरियाणा NMMSS एडमिट कार्ड {future_date_str} को जारी होगा।",
    "summary_en": f"Haryana NMMSS Admit card will be released on {future_date_str}.",
    "confidence": "high",
    "title_hi": "हरियाणा NMMS 2026: एडमिट कार्ड जारी",
    "reason": "Major news source TOI"
}

with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_toi), \
     patch("main.send_telegram_message", return_value=501) as mock_send_l:
    main.process_and_post_notice(toi_notice)
    acc_count_l = main.process_corroborated_news_events()
    assert acc_count_l == 1
    assert mock_send_l.call_count == 1
    print("-> PASS: Single trusted major publisher news (Times of India) was accepted and posted!\n")

# ----------------- Scenario (m): State Pollution Guard (Rajasthan Title searched under Bihar rejected) ----------------- #
print("--- SCENARIO (m): State Pollution Guard (Rajasthan in Title searched under Bihar is REJECTED) ---")
_memory_store.clear()
pollution_notice = {
    "state": "Bihar",
    "title": "Rajasthan NMMS 2026-27: Check Eligibility, Exam Date, Application Process",
    "update_type": "EXAM_DATE",
    "apply_link": "",
    "source_url": "https://news.google.com/rss/articles/CBMiRAJ123",
    "publisher_url": "https://timesofindia.indiatimes.com/education/rajasthan-nmms-2026",
    "publisher_domain": "timesofindia.indiatimes.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": fresh_pub_date.year,
    "content_context": f"Rajasthan NMMS 2026 exam will be held soon. Students from Bihar and other states can read rules.",
    "is_fallback": True,
    "origin": "news"
}
with patch("main.analyze_notice_with_groq_pipeline") as mock_ai_poll, \
     patch("main.send_telegram_message") as mock_send_poll:
    res_poll = main.process_and_post_notice(pollution_notice)
    assert res_poll == 0
    # Must NOT call AI or post to telegram
    assert mock_ai_poll.call_count == 0
    assert mock_send_poll.call_count == 0
    print("-> PASS: Rajasthan title searched under Bihar was strictly REJECTED before AI call!\n")

# ----------------- Scenario (n): Junk District Notice Filtered Out ----------------- #
print("--- SCENARIO (n): Single-District Junk News ('पाने का मौका', 'नूंह में परीक्षा') is Strictly REJECTED ---")
_memory_store.clear()
haryana_nuh_notice = {
    "state": "Haryana",
    "title": "कक्षा 9वीं से 12वीं तक हर माह 1000 रुपये छात्रवृत्ति पाने का मौका, नूंह में 29 नवंबर को होगी NMMS परीक्षा",
    "update_type": "EXAM_DATE",
    "apply_link": "",
    "source_url": "https://news.google.com/rss/articles/CBMiNUH123",
    "publisher_url": "https://timesofindia.indiatimes.com/education/nuh-haryana-nmms",
    "publisher_domain": "timesofindia.indiatimes.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": fresh_pub_date.year,
    "content_context": f"हरियाणा के नूंह में NMMS परीक्षा 29 नवंबर को होगी।",
    "is_fallback": True,
    "origin": "news"
}
with patch("main.analyze_notice_with_groq_pipeline") as mock_ai_nuh, \
     patch("main.send_telegram_message") as mock_send_nuh:
    res_nuh = main.process_and_post_notice(haryana_nuh_notice)
    assert res_nuh == 0
    # Must be rejected at fast junk filter before AI call
    assert mock_ai_nuh.call_count == 0
    assert mock_send_nuh.call_count == 0
    print("-> PASS: Single-district clickbait news ('पाने का मौका', 'नूंह') strictly REJECTED as junk before AI call!\n")

# ----------------- Scenario (o): Bihar Single-Source Fresh News Accepted with Disclaimer ----------------- #
print("--- SCENARIO (o): Bihar Single-Source Fresh News Accepted Even Without 2nd Publisher ---")
_memory_store.clear()
bihar_single_news = {
    "state": "Bihar",
    "title": "Bihar NMMS 2026-27: Online Application Date Extended",
    "update_type": "EXTENSION",
    "apply_link": "",
    "source_url": "https://news.google.com/rss/articles/CBMiBIHAR1",
    "publisher_url": "https://www.localbiharnews.in/bihar-nmms-extended",
    "publisher_domain": "www.localbiharnews.in",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": fresh_pub_date.year,
    "content_context": f"SCERT Bihar has extended Bihar NMMS 2026-27 application deadline to {future_date_str}.",
    "is_fallback": True,
    "origin": "news"
}
mock_ai_bihar_single = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "EXTENSION",
    "state": "Bihar",
    "dates": [{"label": "Extended Date", "value": future_date_str, "evidence_quote": future_date_str}],
    "summary_hi": f"बिहार NMMS 2026-27 आवेदन की अंतिम तिथि {future_date_str} तक बढ़ाई गई है।",
    "summary_en": f"Bihar NMMS 2026-27 application deadline extended to {future_date_str}.",
    "confidence": "high",
    "title_hi": "बिहार NMMS 2026: आवेदन तिथि बढ़ी",
    "reason": "Fresh Bihar update"
}
with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_bihar_single), \
     patch("main.send_telegram_message", return_value=701) as mock_send_o:
    main.process_and_post_notice(bihar_single_news)
    acc_o = main.process_corroborated_news_events()
    assert acc_o == 1
    assert mock_send_o.call_count == 1
    assert "यह सूचना समाचार रिपोर्टों पर आधारित है" in mock_send_o.call_args[1]["text"]
    print("-> PASS: Bihar single-source fresh news was accepted and posted with verification disclaimer!\n")

# ----------------- Scenario (p): Prabhat Khabar Trusted Publisher Single Source Accepted (Jharkhand) ----------------- #
print("--- SCENARIO (p): Prabhat Khabar Single Source Accepted for Jharkhand ---")
_memory_store.clear()
jh_prabhat_news = {
    "state": "Jharkhand",
    "title": "Jharkhand NMMS Scholarship 2026-27: ऑनलाइन आवेदन शुरू",
    "update_type": "FORM_START",
    "apply_link": "",
    "source_url": "https://news.google.com/rss/articles/CBMiJH1",
    "publisher_url": "https://www.prabhatkhabar.com/education/jharkhand-nmms-2026",
    "publisher_domain": "www.prabhatkhabar.com",
    "pub_date": fresh_pub_date.isoformat(),
    "pub_date_obj": fresh_pub_date,
    "pub_date_year": fresh_pub_date.year,
    "content_context": f"JAC Jharkhand has started NMMS 2026-27 applications until {future_date_str}.",
    "is_fallback": True,
    "origin": "news"
}
mock_ai_jh = {
    "is_error": False,
    "decision": "ACCEPT",
    "event_type": "FORM_START",
    "state": "Jharkhand",
    "dates": [{"label": "Last Date", "value": future_date_str, "evidence_quote": future_date_str}],
    "summary_hi": f"झारखंड NMMS 2026-27 के लिए आवेदन {future_date_str} तक खुले हैं।",
    "summary_en": f"Jharkhand NMMS 2026-27 applications open until {future_date_str}.",
    "confidence": "high",
    "title_hi": "झारखंड NMMS 2026: आवेदन शुरू",
    "reason": "Trusted publisher Prabhat Khabar"
}
with patch("main.analyze_notice_with_groq_pipeline", return_value=mock_ai_jh), \
     patch("main.send_telegram_message", return_value=702) as mock_send_p:
    main.process_and_post_notice(jh_prabhat_news)
    acc_p = main.process_corroborated_news_events()
    assert acc_p == 1
    assert mock_send_p.call_count == 1
    print("-> PASS: Prabhat Khabar single source accepted and posted for Jharkhand!\n")

print("=================================================================")
print("ALL TEST SCENARIOS VERIFIED SUCCESSFULLY WITH 100% PASS RATE")
print("=================================================================")
