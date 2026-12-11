"""A booked count is dated by when it was last new in our reads, not by our read (owner 2026-12-11: "maharera records are mostly
month old"): the builder files it each quarter, so "booked as per MahaRERA on <today>" made a months-old count look fresh."""
from datetime import datetime

from app.modules.areastats import pagefacts, pages


def reg(regno, booked_history, **kw):
    return {"_id": regno, "regno": regno, "name": f"AURUM {regno[-1]}", "units_total": 100, "units_booked": booked_history[-1]["booked"],
            "booked_history": booked_history, "cluster_id": "c1", "page_slug": "aurum-kharadi", "status": "registered",
            "promoter": "Aurum", "locality": "kharadi", "pune_place_name": "Kharadi", "completion_now": "2028-06-30", **kw}


def test_a_count_that_moved_is_dated_by_its_last_change():
    doc = {"booked_history": [{"at": datetime(2026, 10, 4, 15), "booked": 20}, {"at": datetime(2026, 11, 3, 18), "booked": 28}]}
    assert pagefacts.booked_dated(doc) == {"on": "2026-11-03", "changed": True}


def test_a_count_that_never_moved_is_dated_by_our_first_read_and_says_so():
    assert pagefacts.booked_dated({"booked_history": [{"at": datetime(2026, 10, 4, 15), "booked": 28}]}) == {"on": "2026-10-04", "changed": False}


def test_a_record_with_no_readings_has_no_date():
    assert pagefacts.booked_dated({}) is None


def test_a_whole_project_takes_the_newest_change_of_its_parts():
    a = reg("P52100000001", [{"at": datetime(2026, 10, 4), "booked": 10}, {"at": datetime(2026, 11, 20), "booked": 12}])
    b = reg("P52100000002", [{"at": datetime(2026, 10, 4), "booked": 40}], cluster_primary="P52100000001")
    scope = pages.project_scope(a, [a, b])
    assert scope is not None and scope["booked_dated"] == {"on": "2026-11-20", "changed": True}
