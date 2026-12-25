"""How a lead leaves New (owner, 22 Dec 2026: "How new lead status can change": 66 buyers stood in New, held by agents, and neither the
desk nor a reply typed to them moved one)."""
from datetime import timedelta

import pytest

from app.modules.inbox.service import InboxError, _enc
from app.modules.tracking.delivery import undelivered
from app.modules.tracking.replied import replied
from app.modules.tracking.schemas import LeadEdit, OutcomeIn, StageUpdate
from app.modules.tracking.service import TrackingError

from .test_inbox_team_replies import AMIT, NOW, OWNER, FakeWhatsApp, make as make_inbox, web_chat
from .test_tracking import make as make_tracking

pytestmark = pytest.mark.asyncio


async def passed_lead(**kw):
    """House A1 gave the lead to agent A2."""
    svc, db, clock = await make_tracking()
    await db.get_collection("contacts").insert_one({"_id": "P1", "agent_id": "A2", "passed_by": "A1", "name": "Jay", "phone": "+919800000001",
        "stage": "new", "created_at": clock(), "last_activity_at": clock(), "notes": [], **kw})
    return svc, db, clock


async def get(db, i="P1"):
    return await db.get_collection("contacts").find_one({"_id": i})


async def test_the_desk_moves_a_lead_it_gave_out_and_the_agent_sees_who_and_why():
    svc, db, _ = await passed_lead()
    out = await svc.update_stage("A1", "P1", StageUpdate(stage="site_visit", note="Buyer told us the visit is Sunday"), by="PRIYA", passed=True)
    doc = await get(db)
    assert doc["stage"] == "site_visit" and doc["agent_id"] == "A2" and out["stage"] == "site_visit"
    assert doc["stage_changes"][-1]["by"] == doc["notes"][-1]["by"] == "PRIYA"
    assert (await svc.lead_detail("A2", "P1"))["notes"][-1]["text"] == "Buyer told us the visit is Sunday"


async def test_only_the_desk_that_gave_it_out_moves_it():
    svc, db, _ = await passed_lead()
    move = StageUpdate(stage="contacted", note="Spoke")
    for account, kw in (("A1", {}), ("A3", {"passed": True}), ("A1", {"passed": True, "only": "S1"})):
        with pytest.raises(TrackingError) as e:
            await svc.update_stage(account, "P1", move, **kw)
        assert e.value.status_code == 404
    assert (await get(db))["stage"] == "new"
    await db.get_collection("contacts").update_one({"_id": "P1"}, {"$unset": {"passed_by": ""}})   # a buyer the agent found themselves
    with pytest.raises(TrackingError):
        await svc.update_stage("A1", "P1", move, passed=True)


async def test_the_desk_logs_a_call_and_sets_the_follow_up_on_a_lead_it_gave_out():
    # owner, 25 Dec 2026: "All tabs and functionality needs to be there" on a passed lead (it was the agent's alone since 22 Dec)
    svc, db, clock = await passed_lead()
    await svc.update_stage("A1", "P1", StageUpdate(call="answered", note="Spoke, wants a Sunday visit"), by="PRIYA", passed=True)
    at = clock() + timedelta(days=1)
    await svc.update_stage("A1", "P1", StageUpdate(reminder_at=at), by="PRIYA", passed=True)
    doc = await get(db)
    assert doc["agent_id"] == "A2" and doc["calls"][-1]["by"] == "PRIYA" and doc["stage"] == "contacted"
    assert doc["reminder"]["by"] == "PRIYA" and doc["follow_up_due_at"] == at
    await svc.update_stage("A1", "P1", StageUpdate(reminder_at=None), by="PRIYA", passed=True)
    assert not (await get(db)).get("reminder")


async def test_another_desk_or_a_sales_person_still_cannot_call_or_follow_up_a_lead_it_did_not_give_out():
    svc, db, clock = await passed_lead()
    for account, kw in (("A1", {}), ("A3", {"passed": True}), ("A1", {"passed": True, "only": "S1"})):
        with pytest.raises(TrackingError) as e:
            await svc.update_stage(account, "P1", StageUpdate(call="answered", note="Spoke"), **kw)
        assert e.value.status_code == 404
    assert not (await get(db)).get("calls")


