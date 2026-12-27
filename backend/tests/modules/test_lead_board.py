"""Lead board (inbox/board.py): MahaRERA-verified agents see the owner's open leads without name or number, ask for one free, and
the owner gives it to one of them (owner, 2026-10-31; offers off and verified agents only, 2026-11-27)."""
from datetime import datetime, timedelta

from app.modules.inbox import board as board_mod
from app.modules.inbox.board import PREVIEW, LeadBoard, ref_of
from app.modules.inbox.service import InboxError, InboxService

from .fakes import FakeDb
from .test_lead_handover import FakeWhatsApp

NOW = datetime(2026, 10, 31, 6, 0)
OWNER, HD, STAVAN = "OWNER", "HD", "STAVAN"


def lead(_id, ago=timedelta(days=2), **kw):
    return {"_id": _id, "agent_id": OWNER, "name": "Rahul Thombare", "phone": "+919876500001", "stage": "contacted", "channel": "form",
            "message": "About Site visit: MANSHA PHASE-II (MahaRERA P52100028315): call me on 9876500001", "source": "google",
            "first_touch": {"enquiry_page": "/projects/mansha-phase-ii-wagholi", "referrer": "https://www.google.com/"},
            "created_at": NOW - ago, "last_activity_at": NOW - ago, "score_base": 25,
            "requirement": {"bhk": 2.0, "budget_max_inr": 7500000, "timeline": "1_3_months", "financing": "home_loan",
                            "localities": [], "source": "stated"},
            "calls": [{"ts": NOW - ago + timedelta(hours=1), "outcome": "answered"}], **kw}


def checked(number, status="verified"):
    return {"rera_check": {"status": status, "number": number, "by": OWNER, "at": NOW,
                           "register_url": "https://maharera.maharashtra.gov.in/agents/x"}}


async def setup(*leads):
    board_mod._demand.clear()
    board_mod._names.clear()
    db = FakeDb()
    await db.get_collection("projects").insert_one({"_id": "P52100028315", "regno": "P52100028315", "name": "MANSHA PHASE-II",
                                                    "locality": "wagholi", "page_slug": "mansha-phase-ii-wagholi"})
    for p in ({"agent_id": HD, "slug": "house-deal", "phone": "+919921900001",
               "branding_data": {"business_name": "House Deal", "rera_agent_no": "A52100000001"}, **checked("A52100000001")},
              {"agent_id": STAVAN, "slug": "stavan", "phone": "+919921900002", "agent_name": "Stavan",
               "branding_data": {"rera_agent_no": "A52100000002"}, **checked("A52100000002")},
              {"agent_id": OWNER, "slug": "avasetu", "phone": "+919767900001"}):
        await db.get_collection("agent_public_profiles").insert_one(p)
    for c in leads:
        await db.get_collection("contacts").insert_one(c)
    wa = FakeWhatsApp()
    return db, LeadBoard(db, InboxService(db, wa, now=lambda: NOW), [OWNER], now=lambda: NOW), wa


async def test_an_agent_sees_what_the_buyer_wants_but_never_their_name_number_or_words():
    db, board, _ = await setup(lead("rahul"))
    items = (await board.cards(HD))["items"]
    assert len(items) == 1
    c = items[0]
    assert (c["project"], c["areas"], c["bhk"], c["budget"], c["when"], c["paying"], c["wants"]) == (
        "Mansha Phase-II", ["Wagholi"], "2 BHK", "under 75L", "1-3 months", "Home loan", "A site visit")
    assert c["age"] == "Came in 2 days ago" and c["came_from"] == "Google search" and c["genuine"] == "called"
    assert "Picked up our call" in c["signals"] and "Told us their budget, BHK, when themselves" in c["signals"]
    shown = repr(c)
    for secret in ("Rahul", "Thombare", "98765", "rahul", "call me"):
        assert secret not in shown, secret


async def test_every_lead_shows_except_won_deals_tests_and_bare_comments():
    _, board, _ = await setup(lead("ok"), lead("won", stage="won"), lead("lost", stage="lost"),
                              lead("given", agent_id=STAVAN, passed_by=OWNER, passed_to=STAVAN, handover={"by": "board"}),
                              lead("old", ago=timedelta(days=40)), lead("test", name="claude test"), lead("nonum", phone=""),
                              lead("hello", phone="", message="", requirement=None, source="instagram_comment"))
    cards = {c["ref"]: c for c in (await board.cards(HD))["items"]}
    assert set(cards) == {ref_of(i) for i in ("ok", "lost", "given", "old", "nonum")}
    assert all("stage" not in c for c in cards.values())   # no follow-up state on a card: only what sells the lead
    assert cards[ref_of("nonum")]["genuine"] == "called"   # picked up our call, number or not


