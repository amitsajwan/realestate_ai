"""The bot has the first conversation only, then a person answers (owner, 30 Dec 2026; tracking/botoff.py, whatsapp/takeover.py)."""
from datetime import datetime, timedelta

import pytest

from app.modules.inbox import waiting
from app.modules.inbox.service import InboxService
from app.modules.tracking import contact as contactmod

from .helpers import NOW, say
from .test_appointments import OWNER
from .test_sales import one_price, OPENER, conv_of, setup

pytestmark = pytest.mark.asyncio

LINE = "Our consultant will reach you shortly."
COMPLETE = "2 BHK, 80 L"


def alerts(db, kind):
    return [n for n in db.get_collection("notifications").docs if n["kind"] == kind]


async def lead(db):
    return db.get_collection("contacts").docs[0]


async def note(db, text="Spoke to her, husband wants to wait", by="sales-1", at=None):
    doc = await lead(db)
    await db.get_collection("contacts").update_one({"_id": doc["_id"]}, {"$set": {"notes": [*doc.get("notes", []), {"text": text, "by": by, "ts": at or NOW}]}})


async def test_the_bot_hands_over_once_the_visit_it_offered_is_answered_then_stays_quiet():
    svc, db, _, clock = await setup()
    await say(svc, OPENER)
    r = await say(svc, COMPLETE)
    assert "Would you like to see" in r["reply"] and LINE not in r["reply"]        # it never asks and then goes quiet
    r = await say(svc, "not now")
    assert r["reply"].endswith(LINE)
    assert (await conv_of(db))["handover_at"] == clock["now"]
    assert alerts(db, "whatsapp_needs_you")[-1]["summary"].endswith("Your reply is next.")
    r = await say(svc, "what about parking?")
    assert r["status"] == "held" and r["reply"] is None
    assert alerts(db, "whatsapp_reply")


async def test_a_persons_note_stops_the_bot_and_a_system_note_does_not():
    svc, db, _, clock = await setup()
    await say(svc, OPENER)
    await note(db, "Assigned to Ravi", by="owner-1")
    await note(db, "Sent the price sheet", by="whatsapp_bot")
    assert (await say(svc, "2 bhk"))["status"] == "answered"
    clock["now"] += timedelta(minutes=1)
    await note(db, at=clock["now"])
    clock["now"] += timedelta(minutes=1)
    r = await say(svc, "is it ready to move?")
    assert r["status"] == "held" and r["reply"] is None


async def test_turning_the_bot_back_on_lets_it_answer_until_the_next_note():
    svc, db, _, clock = await setup()
    await say(svc, OPENER)
    await note(db)
    assert (await say(svc, "2 bhk"))["status"] == "held"
    clock["now"] += timedelta(minutes=1)
    await db.get_collection("contacts").update_one({"_id": (await lead(db))["_id"]}, {"$set": {"bot_on_at": clock["now"]}})
    r = await say(svc, COMPLETE)
    assert r["status"] == "answered" and LINE not in r["reply"]
    clock["now"] += timedelta(minutes=1)
    await note(db, "Call her on Sunday", at=clock["now"])
    assert (await say(svc, "ok what next"))["status"] == "held"


async def test_stop_is_honoured_after_the_bot_has_stopped():
    svc, db, _, _ = await setup()
    await say(svc, OPENER)
    await note(db)
    r = await say(svc, "STOP")
    assert r["status"] == "stopped" and r["reply"]
    assert (await conv_of(db))["opted_out"]


async def test_a_team_reply_stops_the_bot_for_good_not_for_twelve_hours():
    svc, db, _, clock = await setup()
    await say(svc, OPENER)
    inbox = InboxService(db, svc, now=lambda: clock["now"])
    tid = (await inbox.threads(OWNER))[0]["id"]
    clock["now"] += timedelta(minutes=1)
    out = await inbox.reply(OWNER, tid, "Hi, I will share the details.", "person", by_id=OWNER)
    assert out["bot_off"]["why"] == "reply"
    clock["now"] += timedelta(days=3)
    assert (await say(svc, "any update?"))["status"] == "held"


