"""Who did what on a lead (docs/plan/studio-crm.md step 6; studio-roles.md "Not done yet": what presales did was recorded under the
house account, so who called which buyer could not be told apart from the owner)."""
from bson import ObjectId
import pytest

from app.modules.onboarding import roles
from app.modules.tracking.schemas import StageUpdate

from .test_act_now_tasks import plans
from .test_lead_clock import NOW, OWNER, lead, make
from .test_tracking import hand, make as make_tracking

pytestmark = pytest.mark.asyncio
PRIYA = ObjectId("65a000000000000000000001")


async def add_priya(db):
    await db.get_collection("users").insert_one({"_id": PRIYA, "first_name": "Priya", "last_name": "Shah", "phone": "+919800000011",
                                                 "studio_role": "presales"})


async def test_names_come_from_the_account_or_the_last_digits_of_its_number():
    svc, db, _ = await make_tracking()
    await add_priya(db)
    await db.get_collection("users").insert_one({"_id": ObjectId("65a000000000000000000002"), "phone": "+919800004321"})
    got = await roles.names(db, [str(PRIYA), "65a000000000000000000002", "not-an-account", None])
    assert got == {str(PRIYA): "Priya Shah", "65a000000000000000000002": "…4321"}
    assert await roles.names(db, []) == {}


async def test_a_note_call_and_stage_change_by_presales_on_the_house_lead_are_theirs():
    svc, db, _ = await make_tracking()
    await add_priya(db)
    lead_id = (await svc.add_by_hand("A1", "A1", hand()))["id"]
    await svc.update_stage("A1", lead_id, StageUpdate(call="answered", note="Wants a Sunday visit"), by=str(PRIYA))
    doc = await db.get_collection("contacts").find_one({"_id": lead_id})
    assert doc["notes"][-1]["by"] == doc["calls"][-1]["by"] == doc["stage_changes"][-1]["by"] == str(PRIYA)
    detail = await svc.lead_detail("A1", lead_id)
    assert detail["notes"][-1]["by_name"] == "Priya Shah"


async def test_without_a_person_the_account_is_recorded_as_before():
    svc, db, _ = await make_tracking()
    lead_id = (await svc.add_by_hand("A1", "A1", hand()))["id"]
    await svc.update_stage("A1", lead_id, StageUpdate(note="Called, busy"))
    doc = await db.get_collection("contacts").find_one({"_id": lead_id})
    assert doc["notes"][-1]["by"] == "A1"
    assert (await svc.lead_detail("A1", lead_id))["notes"][-1]["by_name"] == "rahul"   # the agent page's name


async def test_presales_logging_a_call_from_act_now_is_named_on_the_call_and_the_timeline():
    db, desk, _, _ = await make(lead())
    await add_priya(db)
    await desk.sync()
    await desk.outcome(OWNER, "L1", "spoke_interested", "Wants 2 BHK", person=str(PRIYA))
    doc = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert doc["calls"][-1]["by"] == str(PRIYA)
    clock = await db.get_collection("lead_clocks").find_one({"_id": "L1"})
    assert clock["steps"][-1]["by"] == str(PRIYA)
    assert (await desk._names([str(PRIYA)]))[str(PRIYA)] == "Priya Shah"


async def test_mark_done_from_act_now_records_the_person():
    db, desk, _, _ = await make(plans())
    await add_priya(db)
    await desk.request_done(OWNER, "P1", "Sent the plans", person=str(PRIYA))
    assert (await db.get_collection("lead_board_done").find_one({"_id": "P1"}))["by"] == str(PRIYA)
    assert (await db.get_collection("contacts").find_one({"_id": "P1"}))["notes"][-1]["by"] == str(PRIYA)
