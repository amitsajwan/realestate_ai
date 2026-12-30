"""Buyers waiting for a person (inbox/waiting.py): an owner, an alert within minutes, an escalation after 30 minutes (2 hours until 6 Dec 2026) and a morning list
(5 Dec 2026 review: a Ravet buyer asked for floor plans on 30 Nov at 17:46 IST while the bot held back after the owner's reply, and
nothing happened until the bot's fallback the next afternoon)."""
from datetime import datetime, timedelta

import pytest

from app.modules.inbox import waiting
from app.modules.inbox.service import InboxService
from app.modules.tracking.due import call_by

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio

ASKED = datetime(2026, 11, 30, 12, 16)    # 17:46 IST
OWNER = "OWNER"


class FakeWhatsApp:
    class cfg:
        phone_number_id = "P"
        dry_run = False

    def __init__(self):
        self.templates, self.texts = [], []

    def in_window(self, conv, now):
        return bool(conv.get("last_inbound_at")) and now - conv["last_inbound_at"] < timedelta(hours=24)

    async def send_template(self, conv, name, lang, params, text, now):
        self.templates.append((conv["wa_id"], name, params))
        return {"_id": f"t{len(self.templates)}", "status": "sent"}

    async def _send(self, conv, text, now):
        self.texts.append((conv["wa_id"], text))
        return {"_id": f"x{len(self.texts)}", "status": "sent"}


class Told:
    def __init__(self):
        self.rows = []

    async def __call__(self, db, agent_id, kind, summary, ref=None, now=None):
        self.rows.append((agent_id, kind, summary, ref))

    def kinds(self):
        return [(a, k) for a, k, _, _ in self.rows if k != "buyers_waiting_daily"]


def ravet_chat(**kw):
    return {"_id": "P:918459149041", "wa_id": "918459149041", "agent_id": OWNER, "name": "Ravet buyer", "lead_id": "L1", "needs_human": True,
            "data": {"questions": ["2 BHK in Ravet 50-80 L"]}, "updated_at": ASKED, "last_inbound_at": ASKED,
            "messages": [{"role": "user", "text": "50-80 under", "ts": ASKED - timedelta(minutes=50)},
                         {"role": "bot", "text": "I have passed this to the team.", "ts": ASKED - timedelta(minutes=50)},
                         {"role": "agent", "sent_by": "owner", "text": "Sorry, our earlier reply was wrong ...", "ts": ASKED - timedelta(minutes=15)},
                         {"role": "user", "text": "Share all of this projects Designs and floor plans", "ts": ASKED}], **kw}


async def make_db(*convs):
    db = FakeDb()
    for c in convs:
        await db.get_collection("whatsapp_conversations").insert_one(c)
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": OWNER, "name": "Ravet buyer", "phone": "+918459149041", "stage": "new",
                                                    "created_at": ASKED - timedelta(hours=1), "last_activity_at": ASKED, "notes": []})
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": OWNER, "slug": "avasetu", "phone": "+919767971656"})
    wa = FakeWhatsApp()
    return db, wa, InboxService(db, wa, now=lambda: ASKED)


def project_of_none(inbox):
    async def none(lead):
        return None
    inbox.project_of = none


async def test_a_message_held_back_after_a_persons_reply_alerts_the_owner_in_minutes_on_studio_and_whatsapp():
    db, wa, inbox = await make_db(ravet_chat())
    project_of_none(inbox)
    told = Told()
    r = await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=6), notify=told)
    assert r["opened"] == 1 and r["alerted"] == 1
    assert told.kinds() == [(OWNER, "buyer_waiting")] and "floor plans" in told.rows[0][2] and "30 Nov, 5:46 pm" in told.rows[0][2]
    [(to, name, params)] = wa.templates   # the owner's own chat with us is closed: the approved card goes
    assert to == "919767971656" and name == "lead_passed_v2" and params[3].startswith("WAITING since 30 Nov, 5:46 pm IST")
    # the next pass does not alert again; at 10 minutes the person is reminded once, in Studio (6 Dec 2026 spec)
    told.rows.clear()
    await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=8), notify=told)
    assert told.rows == [] and len(wa.templates) == 1
    await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=11), notify=told)
    await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=12), notify=told)
    assert told.kinds() == [(OWNER, "lead_remind")] and len(wa.templates) == 1


