"""When a lead the system flags is due (tracking/due.py, owner 30 Dec 2026: an enquiry an hour old, or one from 9:54 pm, read
"Overdue" before anyone could have rung). Times are stored as naive UTC; India is 5 h 30 min ahead."""
from datetime import datetime

import pytest

from app.modules.tracking.due import call_by, callback_wanted

from ..fakes import FakeDb

AFTERNOON = datetime(2026, 12, 29, 8, 30)     # 2:00 pm IST
EVENING = datetime(2026, 12, 29, 14, 30)      # 8:00 pm IST
NIGHT = datetime(2026, 12, 29, 16, 29)        # 9:59 pm IST
EARLY = datetime(2026, 12, 29, 1, 0)          # 6:30 am IST


@pytest.mark.parametrize("flagged,due", [
    (AFTERNOON, datetime(2026, 12, 29, 10, 30)),   # 4:00 pm the same day
    (EVENING, datetime(2026, 12, 30, 4, 30)),      # one hour tonight, one tomorrow: 10:00 am
    (NIGHT, datetime(2026, 12, 30, 5, 30)),        # 11:00 am tomorrow
    (EARLY, datetime(2026, 12, 29, 5, 30)),        # 11:00 am today
])
def test_a_flagged_lead_is_due_two_working_hours_on(flagged, due):
    assert call_by(flagged) == due


@pytest.mark.asyncio
async def test_a_call_asked_for_at_night_is_not_overdue_until_the_next_morning():
    db = FakeDb()
    await db.get_collection("contacts").insert_one({"_id": "L1", "stage": "new", "notes": []})
    assert await callback_wanted(db, "L1", NIGHT)
    lead = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert lead["follow_up_due_at"] == datetime(2026, 12, 30, 5, 30) and lead["notes"][-1]["ts"] == NIGHT
