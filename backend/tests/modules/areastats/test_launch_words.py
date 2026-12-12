""""New launch" means one thing on every page (docs/plan/page-facts.md, "Definitions"): a place page's stage group and the New
launches list and cards use the same year (app.core.definitions.LAUNCH_DAYS)."""
from datetime import date, datetime, timezone

from app.core import definitions
from app.modules.areastats import hot, pages

TODAY = date(2026, 12, 12)
NOW = datetime(2026, 12, 12, tzinfo=timezone.utc)


def _doc(registered: str) -> dict:
    return {"registered_on": registered, "completion_now": "2030-06-30"}


def test_a_project_on_the_new_launches_list_is_in_the_new_launch_stage_group():
    eight_months = _doc("2026-04-10")
    assert hot.launch(eight_months, NOW) and pages.stage(eight_months, TODAY) == "new"


def test_a_project_past_the_launch_year_is_neither():
    old = _doc("2025-11-01")
    assert not hot.launch(old, NOW) and pages.stage(old, TODAY) != "new"


def test_both_read_the_one_definition():
    assert pages.NEW_LAUNCH_DAYS == hot.LAUNCH_DAYS == definitions.LAUNCH_DAYS
