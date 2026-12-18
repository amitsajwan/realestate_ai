"""A WhatsApp message Meta took and then could not deliver (tracking/delivery.py, WhatsAppService.status_update). 18 Dec 2026: a form
lead read "Contacted" and "You messaged on WhatsApp" while her only message had failed with 131026 eleven seconds after it went out."""
from datetime import timedelta

from app.modules.inbox import followups
from app.modules.tracking import contact as contactmod

from ..fakes import FakeDb
from .helpers import BUYER, NOW, PID, cfg, make

SENT = NOW - timedelta(minutes=29)
MID = "wamid.welcome"
UNDELIVERABLE = {"code": 131026, "title": "Message undeliverable", "error_data": {"details": "Message Undeliverable."}}


async def welcomed(contacted_at=SENT, stage="contacted"):
    """A form lead and the automatic welcome, as inbox/service.py start leaves them after Meta took the message."""
    db = FakeDb()
    await db.get_collection("contacts").insert_one({
        "_id": "monika", "agent_id": "A", "name": "Monika", "phone": "+" + BUYER, "stage": stage, "channel": "form",
        "message": "About Site visit: TRANQUIL", "created_at": SENT - timedelta(minutes=4), "last_activity_at": SENT,
        "contacted_at": contacted_at, "follow_up_due_at": SENT + timedelta(days=2), "notes": [],
        "stage_changes": [{"from": "new", "to": "contacted", "at": SENT, "by": "auto", "why": "WhatsApp follow-up sent"}]})
    await db.get_collection("whatsapp_conversations").insert_one({
        "_id": f"{PID}:{BUYER}", "wa_id": BUYER, "phone_number_id": PID, "agent_id": "A", "lead_id": "monika",
        "messages": [{"role": "agent", "sent_by": "auto", "text": "Namaste {name} ji, this is Avasetu.", "ts": SENT, "status": "sent"}]})
    await db.get_collection("whatsapp_messages").insert_one({
        "_id": MID, "direction": "out", "wa_id": BUYER, "phone_number_id": PID, "agent_id": "A", "type": "template",
        "template": "project_enquiry_v2", "ts": SENT, "status": "sent"})
    svc, *_ = make(cfg(dry_run=False), db=db)
    return svc, db


async def state(db):
    lead = await db.get_collection("contacts").find_one({"_id": "monika"})
    return lead, contactmod.state_of(lead, (await contactmod.conversations_by_lead(db, [lead]))["monika"])


async def test_an_undelivered_welcome_puts_the_lead_back_to_new_and_says_whatsapp_did_not_reach_them():
    svc, db = await welcomed()
    await svc.status_update({"id": MID, "status": "failed", "errors": [UNDELIVERABLE]})
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": f"{PID}:{BUYER}"})
    assert conv["messages"][-1]["status"] == "failed" and conv["messages"][-1]["error"].startswith("131026")
    lead, s = await state(db)
    assert lead["stage"] == "new" and "contacted_at" not in lead and "follow_up_due_at" not in lead
    assert lead["stage_changes"][-1]["to"] == "new" and "131026" in lead["stage_changes"][-1]["why"]
    assert s["state"] == "not_delivered" and s["at"] == SENT and s["channel"] == "whatsapp" and s["error"].startswith("131026")


async def test_before_meta_reports_a_failure_the_welcome_still_counts_as_sent():
    svc, db = await welcomed()
    await svc.status_update({"id": MID, "status": "delivered"})
    lead, s = await state(db)
    assert lead["stage"] == "contacted" and s["state"] == "no_reply"


async def test_a_lead_a_person_moved_on_keeps_its_stage_but_still_shows_the_failed_message():
    svc, db = await welcomed(contacted_at=SENT + timedelta(minutes=10))   # someone marked it after a call
    await svc.status_update({"id": MID, "status": "failed", "errors": [UNDELIVERABLE]})
    lead, s = await state(db)
    assert lead["stage"] == "contacted" and s["state"] == "not_delivered"


async def test_once_they_write_to_us_the_failed_message_no_longer_decides_the_status():
    svc, db = await welcomed()
    await svc.status_update({"id": MID, "status": "failed", "errors": [UNDELIVERABLE]})
    convs = db.get_collection("whatsapp_conversations")
    conv = await convs.find_one({"_id": f"{PID}:{BUYER}"})
    await convs.update_one({"_id": conv["_id"]}, {"$set": {"messages": conv["messages"] + [
        {"role": "user", "text": "Hi, got your number from the site", "ts": SENT + timedelta(hours=1)}]}})
    _, s = await state(db)
    assert s["state"] == "waiting_you"


async def test_the_owner_is_told_at_once_to_call_a_lead_whatsapp_did_not_reach():
    svc, db = await welcomed()
    await svc.status_update({"id": MID, "status": "failed", "errors": [UNDELIVERABLE]})
    told = []

    async def notify(db_, agent, kind, text, ref, now):
        told.append((ref["lead_id"], text))

    # 1 minute after the failure: no 2-hour wait for this one
    assert await followups.waiting_alerts(db, SENT + timedelta(minutes=1), notify) == 1
    assert told[0][0] == "monika" and "WhatsApp could not reach Monika" in told[0][1] and "Call them" in told[0][1]
    assert await followups.waiting_alerts(db, SENT + timedelta(minutes=5), notify) == 0