async def test_a_number_we_know_keeps_any_lead_off_even_a_passed_one_but_a_passed_lead_is_not_dropped_by_its_name():
    db, board, _ = await setup(lead("agentnum", agent_id=HD, passed_by=OWNER, passed_to=HD, phone="+919921900002"),
                               lead("office", phone="9822000111"), lead("mine", phone="+91 97679 71656"),
                               lead("hd", agent_id=HD, passed_by=OWNER, passed_to=HD, phone="+919876500003", name="test buyer"))
    await db.get_collection("agent_public_profiles").update_one({"agent_id": HD}, {"$set": {"branding_data.office_phone": "+91 98220 00111"}})
    assert [c["ref"] for c in (await board.cards(OWNER))["items"]] == [ref_of("hd")]


async def test_asking_is_free_and_the_owner_gives_the_lead_to_one_agent():
    db, board, wa = await setup(lead("rahul"))
    ref = ref_of("rahul")
    await board.ask(HD, ref)
    await board.ask(STAVAN, ref, "I work Wagholi daily")
    seen = (await board.cards(HD))["items"][0]
    assert seen["asked"] == 2 and seen["mine"]["note"] is None and "asks" not in seen and "lead_id" not in seen
    mine = (await board.cards(OWNER))["items"][0]
    assert [(a["agent_name"], a["note"]) for a in mine["asks"]] == [("House Deal", None), ("Stavan", "I work Wagholi daily")]
    assert not any("offer" in k for a in mine["asks"] for k in a)
    alert = await db.get_collection("notifications").find_one({"agent_id": OWNER, "kind": "lead_asked"})
    assert "House Deal asked for the lead (2 BHK · Mansha Phase-II)." == alert["summary"]

    r = await board.give(OWNER, ref, STAVAN)
    assert r["passed_to"] == "Stavan" and wa.sent[0][0] == "919921900002"
    moved = await db.get_collection("contacts").find_one({"_id": "rahul"})
    assert moved["agent_id"] == STAVAN and moved["handover"]["by"] == "board"
    assert moved["phone_locked"]["for"] == "STAVAN"   # an agent sees the number only once the team approves it (tracking.numbers)
    assert len((await board.cards(HD))["items"]) == 1   # still on the board, now with Stavan
    closed = await db.get_collection("notifications").find_one({"agent_id": HD, "kind": "lead_ask_closed"})
    assert closed is not None


async def test_view_as_an_agent_shows_what_any_agent_reads_and_nothing_of_the_owner():
    _, board, _ = await setup(lead("rahul"), lead("saket", agent_id=HD, passed_by=OWNER, passed_to=HD))
    await board.ask(HD, ref_of("rahul"))
    view = await board.cards(PREVIEW)
    assert view["preview"] is True and view["owner"] is False and len(view["items"]) == 2
    assert all("lead_id" not in c and "asks" not in c and "holder" not in c and c["mine"] is None for c in view["items"])


async def test_the_owner_cannot_ask_and_a_lead_goes_only_to_an_agent_who_asked():
    _, board, _ = await setup(lead("rahul"))
    for call in (board.ask(OWNER, ref_of("rahul")), board.give(OWNER, ref_of("rahul"), HD)):
        try:
            await call
            assert False, "should be refused"
        except InboxError as e:
            assert e.status_code in (404, 409)


async def test_a_lead_from_a_team_or_agent_number_is_a_test_and_the_owner_removes_any_other():
    db, board, _ = await setup(lead("buyer"), lead("ours", phone="+919767900001"), lead("signin", phone="+919800000009"),
                               lead("tried", phone="+919800000010"))
    await db.get_collection("users").insert_one({"_id": "u1", "phone": "9800000009"})   # an older sign-in stored without +91
    assert {c["ref"] for c in (await board.cards(OWNER))["items"]} == {ref_of("buyer"), ref_of("tried")}
    await board.ask(HD, ref_of("tried"))
    await board.remove(OWNER, ref_of("tried"))
    assert [c["ref"] for c in (await board.cards(HD))["items"]] == [ref_of("buyer")]
    assert (await db.get_collection("lead_asks").find_one({"_id": "tried:HD"}))["status"] == "removed"
    try:
        await board.remove(HD, ref_of("buyer"))
        assert False, "an agent removed a lead"
    except InboxError as e:
        assert e.status_code == 403


async def test_a_lead_passed_before_reads_as_open_and_giving_it_moves_it_from_the_agent_who_has_it():
    # passed 5 hours ago: within the day an agent has to report (a day on with no word it is the owner's to chase, tested below)
    db, board, _ = await setup(lead("saket", agent_id=HD, passed_by=OWNER, passed_to=HD, passed_at=NOW - timedelta(hours=5),
                                    handover={"by": "owner"}))
    for agent in (HD, STAVAN):   # nothing says it was shared, to anyone but the owner
        seen = (await board.cards(agent))["items"][0]
        assert "lead_id" not in seen and "holder" not in seen and "with_agent" not in seen
    # the owner's own board says who has it (owner's design, 5 Dec 2026: an Owner column and a "With an agent" tab)
    mine = (await board.cards(OWNER))["items"][0]
    assert mine["holder"] == "House Deal" and mine["stage"] == "agent"
    assert mine["passed"] == {"to": "House Deal", "at": NOW - timedelta(hours=5), "by": "owner"}
    assert mine["status"] == "contacted" and mine["contact"]["state"] == "in_touch"   # our call was answered
    await board.ask(HD, ref_of("saket"))
    alert = await db.get_collection("notifications").find_one({"kind": "lead_asked"})
    assert alert["agent_id"] == OWNER   # the owner hears of the ask, not the agent holding it
    await board.ask(STAVAN, ref_of("saket"))
    r = await board.give(OWNER, ref_of("saket"), STAVAN)
    moved = await db.get_collection("contacts").find_one({"_id": "saket"})
    assert r["passed_to"] == "Stavan" and moved["agent_id"] == STAVAN and moved["passed_by"] == OWNER



