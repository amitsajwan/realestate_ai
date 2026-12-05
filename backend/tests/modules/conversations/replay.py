"""Replays of real WhatsApp and website chats from 28 Nov to 5 Dec 2026 (review of 5 Dec), anonymised: names, numbers and wording
that could identify a person are changed; what made the bot go wrong is kept. Shared fixtures for the replay tests."""
from app.modules.whatsapp import lang as L  # noqa: F401  (tests read the language tables through here)

from ..whatsapp.helpers import BUYER, PID, later, make, say  # noqa: F401

GUIDE_PLANS = {"_id": "cal-uk-plans", "slug": "upper-kharadi-floor-plan-check", "title": "Floor plan check before you book in Upper Kharadi",
               "caption": "Floor plan check before you book in Upper Kharadi", "status": "published",
               "page_url": "https://avasetu.test/guides/upper-kharadi",
               "reply_facts": ["Ask for the carpet area of each room in writing before you book.",
                               "Check that the balcony is counted separately from the carpet area."],
               "creative": {"audience": "buyers"}}


async def conv_of(db, pid=PID, wa=BUYER):
    return await db.get_collection("whatsapp_conversations").find_one({"_id": f"{pid}:{wa}"})


def bot_texts(conv):
    return [m["text"] for m in conv["messages"] if m["role"] == "bot"]