async def test_after_thirty_minutes_the_owner_is_told_again_and_the_lead_is_due_now():
    db, wa, inbox = await make_db(ravet_chat(agent_id="AG2"))
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": "AG2", "slug": "agent-two", "phone": "+919800000002"})
    project_of_none(inbox)
    told = Told()
    await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=6), notify=told)
    assert told.kinds() == [("AG2", "buyer_waiting")]   # the agent the chat is with is its owner
    told.rows.clear()
    late = ASKED + timedelta(minutes=31)
    r = await waiting.run(db, inbox, OWNER, late, notify=told)
    assert r["escalated"] == 1
    assert set(told.kinds()) == {(OWNER, "buyer_waiting_escalated"), ("AG2", "buyer_waiting_escalated")}   # no reminder as well
    assert "after 31 minutes" in told.rows[0][2]
    lead = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert lead["follow_up_due_at"] == call_by(late) and "Waiting for a person" in lead["notes"][-1]["text"]
    assert lead["notes"][-1]["ts"] == late   # the note says when it happened, not when the call is due


async def test_a_persons_reply_closes_the_wait_and_the_same_hand_off_does_not_open_it_again():
    db, wa, inbox = await make_db(ravet_chat())
    project_of_none(inbox)
    told = Told()
    await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=6), notify=told)
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": "P:918459149041"})
    msgs = conv["messages"] + [{"role": "agent", "sent_by": "owner", "text": "Sending them now", "ts": ASKED + timedelta(minutes=20)}]
    await db.get_collection("whatsapp_conversations").update_one({"_id": conv["_id"]}, {"$set": {"messages": msgs}})
    r = await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=25), notify=told)
    assert r["closed"] == 1 and await waiting.open_waits(db) == []
    # the bot answers their thanks; the chat stays flagged from before, but no new hand-off: nobody is waiting
    msgs += [{"role": "user", "text": "thanks", "ts": ASKED + timedelta(minutes=30)}, {"role": "bot", "text": "Welcome!", "ts": ASKED + timedelta(minutes=30)}]
    await db.get_collection("whatsapp_conversations").update_one({"_id": conv["_id"]}, {"$set": {"messages": msgs}})
    r = await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=40), notify=told)
    assert r["opened"] == 0


async def test_a_chat_the_bot_answered_without_a_hand_off_is_not_waiting():
    chat = ravet_chat(needs_human=False)
    chat["messages"].append({"role": "bot", "text": "Here are the plans.", "ts": ASKED})
    db, wa, inbox = await make_db(chat)
    r = await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=10), notify=Told())
    assert r["opened"] == 0


async def test_the_owner_gets_one_morning_list_of_who_is_waiting():
    db, wa, inbox = await make_db(ravet_chat())
    project_of_none(inbox)
    told = Told()
    await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=6), notify=told)
    morning = datetime(2026, 12, 1, 3, 40)   # 09:10 IST
    told.rows.clear()
    assert await waiting.daily(db, OWNER, morning, notify=told)
    assert [k for _, k, _, _ in told.rows] == ["buyers_waiting_daily"] and "1 buyer waiting for a person: Ravet buyer since 30 Nov, 5:46 pm IST" in told.rows[0][2]
    assert not await waiting.daily(db, OWNER, morning + timedelta(hours=3), notify=told)   # once a day
    assert [w["name"] for w in await waiting.open_waits(db)] == ["Ravet buyer"]


async def test_a_wait_first_seen_hours_late_goes_on_the_morning_list_without_a_burst_of_alerts():
    db, wa, inbox = await make_db(ravet_chat())
    told = Told()
    r = await waiting.run(db, inbox, OWNER, ASKED + timedelta(hours=7), notify=told)
    assert r["opened"] == 1 and r["alerted"] == 0 and r["escalated"] == 0 and told.kinds() == [] and wa.templates == []
    assert len(await waiting.open_waits(db)) == 1


async def test_a_thumbs_up_on_our_message_is_not_a_buyer_waiting():
    chat = ravet_chat(needs_human=False)
    chat["messages"] += [{"role": "bot", "text": "Here you go.", "ts": ASKED}, {"role": "user", "text": "[reaction]", "ts": ASKED + timedelta(minutes=1)}]
    db, wa, inbox = await make_db(chat)
    assert (await waiting.run(db, inbox, OWNER, ASKED + timedelta(minutes=10), notify=Told()))["opened"] == 0