async def test_the_card_tells_what_they_read_on_how_many_days_from_which_device_and_city():
    db, board, _ = await setup(lead("rahul"))
    ev = db.get_collection("events")
    for i, (path, day, read) in enumerate([("/projects/mansha-phase-ii-wagholi?src=fb", 0, 240), ("/projects/area/wagholi/2-bhk", 0, 60),
                                           ("/projects/mansha-phase-ii-wagholi", 2, 120), ("/projects/ivy-estate-wagholi", 2, 10),
                                           ("/enquire", 2, 5)]):
        await ev.insert_one({"_id": f"e{i}", "contact_id": "rahul", "type": "page_view", "path": path, "read_s": read,
                             "ts": NOW - timedelta(days=3 - day, minutes=10 - i), "device": "Android phone · Chrome", "area": "Wagholi, Maharashtra"})
    await ev.insert_one({"_id": "w", "contact_id": "rahul", "type": "whatsapp_click", "ts": NOW - timedelta(days=1)})
    c = (await board.cards(HD))["items"][0]
    a = c["activity"]
    assert [(p["label"], p["minutes"]) for p in a["pages"]] == [("Mansha Phase-II", 6), ("Wagholi projects (2 BHK)", 1), ("Ivy Estate Wagholi", 0)]
    assert (a["visits"], a["days"], a["device"], a["city"], a["projects_seen"]) == (2, 2, "Phone", "Wagholi", 2)
    assert "Came back on 2 different days" in c["signals"] and "Compared 2 projects" in c["signals"] and "Tapped WhatsApp" in c["signals"]
    assert c["caution"] is None


async def test_an_enquiry_from_a_signed_in_studio_browser_is_a_test():
    db, board, _ = await setup(lead("ours"), lead("buyer", phone="+919876500002"))
    await db.get_collection("events").insert_one({"_id": "s", "contact_id": "ours", "type": "page_view", "path": "/", "ts": NOW, "staff": True})
    assert [c["ref"] for c in (await board.cards(HD))["items"]] == [ref_of("buyer")]


async def test_giving_a_lead_to_the_agent_who_already_has_it_leaves_it_with_them():
    db, board, wa = await setup(lead("saket", agent_id=HD, passed_by=OWNER, passed_to=HD, handover={"by": "owner"}))
    await board.ask(HD, ref_of("saket"))
    r = await board.give(OWNER, ref_of("saket"), HD)
    kept = await db.get_collection("contacts").find_one({"_id": "saket"})
    assert r["passed_to"] == "House Deal" and kept["agent_id"] == HD and kept["handover"]["by"] == "board" and wa.sent == []


async def test_a_reply_to_our_whatsapp_is_a_reply_not_a_conversation_with_us():
    db, board, _ = await setup(lead("vikram", calls=[]))
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "P:919876500001", "wa_id": "919876500001", "lead_id": "vikram",
        "agent_id": OWNER, "messages": [{"role": "agent", "sent_by": "auto", "text": "Namaste", "ts": NOW - timedelta(days=1)},
                                        {"role": "user", "text": "Yes", "ts": NOW - timedelta(days=1)},
                                        {"role": "user", "text": "Katraj", "ts": NOW - timedelta(days=1)}]})
    c = (await board.cards(HD))["items"][0]
    assert c["genuine"] == "replied" and "Replied to us on WhatsApp (2 messages)" in c["signals"]


async def test_the_owner_gets_the_agents_to_send_the_board_to_those_with_no_listings_first():
    db, board, _ = await setup(lead("rahul"))
    await db.get_collection("listings").insert_one({"_id": "l1", "agent_id": HD})
    rows = await board.agents(OWNER)
    assert [(r["name"], r["whatsapp"], r["listings"], r["first_name"]) for r in rows] == [
        ("Stavan", "919921900002", 0, "Stavan"), ("House Deal", "919921900001", 1, "House")]
    try:
        await board.agents(HD)
        assert False, "an agent got the agent list"
    except InboxError as e:
        assert e.status_code == 403


