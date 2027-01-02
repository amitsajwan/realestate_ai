"""A lead card says when the buyer was last active and on what, and marks them active while they are on the site (owner, 2026-12-19:
"Last seen. Is it important, can we show correct time, and may be active")."""
from datetime import timedelta

import pytest

from app.modules.tracking import live, seen

from ..reverse_helpers import add_lead, make

pytestmark = pytest.mark.asyncio


async def view(db, clock, lead, path, ago, last_seen_ago=None, **marks):
    ts = clock() - ago
    await db.get_collection("events").insert_one({
        "agent_id": "A1", "anon_id": f"anon-{lead}", "contact_id": lead, "type": "page_view", "path": path, "ts": ts,
        **({"last_seen": clock() - last_seen_ago} if last_seen_ago is not None else {}), **marks})


async def wrote(db, lead, phone_digits, ts, role="user"):
    await db.get_collection("whatsapp_conversations").insert_one({
        "_id": f"wa-{lead}-{ts.isoformat()}", "lead_id": lead, "wa_id": phone_digits, "messages": [{"role": role, "text": "hi", "ts": ts}]})


async def test_the_card_names_the_buyers_last_page_and_message_with_their_times():
    svc, db, clock = await make()
    await add_lead(db, clock, "L1", phone="98765 00001")
    await view(db, clock, "L1", "/pune/kothrud/alapshree-kothrud?src=google", timedelta(hours=16, minutes=20))
    await view(db, clock, "L1", "/pune/kothrud/elitas-kothrud", timedelta(hours=16), last_seen_ago=timedelta(hours=15, minutes=50))
    await wrote(db, "L1", "919876500001", clock() - timedelta(hours=16, minutes=30))
    await wrote(db, "L1", "919876500001", clock() - timedelta(hours=2), role="agent")   # ours: not the buyer being active
    buyer = {v["id"]: v["buyer"] for v in await svc.list_leads("A1")}["L1"]
    assert buyer == {"wrote_at": clock() - timedelta(hours=16, minutes=30), "wrote_on": "whatsapp",
                     "viewed_at": clock() - timedelta(hours=15, minutes=50), "page": "Elitas Kothrud", "active_now": False}
    assert (await svc.lead_detail("A1", "L1"))["buyer"] == buyer


async def test_the_list_says_when_the_buyer_last_did_something_a_message_included():
    svc, db, clock = await make()
    await add_lead(db, clock, "L1", phone="98765 00001", last_activity_days_ago=30)
    await add_lead(db, clock, "L2", phone="98765 00002", last_activity_days_ago=20)
    await wrote(db, "L1", "919876500001", clock() - timedelta(minutes=3))
    at = {v["id"]: v["buyer_at"] for v in await svc.list_leads("A1")}
    assert at == {"L1": clock() - timedelta(minutes=3), "L2": clock() - timedelta(days=20)}


async def test_a_buyer_whose_page_pinged_in_the_last_five_minutes_is_active_now():
    svc, db, clock = await make()
    await add_lead(db, clock, "L1", phone="98765 00001")
    await view(db, clock, "L1", "/pune/kothrud/alapshree-kothrud", timedelta(minutes=20), last_seen_ago=timedelta(minutes=1))
    buyer = (await svc.lead_detail("A1", "L1"))["buyer"]
    assert buyer["active_now"] is True and buyer["page"] == "Alapshree Kothrud"
    clock.advance(minutes=5, seconds=1)
    assert (await svc.lead_detail("A1", "L1"))["buyer"]["active_now"] is False


async def test_robots_link_checkers_and_studio_browsers_never_make_a_buyer_active():
    svc, db, clock = await make()
    await add_lead(db, clock, "L1", phone="98765 00001")
    await view(db, clock, "L1", "/pune/kothrud/alapshree-kothrud", timedelta(minutes=1), robot=True)   # Meta's link checker
    await view(db, clock, "L1", "/pune/kothrud/alapshree-kothrud", timedelta(minutes=1), staff=True)   # the agent's own browser
    assert (await svc.lead_detail("A1", "L1"))["buyer"] is None


async def test_a_lead_nobody_saw_write_or_read_has_no_buyer_line():
    svc, db, clock = await make()
    await add_lead(db, clock, "L1", phone="98765 00001")
    assert {v["id"]: v["buyer"] for v in await svc.list_leads("A1")}["L1"] is None


def test_active_now_is_the_same_window_as_right_now():
    assert seen.ACTIVE_WINDOW == live.NOW_WINDOW
    assert seen.VIEW_TYPES == live.VIEW_TYPES


def test_pages_are_named_as_a_person_reads_them():
    assert seen.page_name("/pune/kothrud/alapshree-kothrud?src=x#plans") == "Alapshree Kothrud"
    assert seen.page_name("/") == "Home page"
    assert seen.page_name(None) is None
