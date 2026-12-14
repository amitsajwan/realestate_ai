"""Chats that are not buyers are blocked (whatsapp/intents.promotion, service._block). 14 Dec 2026: Vera's "AI receptionist" pitch,
with links and a Rs 589 trial, became a lead and got the week's check-in "Namaste WhatsApp ji ... Did anyone reach you?"."""
import pytest

from app.modules.whatsapp import intents

from .helpers import BUYER, PID, later, make, say

pytestmark = pytest.mark.asyncio

VERA = ("Got it, text works: Vera's AI receptionist answers property enquiries on WhatsApp 24x7, even when your team is busy.\n"
        "• Asks each buyer for area, BHK and budget, then turns chats into leads\n"
        "• Google profile kept active with regular posts on Instagram, Facebook and other social media\n"
        "• Nearby ads bring property seekers straight to WhatsApp\n"
        "Start the trial at Rs 589 today; AutoPay cancellable anytime from UPI.\n\n"
        "Your free website is ready: https://magicpin.com/profilemerchant?merchantId=106455404&utm_source=vera-whatsapp\n\n"
        "https://vera-ai.app/st/rZhDN14x")


def test_a_sales_pitch_is_read_as_one_and_buyers_are_not():
    assert intents.promotion(VERA)
    assert intents.promotion("Grow your business with our digital marketing services. Get more leads, plans start at Rs 999 per month.")
    for buyer in ("2 BHK in Wagholi under 60 L, send brochure", "Is there any offer on 3 BHK? Please share price sheet",
                  "I am looking for a 1 BHK for my family, budget 45 lakh, Kharadi or Wagholi",
                  "https://avasetu.in/pune/wagholi/euphoric-blossom-wagholi what is the price of 2 BHK here?",
                  "My company is in Hinjawadi, need a flat near it, 24x7 water?", "Contact after 4 p.m"):
        assert not intents.promotion(buyer), buyer


async def test_a_sales_pitch_gets_no_reply_its_lead_is_not_a_lead_and_nothing_more_goes_to_it():
    svc, db, _, clock = make()
    await say(svc, "Hi")   # its first message (Vera's was a media file): the chat and its lead exist
    later(clock, minutes=5)
    r = await say(svc, VERA)
    assert r.get("reply") is None
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": f"{PID}:{BUYER}"})
    assert conv["opted_out"] and conv["not_a_lead"]["reason"] == "promotion" and not conv["needs_human"]
    lead = await db.get_collection("contacts").find_one({"_id": conv["lead_id"]})
    assert lead["not_a_lead"]["reason"] == "promotion" and lead["whatsapp"]["opted_out"]
    [alert] = [n for n in db.get_collection("notifications").docs if n["kind"] == "whatsapp_auto_sender"]
    assert "sent a sales pitch" in alert["summary"] and "blocked, and not a lead" in alert["summary"]
    later(clock, minutes=5)
    r = await say(svc, "Hello? Interested?")
    assert r.get("reply") is None   # silent from now on, as after STOP


async def test_a_pitch_as_the_first_message_never_becomes_a_lead():
    svc, db, _, _ = make()
    r = await say(svc, VERA)
    assert r.get("reply") is None
    assert db.get_collection("contacts").docs == []
