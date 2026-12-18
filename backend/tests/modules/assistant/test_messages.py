"""WhatsApp from the owner's assistant (assistant/messages.py; owner, 14 Dec 2026: "an MCP tool that can send messages to agents
and buyers"): a preview first, a send of exactly what was previewed, the buyer's name filled on the server, and the limits."""
from datetime import timedelta

import pytest
from fastapi import HTTPException

from app.modules.assistant import allowlist, messages
from app.modules.assistant.messages import MessageIn, Outbox
from app.modules.inbox.board import ref_of
from app.modules.inbox.service import InboxService

from ..whatsapp.helpers import NOW, PID, make

pytestmark = pytest.mark.asyncio
BUYER = "919876543210"


async def setup(last_in=NOW - timedelta(hours=2)):
    svc, db, rec, clock = make()
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": "OWNER", "name": "Priya Sharma", "phone": "+" + BUYER,
                                                    "stage": "contacted", "created_at": NOW - timedelta(days=1)})
    conv = {"_id": f"{PID}:{BUYER}", "wa_id": BUYER, "phone_number_id": PID, "agent_id": "OWNER", "lead_id": "L1", "messages": [],
            "opted_out": False}
    if last_in:
        conv["last_inbound_at"] = last_in
    await db.get_collection("whatsapp_conversations").insert_one(conv)
    inbox = InboxService(db, svc, now=lambda: clock["now"])
    return Outbox(db, inbox, "OWNER", now=lambda: clock["now"]), db


def body(**kw):
    return MessageIn(**{"to_kind": "buyer", "to": ref_of("L1"), **kw})


async def test_preview_shows_the_text_with_name_unfilled_and_send_fills_the_first_name_on_the_server():
    box, db = await setup()
    p = await box.preview(body(text="Namaste {name} ji, the price sheet is ready. Avasetu team"))
    assert p["window_open"] and p["mode"] == "text" and "{name}" in p["text"] and "Priya" not in str(p) and p["confirm"]
    await box.send(body(text="Namaste {name} ji, the price sheet is ready. Avasetu team", confirm=p["confirm"]), "assistant:pc")
    sent = await db.get_collection("whatsapp_messages").find_one({"direction": "out"})
    assert sent["text"] == "Namaste Priya ji, the price sheet is ready. Avasetu team" and sent["sent_by"] == "assistant:pc"


async def test_a_send_with_another_text_than_the_preview_is_refused():
    box, db = await setup()
    p = await box.preview(body(text="Hello {name}"))
    with pytest.raises(HTTPException) as e:
        await box.send(body(text="Hello {name}, 10% off today", confirm=p["confirm"]), "assistant:pc")
    assert e.value.status_code == 409 and await db.get_collection("whatsapp_messages").count_documents({}) == 0


async def test_outside_24_hours_a_buyer_gets_only_the_follow_up_template():
    box, db = await setup(last_in=NOW - timedelta(days=3))
    p = await box.preview(body(text="Hi {name}"))
    assert p["mode"] == "followup_template" and not p["window_open"]
    await box.send(body(text="Hi {name}", confirm=p["confirm"]), "assistant:pc")
    sent = await db.get_collection("whatsapp_messages").find_one({"direction": "out"})
    assert sent["type"] == "template" and sent["sent_by"] == "assistant:pc"


async def test_stop_and_the_per_person_limit_refuse_before_anything_goes():
    box, db = await setup()
    await db.get_collection("whatsapp_conversations").update_one({"_id": f"{PID}:{BUYER}"}, {"$set": {"opted_out": True}})
    assert "STOP" in (await box.preview(body(text="Hi")))["refused"]
    await db.get_collection("whatsapp_conversations").update_one({"_id": f"{PID}:{BUYER}"}, {"$set": {"opted_out": False}})
    for i in range(messages.PER_PERSON):
        await db.get_collection("whatsapp_messages").insert_one({"_id": f"m{i}", "direction": "out", "wa_id": BUYER, "ts": NOW,
                                                                 "status": "sent", "sent_by": "assistant:pc"})
    assert "today" in (await box.preview(body(text="Hi")))["refused"]


async def test_an_agent_outside_24_hours_is_refused_since_we_have_no_general_agent_template():
    box, db = await setup()
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": "AGENT1", "agent_name": "Aditya", "phone": "+919822000359"})
    p = await box.preview(MessageIn(to_kind="agent", to="AGENT1", text="Hi {name}"))
    assert "no approved general template" in p["refused"]


def test_preview_is_a_read_and_send_an_act_on_the_allowlist():
    assert allowlist.find("POST", "/assistant/messages/preview").tier == "read"
    assert allowlist.find("POST", "/assistant/messages/send").tier == "act"
    assert allowlist.find("POST", "/lead-board/partners").action == "partners_add"
    assert allowlist.find("POST", "/lead-board/partners/919822012345/status") is None   # making a partner stays the owner's


async def test_a_buyer_found_by_ref_keeps_their_number_when_the_lookup_reads_only_ids(monkeypatch):
    """18 Dec 2026: every buyer preview said "No Indian mobile number" because the ref scan reads ids only, as Mongo does."""
    box, db = await setup()
    contacts = db.get_collection("contacts")
    whole = contacts.find

    def ids_only(flt=None, projection=None):
        cur = whole(flt, projection)
        if projection:
            cur.docs = [{k: d[k] for k in projection if k in d} for d in cur.docs]
        return cur

    monkeypatch.setattr(contacts, "find", ids_only)
    p = await box.preview(body(text="Hi {name}"))
    assert "refused" not in p and p["mode"] == "text"
