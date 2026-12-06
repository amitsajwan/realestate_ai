"""Where a WhatsApp buyer found us (spec, 6 Dec 2026: 13 of 19 leads showed "WhatsApp" as their source, which is how they reached us).
The site's button ends its first message "(page <slug>, src google)"; the lead keeps "google" as its source and "whatsapp" as its channel."""
from datetime import datetime

import pytest

from app.modules.tracking import leadcount
from app.modules.whatsapp import adapters, brain

from ..fakes import FakeDb

NOW = datetime(2026, 12, 6, 6, 0)
ASK = "Hi, please send today's price sheet and floor plans for Maitri Meadows (page maitri-meadows-lohegaon, src chatgpt)"


def test_the_page_ask_still_reads_its_page_with_a_source_after_it():
    assert brain.PAGE_ASK.search(ASK).group(1) == "maitri-meadows-lohegaon"
    assert adapters.src_of(ASK) == "chatgpt" and adapters.src_of("Hi (src google)") == "google"
    assert brain.PAGE_ASK.search("Similar options (page maitri-meadows-lohegaon, alt, src google)") is None   # not a price-sheet ask
    assert adapters.src_of("Hi, I want a 2 BHK") is None


@pytest.mark.asyncio
async def test_a_whatsapp_lead_keeps_where_it_came_from_and_how_it_reached_us():
    db = FakeDb()
    cid, created = await adapters.upsert_lead(db, agent_id="OWNER", phone="+918459149041", wa_id="918459149041", name="Buyer", data=adapters.new_chat_state("+918459149041", "Buyer"),
                                              message=ASK, now=NOW, phone_number_id="P")
    lead = await db.get_collection("contacts").find_one({"_id": cid})
    assert created and lead["source"] == "chatgpt" and lead["channel"] == "whatsapp" and leadcount.channel_of(lead) == "whatsapp"


@pytest.mark.asyncio
async def test_the_visitor_id_in_the_message_joins_the_website_visit_to_the_lead():
    from datetime import timedelta
    db = FakeDb()
    for path in ("/projects/rohan-yuva-bldg-b-c", "/projects/tranquil-wagholi"):
        await db.get_collection("events").insert_one({"anon_id": "3f9a0c11b2d4e5f60718293a4b5c6d7e", "type": "page_view", "path": path,
                                                      "ts": NOW - timedelta(minutes=20), "contact_id": None, "agent_id": "OWNER"})
    text = ("Hi, please send today's price sheet and floor plans for Tranquil (page tranquil-wagholi, src chatgpt, v 3f9a0c11b2d4)")
    assert brain.PAGE_ASK.search(text).group(1) == "tranquil-wagholi" and adapters.src_of(text) == "chatgpt"
    assert adapters.visitor_of(text) == "3f9a0c11b2d4"
    cid, _ = await adapters.upsert_lead(db, agent_id="OWNER", phone="+918459149041", wa_id="918459149041", name="Sagar",
                                        data=adapters.new_chat_state("+918459149041", "Sagar"), message=text, now=NOW,
                                        phone_number_id="P")
    lead = await db.get_collection("contacts").find_one({"_id": cid})
    assert "3f9a0c11b2d4e5f60718293a4b5c6d7e" in lead["anon_ids"]
    assert all(e["contact_id"] == cid for e in await db.get_collection("events").find({}).to_list(10))
