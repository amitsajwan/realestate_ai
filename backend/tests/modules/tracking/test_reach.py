"""Studio's Dashboard numbers (tracking/reach.py) and how a visit went (tracking/visitresult.py)."""
from datetime import datetime, timedelta

import pytest

from app.modules.tracking import reach
from app.modules.tracking.schemas import StageUpdate, VisitIn

from ..reverse_helpers import add_lead
from .helpers import make

NOW = datetime(2026, 12, 24, 6)


def lead(stage="new", *moves, **kw):
    return {"stage": stage, "source": "google", "stage_changes": [{"from": a, "to": b} for a, b in moves], **kw}


def went(result, stopping=None):
    return {"visit_results": [{"result": result, "stopping": stopping, "at": NOW}]}


def test_a_lead_counts_by_the_furthest_it_got_even_when_it_was_lost():
    out = reach.report([lead(), lead("lost", ("negotiating", "lost")), lead("not_interested"), lead("won")], 30, 0, lambda d: None, lambda d: "Rahul")
    assert {s["stage"]: s["count"] for s in out["steps"]} == {"new": 4, "contacted": 3, "site_visit": 2, "negotiating": 2, "won": 1}


def test_a_visit_counts_once_they_went():
    assert not reach.visited(lead("site_visit"))                       # booked, not done yet
    assert not reach.visited(lead("negotiating", **went("missed")))    # did not come
    assert reach.visited(lead("site_visit", **went("liked")))
    assert reach.visited(lead("negotiating"))                          # moved on from the visit without saying how it went


def test_visits_that_turn_into_bookings_with_what_stops_the_rest():
    leads = [lead("won", **went("liked", "loan")), lead("site_visit", **went("liked", "price")), lead("lost", **went("not_for_me", "price")), lead()]
    row = reach.report(leads, 30, 0, lambda d: "Godrej Ivara", lambda d: "Rahul")["visits"]["project"]
    assert row == [{"name": "Godrej Ivara", "visits": 3, "liked": 2, "booked": 1, "stopping": "price"}]


@pytest.mark.parametrize("doc, temperature, wants", [
    (lead("contacted", contacted_at=NOW - timedelta(hours=49)), "warm", True),
    (lead("contacted", contacted_at=NOW - timedelta(hours=47)), "hot", False),
    (lead("contacted", contacted_at=NOW - timedelta(hours=49)), "cold", False),
    (lead("contacted", contacted_at=NOW - timedelta(hours=49), visit_at=NOW), "hot", False),
    (lead("not_interested", contacted_at=NOW - timedelta(hours=49)), "hot", False),
])
def test_interested_with_no_visit_booked_after_two_days(doc, temperature, wants):
    assert reach.wants_visit(doc, temperature, NOW) is wants


@pytest.mark.asyncio
async def test_the_answer_after_a_visit_is_on_the_lead_with_the_buyers_own():
    svc, db, clock = await make()
    await add_lead(db, clock, "B1", stage="site_visit")
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "c", "lead_id": "B1", "messages": [], "data": {"visit_feedback": "liked"}})
    out = await svc.update_stage("A1", "B1", StageUpdate(visit=VisitIn(result="thinking", stopping="price")), by="A1")
    assert (out["visit"]["result"], out["visit"]["stopping"], out["visit_said"]) == ("thinking", "price", "liked")
    assert out["notes"][-1]["text"] == "Site visit: is thinking about it. What is stopping them: the price"


@pytest.mark.asyncio
async def test_the_dashboard_reads_only_the_sales_persons_leads_for_them():
    svc, db, clock = await make()
    for cid, to in (("B1", "S1"), ("B2", None)):
        await add_lead(db, clock, cid, stage="site_visit", phone=f"+91980000000{cid[1]}", source="google")
        await db.get_collection("contacts").update_one({"_id": cid}, {"$set": {"assigned_to": to, "visit_results": went("liked")["visit_results"]}})
    assert (await svc.reach("A1", 30))["steps"][0]["count"] == 2
    mine = await svc.reach("A1", 30, only="S1")
    assert mine["steps"][0]["count"] == 1 and mine["visits"]["source"] == [{"name": "google", "visits": 1, "liked": 1, "booked": 0, "stopping": None}]
