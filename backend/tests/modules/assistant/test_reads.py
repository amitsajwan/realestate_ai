"""What the Studio assistant reads in a safe form (assistant/reads.py; its list, 5 Dec 2026): chats without names or numbers,
the leads by ref, one lead definition per day, agents' numbers checked for shape, and the bot's fallbacks per day."""
from datetime import datetime, timedelta

import pytest

from app.modules.assistant import allowlist, reads
from app.modules.whatsapp import brain

from ..fakes import FakeDb

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 5, 6, 0)
SINCE = NOW - timedelta(days=7)


def test_scrub_masks_numbers_emails_and_names_but_keeps_sizes_and_prices():
    said = reads.scrub("Namaste Pallavi ji, call 98765 43210 or pallavi@x.in about 2 BHK under 80 L, Pallavi", ["Pallavi Shinde"])
    assert "98765" not in said and "pallavi@" not in said and "Pallavi" not in said and "pallavi" not in said
    assert "Namaste [name] ji" in said and "[number]" in said and "[email]" in said
    assert "2 BHK under 80 L" in said and len(reads.scrub("x" * 900)) <= reads.MAX_TEXT


async def test_conversations_mask_each_side_and_flag_the_bots_fallback():
    db = FakeDb()
    await db.get_collection("whatsapp_conversations").insert_one({
        "_id": "pid:919876543210", "name": "Babi Shah", "wa_id": "919876543210", "lead_id": "L1", "updated_at": NOW, "needs_human": True,
        "messages": [{"role": "user", "text": "I am Babi, call me on 9876543210", "ts": NOW - timedelta(hours=2)},
                     {"role": "bot", "text": brain.PERSON_WILL_ANSWER["en"], "ts": NOW - timedelta(hours=2)},
                     {"role": "user", "text": "old", "ts": NOW - timedelta(days=30)}]})
    await db.get_collection("chat_sessions").insert_one({"_id": "s1", "updated_at": NOW, "messages": [
        {"role": "user", "text": "2 BHK Wagholi?", "ts": NOW - timedelta(hours=1)}, {"role": "bot", "text": "Here are 3.", "ts": NOW - timedelta(hours=1)}]})
    got = await reads.conversations(db, SINCE)
    assert {c["channel"] for c in got} == {"whatsapp", "website"}
    wa = next(c for c in got if c["channel"] == "whatsapp")
    shown = repr(wa)
    assert "Babi" not in shown and "9876543210" not in shown and "pid:" not in shown
    assert wa["fallbacks"] == 1 and wa["messages"][1]["fallback"] and len(wa["messages"]) == 2 and wa["lead_ref"]
    assert [c["channel"] for c in await reads.conversations(db, SINCE, fallback=True)] == ["whatsapp"]
    assert [c["channel"] for c in await reads.conversations(db, SINCE, needs_human=False)] == ["website"]
    assert [c["channel"] for c in await reads.conversations(db, SINCE, channel="website")] == ["website"]


def test_a_board_row_for_the_assistant_has_no_lead_id_or_words_and_says_how_long_they_waited():
    row = {"ref": "abc", "lead_id": "L1", "history": [{"what": "secret"}], "project_name": "Gini Vivante", "areas": ["Ravet"],
           "request": {"kind": "floor_plans", "label": "Floor plans", "what": "Send floor plans to Rahul", "at": NOW - timedelta(days=4, hours=20),
                       "action": "Send", "broken": False}}
    r = reads.board_row(row, NOW)
    assert "lead_id" not in r and "history" not in r and "what" not in r["request"]
    assert r["request"]["waited"] == "4 d 20 h" and r["request"]["late"]


async def test_lead_stats_count_one_definition_per_india_day_with_contact_only_and_wrong_numbers():
    db = FakeDb()
    c = db.get_collection("contacts")
    base = {"agent_id": "OWNER", "stage": "new", "source": "whatsapp", "channel": "whatsapp", "name": "Buyer"}
    await c.insert_one({**base, "_id": "a", "phone": "+919800000001", "created_at": NOW - timedelta(days=1), "requirement": {"bhk": 2}})
    await c.insert_one({**base, "_id": "b", "phone": "+919800000002", "created_at": NOW - timedelta(days=1)})
    await c.insert_one({**base, "_id": "w", "phone": "+919800000003", "created_at": NOW - timedelta(days=1), "not_a_lead": {"reason": "wrong_number"}})
    await c.insert_one({**base, "_id": "t", "phone": "+919800000004", "created_at": NOW - timedelta(days=1), "name": "test buyer"})
    await c.insert_one({**base, "_id": "o", "phone": "+919800000005", "created_at": NOW - timedelta(days=40)})
    got = await reads.lead_stats(db, ["OWNER"], SINCE, NOW)
    day = next(d for d in got["days"] if d["date"] == "2026-12-04")
    assert got["total"] == 3 and day["leads"] == 3 and day["contact_only"] == 2 and day["wrong_number"] == 1
    assert day["by_channel"] == {"whatsapp": 3}