async def test_the_desk_edits_a_buyer_it_gave_out_and_nobody_else_does():
    svc, db, _ = await passed_lead()
    for account, kw in (("A1", {}), ("A3", {"passed": True}), ("A1", {"passed": True, "only": "S1"})):
        with pytest.raises(TrackingError) as e:
            await svc.edit_lead(account, "P1", LeadEdit(name="Jay Shah"), "PRIYA", **kw)
        assert e.value.status_code == 404
    assert (await svc.edit_lead("A1", "P1", LeadEdit(name="Jay Shah"), "PRIYA", passed=True))["saved"]
    doc = await get(db)
    assert doc["name"] == "Jay Shah" and doc["edited"]["by"] == "PRIYA" and doc["agent_id"] == "A2"


async def test_a_new_number_for_a_passed_buyer_is_checked_against_the_agents_leads():
    svc, db, clock = await passed_lead()
    await db.get_collection("contacts").insert_one({"_id": "P2", "agent_id": "A2", "name": "Jay again", "phone": "+919800000002",
                                                    "stage": "new", "created_at": clock(), "last_activity_at": clock(), "notes": []})
    out = await svc.edit_lead("A1", "P1", LeadEdit(phone="+919800000002"), "PRIYA", passed=True)
    assert out == {"saved": False, "same_number": {"id": "P2", "name": "Jay again"}}


async def test_the_desk_closes_a_lead_it_gave_out_as_lost():
    svc, db, _ = await passed_lead()
    await svc.update_stage("A1", "P1", StageUpdate(stage="lost", outcome=OutcomeIn(lost_reason="price")), by="PRIYA", passed=True)
    doc = await get(db)
    assert doc["stage"] == "lost" and doc["outcome"]["lost_reason"] == "price"


async def wa_chat(db, **kw):
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": OWNER, "name": "Jay", "phone": "+919800000001", "stage": "new", **kw})
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "P:919800000001", "wa_id": "919800000001", "phone_number_id": "P",
        "agent_id": OWNER, "lead_id": "L1", "last_inbound_at": NOW - timedelta(hours=1),
        "messages": [{"role": "user", "text": "Price?", "ts": NOW - timedelta(hours=1)}]})
    await db.get_collection("whatsapp_messages").insert_one({"_id": "x1", "wa_id": "919800000001", "phone_number_id": "P", "direction": "out",
                                                             "text": "Hello", "ts": NOW, "status": "sent"})


async def test_a_reply_typed_on_whatsapp_moves_a_new_lead_to_contacted():
    db, inbox = await make_inbox(whatsapp=FakeWhatsApp())
    await wa_chat(db)
    await inbox.reply(OWNER, _enc("wa", "P:919800000001"), "Hello", "person", by_id=str(AMIT))
    doc = await get(db, "L1")
    assert doc["stage"] == "contacted" and doc["contacted_at"] == NOW and doc["follow_up_due_at"] == NOW + timedelta(days=2)
    assert doc["stage_changes"][-1] == {"from": "new", "to": "contacted", "at": NOW, "by": str(AMIT), "why": "replied in the chat"}
    assert await undelivered(db, "L1", NOW, "131026", NOW) and (await get(db, "L1"))["stage"] == "new"   # it never reached them


async def test_a_reply_leaves_a_later_stage_and_a_time_someone_picked():
    db, inbox = await make_inbox(whatsapp=FakeWhatsApp())
    await wa_chat(db, stage="negotiating")
    await inbox.reply(OWNER, _enc("wa", "P:919800000001"), "Hello", "person", by_id=str(AMIT))
    assert (await get(db, "L1"))["stage"] == "negotiating"
    at = NOW + timedelta(hours=5)
    await db.get_collection("contacts").insert_one({"_id": "L2", "agent_id": OWNER, "stage": "new", "reminder": {"at": at, "alerted_at": None}})
    assert await replied(db, "L2", "U1", NOW)
    assert (await get(db, "L2"))["follow_up_due_at"] == at


async def test_a_reply_in_a_website_chat_moves_it_and_a_refused_one_does_not():
    db, inbox = await make_inbox()
    await db.get_collection("chat_sessions").insert_one(web_chat(lead_id="L1"))
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": OWNER, "name": "Ravi", "phone": "+919800000001", "stage": "new"})
    with pytest.raises(InboxError):
        await inbox.reply(OWNER, _enc("web", "sess1234567890"), " ", "person", by_id=str(AMIT))
    assert (await get(db, "L1"))["stage"] == "new"
    await inbox.reply(OWNER, _enc("web", "sess1234567890"), "Hi Ravi", "person", by_id=str(AMIT))
    assert (await get(db, "L1"))["stage"] == "contacted"