async def test_the_week_counts_real_readers_and_enquiries_per_area_without_robots_or_our_browsers():
    db, board, _ = await setup(lead("rahul"))
    ev = db.get_collection("events")
    rows = [("a1", "/projects/mansha-phase-ii-wagholi", "page_view", {}), ("a1", "/projects/area/wagholi/2-bhk", "page_view", {}),
            ("a2", "/projects/mansha-phase-ii-wagholi", "page_view", {}), ("a2", "/projects/mansha-phase-ii-wagholi", "inquiry", {}),
            ("a3", "/localities/kharadi", "page_view", {}), ("bot", "/projects/mansha-phase-ii-wagholi", "page_view", {"robot": True}),
            ("us", "/localities/kharadi", "page_view", {"staff": True}), ("a4", "/news", "page_view", {})]
    for i, (anon, path, kind, extra) in enumerate(rows):
        await ev.insert_one({"_id": f"d{i}", "agent_id": OWNER, "anon_id": anon, "path": path, "type": kind, "ts": NOW - timedelta(days=1), **extra})
    await ev.insert_one({"_id": "old", "agent_id": OWNER, "anon_id": "a9", "path": "/localities/kharadi", "type": "page_view", "ts": NOW - timedelta(days=9)})
    d = (await board.cards(HD))["demand"]
    assert (d["days"], d["visitors"], d["enquiries"], d["new_leads"]) == (7, 4, 1, 1)
    assert d["areas"] == [{"area": "Wagholi", "readers": 2, "enquiries": 1}, {"area": "Kharadi", "readers": 1, "enquiries": 0}]


async def test_a_lead_given_from_the_board_tells_the_other_agents_how_fast_it_went():
    db, board, _ = await setup(lead("rahul", ago=timedelta(hours=5)))
    await board.ask(STAVAN, ref_of("rahul"))
    await db.get_collection("contacts").update_one({"_id": "rahul"}, {"$set": {"created_at": NOW - timedelta(hours=5)}})
    await board.give(OWNER, ref_of("rahul"), STAVAN)
    await db.get_collection("contacts").update_one({"_id": "rahul"}, {"$set": {"handover.at": NOW - timedelta(hours=3)}})
    other = (await board.cards(HD))["items"][0]
    assert other["given"] == "Given to an agent 2 hours after it came in"
    assert (await board.cards(STAVAN))["items"][0]["given"] is None


async def test_an_offer_stored_before_offers_went_off_is_kept_but_never_shown():
    db, board, _ = await setup(lead("rahul"))
    await db.get_collection("lead_asks").insert_one({"_id": "rahul:HD", "lead_id": "rahul", "owner_id": OWNER, "agent_id": HD,
                                                     "status": "open", "offer_kind": "fee", "offer_value": 2000, "note": None,
                                                     "at": NOW})
    for viewer in (HD, OWNER):
        shown = repr((await board.cards(viewer))["items"][0])
        assert "2000" not in shown and "2,000" not in shown and "fee" not in shown
    assert (await db.get_collection("lead_asks").find_one({"_id": "rahul:HD"}))["offer_value"] == 2000


async def test_an_agent_not_verified_on_maharera_sees_why_and_no_cards_and_cannot_ask():
    db, board, _ = await setup(lead("rahul"))
    profiles = db.get_collection("agent_public_profiles")
    await profiles.insert_one({"agent_id": "NEW", "slug": "new", "phone": "+919921900009", "agent_name": "New Agent"})
    view = await board.cards("NEW")
    assert view["items"] == [] and view["locked"]["status"] == "pending" and "Add your MahaRERA agent number" in view["locked"]["reason"]
    await profiles.update_one({"agent_id": "NEW"}, {"$set": {"branding_data": {"rera_agent_no": "A52100000009"}}})
    assert "checking" in (await board.cards("NEW"))["locked"]["reason"]
    await profiles.update_one({"agent_id": "NEW"}, {"$set": checked("A52100000009", "rejected")})
    assert (await board.cards("NEW"))["locked"]["status"] == "rejected"
    try:
        await board.ask("NEW", ref_of("rahul"))
        assert False, "should be refused"
    except InboxError as e:
        assert e.status_code == 403
    assert await db.get_collection("lead_asks").find_one({"agent_id": "NEW"}) is None


async def test_changing_the_maharera_number_closes_the_board_until_the_new_one_is_checked():
    db, board, _ = await setup(lead("rahul"))
    assert (await board.cards(HD))["items"]
    await db.get_collection("agent_public_profiles").update_one({"agent_id": HD}, {"$set": {"branding_data.rera_agent_no": "A52199999999"}})
    assert (await board.cards(HD))["locked"]["status"] == "pending"


