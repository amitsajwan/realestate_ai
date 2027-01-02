"""Act now as each person's one list of what they owe (docs/plan/studio-crm.md step 5; 15 Dec 2026: 60 of 61 promises to buyers were
late and only the owner's lead board showed them, and a follow-up more than 14 days late fell off every list)."""
from datetime import timedelta

import pytest

from app.modules.inbox import desk as deskmod

from .test_lead_clock import AGENT, NOW, OWNER, lead, make

pytestmark = pytest.mark.asyncio
DAY = timedelta(days=1)


def plans(**kw):
    """A buyer who asked for floor plans three days ago on the site's form: no clock runs on them any more."""
    return lead(**{"_id": "P1", "message": "Floor plans of Breeza (MahaRERA P52100012345)", "created_at": NOW - 3 * DAY,
                   "last_activity_at": NOW - 3 * DAY, "stage": "contacted", "channel": "form", **kw})


def ids(rows):
    return [r["lead_id"] for r in rows]


async def test_floor_plans_nobody_sent_wait_on_act_now_once_even_with_a_follow_up_date():
    db, desk, _, _ = await make(plans(follow_up_due_at=NOW - DAY))
    q = await desk.queue(OWNER)
    assert ids(q["waiting"]) == ["P1"] and q["follow_ups"] == [] and q["items"] == []
    req = q["waiting"][0]["request"]
    assert (req["label"], req["action"], req["late"], req["waited"]) == ("Floor plans", "Send", True, "3 d 0 h")


async def test_a_follow_up_a_month_late_is_still_on_the_list_marked_late():
    old = lead(_id="F1", message="About Baner: 2 BHK", stage="contacted", created_at=NOW - 60 * DAY, last_activity_at=NOW - 40 * DAY,
               follow_up_due_at=NOW - 30 * DAY)
    soon = lead(_id="F2", message="About Baner: 2 BHK", stage="contacted", created_at=NOW - 60 * DAY, last_activity_at=NOW - 40 * DAY,
                follow_up_due_at=NOW + timedelta(hours=2))
    _, desk, _, _ = await make(old, soon)
    q = await desk.queue(OWNER)
    assert ids(q["follow_ups"]) == ["F1", "F2"]
    assert [r["late"] for r in q["follow_ups"]] == [True, False]


async def test_an_agent_sees_only_what_they_owe():
    _, desk, _, _ = await make(plans(), plans(_id="P2", agent_id=AGENT))
    assert ids((await desk.queue(AGENT))["waiting"]) == ["P2"]
    assert sorted(ids((await desk.queue(OWNER))["waiting"])) == ["P1", "P2"]
    assert "owes" not in await desk.queue(AGENT)


async def test_the_holder_marks_it_done_with_a_note_and_it_leaves_the_list():
    db, desk, _, clock = await make(plans(_id="P2", agent_id=AGENT))
    with pytest.raises(Exception) as e:
        await desk.request_done(AGENT, "P2", "  ")
    assert e.value.status_code == 422
    with pytest.raises(Exception) as e:
        await desk.request_done("SOMEONE", "P2", "Sent the plans")
    assert e.value.status_code == 404
    clock.at = NOW + timedelta(minutes=5)
    await desk.request_done(AGENT, "P2", "Sent the plans on my WhatsApp")
    assert (await desk.queue(AGENT))["waiting"] == []
    mark = await db.get_collection("lead_board_done").find_one({"_id": "P2"})
    assert (mark["by"], mark["note"], mark["at"]) == (AGENT, "Sent the plans on my WhatsApp", clock.at)
    lead_doc = await db.get_collection("contacts").find_one({"_id": "P2"})
    assert lead_doc["notes"][-1]["text"] == "Done: Sent the plans on my WhatsApp" and lead_doc["stage"] == "contacted"


async def test_the_owner_sees_who_owes_what_most_first():
    late_follow = lead(_id="F1", agent_id=AGENT, message="About Baner: 2 BHK", stage="contacted", created_at=NOW - 60 * DAY,
                       last_activity_at=NOW - 40 * DAY, follow_up_due_at=NOW - 2 * DAY)
    fresh = plans(_id="P3", created_at=NOW - timedelta(hours=2))   # asked 2 hours ago: waiting, not late yet
    _, desk, _, _ = await make(plans(_id="P2", agent_id=AGENT), late_follow, plans(), fresh)
    owes = (await desk.queue(OWNER))["owes"]
    assert owes == [
        {"agent_id": AGENT, "name": "House Deal", "first_calls": 0, "waiting": 1, "follow_ups": 1, "total": 2},
        {"agent_id": OWNER, "name": "You", "first_calls": 0, "waiting": 1, "follow_ups": 0, "total": 1},
    ]


def test_owes_counts_only_what_is_late():
    rows = deskmod.owes([{"holder_id": "A", "overdue": True}, {"holder_id": "A", "overdue": False}],
                        [{"holder_id": "B", "request": {"late": False}}], [{"holder_id": "B", "late": False}], {"A": "Asha"})
    assert rows == [{"agent_id": "A", "name": "Asha", "first_calls": 1, "waiting": 0, "follow_ups": 0, "total": 1}]


