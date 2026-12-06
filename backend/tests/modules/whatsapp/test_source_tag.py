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