async def test_every_verified_agent_sees_every_card_and_each_card_says_why_it_fits_them():
    db, board, _ = await setup(lead("rahul"), lead("baner", first_touch={}, requirement={"bhk": 3.0, "localities": ["Baner"],
                                                                                         "source": "stated"}))
    listings = db.get_collection("listings")
    await listings.insert_one({"_id": "l1", "agent_id": HD, "status": "live", "rera_no": "p52100028315", "locality": "Wagholi",
                               "created_at": NOW - timedelta(days=3)})
    await db.get_collection("agent_public_profiles").update_one({"agent_id": STAVAN}, {"$set": {"branding_data.areas": ["wagholi"]}})
    for agent in (HD, STAVAN):
        assert {c["ref"] for c in (await board.cards(agent))["items"]} == {ref_of("rahul"), ref_of("baner")}
    hd = {c["ref"]: c["fit"] for c in (await board.cards(HD))["items"]}
    assert hd == {ref_of("rahul"): ["You have a listing in this project"], ref_of("baner"): []}
    st = {c["ref"]: c["fit"] for c in (await board.cards(STAVAN))["items"]}
    assert st == {ref_of("rahul"): ["You cover Wagholi"], ref_of("baner"): []}
    assert all(c["fit"] == [] for c in (await board.cards(OWNER))["items"])


async def test_a_listing_that_is_not_fresh_or_not_live_says_nothing_about_fit():
    db, board, _ = await setup(lead("rahul"))
    listings = db.get_collection("listings")
    await listings.insert_one({"_id": "sold", "agent_id": HD, "status": "sold", "locality": "Wagholi"})
    await listings.insert_one({"_id": "undated", "agent_id": HD, "status": "live", "locality": "Wagholi"})
    await listings.insert_one({"_id": "old", "agent_id": HD, "status": "live", "locality": "Wagholi",
                               "confirmed_at": NOW - timedelta(days=400), "updated_at": NOW - timedelta(days=400),
                               "created_at": NOW - timedelta(days=400)})
    assert (await board.cards(HD))["items"][0]["fit"] == []


async def test_a_lead_with_nothing_known_is_contact_only_and_sorted_below_real_buyers():
    # 5 Dec 2026 review: leads with no project, area, BHK or budget read like buyers at the top of the board
    bare = lead("bare", ago=timedelta(hours=1), phone="+919876500009", message="Hi", first_touch={}, requirement=None, calls=[], stage="new")
    db, board, _ = await setup(bare, lead("rahul"))
    items = (await board.cards(HD))["items"]
    assert [i["ref"] for i in items] == [ref_of("rahul"), ref_of("bare")]   # the newer lead goes below
    assert items[1]["contact_only"] and not items[0]["contact_only"]


async def test_a_callback_nobody_has_reached_says_since_when_it_waits():
    cb = lead("cb", ago=timedelta(days=3), calls=[], stage="new", message="Call back: MANSHA PHASE-II (MahaRERA P52100028315)")
    db, board, _ = await setup(cb)
    [c] = (await board.cards(HD))["items"]
    assert c["wants"] == "A call back" and c["waiting_since"] == NOW - timedelta(days=3)
    assert c["waiting"] == "Waiting since 28 Oct, 11:30 am"
    [called] = (await (await setup(lead("rahul")))[1].cards(HD))["items"]
    assert called["waiting"] is None   # a person spoke with them


# ---- the owner's board: who is waiting on us, and what we promised (promises.py; owner's design, 5 Dec 2026) -----------------
def callback(_id, ago=timedelta(hours=20), **kw):
    return lead(_id, ago=ago, **{"message": "Call back: Gini Vivante (MahaRERA P52100000009)", "stage": "new", "calls": [], **kw})


async def owner_rows(board):
    got = await board.cards(OWNER)
    return {c["lead_id"]: c for c in got["items"]}, got["totals"]


async def test_a_call_back_nobody_made_is_waiting_on_us_with_a_call_button_and_agents_never_see_it():
    _, board, _ = await setup(callback("cb"))
    rows, _ = await owner_rows(board)
    r = rows["cb"]["request"]
    assert (r["kind"], r["label"], r["action"], r["at"], r["broken"]) == ("callback", "Call back", "Call", NOW - timedelta(hours=20), False)
    assert rows["cb"]["stage"] == "act" and rows["cb"]["holder"] is None and rows["cb"]["passed"] is None
    assert rows["cb"]["status"] == "new" and rows["cb"]["contact"]["state"] == "not_contacted"
    agent = (await board.cards(HD))["items"][0]
    assert "request" not in agent and "history" not in agent and "totals" not in await board.cards(HD)


async def test_an_unanswered_call_is_a_try_and_keeps_the_ask_open_until_one_is_picked_up():
    # 5 Dec 2026: one "No answer" took a buyer nobody had spoken to off Act now
    _, board, _ = await setup(callback("cb", calls=[{"ts": NOW - timedelta(hours=2), "outcome": "no_answer"}]),
                              callback("ok", phone="+919876500002", calls=[{"ts": NOW - timedelta(hours=2), "outcome": "answered"}]))
    rows, _ = await owner_rows(board)
    assert rows["cb"]["request"]["kind"] == "callback" and rows["cb"]["stage"] == "act"
    assert rows["ok"]["request"] is None and rows["ok"]["stage"] == "open"


