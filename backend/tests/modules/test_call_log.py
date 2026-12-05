"""A call logged on a lead (Studio home's call list and the lead screen): what it does to the stage and the follow-up date."""
from datetime import timedelta

import pytest

from app.modules.tracking.schemas import StageUpdate

from .reverse_helpers import add_lead, make

pytestmark = pytest.mark.asyncio


async def _due(db, cid):
    return (await db.get_collection("contacts").find_one({"_id": cid}))["follow_up_due_at"]


async def test_an_answered_call_on_an_overdue_follow_up_moves_the_follow_up_on():
    svc, db, clock = await make()
    await add_lead(db, clock, "B1", stage="contacted", follow_up_due_at=clock() - timedelta(days=3))
    await svc.update_stage("A1", "B1", StageUpdate(call="answered", note="test note"))
    assert await _due(db, "B1") == clock() + timedelta(days=2)


async def test_an_answered_call_keeps_a_follow_up_that_is_still_ahead():
    svc, db, clock = await make()
    ahead = clock() + timedelta(days=5)
    await add_lead(db, clock, "B1", stage="contacted", follow_up_due_at=ahead)
    await svc.update_stage("A1", "B1", StageUpdate(call="answered", note="test note"))
    assert await _due(db, "B1") == ahead


async def test_an_answered_call_on_a_new_lead_makes_it_contacted_with_a_follow_up():
    svc, db, clock = await make()
    await add_lead(db, clock, "B1")
    out = await svc.update_stage("A1", "B1", StageUpdate(call="answered", note="test note"))
    assert out["stage"] == "contacted" and await _due(db, "B1") == clock() + timedelta(days=2)


async def test_no_answer_tries_again_tomorrow_even_when_overdue():
    svc, db, clock = await make()
    await add_lead(db, clock, "B1", stage="contacted", follow_up_due_at=clock() - timedelta(days=3))
    await svc.update_stage("A1", "B1", StageUpdate(call="no_answer", note="test note"))
    assert await _due(db, "B1") == clock() + timedelta(days=1)


async def test_a_date_given_with_the_call_wins():
    svc, db, clock = await make()
    await add_lead(db, clock, "B1", stage="contacted", follow_up_due_at=clock() - timedelta(days=3))
    when = clock() + timedelta(days=7)
    await svc.update_stage("A1", "B1", StageUpdate(call="answered", follow_up_at=when, note="test note"))
    assert await _due(db, "B1") == when


async def test_a_logged_call_and_note_keep_who_logged_them():
    svc, db, clock = await make()
    await add_lead(db, clock, "B1", stage="new")
    await svc.update_stage("A1", "B1", StageUpdate(call="no_answer", note="Rang twice"))
    lead = await db.get_collection("contacts").find_one({"_id": "B1"})
    assert lead["calls"][-1]["by"] == "A1" and lead["notes"][-1]["by"] == "A1"


async def test_a_status_change_keeps_who_made_it_and_why():
    svc, db, clock = await make()
    await add_lead(db, clock, "B1", stage="new")
    await svc.update_stage("A1", "B1", StageUpdate(call="answered", note="test note"))
    await svc.update_stage("A1", "B1", StageUpdate(stage="site_visit", note="test note"))
    ch = (await db.get_collection("contacts").find_one({"_id": "B1"}))["stage_changes"]
    assert [(c["from"], c["to"], c["by"], c["why"]) for c in ch] == [("new", "contacted", "A1", "call logged"), ("contacted", "site_visit", "A1", None)]


def test_a_call_or_status_change_without_a_note_is_refused():
    # 5 Dec 2026: one "No answer" tapped by mistake read as "Person called" and "Contacted" on a buyer nobody had called
    for bad in ({"call": "no_answer"}, {"stage": "contacted"}, {"stage": "site_visit", "note": "   "}):
        with pytest.raises(ValueError):
            StageUpdate(**bad)
    assert StageUpdate(stage="won").stage == "won"   # Won and Lost write their note from the sheet


async def test_the_note_is_kept_on_the_call_and_on_the_status_change():
    svc, db, clock = await make()
    await add_lead(db, clock, "B1", stage="new")
    await svc.update_stage("A1", "B1", StageUpdate(call="no_answer", note="Rang twice, switched off"))
    lead = await db.get_collection("contacts").find_one({"_id": "B1"})
    assert lead["calls"][-1]["note"] == "Rang twice, switched off"
    assert lead["stage_changes"][-1]["note"] == "Rang twice, switched off"


async def test_won_and_lost_without_a_note_write_one_from_the_outcome():
    from app.modules.tracking.schemas import OutcomeIn
    svc, db, clock = await make()
    await add_lead(db, clock, "B1", stage="contacted")
    await add_lead(db, clock, "B2", stage="contacted")
    await svc.update_stage("A1", "B1", StageUpdate(stage="lost", outcome=OutcomeIn(lost_reason="bought_elsewhere")))
    await svc.update_stage("A1", "B2", StageUpdate(stage="won"))
    b1 = await db.get_collection("contacts").find_one({"_id": "B1"})
    b2 = await db.get_collection("contacts").find_one({"_id": "B2"})
    assert b1["notes"][-1]["text"] == "Marked lost: bought elsewhere" and b1["stage_changes"][-1]["note"] == "Marked lost: bought elsewhere"
    assert b2["notes"][-1]["text"] == "Marked won"
