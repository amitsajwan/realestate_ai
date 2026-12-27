"""New and Contacted say what a person did (owner, 27 Dec 2026): the bot and automatic messages contact nobody, and the leads they had moved
to Contacted go back to New once."""
from datetime import datetime, timedelta

import pytest

from app.modules.inbox.service import InboxService
from app.modules.tracking import contact, reach, untouched
from app.modules.tracking.schemas import StageUpdate
from app.modules.tracking.service import TrackingService

from ..fakes import FakeDb
from ..test_lead_followups import FakeWhatsApp

NOW = datetime(2026, 12, 27, 6)
SENT = NOW - timedelta(days=9)
AUTO = {"role": "agent", "sent_by": "auto", "text": "Thank you for your enquiry", "ts": SENT}
THEIRS = {"role": "user", "text": "2 BHK", "ts": SENT + timedelta(minutes=5)}
BOT = {"role": "assistant", "text": "Here are the prices", "ts": SENT + timedelta(minutes=6)}
PERSON = {"role": "agent", "sent_by": "person", "by_id": "me", "text": "Shall I call at 5?", "ts": SENT + timedelta(hours=1)}


def lead(_id="x", n=1, by="auto", **kw):
    """One the automatic follow-up had moved to Contacted."""
    return {"_id": _id, "agent_id": "OWNER", "name": _id, "phone": f"+91987650000{n}", "stage": "contacted", "created_at": SENT, "notes": [],
            "contacted_at": SENT, "follow_up_due_at": SENT + timedelta(days=2), "last_activity_at": SENT,
            "stage_changes": [{"from": "new", "to": "contacted", "at": SENT, "by": by, "why": "WhatsApp follow-up sent"}], **kw}


def chat(*messages):
    return [{"channel": "whatsapp", "doc": {"messages": list(messages)}}]


async def after(doc, *messages, stored=()):
    db = FakeDb()
    await db.get_collection("contacts").insert_one(doc)
    if messages:
        await db.get_collection("whatsapp_conversations").insert_one({"_id": "P:1", "lead_id": doc["_id"], "messages": list(messages)})
    for i, m in enumerate(stored):
        await db.get_collection("whatsapp_messages").insert_one({"_id": f"m{i}", "wa_id": contact.wa_digits(doc["phone"]), "direction": "out", **m})
    moved = await untouched.back_to_new(db, NOW)
    assert await untouched.back_to_new(db, NOW) == 0    # every start of the API runs it
    return moved, await db.get_collection("contacts").find_one({"_id": doc["_id"]})


async def test_a_lead_only_automatic_messages_went_to_is_new_again():
    moved, now = await after(lead(), AUTO, THEIRS, BOT, stored=[{"sent_by": "auto", "status": "sent"}])
    assert moved == 1 and now["stage"] == "new"
    assert "contacted_at" not in now and "follow_up_due_at" not in now    # the date came with the move
    assert (now["stage_changes"][-1]["from"], now["stage_changes"][-1]["to"], now["stage_changes"][-1]["by"]) == ("contacted", "new", "auto")


async def test_a_follow_up_somebody_picked_stays():
    picked = NOW + timedelta(days=1)
    _, now = await after(lead(follow_up_due_at=picked), AUTO)
    assert now["stage"] == "new" and now["follow_up_due_at"] == picked


async def test_a_move_from_before_it_kept_who_made_it_is_known_by_the_messages_time():
    assert (await after(lead(by=None), AUTO))[0] == 1
    assert (await after(lead(by=None, contacted_at=SENT + timedelta(hours=3)), AUTO))[0] == 0    # moved later, so by hand


