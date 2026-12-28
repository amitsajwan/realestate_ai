from datetime import datetime, timedelta

import pytest

from app.modules.areastats import upcoming
from app.modules.tracking import scoring
from app.modules.tracking import service as tracking_service
from app.modules.tracking.schemas import EventIn, InquiryIn, StageUpdate
from app.modules.tracking.service import TrackingError, TrackingService, is_bot

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio
BROWSER = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) AppleWebKit/605.1.15 Mobile Safari/604.1"


class Clock:
    def __init__(self):
        self.t = datetime(2026, 1, 1, 12, 0, 0)

    def __call__(self):
        return self.t

    def advance(self, **kw):
        self.t += timedelta(**kw)


async def make():
    db, clock = FakeDb(), Clock()
    profiles = db.get_collection("agent_public_profiles")
    await profiles.insert_one({"slug": "rahul", "agent_id": "A1", "is_public": True})
    await profiles.insert_one({"slug": "priya", "agent_id": "A2", "is_public": True})
    return TrackingService(db, now=clock), db, clock


def ev(type_, listing="L1", anon="anon-visitor-1", slug="rahul", **kw):
    return EventIn(agent_slug=slug, anon_id=anon, type=type_, listing_id=listing, **kw)


def inquiry(**kw):
    base = dict(agent_slug="rahul", anon_id="anon-visitor-1", name="Amit", phone="98765 43210",
                message="Is 2BHK available?", consent=True, listing_id="L1", source="whatsapp")
    base.update(kw)
    return InquiryIn(**base)


def test_bot_detection():
    assert is_bot(None) and is_bot("Googlebot/2.1") and is_bot("WhatsApp/2.23 A")
    assert not is_bot(BROWSER)


def test_scoring_rules():
    assert scoring.event_points("listing_view", 0) == 1
    assert scoring.event_points("listing_view", 1) == 3  # repeat view bonus
    assert scoring.event_points("listing_view", 5) == 0  # capped
    assert scoring.event_points("inquiry") == 25
    now = datetime(2026, 1, 20)
    assert scoring.score(40, now - timedelta(days=1), now) == 40
    assert scoring.score(40, now - timedelta(days=10), now) == 28
    assert scoring.score(40, now - timedelta(days=30), now) == 16
    assert [scoring.temperature(v) for v in (0, 15, 35)] == ["cold", "warm", "hot"]


async def test_events_ignored_for_bots_and_unknown_agents():
    svc, db, _ = await make()
    assert await svc.track_event(ev("listing_view"), "Googlebot") is False
    assert await svc.track_event(ev("listing_view"), BROWSER) is True
    with pytest.raises(TrackingError) as e:
        await svc.track_event(ev("listing_view", slug="ghost"), BROWSER)
    assert e.value.status_code == 404
    assert await db.get_collection("events").count_documents({}) == 1


async def test_event_rate_limit_per_visitor():
    svc, db, _ = await make()
    for _ in range(60):
        assert await svc.track_event(ev("page_view", listing=None), BROWSER)
    assert await svc.track_event(ev("page_view", listing=None), BROWSER) is False


async def test_anonymous_history_becomes_lead_timeline_and_score():
    svc, db, clock = await make()
    await svc.track_event(ev("listing_view"), BROWSER)            # 1
    clock.advance(minutes=5)
    await svc.track_event(ev("listing_view"), BROWSER)            # 3 (repeat)
    clock.advance(minutes=1)
    await svc.track_event(ev("whatsapp_click"), BROWSER)          # 10
    clock.advance(minutes=1)
    res = await svc.capture_inquiry(inquiry())                    # +25
    assert res == {"received": True, "new_lead": True}

    leads = await svc.list_leads("A1")
    assert len(leads) == 1
    lead = leads[0]
    assert lead["phone"] == "+919876543210" and lead["stage"] == "new"
    assert lead["score"] == 1 + 3 + 10 + 25 and lead["temperature"] == "hot"

    detail = await svc.lead_detail("A1", lead["id"])
    assert [t["type"] for t in detail["timeline"]] == ["listing_view", "listing_view", "whatsapp_click", "inquiry"]
    assert detail["consent"]["purpose"]

    # after identification, new events from that browser attach to the lead
    clock.advance(hours=1)
    await svc.track_event(ev("call_click"), BROWSER)
    detail = await svc.lead_detail("A1", lead["id"])
    assert detail["timeline"][-1]["type"] == "call_click" and detail["score"] == 49


