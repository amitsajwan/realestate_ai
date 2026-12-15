"""Studio's Import buyers (docs/plan/studio-crm.md step 2): an agent's existing buyers from a pasted list or a CSV."""
from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.modules.inbox import clock as ck
from app.modules.tracking import leadcount
from app.modules.tracking.schemas import ImportIn, ImportRow

from .test_tracking import inquiry, make

pytestmark = pytest.mark.asyncio


def body(*rows, **kw):
    base = dict(rows=[ImportRow(**r) for r in rows], consent=True)
    base.update(kw)
    return ImportIn(**base)


async def test_the_preview_says_what_happens_to_each_row_and_saves_nothing():
    svc, db, _ = await make()
    await svc.capture_inquiry(inquiry(name="Amit Joshi", phone="98765 43210"))
    out = await svc.import_buyers("A1", "U7", body(
        {"name": "Sunita Kulkarni", "phone": "098220-11223"},
        {"name": "Amit J", "phone": "+91 98765 43210"},
        {"name": "Sunita K (again)", "phone": "9822011223"},
        {"name": "Ravi", "phone": "12345"},
        {"name": "", "phone": "9822099887"},
    ))
    assert [r["status"] for r in out["rows"]] == ["add", "exists", "repeat", "invalid", "invalid"]
    assert out["rows"][0]["phone"] == "+919822011223"
    assert out["rows"][1]["lead_name"] == "Amit Joshi" and out["rows"][1]["lead_id"]
    assert out["rows"][2]["reason"] == "Same number as row 1"
    assert out["rows"][3]["reason"] == "Not a 10-digit Indian mobile" and out["rows"][4]["reason"] == "No name"
    assert out["counts"] == {"add": 1, "exists": 1, "repeat": 1, "invalid": 2} and out["added"] == 0 and out["saved"] is False
    assert await db.get_collection("contacts").count_documents({}) == 1


async def test_saving_adds_only_the_new_buyers_with_their_consent_stage_and_requirement():
    svc, db, clock = await make()
    await svc.capture_inquiry(inquiry(name="Amit Joshi", phone="98765 43210"))
    out = await svc.import_buyers("A1", "U7", body(
        {"name": "Sunita  Kulkarni", "phone": "9822011223", "note": "Bought in Baner in 2023", "locality": "Wakad", "bhk": 3,
         "budget_max_inr": 15_000_000},
        {"name": "Amit J", "phone": "9876543210", "note": "would overwrite"},
        save=True, source="referral", stage="new"))
    assert out["added"] == 1 and out["saved"] is True
    new = await db.get_collection("contacts").find_one({"_id": out["rows"][0]["lead_id"]})
    assert (new["name"], new["stage"], new["source"], new["channel"], new["added_by"]) == ("Sunita Kulkarni", "new", "referral", "studio", "U7")
    assert new["imported_at"] == clock.t and new["consent"]["recorded_by"] == "U7"
    assert new["notes"] == [{"text": "Bought in Baner in 2023", "ts": clock.t, "stage": "new", "by": "U7"}]
    req = new["requirement"]
    assert (req["bhk"], req["budget_max_inr"], req["localities"]) == (3, 15_000_000, ["Wakad"])
    old = await db.get_collection("contacts").find_one({"phone": "+919876543210"})
    assert old["name"] == "Amit Joshi" and not any(n.get("text") == "would overwrite" for n in old.get("notes") or [])
    assert [l["id"] for l in await svc.list_leads("A1")].count(new["_id"]) == 1


async def test_another_agents_buyer_with_the_same_number_is_not_a_duplicate_here():
    svc, db, _ = await make()
    await svc.capture_inquiry(inquiry(agent_slug="priya", phone="9822011223"))
    out = await svc.import_buyers("A1", "U7", body({"name": "Sunita", "phone": "9822011223"}, save=True))
    assert out["rows"][0]["status"] == "add" and await db.get_collection("contacts").count_documents({}) == 2


async def test_imported_buyers_are_contacted_by_default_and_need_the_consent_tick_to_save():
    assert ImportIn(rows=[ImportRow(name="A B", phone="9822011223")]).stage == "contacted"
    ImportIn(rows=[ImportRow(name="A B", phone="9822011223")])   # a preview needs no tick
    with pytest.raises(ValidationError):
        ImportIn(rows=[ImportRow(name="A B", phone="9822011223")], save=True)
    with pytest.raises(ValidationError):
        ImportIn(rows=[ImportRow(name="A B", phone="9822011223")] * 501)


async def test_an_imported_buyer_starts_no_first_call_clock_and_is_not_a_lead_that_came_in():
    svc, db, clock = await make()
    out = await svc.import_buyers("A1", "U7", body({"name": "Sunita Kulkarni", "phone": "9822011223"}, save=True, stage="new"))
    doc = await db.get_collection("contacts").find_one({"_id": out["rows"][0]["lead_id"]})
    assert ck.start_of(doc, clock.t + timedelta(hours=3)) is None
    assert not leadcount.is_lead(doc)
    walk_in = {**doc, "imported_at": None}
    assert ck.start_of(walk_in, clock.t) is not None and leadcount.is_lead(walk_in)


async def test_todays_new_enquiries_leave_out_an_import():
    svc, _, _ = await make()
    await svc.capture_inquiry(inquiry(name="Amit Joshi", phone="98765 43210"))
    await svc.import_buyers("A1", "U7", body({"name": "Sunita Kulkarni", "phone": "9822011223"},
                                             {"name": "Ravi Patil", "phone": "9822011224"}, save=True))
    assert (await svc.today("A1"))["counts"]["new_enquiries_24h"] == 1
