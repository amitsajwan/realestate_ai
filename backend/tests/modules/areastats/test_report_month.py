"""The monthly report counts only what our dated readings can show for that month."""
from datetime import date, datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.areastats import report_month
from app.modules.areastats import router as ar

from ..fakes import FakeDb

TODAY = date(2027, 1, 2)


def _at(m, d, y=2026):
    return datetime(y, m, d, 9, tzinfo=timezone.utc)


def _doc(n, history, **extra):
    return {"_id": f"P{n}", "regno": f"P{n}", "name": f"Project {n}", "locality": "wagholi", "project_type": "Residential",
            "units_total": 100, "booked_history": [{"at": t, "booked": b} for t, b in history], **extra}


def _filler(n=report_month.MIN_COMPARED):
    return [_doc(1000 + i, [(_at(11, 1), 10)]) for i in range(n)]


def test_homes_booked_is_the_rise_inside_the_month_from_a_reading_before_it():
    docs = _filler() + [
        _doc(1, [(_at(11, 20), 10), (_at(12, 5), 14), (_at(12, 28), 21), (_at(1, 2, 2027), 30)]),
        _doc(2, [(_at(12, 3), 5), (_at(12, 30), 9)]),     # first read inside the month: nothing to compare with
        _doc(3, [(_at(11, 2), 0), (_at(12, 9), 40)]),     # 0 until the first filing: the count catching up
    ]
    r = report_month.month_report(docs, "2026-12", TODAY)
    assert r["label"] == "December 2026"
    assert r["totals"] == {"compared": report_month.MIN_COMPARED + 1, "booked": 11, "with_bookings": 1, "moved": 0}
    assert [(x["name"], x["homes"]) for x in r["booked"]] == [("Project 1", 11)]


def test_a_date_counts_when_the_builder_moved_it_later_in_that_month():
    moved = _doc(1, [(_at(11, 1), 10)], completion_history=[{"from": "2027-06-30", "to": "2028-06-30", "seen_at": _at(12, 14)}])
    earlier = _doc(2, [(_at(11, 1), 10)], completion_history=[{"from": "2027-06-30", "to": "2028-06-30", "seen_at": _at(11, 14)}])
    extension = _doc(3, [(_at(11, 1), 10)], registered_on="2024-01-01",
                     completion_history=[{"from": "2027-06-30", "to": "2027-10-31", "seen_at": _at(12, 14)}])
    r = report_month.month_report(_filler() + [moved, earlier, extension], "2026-12", TODAY)
    assert [(x["name"], x["months"]) for x in r["moved"]] == [("Project 1", 12)] and r["totals"]["moved"] == 1


def test_no_report_for_a_month_not_over_or_with_too_little_to_compare():
    assert report_month.complete_months(TODAY) == ["2026-12"]
    assert report_month.month_report(_filler(), "2027-01", TODAY) is None
    assert report_month.month_report(_filler(3), "2026-12", TODAY) is None


def test_a_project_in_several_registrations_counts_once_with_its_homes_summed():
    a = _doc(1, [(_at(11, 1), 10), (_at(12, 9), 13)])
    b = _doc(2, [(_at(11, 1), 20), (_at(12, 9), 24)], cluster_primary="P1",
             completion_history=[{"from": "2027-06-30", "to": "2028-06-30", "seen_at": _at(12, 14)}], promoter="Blue Builders LLP")
    r = report_month.month_report(_filler() + [a, b], "2026-12", TODAY)
    assert [(x["name"], x["homes"], x["registrations"]) for x in r["booked"]] == [("Project 1", 7, 2)]
    assert [(x["name"], x["regno"], x["builder"]) for x in r["moved"]] == [("Project 1", "P2", "Blue Builders LLP")]
    assert r["totals"]["compared"] == report_month.MIN_COMPARED + 1


def test_the_report_answers_where_the_site_asks_for_it():
    """The site reads /api/v1/public/areas/monthly-report (frontend/lib/site/monthlyReport.ts). The routes first shipped
    without "/areas", so every report page was "not found" (2027-01-02)."""
    app = FastAPI()
    app.include_router(ar.public_router, prefix="/api/v1/public")
    app.dependency_overrides[ar.get_db] = lambda: FakeDb()
    client = TestClient(app)
    assert client.get("/api/v1/public/areas/monthly-report").json() == {"months": []}
    assert client.get("/api/v1/public/areas/monthly-report/2026-12").json() == {"detail": "No report for this month"}


def test_a_move_the_size_of_maharera_s_own_extension_is_never_laid_on_the_builder():
    """Amco Equa Wing C showed "4 months later" in December 2026: 31 Dec 2028 to 30 Apr 2029, the shape of the 2026 order, on a
    record whose history already listed one such step."""
    d = _doc(1, [(_at(11, 1), 10)], registered_on="2025-09-22",
             maharera_extensions=[{"from": "2027-06-30", "to": "2027-10-31", "kind": "blanket"}],
             completion_history=[{"from": "2028-12-31", "to": "2029-04-30", "seen_at": _at(12, 14)}])
    assert report_month.month_report(_filler() + [d], "2026-12", TODAY)["moved"] == []