async def test_second_inquiry_same_phone_updates_same_lead():
    svc, db, _ = await make()
    await svc.capture_inquiry(inquiry())
    res = await svc.capture_inquiry(inquiry(anon_id="anon-visitor-2", message="Call me"))
    assert res["new_lead"] is False
    assert len(await svc.list_leads("A1")) == 1
    assert (await svc.list_leads("A1"))[0]["message"] == "Call me"


async def test_consent_is_required():
    svc, db, _ = await make()
    with pytest.raises(TrackingError):
        await svc.capture_inquiry(inquiry(consent=False))
    assert await db.get_collection("contacts").count_documents({}) == 0


async def test_agents_only_see_their_own_leads():
    svc, _, _ = await make()
    await svc.capture_inquiry(inquiry())
    await svc.capture_inquiry(inquiry(agent_slug="priya", anon_id="anon-visitor-9", phone="9123456780"))
    a1, a2 = await svc.list_leads("A1"), await svc.list_leads("A2")
    assert len(a1) == 1 and len(a2) == 1 and a1[0]["id"] != a2[0]["id"]
    with pytest.raises(TrackingError) as e:
        await svc.lead_detail("A2", a1[0]["id"])
    assert e.value.status_code == 404
    with pytest.raises(TrackingError):
        await svc.update_stage("A2", a1[0]["id"], StageUpdate(stage="won"))


async def test_stage_update_with_note_and_hottest_first():
    svc, _, clock = await make()
    await svc.capture_inquiry(inquiry(phone="9876543210", anon_id="anon-visitor-1"))
    clock.advance(minutes=1)
    await svc.track_event(ev("whatsapp_click", anon="anon-visitor-1"), BROWSER)
    await svc.capture_inquiry(inquiry(phone="9123456780", anon_id="anon-visitor-2", name="Sita"))
    leads = await svc.list_leads("A1")
    assert leads[0]["name"] == "Amit"  # higher score first
    out = await svc.update_stage("A1", leads[0]["id"], StageUpdate(stage="site_visit", note="Visit Sat 11am"))
    assert out["stage"] == "site_visit" and out["notes"][0]["text"] == "Visit Sat 11am"
    assert [l["id"] for l in await svc.list_leads("A1", stage="site_visit")] == [leads[0]["id"]]


async def test_an_enquiry_form_with_no_area_of_its_own_takes_the_area_page_read_just_before_it():
    # Shrenik (14 Dec 2026) read /pune/viman-nagar, tapped through to /enquire a second later, and his lead had no area
    svc, db, clock = await make()
    contacts = db.get_collection("contacts")
    assert await svc.track_event(ev("page_view", listing=None, path="/pune/kharadi"), BROWSER)
    clock.advance(minutes=3)
    assert await svc.track_event(ev("page_view", listing=None, path="/pune/viman-nagar"), BROWSER)
    clock.advance(seconds=2)
    assert await svc.track_event(ev("page_view", listing=None, path="/enquire"), BROWSER)
    clock.advance(seconds=25)
    await svc.capture_inquiry(inquiry(listing_id=None, message="About a home in Pune (from the enquiry page)", path="/enquire", bhk=2))
    req = (await contacts.find_one({"phone": "+919876543210"}))["requirement"]
    assert req["localities"] == ["Viman Nagar"] and req["bhk"] == 2
    # an area page read hours before is not this enquiry's
    clock.advance(hours=3)
    await svc.capture_inquiry(inquiry(listing_id=None, phone="98765 43211", message="Call me", path="/enquire"))
    assert not ((await contacts.find_one({"phone": "+919876543211"})).get("requirement") or {}).get("localities")


async def test_an_enquiry_on_a_project_or_area_page_is_about_that_area(monkeypatch):
    # Subhash (2026-10-30) asked for a visit on the 96 Arrcade, Kharadi page; his lead had no area, so our follow-up asked which part
    # of Pune he wanted
    from app.modules.tracking import service as tracking_service

    async def project_area(db, slug):
        return {"96-arrcade-kharadi": "Kharadi"}.get(slug)

    monkeypatch.setattr(tracking_service, "_project_area", project_area)
    svc, db, _ = await make()
    contacts = db.get_collection("contacts")
    await svc.capture_inquiry(inquiry(listing_id=None, message="About Site visit: 96 Arrcade (MahaRERA P52100078739)",
                                      path="/projects/96-arrcade-kharadi"))
    assert (await contacts.find_one({"phone": "+919876543210"}))["requirement"]["localities"] == ["Kharadi"]
    await svc.capture_inquiry(inquiry(listing_id=None, phone="98765 43211", message="Call me", path="/projects/area/upper-kharadi/2-bhk"))
    assert (await contacts.find_one({"phone": "+919876543211"}))["requirement"]["localities"] == ["Upper Kharadi"]
    # a place they name themselves wins over the page's
    await svc.capture_inquiry(inquiry(listing_id=None, phone="98765 43212", message="2bhk in Baner", path="/projects/96-arrcade-kharadi"))
    assert (await contacts.find_one({"phone": "+919876543212"}))["requirement"]["localities"] == ["Baner"]