async def test_an_agent_who_has_not_reported_on_a_passed_lead_is_asked_in_their_own_words():
    passed = lead(_id="R1", agent_id=AGENT, message="About Baner: 2 BHK", stage="new", channel="whatsapp", created_at=NOW - 3 * DAY,
                  last_activity_at=NOW - 3 * DAY, passed_by="owner", passed_at=NOW - 2 * DAY)
    _, desk, _, _ = await make(passed)
    mine = (await desk.queue(AGENT))["waiting"][0]["request"]
    assert (mine["label"], mine["what"]) == ("Report back", "Passed to you: tell us whether you reached the buyer")
    theirs = next(r for r in (await desk.queue(OWNER))["waiting"] if r["lead_id"] == "R1")["request"]
    assert theirs["label"] == "Agent hasn't reported"


# ---- a buyer who writes is on top (owner, 1 Jan 2027) ------------------------------------------------------------------------------
async def chat(db, lead_id, *messages, **kw):
    """A WhatsApp chat of that lead: (who, minutes ago, text) a line."""
    role = {"buyer": "user", "person": "agent", "bot": "bot"}
    msgs = [{"role": role[who], "ts": NOW - timedelta(minutes=ago), "text": text, **({"sent_by": "person"} if who == "person" else {})}
            for who, ago, text in messages]
    await db.get_collection("whatsapp_conversations").insert_one(
        {"_id": f"wa:{lead_id}", "lead_id": lead_id, "wa_id": "9190000000", "messages": msgs, **kw})


def old(lead_id, **kw):
    """A lead from two months ago, with nothing open on it."""
    return lead(**{"_id": lead_id, "message": "About Baner: 2 BHK", "stage": "contacted", "created_at": NOW - 60 * DAY,
                   "last_activity_at": NOW - timedelta(minutes=5), **kw})


async def test_a_message_only_the_bot_answered_is_on_top_newest_first_however_old_the_lead():
    db, desk, _, _ = await make(old("W1"), old("W2"), plans())
    await chat(db, "W1", ("buyer", 300, "Is the price final?"), ("bot", 299, "Our consultant will reach you shortly."))
    await chat(db, "W2", ("buyer", 20, "Any 3 BHK left?"), ("buyer", 19, "[reaction]"))
    q = await desk.queue(OWNER)
    assert ids(q["wrote"]) == ["W2", "W1"] and ids(q["waiting"]) == ["P1"]
    assert (q["wrote"][0]["wrote"]["text"], q["wrote"][0]["wrote"]["waited"], q["wrote"][0]["wrote"]["late"]) == ("Any 3 BHK left?", "20 min", False)


async def test_a_persons_reply_call_note_or_mark_done_takes_the_message_off():
    noted = old("N1", notes=[{"ts": NOW - timedelta(minutes=5), "by": OWNER, "text": "Spoke to them"}])
    called = old("C1", calls=[{"ts": NOW - timedelta(minutes=5), "outcome": "no_answer", "by": OWNER}])
    db, desk, _, clock = await make(old("R1"), noted, called, old("D1", agent_id=AGENT))
    await chat(db, "R1", ("buyer", 30, "Hello"), ("person", 10, "Hi, calling you now"))
    for i in ("N1", "C1", "D1"):
        await chat(db, i, ("buyer", 30, "Hello"))
    assert ids((await desk.queue(OWNER))["wrote"]) == ["D1"]
    clock.at = NOW + timedelta(minutes=1)
    await desk.request_done(AGENT, "D1", "Replied from my own phone")
    assert (await desk.queue(OWNER))["wrote"] == []


async def test_a_closed_buyer_who_writes_again_shows_but_not_one_who_said_stop_or_is_not_a_lead():
    db, desk, _, _ = await make(old("L1", stage="lost"), old("S1", whatsapp={"opted_out": True}),
                                old("X1", not_a_lead={"reason": "wrong_number"}))
    for i in ("L1", "S1", "X1"):
        await chat(db, i, ("buyer", 10, "Is it still available?"))
    assert ids((await desk.queue(OWNER))["wrote"]) == ["L1"]


async def test_a_message_older_than_two_weeks_is_left_to_the_chat():
    db, desk, _, _ = await make(old("W1"))
    await chat(db, "W1", ("buyer", 15 * 24 * 60, "Hello"))
    assert (await desk.queue(OWNER))["wrote"] == []


async def test_a_buyer_who_wrote_is_in_one_place_and_counts_once_for_its_holder():
    db, desk, _, _ = await make(plans(_id="P2", agent_id=AGENT, last_activity_at=NOW - DAY, follow_up_due_at=NOW - DAY))
    await chat(db, "P2", ("buyer", 24 * 60, "Please send the plans"))
    q = await desk.queue(OWNER)
    assert ids(q["wrote"]) == ["P2"] and q["waiting"] == [] and q["follow_ups"] == [] and q["items"] == []
    assert q["wrote"][0]["request"]["label"] == "Floor plans"
    assert q["owes"] == [{"agent_id": AGENT, "name": "House Deal", "first_calls": 0, "waiting": 1, "follow_ups": 0, "total": 1}]