@pytest.mark.parametrize("kept", [
    {"passed_by": "OWNER", "agent_id": "HD"}, {"passed_back": [{"from": "HD"}]}, {"assigned_to": "S1"}, {"kept_by_agent": {"at": NOW}},
    {"calls": [{"outcome": "no_answer", "ts": NOW}]}, {"by": "me"}, {"notes": [{"text": "Spoke to her", "ts": NOW, "by": "me"}]},
])
async def test_a_lead_an_agent_has_or_had_or_a_person_worked_stays_contacted(kept):
    moved, now = await after(lead(**kept), AUTO)
    assert moved == 0 and now["stage"] == "contacted" and now["contacted_at"] == SENT


@pytest.mark.parametrize("by", ["system", "whatsapp_bot", "website_chat", None])
async def test_a_note_the_system_wrote_is_not_a_persons_work(by):
    assert (await after(lead(notes=[{"text": "Booked a call back, 5 PM", "ts": SENT, "by": by}]), AUTO))[0] == 1


async def test_a_persons_message_counts_also_once_the_chat_has_dropped_it():
    assert (await after(lead(), AUTO, PERSON))[0] == 0
    assert (await after(lead(), AUTO, stored=[{"sent_by": "person", "status": "sent"}]))[0] == 0
    assert (await after(lead(), AUTO, stored=[{"sent_by": "person", "status": "failed"}]))[0] == 1    # it never arrived


async def test_a_mark_done_on_the_lead_board_counts_and_a_lead_moved_in_spite_of_it_is_given_back():
    """27 Dec 2026: "Ringing" and "Call forwarding" stood only in lead_board_done, and both leads had gone back to New."""
    db = FakeDb()
    contacts, marks = db.get_collection("contacts"), db.get_collection("lead_board_done")
    for i, _id in enumerate(("rung", "marked", "nobody"), 1):
        await contacts.insert_one(lead(_id, n=i))
    await untouched.back_to_new(db, NOW)    # that day's first run: before the marks were read
    await contacts.update_one({"_id": "marked"}, {"$set": {"stage": "contacted", "contacted_at": SENT}})
    for _id in ("rung", "marked"):
        await marks.insert_one({"_id": _id, "at": NOW - timedelta(days=8), "by": "OWNER", "note": "Ringing"})
    for _ in range(2):    # every start of the API
        await untouched.set_right(db, NOW + timedelta(hours=1))
    now = {c["_id"]: c for c in await contacts.find({}).to_list(None)}
    assert {k: c["stage"] for k, c in now.items()} == {"rung": "contacted", "marked": "contacted", "nobody": "new"}
    assert now["rung"]["contacted_at"] == NOW - timedelta(days=8)    # when they were rung
    assert now["rung"]["follow_up_due_at"] == NOW + timedelta(hours=1, days=2)
    assert [n["text"] for n in now["rung"]["notes"]] == ["Done: Ringing"]
    assert contact.state_of(now["rung"], [])["person"] is True


async def test_the_owners_words_stay_off_a_lead_an_agent_reads():
    db = FakeDb()
    await db.get_collection("contacts").insert_one(lead(passed_by="OWNER", agent_id="HD"))
    await db.get_collection("lead_board_done").insert_one({"_id": "x", "at": SENT, "by": "OWNER", "note": "Difficult buyer"})
    await untouched.set_right(db, NOW)
    now = await db.get_collection("contacts").find_one({"_id": "x"})
    assert [n["text"] for n in now["notes"]] == ["Marked done on the lead board"] and now["stage"] == "contacted"


async def moved_on(doc, *messages, mark=None):
    db = FakeDb()
    await db.get_collection("contacts").insert_one(doc)
    if messages:
        await db.get_collection("whatsapp_conversations").insert_one({"_id": "P:1", "lead_id": doc["_id"], "messages": list(messages)})
    if mark:
        await db.get_collection("lead_board_done").insert_one({"_id": doc["_id"], "at": SENT, "by": "OWNER", "note": mark})
    for _ in range(2):
        await untouched.set_right(db, NOW)
    now = await db.get_collection("contacts").find_one({"_id": doc["_id"]})
    assert len([m for m in now["stage_changes"] if m["by"] == "system"]) <= 1    # every start of the API runs it
    return now