def hand(**kw):
    from app.modules.tracking.schemas import HandLeadIn
    base = dict(name="Sunita Kulkarni", phone="98220 11223", source="walk_in", consent=True)
    base.update(kw)
    return HandLeadIn(**base)


def test_a_buyer_added_by_hand_needs_their_consent_and_a_name():
    with pytest.raises(ValueError):
        hand(consent=False)
    with pytest.raises(ValueError):
        hand(name=" A ")
    with pytest.raises(ValueError):
        hand(budget_min_inr=9_000_000, budget_max_inr=8_000_000)
    assert hand(phone="+91 98220-11223").phone == hand().phone


async def test_a_walk_in_added_by_hand_is_a_new_lead_with_what_they_said():
    svc, db, clock = await make()
    out = await svc.add_by_hand("A1", "U7", hand(note="Met at Baner site office", bhk=2, budget_min_inr=8_000_000,
                                                 budget_max_inr=9_500_000, timeline="1_3_months", locality="Baner"))
    assert out["created"] is True
    doc = await db.get_collection("contacts").find_one({"_id": out["id"]})
    assert doc["stage"] == "new" and doc["source"] == "walk_in" and doc["channel"] == "studio" and doc["added_by"] == "U7"
    assert doc["consent"]["recorded_by"] == "U7" and doc["consent"]["given_at"] == clock.t
    assert doc["notes"] == [{"text": "Met at Baner site office", "ts": clock.t, "stage": "new", "by": "U7"}]
    req = doc["requirement"]
    assert (req["bhk"], req["budget_max_inr"], req["timeline"], req["localities"]) == (2, 9_500_000, "1_3_months", ["Baner"])
    assert req["field_sources"]["budget"] == "stated"
    leads = await svc.list_leads("A1")
    assert [l["id"] for l in leads] == [out["id"]] and leads[0]["phone"] == doc["phone"]
    detail = await svc.lead_detail("A1", out["id"])
    assert detail["stage"] == "new"
    assert await svc.list_leads("A2") == []


async def test_a_number_already_on_the_account_is_not_added_twice_and_keeps_the_note():
    svc, db, clock = await make()
    await svc.capture_inquiry(inquiry(phone="98220 11223"))
    first = (await svc.list_leads("A1"))[0]
    clock.advance(hours=3)
    out = await svc.add_by_hand("A1", "U7", hand(note="Called my phone, wants a Sunday visit", locality="Wakad"))
    assert out == {"id": first["id"], "created": False}
    assert await db.get_collection("contacts").count_documents({}) == 1
    doc = await db.get_collection("contacts").find_one({"_id": first["id"]})
    assert doc["notes"][-1]["text"] == "Called my phone, wants a Sunday visit" and doc["source"] == "whatsapp"
    assert "Wakad" in doc["requirement"]["localities"] and doc["last_activity_at"] == clock.t


async def test_another_agents_buyer_with_the_same_number_stays_theirs():
    svc, db, _ = await make()
    await svc.capture_inquiry(inquiry(agent_slug="priya", phone="98220 11223"))
    out = await svc.add_by_hand("A1", "U7", hand())
    assert out["created"] is True
    assert await db.get_collection("contacts").count_documents({}) == 2


UNREGISTERED = {"slug": "esbee-wagholi", "name": "Esbee new project", "builder": "Esbee Realty", "area": "wagholi",
                "summary": "An upcoming project the builder has announced and MahaRERA has not registered yet.",
                "sources": [{"name": "Builder's blog", "read_on": "2026-10-23"}]}


async def test_no_enquiry_is_taken_for_a_project_maharera_has_not_registered(monkeypatch):
    monkeypatch.setattr(tracking_service, "_unregistered", upcoming.named_in)   # as app/wiring.py gives it
    svc, db, clock = await make()
    await upcoming.put(db, UNREGISTERED, clock())
    with pytest.raises(TrackingError, match="not registered with MahaRERA"):
        await svc.capture_inquiry(inquiry(message="About Esbee new project (upcoming, not yet MahaRERA registered): tell me when it registers"))
    assert not db.get_collection("contacts").docs
    assert (await svc.capture_inquiry(inquiry(message="About Esbee Azura")))["new_lead"] is True
