"""A buyer's first enquiry, from the website form or a first WhatsApp message, is a lead in every report that counts them.

16 to 18 Dec 2026 read 0 leads a day on lead-stats and Health after 3 to 6 a day. Production showed buyers simply stopped writing
(the webhook still ran, forms still saved), and these pin the code path so a real drop can be told from a counting one: each
enquiry goes in the way the site or WhatsApp sends it, and comes out as one lead in tracking.leadcount, the assistant's
lead-stats and the admin Health counts."""
from datetime import datetime, timedelta

import pytest

from app.modules.admin.service import AdminService
from app.modules.assistant import reads
from app.modules.tracking import leadcount
from app.modules.tracking.schemas import InquiryIn
from app.modules.tracking.service import TrackingService

from .fakes import FakeDb
from .whatsapp.helpers import BUYER, make as make_whatsapp, say

pytestmark = pytest.mark.asyncio

PAGE = "/pune/kharadi/gera-island-kharadi"
# the first messages a buyer sends: the project page's prefill before 17 Dec and after it (frontend lib/site/links.pageWhatsApp),
# the website chat's hand-off (chat/service.whatsapp_url), a typed ask, and a bare hello after a tap
FIRST_MESSAGES = [
    "Hi, I am looking at Gera Island (page gera-island-kharadi)",
    "Hi Avasetu, please send the price sheet and floor plans for Gera Island (all sizes). https://avasetu.in/pune/kharadi/gera-island-kharadi (page gera-island-kharadi)",
    "Hi Avasetu, I am interested in Gera Island. (chat 3f9a0c11)",
    "Need 2 BHK in Kharadi under 90 lakh, ready by 2027",
    "Hi",
]


async def form_service(now: datetime):
    db = FakeDb()
    await db.get_collection("agent_public_profiles").insert_one({"slug": "avasetu", "agent_id": "OWNER", "is_public": True})
    return TrackingService(db, now=lambda: now), db


def enquiry(**kw) -> InquiryIn:
    base = dict(agent_slug="avasetu", anon_id="anon-buyer-0001", name="Priya", phone="98765 43210", consent=True, path=PAGE,
                message="Please share the price sheet for Gera Island")
    base.update(kw)
    return InquiryIn(**base)


async def counted(db, now: datetime) -> dict:
    """What every report says about the contacts in `db`: leadcount, lead-stats' total and Health's leads today."""
    known = await leadcount.known_numbers(db)
    contacts = await db.get_collection("contacts").find({}).to_list(100)
    stats = await reads.lead_stats(db, ["OWNER"], now - timedelta(days=1), now)
    health = await AdminService(db, now=lambda: now).counts()
    return {"leads": [leadcount.is_lead(c, known) for c in contacts], "channels": [leadcount.channel_of(c) for c in contacts],
            "stats": stats["total"], "health_week": health["week"]["leads"]}


async def test_a_project_page_form_enquiry_is_one_lead_in_every_report():
    now = datetime(2026, 12, 17, 6, 0, 0)
    svc, db = await form_service(now)
    assert (await svc.capture_inquiry(enquiry()))["new_lead"] is True
    got = await counted(db, now)
    assert got == {"leads": [True], "channels": ["form"], "stats": 1, "health_week": 1}


async def test_a_call_back_request_with_only_a_number_is_one_lead_in_every_report():
    now = datetime(2026, 12, 17, 6, 0, 0)
    svc, db = await form_service(now)
    await svc.capture_inquiry(enquiry(name="", callback=True, message=None, callback_time="Evening"))
    got = await counted(db, now)
    assert got["leads"] == [True] and got["stats"] == 1 and got["health_week"] == 1


@pytest.mark.parametrize("text", FIRST_MESSAGES)
async def test_a_buyers_first_whatsapp_message_is_one_lead_in_every_report(text):
    svc, db, _, clock = make_whatsapp()
    await say(svc, text)
    got = await counted(db, clock["now"])
    whatsapp = [c for c in await db.get_collection("contacts").find({}).to_list(10) if BUYER in (c.get("phone") or "")]
    assert len(whatsapp) == 1, got
    assert got["leads"] == [True] and got["channels"] == ["whatsapp"], got
    assert got["stats"] == 1 and got["health_week"] == 1, got
