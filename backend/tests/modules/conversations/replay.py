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


# a project page outside our eight areas, as the register holds it (the reviewed chat came from a Kamshet project's page)
FORISAQUA = {"_id": "P52100099999", "regno": "P52100099999", "name": "FORISAQUA", "promoter": "Forest Homes LLP", "pune_place": "kamshet",
             "pune_place_name": "Kamshet", "page_slug": "forisaqua-kamshet", "completion_now": "2028-12-31", "units_total": 120,
             "units_booked": 30}
PAGE_MSG = "Hi, please send today's price sheet and floor plans for Forisaqua (page forisaqua-kamshet)"


async def with_project(db, doc=None):
    from app.modules.newsroom.store import Store
    await Store(db).projects.insert_one(dict(doc or FORISAQUA))


async def conv_of(db, pid=PID, wa=BUYER):
    return await db.get_collection("whatsapp_conversations").find_one({"_id": f"{pid}:{wa}"})


def bot_texts(conv):
    return [m["text"] for m in conv["messages"] if m["role"] == "bot"]
