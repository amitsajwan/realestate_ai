"""Buyers who were blocked by mistake (review of 18 Dec 2026): "cancel" while fixing a visit, "already booked a visit",
"don't call, WhatsApp me", and the page's own pre-filled message sent three times. A real STOP still stops everything."""
import pytest

from app.modules.whatsapp import intents

from .helpers import BUYER, PID, later, make, say

pytestmark = pytest.mark.asyncio
PREFILLED = "Hi Avasetu, please send the price sheet and floor plans for Kolte Patil Life Republic (all sizes). https://avasetu.in/p (page kolte-life-republic)"


async def conv_of(db):
    return await db.get_collection("whatsapp_conversations").find_one({"_id": f"{PID}:{BUYER}"})


def test_a_booked_visit_or_another_way_to_reach_them_is_not_a_no():
    for still_a_buyer in ("I already booked a site visit for Sunday", "already booked the visit", "Don't call, WhatsApp me please",
                          "no calls, message only"):
        assert intents.not_a_lead(still_a_buyer) != "not_interested", still_a_buyer
    for no in ("I already bought a flat", "not looking for a flat now"):
        assert intents.not_a_lead(no) == "not_interested", no


async def test_cancel_while_the_visit_time_is_being_fixed_does_not_opt_them_out():
    svc, db, _, clock = make()
    await say(svc, "Hi")
    await db.get_collection("whatsapp_conversations").update_one({"_id": f"{PID}:{BUYER}"}, {"$set": {"visit": {"stage": "when"}}})
    later(clock, minutes=2)
    await say(svc, "cancel")
    assert not (await conv_of(db))["opted_out"]


async def test_cancel_with_nothing_being_booked_still_opts_them_out_and_stop_always_does():
    svc, db, _, clock = make()
    await say(svc, "Hi")
    later(clock, minutes=2)
    await say(svc, "cancel")
    assert (await conv_of(db))["opted_out"]
    svc, db, _, clock = make()
    await say(svc, "Hi")
    await db.get_collection("whatsapp_conversations").update_one({"_id": f"{PID}:{BUYER}"}, {"$set": {"visit": {"stage": "when"}}})
    later(clock, minutes=2)
    await say(svc, "STOP")
    assert (await conv_of(db))["opted_out"]


async def test_the_page_s_prefilled_message_sent_three_times_is_a_keen_buyer_not_a_bot():
    svc, db, _, clock = make()
    for _ in range(3):
        await say(svc, PREFILLED)
        later(clock, minutes=3)
    conv = await conv_of(db)
    assert not conv["opted_out"] and not conv.get("not_a_lead")
