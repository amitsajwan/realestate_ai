from datetime import datetime, timedelta

import pytest

from app.modules.tracking import pipeline
from app.modules.tracking.schemas import StageUpdate

from .test_tracking import hand, make

NOW = datetime(2026, 12, 15, 12, 0)


def lead(stage, value=None, outcome=None, at=NOW):
    return {"stage": stage, "deal_value_inr": value, "outcome": outcome, "last_activity_at": at}


def row(out, stage):
    return next(r for r in out["stages"] if r["stage"] == stage)


def test_open_stages_add_up_only_the_values_agents_typed():
    out = pipeline.summary([lead("negotiating", 9_000_000), lead("negotiating"), lead("site_visit", 7_500_000), lead("new")], NOW)
    assert row(out, "negotiating") == {"stage": "negotiating", "count": 2, "value_inr": 9_000_000, "valued": 1}
    assert out["open"] == {"count": 4, "value_inr": 16_500_000, "valued": 2}
    assert [r["stage"] for r in out["stages"]] == ["new", "contacted", "site_visit", "negotiating", "won", "lost", "not_interested"]


def test_won_counts_deal_prices_and_lost_its_reasons_inside_thirty_days_only():
    recent, old = NOW - timedelta(days=3), NOW - timedelta(days=45)
    out = pipeline.summary([
        lead("won", 1, {"deal_price_inr": 8_200_000, "closed_at": recent}),
        lead("won", None, {"deal_price_inr": 6_000_000, "closed_at": old}),
        lead("won", None, {"closed_at": recent}),
        lead("lost", 5_000_000, {"lost_reason": "price", "closed_at": recent}),
        lead("lost", None, {"lost_reason": "price", "closed_at": recent}),
        lead("lost", None, {"lost_reason": "bought_elsewhere", "closed_at": recent}),
        lead("lost", None, None, at=old),
    ], NOW)
    assert row(out, "won") == {"stage": "won", "count": 2, "value_inr": 8_200_000, "valued": 1}
    assert row(out, "lost") == {"stage": "lost", "count": 3, "value_inr": 0, "valued": 0}
    assert out["top_lost_reason"] == "price" and out["open"]["count"] == 0


def test_a_deal_value_alone_is_a_valid_change_and_zero_clears_it():
    assert StageUpdate(deal_value_inr=9_000_000).deal_value_inr == 9_000_000
    assert StageUpdate(deal_value_inr=0).deal_value_inr == 0
    with pytest.raises(ValueError):
        StageUpdate(deal_value_inr=-1)


@pytest.mark.asyncio
async def test_the_board_totals_cover_every_lead_of_the_account_and_no_other():
    svc, db, clock = await make()
    a = await svc.add_by_hand("A1", "U7", hand())
    await svc.add_by_hand("A1", "U7", hand(phone="98220 11224"))
    await svc.add_by_hand("A2", "U8", hand(phone="98220 11225"))
    out = await svc.update_stage("A1", a["id"], StageUpdate(stage="negotiating", note="Wants 2% off", deal_value_inr=9_500_000))
    assert out["deal_value_inr"] == 9_500_000
    listed = {l["id"]: l["deal_value_inr"] for l in await svc.list_leads("A1")}
    assert listed[a["id"]] == 9_500_000 and sorted(listed.values(), key=str) == [9_500_000, None]
    totals = await svc.pipeline("A1")
    assert row(totals, "negotiating")["value_inr"] == 9_500_000 and row(totals, "new")["count"] == 1
    assert totals["open"]["count"] == 2
    await svc.update_stage("A1", a["id"], StageUpdate(deal_value_inr=0))
    assert row(await svc.pipeline("A1"), "negotiating") == {"stage": "negotiating", "count": 1, "value_inr": 0, "valued": 0}
