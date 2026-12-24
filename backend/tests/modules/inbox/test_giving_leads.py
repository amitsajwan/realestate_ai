"""Giving a lead to our own sales person, and pre-sales following it afterwards (the team, 25 Dec 2026: "pre sales need to see all the
leads even after assignment", "sales created is not able to see leads")."""
from datetime import datetime

import pytest

from app.modules.inbox.service import InboxError, InboxService
from app.modules.onboarding import roles
from app.modules.tracking.schemas import StageUpdate
from app.modules.tracking.service import TrackingError, TrackingService

from ..fakes import FakeDb

NOW = datetime(2026, 12, 25, 5, 0, 0)
HOUSE, PARTNER = "OWNER", "OWNER2"   # the house account presales work on, and another owner's login


@pytest.fixture(autouse=True)
def house():
    before = dict(roles._hooks)
    roles.configure(owner_ids=lambda: (HOUSE, PARTNER), house_id=lambda: HOUSE)
    yield
    roles._hooks.update(before)


async def desk():
    db = FakeDb()

    async def create(phone):
        await db.get_collection("users").insert_one({"_id": "sales1", "phone": phone, "is_active": True})
    await roles.add_member(db, "9876543210", "Riya Shah", "sales", HOUSE, NOW, create)
    leads = TrackingService(db, now=lambda: NOW)
    return db, leads, InboxService(db, None, now=lambda: NOW)


async def lead(db, _id, **over):
    await db.get_collection("contacts").insert_one({
        "_id": _id, "agent_id": HOUSE, "name": "Asha", "phone": "+91981111000" + _id[-1], "stage": "new", "source": "project",
        "created_at": NOW, "last_activity_at": NOW, "notes": [], "anon_ids": [], **over})


async def test_a_sales_person_just_added_can_be_given_a_lead_and_then_sees_it():
    db, leads, inbox = await desk()
    await lead(db, "L1")
    assert [(a["agent_id"], a["name"], a["sales"]) for a in await inbox.agents(HOUSE)] == [("sales1", "Riya Shah", True)]
    assert await leads.list_leads("sales1") == []
    done = await inbox.pass_lead(HOUSE, "L1", "sales1")
    assert done["passed_to"] == "Riya Shah"
    mine = await leads.list_leads("sales1")
    assert [x["id"] for x in mine] == ["L1"] and mine[0]["phone_locked"]          # the number still waits for an approval
    assert (await inbox.passed(HOUSE))[0]["agent_name"] == "Riya Shah"


async def test_a_switched_off_sales_person_and_presales_are_given_nothing():
    db, _, inbox = await desk()
    await lead(db, "L1")
    await db.get_collection("users").insert_one({"_id": "pre1", "phone": "+919800000001", "studio_role": "presales", "is_active": True})
    await roles.set_active(db, "sales1", False, HOUSE, NOW)
    assert await inbox.agents(HOUSE) == []
    for who in ("sales1", "pre1"):
        with pytest.raises(InboxError):
            await inbox.pass_lead(HOUSE, "L1", who)


async def test_presales_keep_seeing_a_lead_after_it_is_given_out_whichever_owner_login_gave_it():
    db, leads, inbox = await desk()
    await lead(db, "L1")
    await lead(db, "L2", agent_id="sales1", passed_by=PARTNER)
    await lead(db, "L3", agent_id="agentX")                                        # an agent's own buyer: never the house's
    await inbox.pass_lead(HOUSE, "L1", "sales1")
    seen = {x["id"]: x["holder"]["name"] for x in await leads.list_leads(HOUSE, passed=True)}
    assert seen == {"L1": "Riya Shah", "L2": "Riya Shah"}
    assert (await leads.pipeline(HOUSE, passed=True))["open"]["count"] == 2
    for i in seen:
        assert (await leads.lead_detail(HOUSE, i, watched=False))["passed_to"] == "Riya Shah"
        assert await inbox.for_lead(HOUSE, i) == []
    await leads.update_stage(HOUSE, "L2", StageUpdate(stage="contacted", note="Called them"), by="pre1", passed=True)
    assert (await db.get_collection("contacts").find_one({"_id": "L2"}))["stage"] == "contacted"
    with pytest.raises(TrackingError):
        await leads.lead_detail(HOUSE, "L3", watched=False)


async def test_an_agent_gets_no_wider_view_from_the_house_having_several_logins():
    db, leads, _ = await desk()
    await lead(db, "L1", agent_id="sales1", passed_by=PARTNER)
    assert await leads.list_leads("agentX", passed=True) == []
    with pytest.raises(TrackingError):
        await leads.lead_detail("agentX", "L1")


async def test_a_list_reaches_past_the_200_leads_touched_last():
    db, leads, _ = await desk()
    for i in range(230):
        await db.get_collection("contacts").insert_one({"_id": f"n{i}", "agent_id": HOUSE, "name": "A", "phone": None, "stage": "new",
                                                        "created_at": NOW, "last_activity_at": NOW, "notes": []})
    assert len(await leads.list_leads(HOUSE, limit=1000)) == 230
