"""The follow-up time a person picks on a lead and the one alert when it comes (inbox/reminders.py, docs/plan/agent-teams.md)."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.modules.inbox import clockloop, reminders
from app.modules.notifications import push
from app.modules.onboarding import roles
from app.modules.tracking import due, merging
from app.modules.tracking.schemas import OutcomeIn, StageUpdate
from app.modules.tracking.service import TrackingError, TrackingService
from tests.modules.fakes import FakeDb
from tests.modules.test_lead_clock import make

NOW = datetime(2026, 12, 22, 9, 0)      # 2:30 pm IST
SIX = datetime(2026, 12, 22, 12, 30)    # 6 pm IST
AGENT, SALES, HOUSE, PRE = "A1", "S1", "HOUSE", "PRE"


@pytest.fixture(autouse=True)
def house():
    before = dict(roles._hooks)
    roles.configure(owner_ids=lambda: (HOUSE,), house_id=lambda: HOUSE)
    yield
    roles._hooks.update(before)


def lead(**kw):
    return {"_id": "L1", "agent_id": AGENT, "name": "Asha Kale", "phone": "+919822012345", "stage": "contacted", "created_at": NOW,
            "last_activity_at": NOW, "notes": [], "score_base": 10, **kw}


def rem(at=SIX, by=AGENT, **kw):
    return {"at": at, "by": by, "set_at": NOW, "alerted_at": None, **kw}


async def db_with(*leads):
    db = FakeDb()
    for x in leads:
        await db.get_collection("contacts").insert_one(x)
    await db.get_collection("users").insert_one({"_id": PRE, "studio_role": "presales", "first_name": "Priya"})
    return db


def svc(db, now=NOW):
    return TrackingService(db, now=lambda: now, geo=lambda ip: None)


async def stored(db, lead_id="L1"):
    return await db.get_collection("contacts").find_one({"_id": lead_id})


async def rows(db):
    return await db.get_collection("notifications").find({}).to_list(100)


# ---- setting it ----------------------------------------------------------------------------------------------------------------------
async def test_setting_a_reminder_sets_the_follow_up_too_and_says_who_set_it():
    db = await db_with(lead())
    out = await svc(db).update_stage(AGENT, "L1", StageUpdate(reminder_at=SIX), by="P9")
    doc = await stored(db)
    assert doc["reminder"] == {"at": SIX, "by": "P9", "set_at": NOW, "alerted_at": None}
    assert doc["follow_up_due_at"] == SIX and out["reminder_at"] == SIX and out["follow_up"]["due_at"] == SIX
    assert (await svc(db).list_leads(AGENT))[0]["reminder_at"] == SIX


def test_a_time_with_a_zone_is_kept_as_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    assert StageUpdate(reminder_at=datetime(2026, 12, 22, 18, 0, tzinfo=ist)).reminder_at == SIX
    assert StageUpdate.model_validate({"reminder_at": "2026-12-22T18:00:00+05:30"}).reminder_at == SIX
    with pytest.raises(ValidationError):
        StageUpdate.model_validate({"reminder_at": "0001-01-01T00:00:00+05:30"})


async def test_null_takes_the_reminder_off_and_leaving_it_out_does_not():
    db = await db_with(lead(reminder=rem(), follow_up_due_at=SIX))
    await svc(db).update_stage(AGENT, "L1", StageUpdate(note="Asked for the plan"))
    assert (await stored(db))["reminder"]["at"] == SIX
    out = await svc(db).update_stage(AGENT, "L1", StageUpdate.model_validate({"reminder_at": None}))
    doc = await stored(db)
    assert "reminder" not in doc and "follow_up_due_at" not in doc and out["reminder_at"] is None
    with pytest.raises(ValidationError):
        StageUpdate()


async def test_taking_it_off_keeps_a_follow_up_date_that_came_from_elsewhere():
    db = await db_with(lead(reminder=rem(), follow_up_due_at=NOW))
    await svc(db).update_stage(AGENT, "L1", StageUpdate(reminder_at=None))
    assert (await stored(db))["follow_up_due_at"] == NOW


@pytest.mark.parametrize("at", [NOW, NOW - timedelta(minutes=1), NOW + timedelta(days=400)])
async def test_a_past_time_or_one_over_a_year_away_is_refused(at):
    db = await db_with(lead())
    with pytest.raises(TrackingError) as e:
        await svc(db).update_stage(AGENT, "L1", StageUpdate(reminder_at=at))
    assert e.value.status_code == 422 and "reminder" not in await stored(db)


@pytest.mark.parametrize("u", [StageUpdate(stage="won"), StageUpdate(stage="lost", outcome=OutcomeIn(lost_reason="not_interested")),
                               StageUpdate(stage="lost", reminder_at=SIX)])
async def test_closing_the_lead_clears_it(u):
    db = await db_with(lead(reminder=rem()))
    await svc(db).update_stage(AGENT, "L1", u)
    assert "reminder" not in await stored(db)


async def test_a_closed_lead_takes_a_reminder_only_when_it_is_opened_again():
    db = await db_with(lead(stage="lost"))
    with pytest.raises(TrackingError):
        await svc(db).update_stage(AGENT, "L1", StageUpdate(reminder_at=SIX))
    await svc(db).update_stage(AGENT, "L1", StageUpdate(stage="contacted", note="Called back", reminder_at=SIX))
    assert (await stored(db))["follow_up_due_at"] == SIX


@pytest.mark.parametrize("u", [StageUpdate(call="no_answer", note="Rang out"),
                               StageUpdate(call="no_answer", note="Rang out", follow_up_at=NOW + timedelta(hours=2)),
                               StageUpdate(stage="contacted", note="Wrote to them")])
async def test_what_the_system_works_out_never_pulls_the_follow_up_away_from_a_reminder_ahead(u):
    later = NOW + timedelta(days=5)
    db = await db_with(lead(stage="new", reminder=rem(later), follow_up_due_at=later))
    await svc(db).update_stage(AGENT, "L1", u)
    doc = await stored(db)
    assert doc["follow_up_due_at"] == later and doc["reminder"] == rem(later)


async def test_a_no_answer_after_the_reminder_rang_is_tried_again_tomorrow():
    db = await db_with(lead(reminder=rem(NOW - timedelta(hours=1), alerted_at=NOW), follow_up_due_at=NOW - timedelta(hours=1)))
    out = await svc(db).update_stage(AGENT, "L1", StageUpdate(call="no_answer", note="Rang out"))
    assert out["follow_up"]["due_at"] == NOW + timedelta(days=1) and out["reminder_at"] is None


async def test_no_answer_on_act_now_keeps_the_time_the_person_picked():
    from tests.modules.test_lead_clock import AGENT as HOLDER, NOW as T, lead as desk_lead
    at = T + timedelta(days=3)
    db, desk, _, _ = await make(desk_lead(agent_id=HOLDER, reminder=rem(at), follow_up_due_at=at))
    await desk.outcome(HOLDER, "L1", "no_answer")
    doc = await stored(db)
    assert doc["follow_up_due_at"] == at and "follow-up 9 Dec" in doc["notes"][-1]["text"] and "try again" not in doc["notes"][-1]["text"]


async def test_the_systems_own_due_date_never_changes_the_reminder():
    db = await db_with(lead(reminder=rem(), follow_up_due_at=SIX))
    await due.followup_due(db, "L1", NOW, "A buyer is waiting")
    doc = await stored(db)
    assert doc["follow_up_due_at"] == NOW and doc["reminder"] == rem()


def test_a_merged_lead_keeps_the_sooner_reminder_still_to_ring():
    rung = rem(NOW - timedelta(days=1), alerted_at=NOW)
    keep, other = lead(reminder=rung), lead(_id="L2", reminder=rem())
    assert merging.combine(keep, other, NOW, AGENT)["reminder"]["at"] == SIX
    assert "reminder" not in merging.combine(lead(), lead(_id="L2", reminder=rung), NOW, AGENT)


# ---- ringing it ----------------------------------------------------------------------------------------------------------------------
async def test_it_rings_once_when_the_time_comes_and_not_before():
    db = await db_with(lead(reminder=rem(), notes=[{"text": "Wants a 2 BHK, call after 6", "ts": NOW, "by": AGENT}]))
    assert await reminders.ring_due(db, SIX - timedelta(seconds=1)) == {"rung": 0, "skipped": 0, "failed": 0}
    assert (await reminders.ring_due(db, SIX))["rung"] == 1
    assert (await reminders.ring_due(db, SIX + timedelta(minutes=1)))["rung"] == 0
    (row,) = await rows(db)
    assert (row["agent_id"], row["kind"]) == (AGENT, "followup_due")
    assert row["summary"] == "Time to follow up with Asha Kale. Last note: Wants a 2 BHK, call after 6"
    assert (await svc(db, SIX).list_leads(AGENT))[0]["reminder_at"] is None


async def test_two_workers_in_the_same_minute_ring_it_once():
    db = await db_with(lead(reminder=rem()))
    both = [await due.due_reminders(db, SIX) for _ in range(2)]
    assert all(both)
    got = [await due.claim_reminder(db, "L1", SIX, SIX) for _ in both]
    assert [bool(x) for x in got] == [True, False]
    db = await db_with(lead(reminder=rem()))
    out = await asyncio.gather(*(reminders.ring_due(db, SIX) for _ in range(2)))
    assert sum(o["rung"] for o in out) == 1 and len(await rows(db)) == 1


async def test_a_time_changed_after_it_was_read_still_rings_at_the_new_time(monkeypatch):
    db = await db_with(lead(reminder=rem()))
    real, new = due.due_reminders, SIX + timedelta(hours=1)

    async def read_then_changed(*a, **kw):
        got = await real(*a, **kw)
        await svc(db, SIX).update_stage(AGENT, "L1", StageUpdate(reminder_at=new))
        return got
    monkeypatch.setattr(due, "due_reminders", read_then_changed)
    assert (await reminders.ring_due(db, SIX))["rung"] == 0
    monkeypatch.setattr(due, "due_reminders", real)
    assert (await reminders.ring_due(db, new))["rung"] == 1


async def test_a_new_reminder_after_one_that_rang_rings_too():
    db = await db_with(lead(reminder=rem()))
    await reminders.ring_due(db, SIX)
    again = SIX + timedelta(days=1)
    await svc(db, SIX).update_stage(AGENT, "L1", StageUpdate(reminder_at=again))
    assert (await reminders.ring_due(db, again))["rung"] == 1 and len(await rows(db)) == 2


async def test_a_closed_lead_and_a_stale_reminder_are_marked_and_nobody_is_told():
    db = await db_with(lead(stage="lost", reminder=rem()), lead(_id="L2", reminder=rem(), follow_up_due_at=SIX),
                       lead(_id="L3", reminder=rem(SIX + timedelta(hours=1))))
    late = SIX + timedelta(hours=6, minutes=1)
    assert await reminders.ring_due(db, late) == {"rung": 1, "skipped": 2, "failed": 0}   # L3 is 5 hours late: still worth a ring
    assert [r["ref"]["lead_id"] for r in await rows(db)] == ["L3"]
    assert (await stored(db))["reminder"]["skipped"] == "closed" and (await stored(db, "L2"))["reminder"]["skipped"] == "late"
    today = await svc(db, late).today(AGENT)
    assert [(f["id"], f["overdue"]) for f in today["follow_ups"]] == [("L2", True)]


async def test_no_phone_number_reaches_an_alert():
    note = "x" * 100 + " her other number is +91 98220 12345, call there"
    db = await db_with(lead(name="98220 12345", reminder=rem(), notes=[{"text": note, "ts": NOW, "by": AGENT}]))
    await reminders.ring_due(db, SIX)
    text = (await rows(db))[0]["summary"]
    assert "a buyer" in text and "[number hidden]" in text and "982" not in text


async def test_the_person_working_the_lead_is_told_in_the_right_chair():
    db = await db_with(lead(assigned_to=SALES, reminder=rem(by=AGENT)))
    await reminders.ring_due(db, SIX)
    (row,) = await rows(db)
    assert row["agent_id"] == SALES
    assert push.open_url(row["ref"]) == f"/studio/leads/L1?team={AGENT}"


@pytest.mark.parametrize("agent_id, by, told", [
    (HOUSE, PRE, PRE),        # root pre-sales on a house lead: them, not the shared account
    (HOUSE, HOUSE, HOUSE),
    (HOUSE, "A9", HOUSE),     # an agent who set it and gave the lead back does not hear about it
    (AGENT, PRE, AGENT),      # passed on since: whoever has it now
])
async def test_on_the_house_account_the_one_who_set_it_is_told(agent_id, by, told):
    db = await db_with(lead(agent_id=agent_id, reminder=rem(by=by)))
    await reminders.ring_due(db, SIX)
    (row,) = await rows(db)
    assert row["agent_id"] == told and push.open_url(row["ref"]) == "/studio/leads/L1"


@pytest.mark.parametrize("by, set_at, told", [
    (PRE, NOW, PRE),                          # the desk followed up on a lead it gave out: the desk is told, not the agent
    (HOUSE, NOW, HOUSE),
    (AGENT, NOW, AGENT),                      # the agent's own follow-up stays theirs
    (PRE, NOW - timedelta(hours=2), AGENT),   # set before the pass: whoever has it now, as before
])
async def test_a_follow_up_the_desk_sets_on_a_lead_it_gave_out_rings_for_the_desk(by, set_at, told):
    passed = {"passed_by": HOUSE, "passed_at": NOW - timedelta(hours=1)}
    db = await db_with(lead(reminder=rem(by=by, set_at=set_at), **passed))
    await reminders.ring_due(db, SIX)
    (row,) = await rows(db)
    assert row["agent_id"] == told


async def test_the_desks_follow_up_rings_for_the_desk_even_when_the_agent_gave_the_lead_to_a_sales_person():
    db = await db_with(lead(reminder=rem(by=PRE), assigned_to=SALES, passed_by=HOUSE, passed_at=NOW - timedelta(hours=1)))
    await reminders.ring_due(db, SIX)
    (row,) = await rows(db)
    assert row["agent_id"] == PRE


async def test_it_sounds_at_night_too():
    night = datetime(2026, 12, 22, 17, 30)   # 11 pm IST
    db = await db_with(lead(reminder=rem(night)))
    await reminders.ring_due(db, night)
    (row,) = await rows(db)
    m = push.message(row["kind"], row["summary"], row["ref"])
    assert m["title"] == "Follow up now" and m["urgent"] and not m["silent"]


async def test_one_alert_that_fails_does_not_stop_the_next():
    db = await db_with(lead(reminder=rem()), lead(_id="L2", name="Ravi", reminder=rem()))
    told = []

    async def flaky(db, agent_id, kind, summary, ref=None, now=None):
        if ref["lead_id"] == "L1":
            raise RuntimeError("down")
        told.append(ref["lead_id"])
    assert await reminders.ring_due(db, SIX, notify=flaky) == {"rung": 1, "skipped": 0, "failed": 1}
    assert told == ["L2"]


# ---- the loop ------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("mode", ["off", "shadow", "on"])
async def test_the_loop_rings_reminders_whatever_the_lead_clock_is_set_to(monkeypatch, mode):
    monkeypatch.setenv("LEAD_CLOCK", mode)
    db, ran = await db_with(lead(reminder=rem())), []

    async def cycle(db, now):
        ran.append(now)
        return {}
    monkeypatch.setattr(clockloop, "cycle", cycle)
    assert await clockloop.one_pass(lambda: db, SIX) == []
    assert len(await rows(db)) == 1 and len(ran) == (0 if mode == "off" else 1)


async def test_a_failure_in_one_never_stops_the_other_and_both_are_said(monkeypatch):
    monkeypatch.setenv("LEAD_CLOCK", "shadow")
    db, ran = await db_with(lead(reminder=rem())), []

    async def broken(*a, **kw):
        ran.append(1)
        raise RuntimeError("boom")
    monkeypatch.setattr(clockloop, "cycle", broken)
    assert await clockloop.one_pass(lambda: db, SIX) == ["lead clock: RuntimeError: boom"]
    assert len(await rows(db)) == 1
    monkeypatch.setattr(reminders, "ring_due", broken)
    assert len(await clockloop.one_pass(lambda: db, SIX)) == 2 and len(ran) == 3


def test_the_worker_check_expects_the_loop_even_with_the_clock_off(monkeypatch):
    from app import worker
    monkeypatch.setenv("LEAD_CLOCK", "off")
    assert worker.expected_intervals()["lead_clock"] == 60.0