# ---- every buyer who wrote, whichever chat it was (owner, 2 Jan 2027: "Act now should get this leads with new message from customer") ---
QUIET = NOW - 40 * DAY   # nothing has touched the lead itself for six weeks


async def site_chat(db, phone, slug="avasetu", ago=10, **kw):
    """A website chat in which the bot answered the visitor. Messages after the first do not move the lead."""
    at = NOW - timedelta(minutes=ago)
    await db.get_collection("chat_sessions").insert_one({
        "_id": f"site-{slug}-{phone}", "agent_slug": slug, "data": {"phone": phone}, "updated_at": at,
        "messages": [{"role": "user", "text": "Is the 3 BHK still there?", "ts": at}, {"role": "bot", "text": "Yes", "ts": at}], **kw})


async def test_a_website_chat_is_on_top_however_long_the_lead_itself_has_been_quiet():
    db, desk, _, _ = await make(old("A1", last_activity_at=QUIET), old("B1", phone="+919822011111", last_activity_at=QUIET),
                                old("C1", phone="+919822022222", last_activity_at=QUIET))
    await site_chat(db, "8459149041")                                        # the same number, written another way
    await site_chat(db, "+919999900000", ago=20, lead_id="B1")               # the chat names its lead
    await site_chat(db, "+919822033333", ago=30)                             # nobody's number
    assert ids((await desk.queue(OWNER))["wrote"]) == ["A1", "B1"]


async def test_a_buyer_passed_to_an_agent_who_writes_on_our_site_is_on_both_lists():
    passed = old("P9", agent_id=AGENT, passed_by=OWNER, last_activity_at=QUIET)
    db, desk, _, _ = await make(passed)
    await site_chat(db, "+918459149041")
    assert ids((await desk.queue(OWNER))["wrote"]) == ["P9"] and ids((await desk.queue(AGENT))["wrote"]) == ["P9"]


async def test_an_agents_own_buyer_does_not_get_what_the_same_number_wrote_to_the_house():
    db, desk, _, _ = await make(old("H1", last_activity_at=QUIET), old("M1", agent_id=AGENT, last_activity_at=QUIET))
    await site_chat(db, "+918459149041")                                     # on our site
    await chat(db, "H1", ("buyer", 5, "Hello"))                              # on our WhatsApp
    assert (await desk.queue(AGENT))["wrote"] == []
    assert ids((await desk.queue(OWNER))["wrote"]) == ["H1"]


async def test_a_whatsapp_message_that_did_not_move_the_lead_still_shows():
    db, desk, _, _ = await make(old("Q1", last_activity_at=QUIET))
    await chat(db, "Q1", ("buyer", 15, "What about the project that is not launched yet?"))
    assert ids((await desk.queue(OWNER))["wrote"]) == ["Q1"]


async def test_a_buyer_taken_off_the_board_comes_back_only_by_writing_again():
    db, desk, _, _ = await make(old("T1"), old("T2"))
    for i, ago in (("T1", 10), ("T2", 300)):
        await db.get_collection("lead_board_off").insert_one({"_id": i, "by": OWNER, "at": NOW - timedelta(minutes=60)})
        await chat(db, i, ("buyer", ago, "Any update?"))
    assert ids((await desk.queue(OWNER))["wrote"]) == ["T1"]


async def test_a_team_note_after_the_ask_is_shown_with_it_so_the_team_can_say_if_it_is_finished():
    noted = plans(notes=[{"ts": NOW - DAY, "by": OWNER, "text": "Sent from my own phone"}])
    older = plans(_id="P2", notes=[{"ts": NOW - 4 * DAY, "by": OWNER, "text": "Before they asked"}])
    machine = plans(_id="P3", notes=[{"ts": NOW - DAY, "by": "whatsapp_bot", "text": "Bot note"},
                                     {"ts": NOW - DAY, "by": OWNER, "text": "Assigned to Asha"}])
    _, desk, _, _ = await make(noted, older, machine)
    rows = {r["lead_id"]: r["request"] for r in (await desk.queue(OWNER))["waiting"]}
    assert rows["P1"]["noted"] == {"at": NOW - DAY, "text": "Sent from my own phone"}
    assert "noted" not in rows["P2"] and "noted" not in rows["P3"]


async def test_the_lead_page_can_ask_what_is_still_open_after_a_note():
    db, desk, _, clock = await make(plans(), plans(_id="P2", agent_id=AGENT))
    assert (await desk.request_of(OWNER, "P1"))["request"]["label"] == "Floor plans"
    with pytest.raises(Exception) as e:
        await desk.request_of(AGENT, "P1")
    assert e.value.status_code == 404
    clock.at = NOW + timedelta(minutes=5)
    await desk.request_done(OWNER, "P1", "Confirmed finished")
    assert (await desk.request_of(OWNER, "P1"))["request"] is None