async def test_a_chat_waiting_for_floor_plans_is_the_request_and_the_oldest_ask_wins():
    db, board, _ = await setup(callback("cb", ago=timedelta(hours=3)))
    await db.get_collection("lead_waits").insert_one({"_id": "wa:1", "conversation_id": "1", "lead_id": "cb", "resolved_at": None,
                                                      "since": NOW - timedelta(days=4, hours=20),
                                                      "what": "Send the floor plans and price sheet of Gini Vivante"})
    rows, totals = await owner_rows(board)
    r = rows["cb"]["request"]
    assert (r["kind"], r["label"], r["action"]) == ("floor_plans", "Floor plans and price sheet", "Send")
    assert totals["waiting"]["count"] == 1 and totals["waiting"]["oldest_at"] == NOW - timedelta(days=4, hours=20)
    assert totals["waiting"]["oldest"] == "Wagholi floor plans and price sheet"


async def test_mark_done_takes_a_lead_off_act_now_until_they_ask_again():
    db, board, _ = await setup(callback("cb"))
    await board.done(OWNER, ref_of("cb"), "Called, sent the floor plans")
    kept = await db.get_collection("contacts").find_one({"_id": "cb"})
    assert kept["notes"][-1]["text"] == "Done: Called, sent the floor plans" and kept["stage"] == "contacted"    # a human contacted them
    rows, totals = await owner_rows(board)
    said = [h["what"] for h in rows["cb"]["history"]]
    assert "Marked done by you: \"Called, sent the floor plans\"" in said and not any(x.startswith("Note") for x in said)    # said once
    assert rows["cb"]["request"] is None and totals["waiting"]["count"] == 0
    await db.get_collection("contacts").update_one({"_id": "cb"}, {"$set": {"checkin_answer": "not_reached", "checkin_answered_at": NOW + timedelta(minutes=1)}})
    board.now = lambda: NOW + timedelta(minutes=5)
    rows, totals = await owner_rows(board)
    assert rows["cb"]["request"]["broken"] and rows["cb"]["request"]["what"] == "Told our check-in nobody called"
    assert totals["promises_broken"] == 1
    try:
        await board.done(HD, ref_of("cb"), "done")
        raise AssertionError("an agent marked the owner's lead done")
    except InboxError as e:
        assert e.status_code == 403


async def test_the_week_counts_buyers_with_a_need_contact_only_and_wrong_numbers_per_day():
    bare = dict(requirement=None, message="", first_touch={})
    _, board, _ = await setup(callback("cb"), lead("need", ago=timedelta(days=3)), lead("bare", ago=timedelta(days=1), **bare),
                              lead("wrong", ago=timedelta(days=1), not_a_lead={"reason": "wrong_number"}, **bare),
                              lead("old", ago=timedelta(days=12)))
    rows, totals = await owner_rows(board)
    new = totals["new"]
    assert (new["count"], new["need"], new["contact_only"], new["wrong_number"]) == (4, 2, 1, 1)
    assert len(new["per_day"]) == 7 and new["per_day"][-1]["date"] == "2026-10-31"
    assert rows["wrong"]["stage"] == "closed" and rows["bare"]["stage"] == "contact"
    assert totals["callbacks"] == {"count": 1, "assigned": 0}


async def test_the_owner_sees_what_happened_in_order_with_the_buyers_words_cut_short():
    db, board, _ = await setup(callback("cb", whatsapp={"wa_id": "919876500001"}))
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "c1", "lead_id": "cb", "wa_id": "919876500001", "messages": [
        {"role": "user", "text": "Floor plans of all 3 please " + "x" * 120, "ts": NOW - timedelta(hours=10)},
        {"role": "assistant", "text": "Our team will send them shortly.", "ts": NOW - timedelta(hours=10) + timedelta(seconds=5)}]})
    rows, _ = await owner_rows(board)
    h = rows["cb"]["history"]
    assert [x["who"] for x in h] == ["buyer", "buyer", "bot"]
    assert h[0]["what"].startswith("Enquired: a call back via") and h[1]["what"].endswith("…") and len(h[1]["what"]) <= 90


async def test_only_a_call_or_a_persons_message_counts_as_reaching_the_buyer_never_the_automatic_ones():
    db, board, _ = await setup(callback("auto", whatsapp={"wa_id": "919876500001"}, stage="contacted"), callback("rang", phone="+919876500002",
                               calls=[{"ts": NOW - timedelta(hours=1), "outcome": "no_answer"}]), callback("none", phone="+919876500003"))
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "c1", "lead_id": "auto", "wa_id": "919876500001", "messages": [
        {"role": "agent", "sent_by": "auto", "text": "Namaste, this is Avasetu.", "ts": NOW - timedelta(hours=19)},
        {"role": "assistant", "text": "Our team will send them shortly.", "ts": NOW - timedelta(hours=18)}]})
    rows, _ = await owner_rows(board)
    assert rows["auto"]["reached"] == {"by": "auto", "at": NOW - timedelta(hours=18)}   # "contacted" by the template, by nobody
    assert rows["rang"]["reached"] == {"by": "tried", "at": NOW - timedelta(hours=1)}   # nobody picked up: a try, not reached
    assert rows["none"]["reached"] == {"by": None, "at": None}