def test_an_agent_number_two_digits_short_is_named_as_such():
    assert reads.rera_shape("A031262600893")["ok"] and reads.rera_shape("a52100000001")["number"] == "A52100000001"
    # the number the owner's agent typed with 2 digits missing (A031262600893 on the register)
    short = reads.rera_shape("A0312626008")
    assert not short["ok"] and short["problem"].startswith("1 or 2 digits short")
    assert "starts with A" in reads.rera_shape("P52100028315")["problem"]
    assert not reads.rera_shape("")["ok"]


async def test_bot_quality_counts_fallbacks_and_a_button_the_bot_did_not_act_on():
    db = FakeDb()
    t = NOW - timedelta(days=2)
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "c1", "updated_at": t, "needs_human": True, "messages": [
        {"role": "user", "text": "Boost (Lodha Camelot)", "ts": t}, {"role": "bot", "text": brain.NOT_IN_POST["en"], "ts": t},
        {"role": "user", "text": "2 BHK?", "ts": t}, {"role": "bot", "text": "Here are homes.", "ts": t}]})
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "agent", "role": "agent", "updated_at": t, "messages": [
        {"role": "bot", "text": brain.NOT_IN_POST["en"], "ts": t}]})
    await db.get_collection("chat_sessions").insert_one({"_id": "s1", "created_at": t, "messages": []})
    got = await reads.bot_quality(db, SINCE, NOW)
    d = got["days"][0]
    assert (d["buyer_messages"], d["bot_replies"], d["fallbacks"], d["buttons_ignored"], d["handed_to_person"]) == (2, 2, 1, 1, 1)
    assert (d["website_chats"], d["website_chats_with_a_message"]) == (1, 0) and got["total"]["fallback_share"] == 0.5


async def test_bot_quality_counts_how_the_written_replies_were_checked():
    db = FakeDb()
    t = NOW - timedelta(days=2)
    bot = lambda status, why="": {"role": "bot", "text": "x", "ts": t, "check": {"status": status, **({"why": why} if why else {})}}
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "c1", "updated_at": t, "messages": [
        bot("ok"), bot("held", "the price is the 2 BHK one, call 9876543210"), {"role": "bot", "text": "a rule's reply", "ts": t}]})
    await db.get_collection("dm_conversations").insert_one({"_id": "d1", "updated_at": t, "messages": [bot("rewritten", "it does not answer")]})
    await db.get_collection("chat_sessions").insert_one({"_id": "s1", "created_at": t, "messages": [bot("ok"), bot("unchecked")]})
    got = await reads.bot_quality(db, SINCE, NOW)
    assert got["checks"] == {"ok": 2, "rewritten": 1, "held": 1, "unchecked": 1, "no_claim": 0}
    assert {w["status"] for w in got["put_right_or_held"]} == {"held", "rewritten"} and "9876543210" not in str(got)


def test_every_new_read_is_on_the_allowlist_as_a_read():
    acts = {r.action: r.tier for r in allowlist.RULES}
    for name in ("conversations", "followups_due", "lead_board_owner", "lead_detail", "lead_stats", "agents", "agent_rera_check", "bot_quality"):
        assert acts[name] == "read", name


def test_visits_name_a_lead_by_its_ref_and_never_by_name_or_record_id():
    live = {"as_of": "now",
            "now": {"count": 2, "visitors": [
                {"who": {"kind": "lead", "label": "Priya Sharma", "lead_id": "c1"}, "page": "/pune/wagholi/x"},
                {"who": {"kind": "visitor", "label": "Visitor 2"}, "page": "/"}]},
            "today": {"visits": 5, "stories": [{"who": {"kind": "lead", "label": "Priya Sharma", "lead_id": "c1"}, "landing": "/"}]}}
    out = reads.visits_view(live)
    text = str(out)
    assert "Priya" not in text and "'c1'" not in text
    ref = reads.ref_of("c1")
    assert out["now"]["visitors"][0]["who"] == {"kind": "lead", "label": f"Lead {ref}", "ref": ref}
    assert out["now"]["visitors"][1]["who"]["label"] == "Visitor 2"
    assert out["today"]["stories"][0]["who"]["ref"] == ref and out["today"]["visits"] == 5


def test_traffic_reads_are_on_the_allowlist_and_today_is_cut_to_its_counts():
    traffic = allowlist.find("GET", "/assistant/visits")
    today = allowlist.find("GET", "/inbox/today")
    assert traffic.action == "site_traffic" and traffic.tier == "read"
    assert today.tier == "read" and set(today.keep) == {"counts", "results", "headline"}


def test_the_results_posting_and_newsroom_screens_are_readable_but_not_changeable():
    for path, action in [("/interest/report", "post_link_results"), ("/calendar/recent", "posts_recent"),
                         ("/calendar/upcoming", "posts_upcoming"), ("/calendar/status", "posts_status"),
                         ("/newsroom/status", "newsroom_status"), ("/newsroom/insights/answers", "questions_to_answer"),
                         ("/newsroom/insights/found", "found_on_google")]:
        rule = allowlist.find("GET", path)
        assert rule.action == action and rule.tier == "read"
    assert allowlist.find("POST", "/calendar/items/abc/approve") is None
