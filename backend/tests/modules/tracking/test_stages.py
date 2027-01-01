"""Lost and Not interested are two states (owner, 24 Dec 2026): what each means, who moves where, and the leads from before."""
from datetime import datetime

import pytest
from pydantic import ValidationError

from app.modules.tracking import botoff, stages
from app.modules.tracking.schemas import OutcomeIn, StageUpdate

from ..reverse_helpers import add_lead
from .helpers import make

pytestmark = pytest.mark.asyncio
NO = OutcomeIn(lost_reason="not_interested")
WROTE = datetime(2027, 1, 1, 10, 0)


async def one(stage="new", moves=()):
    svc, db, clock = await make()
    lead = await add_lead(db, clock, "B1", stage=stage)
    if moves:
        await db.get_collection("contacts").update_one({"_id": "B1"}, {"$set": {"stage_changes": [{"from": a, "to": b} for a, b in moves]}})
    return svc, db, lead


async def test_not_interested_is_a_state_of_its_own_and_never_counted_as_lost():
    svc, _, _ = await one("contacted")
    out = await svc.update_stage("A1", "B1", StageUpdate(stage="not_interested", outcome=OutcomeIn(lost_reason="bought_elsewhere")))
    assert out["stage"] == "not_interested" and out["outcome"]["result"] == "not_interested"
    assert out["notes"][-1]["text"] == "Marked not interested: bought elsewhere"
    assert out["contact"]["state"] == "closed"
    board = await svc.pipeline("A1")
    counts = {r["stage"]: r["count"] for r in board["stages"]}
    assert counts["not_interested"] == 1 and counts["lost"] == 0 and board["open"]["count"] == 0 and board["top_lost_reason"] is None
    results = (await svc.today("A1"))["results"]
    assert (results["deals_lost"], results["not_interested"]) == (0, 1)


@pytest.mark.parametrize("stage, moves, becomes", [
    ("contacted", (), "not_interested"),
    ("site_visit", (), "lost"),
    ("contacted", (("new", "site_visit"), ("site_visit", "contacted")), "lost"),   # visited once, then moved back
])
async def test_a_studio_from_before_still_sends_lost_not_interested_and_it_lands_in_the_right_state(stage, moves, becomes):
    svc, _, _ = await one(stage, moves)
    out = await svc.update_stage("A1", "B1", StageUpdate(stage="lost", outcome=NO))
    assert out["stage"] == becomes and out["outcome"]["result"] == becomes


def test_a_reason_belongs_to_its_state():
    StageUpdate(stage="not_interested", outcome=OutcomeIn(lost_reason="wrong_number"))
    for stage, reason in (("not_interested", "price"), ("lost", "wrong_number"), ("won", "price"), ("contacted", "price")):
        with pytest.raises(ValidationError):
            StageUpdate(stage=stage, note="x", outcome=OutcomeIn(lost_reason=reason))


async def test_leads_closed_before_are_split_once_and_the_ones_we_worked_on_stay_lost():
    _, db, clock = await make()
    contacts = db.get_collection("contacts")
    for cid, moves in (("called", [{"from": "contacted", "to": "lost"}]), ("visited", [{"from": "site_visit", "to": "lost"}])):
        await add_lead(db, clock, cid, stage="lost")
        await contacts.update_one({"_id": cid}, {"$set": {"stage_changes": moves, "outcome": {"result": "lost", "lost_reason": "not_interested"}}})
    await add_lead(db, clock, "price", stage="lost")
    await contacts.update_one({"_id": "price"}, {"$set": {"outcome": {"result": "lost", "lost_reason": "price"}}})
    assert await stages.split_lost(db) == 1
    assert await stages.split_lost(db) == 0
    now = {d["_id"]: d for d in await contacts.find({}).to_list(None)}
    assert {k: d["stage"] for k, d in now.items()} == {"called": "not_interested", "visited": "lost", "price": "lost"}
    assert now["called"]["outcome"]["result"] == "not_interested"


# ---- a closed buyer who writes again (owner, 1 Jan 2027) --------------------------------------------------------------------------
async def test_a_lost_or_not_interested_buyer_who_writes_again_is_new_with_the_move_kept():
    for closed in ("lost", "not_interested"):
        _, db, _ = await one(closed)
        await db.get_collection("contacts").update_one({"_id": "B1"}, {"$set": {"outcome": {"result": closed}}})
        assert await botoff.buyer_wrote(db, "B1", WROTE) is None
        lead = await db.get_collection("contacts").find_one({"_id": "B1"})
        assert (lead["stage"], lead["outcome"]) == ("new", None)
        assert lead["stage_changes"][-1] == {"from": closed, "to": "new", "at": WROTE, "by": None, "why": "they wrote again", "note": None}


@pytest.mark.parametrize("stage, extra", [
    ("won", {}), ("contacted", {}), ("lost", {"not_a_lead": {"reason": "wrong_number"}}),
    ("not_interested", {"whatsapp": {"opted_out": True}}), ("not_interested", {"dm": {"opted_out": True}})])
async def test_a_won_deal_a_wrong_number_and_a_buyer_who_said_stop_stay_as_they_are(stage, extra):
    _, db, _ = await one(stage)
    if extra:
        await db.get_collection("contacts").update_one({"_id": "B1"}, {"$set": extra})
    assert await stages.reopen(db, "B1", WROTE) is False
    assert (await db.get_collection("contacts").find_one({"_id": "B1"}))["stage"] == stage
