"""Act now as each person's one list of what they owe (docs/plan/studio-crm.md step 5; 15 Dec 2026: 60 of 61 promises to buyers were
late and only the owner's lead board showed them, and a follow-up more than 14 days late fell off every list)."""
from datetime import timedelta

import pytest

from app.modules.inbox import desk as deskmod

from .test_lead_clock import AGENT, NOW, OWNER, lead, make

pytestmark = pytest.mark.asyncio
DAY = timedelta(days=1)


def plans(**kw):
    """A buyer who asked for floor plans three days ago on the site's form: no clock runs on them any more."""
    return lead(**{"_id": "P1", "message": "Floor plans of Breeza (MahaRERA P52100012345)", "created_at": NOW - 3 * DAY,
                   "last_activity_at": NOW - 3 * DAY, "stage": "contacted", "channel": "form", **kw})


def ids(rows):
    return [r["lead_id"] for r in rows]


async def test_floor_plans_nobody_sent_wait_on_act_now_once_even_with_a_follow_up_date():
    db, desk, _, _ = await make(plans(follow_up_due_at=NOW - DAY))
    q = await desk.queue(OWNER)
    assert ids(q["waiting"]) == ["P1"] and q["follow_ups"] == [] and q["items"] == []
    req = q["waiting"][0]["request"]
    assert (req["label"], req["action"], req["late"], req["waited"]) == ("Floor plans", "Send", True, "3 d 0 h")


async def test_a_follow_up_a_month_late_is_still_on_the_list_marked_late():
    old = lead(_id="F1", message="About Baner: 2 BHK", stage="contacted", created_at=NOW - 60 * DAY, last_activity_at=NOW - 40 * DAY,
               follow_up_due_at=NOW - 30 * DAY)
    soon = lead(_id="F2", message="About Baner: 2 BHK", stage="contacted", created_at=NOW - 60 * DAY, last_activity_at=NOW - 40 * DAY,
                follow_up_due_at=NOW + timedelta(hours=2))
    _, desk, _, _ = await make(old, soon)
    q = await desk.queue(OWNER)
    assert ids(q["follow_ups"]) == ["F1", "F2"]
    assert [r["late"] for r in q["follow_ups"]] == [True, False]


async def test_an_agent_sees_only_what_they_owe():
    _, desk, _, _ = await make(plans(), plans(_id="P2", agent_id=AGENT))
    assert ids((await desk.queue(AGENT))["waiting"]) == ["P2"]
    assert sorted(ids((await desk.queue(OWNER))["waiting"])) == ["P1", "P2"]
    assert "owes" not in await desk.queue(AGENT)


async def test_the_holder_marks_it_done_with_a_note_and_it_leaves_the_list():
    db, desk, _, clock = await make(plans(_id="P2", agent_id=AGENT))
    with pytest.raises(Exception) as e:
        await desk.request_done(AGENT, "P2", "  ")
    assert e.value.status_code == 422
    with pytest.raises(Exception) as e:
        await desk.request_done("SOMEONE", "P2", "Sent the plans")
    assert e.value.status_code == 404
    clock.at = NOW + timedelta(minutes=5)
    await desk.request_done(AGENT, "P2", "Sent the plans on my WhatsApp")
    assert (await desk.queue(AGENT))["waiting"] == []
    mark = await db.get_collection("lead_board_done").find_one({"_id": "P2"})
    assert (mark["by"], mark["note"], mark["at"]) == (AGENT, "Sent the plans on my WhatsApp", clock.at)
    lead_doc = await db.get_collection("contacts").find_one({"_id": "P2"})
    assert lead_doc["notes"][-1]["text"] == "Done: Sent the plans on my WhatsApp" and lead_doc["stage"] == "contacted"


async def test_the_owner_sees_who_owes_what_most_first():
    late_follow = lead(_id="F1", agent_id=AGENT, message="About Baner: 2 BHK", stage="contacted", created_at=NOW - 60 * DAY,
                       last_activity_at=NOW - 40 * DAY, follow_up_due_at=NOW - 2 * DAY)
    fresh = plans(_id="P3", created_at=NOW - timedelta(hours=2))   # asked 2 hours ago: waiting, not late yet
    _, desk, _, _ = await make(plans(_id="P2", agent_id=AGENT), late_follow, plans(), fresh)
    owes = (await desk.queue(OWNER))["owes"]
    assert owes == [
        {"agent_id": AGENT, "name": "House Deal", "first_calls": 0, "waiting": 1, "follow_ups": 1, "total": 2},
        {"agent_id": OWNER, "name": "You", "first_calls": 0, "waiting": 1, "follow_ups": 0, "total": 1},
    ]


def test_owes_counts_only_what_is_late():
    rows = deskmod.owes([{"holder_id": "A", "overdue": True}, {"holder_id": "A", "overdue": False}],
                        [{"holder_id": "B", "request": {"late": False}}], [{"holder_id": "B", "late": False}], {"A": "Asha"})
    assert rows == [{"agent_id": "A", "name": "Asha", "first_calls": 1, "waiting": 0, "follow_ups": 0, "total": 1}]


async def test_an_agent_who_has_not_reported_on_a_passed_lead_is_asked_in_their_own_words():
    passed = lead(_id="R1", agent_id=AGENT, message="About Baner: 2 BHK", stage="new", channel="whatsapp", created_at=NOW - 3 * DAY,
                  last_activity_at=NOW - 3 * DAY, passed_by="owner", passed_at=NOW - 2 * DAY)
    _, desk, _, _ = await make(passed)
    mine = (await desk.queue(AGENT))["waiting"][0]["request"]
    assert (mine["label"], mine["what"]) == ("Report back", "Passed to you: tell us whether you reached the buyer")
    theirs = next(r for r in (await desk.queue(OWNER))["waiting"] if r["lead_id"] == "R1")["request"]
    assert theirs["label"] == "Agent hasn't reported"
