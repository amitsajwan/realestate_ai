"""A warm buyer back on a project page tells whoever works them, at most once a day (tracking/comeback.py)."""
from datetime import timedelta

import pytest

from app.modules.tracking import service as tracking_service
from app.modules.tracking.schemas import EventIn

from ..reverse_helpers import add_lead
from .helpers import make

pytestmark = pytest.mark.asyncio
PAGE = "/pune/kharadi/godrej-ivara"
PHONE = "Mozilla/5.0 (Linux; Android 14) Chrome/131.0 Mobile"


@pytest.fixture
async def site(monkeypatch):
    svc, db, clock = await make()
    told = []

    async def tell(_db, who, kind, text, ref, now):
        told.append((who, kind, text, ref))
    monkeypatch.setattr(tracking_service, "_tell", tell)
    slug = (await db.get_collection("agent_public_profiles").find_one({"agent_id": "A1"}))["slug"]

    async def buyer(**kw):
        await add_lead(db, clock, "B1", stage="contacted", base=60, last_activity_days_ago=1)
        await db.get_collection("contacts").update_one({"_id": "B1"}, {"$set": {"anon_ids": ["anon-12345"], **kw}})

    async def looks(path=PAGE, **kw):
        await svc.track_event(EventIn(agent_slug=slug, anon_id="anon-12345", type="page_view", path=path, **kw), PHONE)
    return buyer, looks, told, clock


async def test_a_warm_buyer_back_after_a_day_tells_who_works_them_once(site):
    buyer, looks, told, _ = site
    await buyer()
    await looks()
    await looks()
    assert [(w, k) for w, k, _, _ in told] == [("A1", "buyer_back")]
    assert "Godrej Ivara" in told[0][2] and told[0][3]["lead_id"] == "B1"


async def test_the_agent_the_house_gave_them_to_hears_it(site):
    buyer, looks, told, _ = site
    await buyer(agent_id="A9", passed_by="A1")
    await looks()
    assert told[0][0] == "A9"


@pytest.mark.parametrize("why, lead, view", [
    ("closed", {"stage": "not_interested"}, {}), ("cold", {"score_base": 0}, {}),
    ("our own browsing", {}, {"staff": True}), ("not a project page", {}, {"path": "/news"}),
])
async def test_nothing_is_said_when(site, why, lead, view):
    buyer, looks, told, _ = site
    await buyer(**lead)
    await looks(**view)
    assert told == [], why


async def test_a_day_later_it_is_said_again_but_not_within_the_same_visit(site):
    buyer, looks, told, clock = site
    await buyer()
    await looks()
    clock.t += timedelta(hours=2)
    await looks()
    clock.t += timedelta(hours=25)
    await looks()
    assert len(told) == 2