def new(**kw):
    return lead(**{"stage": "new", "stage_changes": [], "contacted_at": None, "follow_up_due_at": None, **kw})


@pytest.mark.parametrize("doc, messages, mark", [
    ({"notes": [{"text": "Not received Call", "ts": SENT, "by": "HD"}]}, [], None),
    ({"calls": [{"outcome": "no_answer", "ts": SENT}]}, [], None),
    ({}, [AUTO, PERSON], None),
    ({"passed_by": "OWNER", "agent_id": "HD"}, [AUTO], "Call Forwarding"),
    ({"agent_id": "HD", "passed_by": "OWNER", "notes": [{"text": "Call Forwarding", "ts": NOW, "by": "HD"}]}, [], "Repeated lead"),
])
async def test_a_new_lead_a_human_had_contacted_is_contacted(doc, messages, mark):
    """27 Dec 2026: 19 of the 41 New leads read on the board were such."""
    now = await moved_on(new(**doc), *messages, mark=mark)
    assert now["stage"] == "contacted" and now["contacted_at"] <= NOW and now["follow_up_due_at"] == NOW + timedelta(days=2)
    assert contact.state_of(now, chat(*messages))["person"] is True


@pytest.mark.parametrize("doc, messages, mark", [
    ({}, [AUTO, THEIRS, BOT], None), ({}, [], "Repeated lead"), ({"passed_by": "OWNER"}, [], "Repeated lead"),
    ({"passed_by": "OWNER", "notes": [{"text": "Marked done on the lead board", "ts": SENT, "by": "OWNER"}]}, [], "Repeated lead"),
    ({"notes": [{"text": "Share the projects list", "ts": SENT, "by": "HD"}]}, [], None),
    ({"notes": [{"text": "Buyer likes Baner", "ts": SENT, "by": "assistant:pc"}]}, [], None),
    # put back to New by hand after the call
    ({"calls": [{"outcome": "no_answer", "ts": SENT}], "stage_changes": [{"from": "contacted", "to": "new", "at": NOW, "by": "OWNER"}]}, [], None),
])
async def test_a_new_lead_no_human_contacted_stays_new(doc, messages, mark):
    assert (await moved_on(new(**doc), *messages, mark=mark))["stage"] == "new"


@pytest.mark.parametrize("note, stage", [("Not received call", "contacted"), ("Ringing", "contacted"), ("Repeated lead", "new"),
                                         ("Repeated lead, talk done", "contacted"), ("Call him tomorrow", "new"), ("Share the projects list", "new")])
async def test_a_note_of_a_contact_moves_a_new_lead_to_contacted(note, stage):
    db = FakeDb()
    await db.get_collection("contacts").insert_one(new())
    await TrackingService(db, now=lambda: NOW).update_stage("OWNER", "x", StageUpdate(note=note), by="me")
    now = await db.get_collection("contacts").find_one({"_id": "x"})
    assert now["stage"] == stage and now["notes"][-1]["stage"] == stage
    assert [m["by"] for m in now["stage_changes"]] == (["me"] if stage == "contacted" else [])


async def test_a_note_leaves_a_picked_follow_up_and_a_later_stage_alone():
    db = FakeDb()
    picked = NOW + timedelta(days=5)
    await db.get_collection("contacts").insert_one(new(follow_up_due_at=picked))
    await db.get_collection("contacts").insert_one(lead("y", n=2, stage="negotiating"))
    for _id in ("x", "y"):
        await TrackingService(db, now=lambda: NOW).update_stage("OWNER", _id, StageUpdate(note="Talk done"), by="me")
    now = {c["_id"]: c for c in await db.get_collection("contacts").find({}).to_list(None)}
    assert now["x"]["stage"] == "contacted" and now["x"]["follow_up_due_at"] == picked and now["y"]["stage"] == "negotiating"