async def test_a_handed_over_buyer_reads_as_waiting_for_a_person_until_one_acts():
    svc, db, _, clock = await setup()
    await say(svc, OPENER)
    await say(svc, COMPLETE)
    await say(svc, "not now")
    doc = await lead(db)
    convs = (await contactmod.conversations_by_lead(db, [doc]))[doc["_id"]]
    assert contactmod.state_of(doc, convs)["state"] == "waiting_you"
    inbox = InboxService(db, svc, now=lambda: clock["now"])
    assert (await inbox.threads(OWNER))[0]["needs_you"]
    conv = await conv_of(db)
    assert waiting.waiting_since(conv, clock["now"]) is not None
    assert waiting.waiting_since(conv, clock["now"], seen_handover=conv["handover_at"]) is None
    noted = {**doc, "notes": [{"text": "Talked, visit next week", "by": "sales-1", "ts": clock["now"]}]}
    assert contactmod.state_of(noted, convs)["state"] == "in_touch"


async def test_a_buyer_who_never_gives_a_budget_still_reaches_a_person():
    svc, db, _, clock = await setup()
    await say(svc, OPENER)
    replies = []
    for text in ("is parking there?", "and the lift?", "which floor?", "vastu?", "water supply?", "what about the gym?", "school nearby?"):
        clock["now"] += timedelta(minutes=5)
        replies.append(await say(svc, text))
    assert replies[-1]["reply"].endswith(LINE) and (await conv_of(db)).get("handover_at")   # their eighth message
    assert (await say(svc, "hello?"))["status"] == "held"


async def test_brochure_and_plans_go_only_as_picked_and_count_as_a_person_writing():
    from app.modules.inbox.desk import Desk

    svc, db, _, clock = await setup()
    await say(svc, OPENER)
    inbox = InboxService(db, svc, now=lambda: clock["now"])

    async def project_of(lead):
        return {"slug": "euphoric-blossom-wagholi", "name": "Euphoric Blossom"}
    inbox.project_of = project_of
    desk = Desk(db, inbox, OWNER, now=lambda: clock["now"])
    lead_id = (await lead(db))["_id"]
    listed = await desk.materials_of(OWNER, lead_id)
    assert listed["can_send"] and [f["kind"] for f in listed["files"]] == ["floor_plan", "sheet"]
    plan = listed["files"][0]
    assert plan["caption"] == "Euphoric Blossom: floor plan 1"
    before = len(db.get_collection("whatsapp_messages").docs)
    with pytest.raises(Exception, match="pick what to send"):
        await desk.send_materials(OWNER, lead_id, [])
    assert len(db.get_collection("whatsapp_messages").docs) == before
    assert await desk.send_materials(OWNER, lead_id, [plan["url"]], by_id=OWNER) == {"ok": True, "sent": 1, "failed": 0}
    sent = db.get_collection("whatsapp_messages").docs[-1]
    assert (sent["link"], sent["sent_by"], sent["by_id"]) == (plan["url"], "person", OWNER)
    assert (await say(svc, "thanks, and the price?"))["status"] == "held"
    clock["now"] += timedelta(days=2)
    shut = await desk.materials_of(OWNER, lead_id)
    assert not shut["can_send"] and "24 hours" in shut["why_not"] and shut["files"]


async def test_after_size_and_budget_a_visit_request_is_the_teams_to_answer():
    svc, db, _, _ = await setup(one_price())
    await say(svc, OPENER)
    await say(svc, "I want 2bhk")
    await say(svc, "Maximum 60 lakhs")
    conv = await conv_of(db)
    assert conv["handover_at"]
    r = await say(svc, "I want to visit")
    assert r["status"] == "held" and not r.get("reply")