async def test_the_history_says_who_logged_each_call():
    _, board, _ = await setup(callback("cb", calls=[{"ts": NOW - timedelta(hours=5), "outcome": "no_answer"},
                                                    {"ts": NOW - timedelta(hours=4), "outcome": "no_answer", "by": OWNER},
                                                    {"ts": NOW - timedelta(hours=3), "outcome": "answered", "by": HD}]))
    rows, _ = await owner_rows(board)
    calls = [h["what"] for h in rows["cb"]["history"] if h["who"] == "call"]
    assert calls == ["Called them, no answer (who logged it not recorded)", "Called them, no answer (logged by you)",
                     "Called them, they picked up (logged by House Deal)"]


async def test_the_owner_row_names_the_project_with_its_full_address_and_price_range(monkeypatch):
    monkeypatch.setenv("PUBLIC_SITE_URL", "https://avasetu.in")
    db, board, _ = await setup(callback("wa", first_touch={}, project_slug="mansha-phase-ii-wagholi"))
    await db.get_collection("projects").update_one({"_id": "P52100028315"}, {"$set": {"prices": {
        "at": NOW - timedelta(days=1), "seen": [],
        "rows": [{"bhk": "2 BHK", "from_inr": 6_200_000, "sources": [{"site": "b.test", "quote": "2 BHK 650 sq ft Rs 62 L onwards"}]}]}}})
    rows, _ = await owner_rows(board)
    r = rows["wa"]
    assert r["project_name"] == "Mansha Phase-II" and r["project_url"].startswith("https://avasetu.in/")
    assert r["project_url"].endswith("mansha-phase-ii-wagholi")
    assert (r["project_price"]["kind"], r["project_price"]["low"]) == ("checked", 6_200_000 + 744_000 + 30_000)   # all in, as the page
    agent = (await board.cards(HD))["items"][0]
    assert "project_url" not in agent and "project_price" not in agent


async def test_the_history_says_who_changed_the_status_and_who_passed_the_lead():
    _, board, _ = await setup(lead("saket", agent_id=HD, passed_by=OWNER, passed_to=HD, passed_at=NOW - timedelta(hours=2),
                                   handover={"by": "owner"}, calls=[],
                                   stage_changes=[{"from": "new", "to": "contacted", "at": NOW - timedelta(hours=3), "by": "auto",
                                                   "why": "WhatsApp follow-up sent"}]))
    rows, _ = await owner_rows(board)
    said = [h["what"] for h in rows["saket"]["history"]]
    assert "Status new → contacted automatically (WhatsApp follow-up sent)" in said
    assert "Passed to House Deal by you" in said


async def test_an_area_saved_word_for_word_shows_as_the_place_it_names_or_not_at_all():
    _, board, _ = await setup(lead("k", first_touch={}, requirement={"localities": ["Kamshey Na Plots", "Haa", "wagholi"], "source": "stated"}))
    assert (await board.cards(OWNER))["items"][0]["areas"] == ["Kamshet", "Wagholi"]


async def test_mark_done_needs_a_note_saying_what_was_done():
    _, board, _ = await setup(callback("cb"))
    try:
        await board.done(OWNER, ref_of("cb"), "  ")
        raise AssertionError("marked done without a note")
    except InboxError as e:
        assert e.status_code == 422
    rows, _ = await owner_rows(board)
    assert rows["cb"]["request"] is not None


async def test_the_history_shows_the_note_with_each_call_and_status_change_and_notes_on_their_own():
    _, board, _ = await setup(callback("cb", calls=[{"ts": NOW - timedelta(hours=3), "outcome": "no_answer", "by": OWNER, "note": "Switched off"}],
                                       stage_changes=[{"from": "new", "to": "contacted", "at": NOW - timedelta(hours=3), "by": OWNER,
                                                       "why": "call logged", "note": "Switched off"}],
                                       notes=[{"text": "Switched off", "ts": NOW - timedelta(hours=3), "by": OWNER},
                                              {"text": "Buyer wants Sunday visit", "ts": NOW - timedelta(hours=1), "by": HD},
                                              {"text": "Waiting for a person", "ts": NOW - timedelta(hours=2), "by": "system"}]))
    said = [h["what"] for h in (await owner_rows(board))[0]["cb"]["history"]]
    assert 'Called them, no answer (logged by you): "Switched off"' in said
    assert 'Status new → contacted by you (call logged): "Switched off"' in said
    assert 'Note by House Deal: "Buyer wants Sunday visit"' in said
    assert 'Automatic note: "Waiting for a person"' in said    # it used to read "by an agent"
    assert sum("Switched off" in x for x in said) == 2   # the note written with the call is not repeated on its own


