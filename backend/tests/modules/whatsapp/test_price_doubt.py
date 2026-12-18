"""A buyer telling us our price is wrong (18 Dec 2026: "on their official website the prices are different" got the same price
twice). The price is not said again, a person is asked to check it, and a second complaint gets a short line, not the same one."""
import pytest

from .helpers import BUYER, PID, later, make, say

pytestmark = pytest.mark.asyncio


async def test_a_price_complaint_on_whatsapp_goes_to_a_person_and_is_answered_once_in_full():
    svc, db, _, clock = make()
    await say(svc, "Hi")
    later(clock, minutes=2)
    r = await say(svc, "the price shown by you is wrong")
    assert "won't guess" in r["reply"] and "₹" not in r["reply"]
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": f"{PID}:{BUYER}"})
    assert conv["needs_human"] and any(q.startswith("Price complaint") for q in conv["data"]["questions"])
    later(clock, minutes=2)
    r = await say(svc, "on the builder's site the prices are different")
    assert "won't guess" not in r["reply"] and "added this" in r["reply"]
