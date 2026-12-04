"""A buyer who keeps chatting after their lead was passed stays one lead, the passed one (Ravet, 2026-11-30)."""
from datetime import datetime

from app.modules.whatsapp import adapters

from ..fakes import FakeDb

NOW = datetime(2026, 11, 30, 11, 27)
OWNER, HD, PHONE = "OWNER", "HD", "+918459149041"


def chat(**said):
    return {**adapters.new_chat_state(PHONE, None), **said}


async def test_a_buyer_who_writes_after_the_pass_updates_the_passed_lead_and_the_agent_hears_the_budget():
    db = FakeDb()
    await db.get_collection("contacts").insert_one({
        "_id": "first", "agent_id": HD, "phone": PHONE, "passed_by": OWNER, "passed_to": HD, "notes": [],
        "requirement": {"bhk": 2.0, "budget_min_inr": None, "budget_max_inr": None, "localities": ["Ravet"], "field_sources": {}}})
    data = chat(tx="buy", locality="Ravet", bhk=2.0, budget_min=5_000_000, budget_max=8_000_000)
    cid, created = await adapters.upsert_lead(db, agent_id=OWNER, phone=PHONE, wa_id="918459149041", name=None, data=data,
                                              message="50-80 under", now=NOW, phone_number_id="P")
    assert (cid, created) == ("first", False)
    assert len(db.get_collection("contacts").docs) == 1
    lead = await db.get_collection("contacts").find_one({"_id": "first"})
    assert lead["agent_id"] == HD and lead["requirement"]["budget_max_inr"] == 8_000_000
    told = [n for n in db.get_collection("notifications").docs if n.get("agent_id") == HD]
    assert len(told) == 1 and "budget 50L-80L" in told[0]["summary"] and told[0]["ref"] == {"lead_id": "first"}


async def test_nothing_new_after_the_pass_tells_the_agent_nothing():
    db = FakeDb()
    await db.get_collection("contacts").insert_one({
        "_id": "first", "agent_id": HD, "phone": PHONE, "passed_by": OWNER, "passed_to": HD, "notes": [],
        "requirement": {"bhk": 2.0, "localities": ["Ravet"], "field_sources": {}}})
    await adapters.upsert_lead(db, agent_id=OWNER, phone=PHONE, wa_id="918459149041", name=None, data=chat(locality="Ravet", bhk=2.0),
                               message="Okey", now=NOW, phone_number_id="P")
    assert not db.get_collection("notifications").docs