async def test_the_owner_removes_a_wrong_call_and_the_lead_it_made_contacted_goes_back_to_new():
    # 5 Dec 2026, Meridian: "No answer" logged by mistake 1.5 min before the pass; Contacted and "Person called" on nobody's call
    at = NOW - timedelta(hours=23)
    db, board, _ = await setup(callback("m", agent_id=HD, passed_by=OWNER, passed_to=HD, passed_at=at + timedelta(minutes=2),
                                        handover={"by": "owner"}, stage="contacted", contacted_at=at,
                                        calls=[{"ts": at, "outcome": "no_answer"}]))
    ref = ref_of("m")
    for who, note in ((HD, "wrong"), (OWNER, " ")):
        try:
            await board.remove_call(who, ref, at, note)
            raise AssertionError("removed")
        except InboxError as e:
            assert e.status_code in (403, 422)
    out = await board.remove_call(OWNER, ref, at, "Nobody called, tapped by mistake")
    assert out["stage"] == "new"
    doc = await db.get_collection("contacts").find_one({"_id": "m"})
    assert doc["calls"] == [] and doc["stage"] == "new" and "contacted_at" not in doc
    assert doc["calls_removed"][0]["removed_by"] == OWNER and doc["calls_removed"][0]["removed_note"] == "Nobody called, tapped by mistake"
    assert (doc["stage_changes"][-1]["from"], doc["stage_changes"][-1]["to"], doc["stage_changes"][-1]["why"]) == ("contacted", "new", "wrong call entry removed")
    rows, _ = await owner_rows(board)
    assert rows["m"]["reached"]["by"] is None and rows["m"]["status"] == "new" and rows["m"]["request"]["kind"] == "callback"
    assert 'Removed a wrong call entry by you: "Nobody called, tapped by mistake"' in [h["what"] for h in rows["m"]["history"]]
    try:
        await board.remove_call(OWNER, ref, at, "again")
        raise AssertionError("removed twice")
    except InboxError as e:
        assert e.status_code == 404


async def test_removing_one_of_two_calls_keeps_the_status():
    at = NOW - timedelta(hours=5)
    db, board, _ = await setup(callback("cb", stage="contacted", contacted_at=at,
                                        calls=[{"ts": at, "outcome": "no_answer"}, {"ts": at + timedelta(hours=1), "outcome": "answered"}]))
    assert (await board.remove_call(OWNER, ref_of("cb"), at, "Logged twice"))["stage"] == "contacted"


async def test_a_lead_passed_a_day_ago_without_word_from_the_agent_comes_back_to_act_now():
    passed = dict(agent_id=HD, passed_by=OWNER, passed_to=HD, handover={"by": "owner"}, stage="contacted",
                  calls=[{"ts": NOW - timedelta(days=2), "outcome": "answered"}], message="About Mansha")
    _, board, _ = await setup(lead("quiet", passed_at=NOW - timedelta(hours=30), **passed),
                              lead("fresh", phone="+919876500002", passed_at=NOW - timedelta(hours=5), **passed),
                              lead("told", phone="+919876500003", passed_at=NOW - timedelta(hours=30),
                                   agent_report={"answer": "spoke", "at": NOW - timedelta(hours=2), "by": HD}, **passed),
                              lead("logged", phone="+919876500004", passed_at=NOW - timedelta(hours=30),
                                   notes=[{"text": "Visit Sunday", "ts": NOW - timedelta(hours=3), "by": HD}], **passed),
                              lead("old", phone="+919876500005", passed_at=NOW - timedelta(days=9), **passed))
    rows, _ = await owner_rows(board)
    r = rows["quiet"]["request"]
    assert (r["kind"], r["label"], r["action"], r["at"]) == ("report", "Agent hasn't reported", "Call", NOW - timedelta(hours=6))
    assert all(rows[i]["request"] is None for i in ("fresh", "told", "logged", "old"))


async def test_a_form_lead_nobody_has_reached_is_on_act_now_until_a_call_gets_through():
    # Shrenik (14 Dec 2026): a Viman Nagar enquiry from the general form got only our automatic WhatsApp and was on no tab that
    # asked anyone to act
    general = dict(message="About a home in Pune (from the enquiry page)", calls=[], stage="contacted", ago=timedelta(hours=6),
                   first_touch={"enquiry_page": "/enquire", "landing": "/pune/viman-nagar"})
    _, board, _ = await setup(lead("shrenik", **general),
                              lead("tried", phone="+919876500002", **{**general, "calls": [{"ts": NOW - timedelta(hours=2), "outcome": "no_answer"}]}),
                              lead("reached", phone="+919876500003", **{**general, "calls": [{"ts": NOW - timedelta(hours=2), "outcome": "answered"}]}),
                              lead("week_old", phone="+919876500004", **{**general, "ago": timedelta(days=8)}),
                              lead("passed", phone="+919876500005", passed_by=OWNER, passed_to=HD, passed_at=NOW - timedelta(hours=5),
                                   **{**general, "agent_id": HD}))
    rows, _ = await owner_rows(board)
    r = rows["shrenik"]["request"]
    assert (r["kind"], r["label"], r["action"], r["at"]) == ("new_lead", "New enquiry", "Call", NOW - timedelta(hours=6))
    assert rows["shrenik"]["stage"] == "act" and rows["tried"]["stage"] == "act"   # a call nobody picked up is only a try
    assert all(rows[i]["request"] is None for i in ("reached", "week_old", "passed"))