def test_a_noted_contact_after_the_last_message_is_the_last_thing_that_happened():
    """27 Dec 2026: House Deal had spoken to the buyer at 3:36 pm, and the card said the bot wrote at 11:08 am."""
    talk = {"text": "Staying in Hadapsar, looking 2bhk. He said let me know the final price", "ts": NOW, "by": "HD"}
    assert contact.state_of(new(notes=[talk]), chat(AUTO, THEIRS, BOT))["noted_at"] == NOW
    assert "noted_at" not in contact.state_of(new(notes=[{**talk, "ts": SENT - timedelta(hours=1)}]), chat(AUTO))    # they were written to since
    assert "noted_at" not in contact.state_of(new(notes=[{**talk, "by": "system"}]), chat(AUTO))


def test_the_contact_status_says_whether_a_person_ever_tried():
    new = lead(stage="new", stage_changes=[])
    st = contact.state_of(new, chat(AUTO))
    assert (st["state"], st["by"], st["person"]) == ("no_reply", "bot", False)    # it used to say "you"
    assert contact.state_of(new, chat(AUTO, THEIRS, BOT))["person"] is False
    assert contact.state_of(lead(), chat(AUTO))["person"] is False    # with an agent, so still Contacted: the card tells the truth
    assert contact.state_of(new, chat(AUTO, PERSON)) | {"at": None} == {"state": "no_reply", "at": None, "by": "you", "channel": "whatsapp", "person": True}
    assert contact.state_of({**new, "calls": [{"outcome": "no_answer", "ts": NOW}]}, [])["person"] is True
    assert contact.state_of(lead(by="me"), [])["person"] is True    # moved on by hand


@pytest.mark.parametrize("text, by, person", [
    ("Rigning -", "me", True), ("Talk done", "me", True), ("Assigned to Rahul", "me", False), ("Moved from A to B", "me", False),
    ("WhatsApp bot: could not answer, a person should reply", "whatsapp_bot", False), ("Waiting for a person on WhatsApp", "system", False)])
def test_a_call_kept_only_as_a_note_is_a_person_trying(text, by, person):
    noted = lead(notes=[{"text": text, "ts": NOW, "by": by}])
    assert contact.state_of(noted, chat(AUTO))["person"] is person
    assert contact.state_of({**noted, "stage": "new"}, chat(AUTO))["person"] is person


@pytest.mark.parametrize("by, stage", [("auto", "new"), ("person", "contacted"), ("assistant:pc", "contacted")])
async def test_the_follow_up_template_makes_a_lead_contacted_only_when_a_person_sends_it(by, stage):
    db = FakeDb()
    await db.get_collection("whatsapp_messages").insert_one({"_id": "m1"})
    await db.get_collection("contacts").insert_one(lead(stage="new", stage_changes=[], contacted_at=None, follow_up_due_at=None))
    assert (await InboxService(db, FakeWhatsApp(), now=lambda: NOW).start("OWNER", "x", by))["sent"]
    assert (await db.get_collection("contacts").find_one({"_id": "x"}))["stage"] == stage


def test_the_dashboard_counts_as_contacted_only_whom_a_person_contacted():
    auto = {"from": "new", "to": "contacted", "by": "auto"}
    back = {"from": "contacted", "to": "new", "by": "auto"}
    hand = {"from": "new", "to": "contacted", "by": "me"}
    assert reach.furthest({"stage": "new", "stage_changes": [auto, back]}) == 0
    assert reach.furthest({"stage": "new", "stage_changes": [{**auto, "by": None}, back]}) == 0
    assert reach.furthest({"stage": "contacted", "stage_changes": [hand]}) == 1
    assert reach.furthest({"stage": "lost", "stage_changes": [auto, {"from": "contacted", "to": "site_visit", "by": "me"}]}) == 2
