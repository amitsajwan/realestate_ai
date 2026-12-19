"""The MahaRERA reading desk's daily list (areastats/reads.py): a fixed day's reads, claimed by people, settled one by one."""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.modules.areastats import landsheet, reads
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 19, 9, 0, tzinfo=timezone.utc)
TOMORROW = NOW + timedelta(days=1)
IVARA = (Path(__file__).parent / "fixtures" / "maharera_page_ivara.txt").read_text(encoding="utf-8")
IVARA_REGNO = "PR1260002502426"


def run(coro):
    return asyncio.run(coro)


def regno(i):
    return f"PR12600025024{i:02d}"


def proj(i, hot):
    return {"_id": regno(i), "regno": regno(i), "name": f"Project {i}", "hot_score": hot, "completion_now": "2032-12-16",
            "source_url": f"https://maharerait.maharashtra.gov.in/public/project/view/{61000 + i}", "units_total": 2792}


def desk(n, per_day=3, monkeypatch=None):
    """n registrations, project 1 the hottest; the desk on with a budget of per_day."""
    monkeypatch.setenv("MAHARERA_DESK", "on")
    monkeypatch.setenv("MAHARERA_READS_PER_DAY", str(per_day))
    db = FakeDb()
    for i in range(1, n + 1):
        run(db.get_collection("projects").insert_one(proj(i, hot=100 - i)))
    return db


def page(i):
    return IVARA.replace(IVARA_REGNO, regno(i))


def queued(db):
    return sorted(d["_id"] for d in db.get_collection("maharera_reads").docs)


def test_the_list_stays_empty_with_the_desk_off(monkeypatch):
    monkeypatch.delenv("MAHARERA_DESK", raising=False)
    db = FakeDb()
    run(db.get_collection("projects").insert_one(proj(1, 50)))
    assert run(reads.fill(db, NOW)) == 0 and queued(db) == []


def test_a_day_holds_only_the_budget_hottest_first(monkeypatch):
    db = desk(6, per_day=3, monkeypatch=monkeypatch)
    assert run(reads.fill(db, NOW)) == 3
    assert queued(db) == [regno(1), regno(2), regno(3)]
    item = run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))
    assert item["why"] and item["day"] == "2026-12-19" and item["result"] is None


def test_asking_again_the_same_day_adds_nothing(monkeypatch):
    db = desk(6, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    assert run(reads.fill(db, NOW)) == 0


def test_what_is_still_waiting_next_day_counts_towards_that_days_budget(monkeypatch):
    db = desk(6, per_day=3, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    run(reads.save_through(db, regno(1), page(1), "amit", NOW))      # one of the three is read
    assert run(reads.fill(db, TOMORROW)) == 1                          # two still wait, so one more fits
    assert queued(db) == [regno(1), regno(2), regno(3), regno(4)]


def test_claims_come_in_the_lists_order_and_two_people_never_get_the_same_one(monkeypatch):
    db = desk(6, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    a = run(reads.claim(db, "amit", 2, NOW))
    b = run(reads.claim(db, "priya", 5, NOW))
    assert [x["regno"] for x in a] == [regno(1), regno(2)]
    assert [x["regno"] for x in b] == [regno(3)]
    assert run(reads.claim(db, "amit", 1, NOW)) == []


def test_a_claim_nobody_saved_goes_back_after_two_hours(monkeypatch):
    db = desk(3, per_day=1, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    run(reads.claim(db, "amit", 1, NOW))
    assert run(reads.claim(db, "priya", 1, NOW + timedelta(hours=1))) == []
    assert [x["regno"] for x in run(reads.claim(db, "priya", 1, NOW + timedelta(hours=3)))] == [regno(1)]


def test_a_saved_page_settles_its_registration_and_it_is_not_asked_for_again(monkeypatch):
    db = desk(3, per_day=1, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    sheet = run(reads.save_through(db, regno(1), page(1), "amit", NOW))
    assert sheet["land_sqm"] == 52104.74
    assert run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))["result"] == "saved"
    run(reads.fill(db, TOMORROW))
    assert queued(db) == [regno(1), regno(2)]      # the read one stays as a record; tomorrow's is the next project


def test_a_refused_page_is_kept_with_its_reason_and_tried_again_the_next_day(monkeypatch):
    db = desk(3, per_day=1, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    with pytest.raises(landsheet.SheetError):
        run(reads.save_through(db, regno(1), page(2), "amit", NOW))      # another registration's page
    item = run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))
    assert item["result"] == "refused" and "not" in item["reason"] and item["tries"] == 1
    run(reads.fill(db, TOMORROW))
    assert run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))["result"] is None
    assert run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))["tries"] == 1


def test_three_refusals_in_a_row_stop_a_registration_until_a_person_releases_it(monkeypatch):
    db = desk(3, per_day=1, monkeypatch=monkeypatch)
    for day in range(3):
        now = NOW + timedelta(days=day)
        run(reads.fill(db, now))
        with pytest.raises(landsheet.SheetError):
            run(reads.save_through(db, regno(1), "no page", "amit", now))
    assert run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))["result"] == "stopped"
    run(reads.fill(db, NOW + timedelta(days=3)))
    assert regno(1) not in [d["_id"] for d in db.get_collection("maharera_reads").docs if d["result"] is None]
    run(reads.release(db, regno(1)))
    assert run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))["result"] is None


def test_a_good_read_after_refusals_starts_the_count_again(monkeypatch):
    db = desk(3, per_day=1, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    with pytest.raises(landsheet.SheetError):
        run(reads.save_through(db, regno(1), "no page", "amit", NOW))
    run(reads.fill(db, TOMORROW))
    run(reads.save_through(db, regno(1), page(1), "amit", TOMORROW))
    assert run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))["tries"] == 0


def test_a_skipped_tab_is_not_a_refusal_and_comes_back_tomorrow(monkeypatch):
    db = desk(3, per_day=1, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    assert run(reads.skip(db, regno(1), "land details did not load", NOW))
    item = run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))
    assert item["result"] == "skipped" and item["tries"] == 0
    run(reads.fill(db, TOMORROW))
    assert run(db.get_collection("maharera_reads").find_one({"_id": regno(1)}))["result"] is None


def test_a_page_that_was_not_on_the_list_is_saved_all_the_same(monkeypatch):
    db = desk(3, per_day=1, monkeypatch=monkeypatch)
    assert run(reads.save_through(db, regno(3), page(3), "amit", NOW))["land_sqm"] == 52104.74
    assert queued(db) == []


def test_today_counts_the_days_work(monkeypatch):
    db = desk(6, per_day=4, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    run(reads.save_through(db, regno(1), page(1), "amit", NOW))
    with pytest.raises(landsheet.SheetError):
        run(reads.save_through(db, regno(2), "no page", "amit", NOW))
    run(reads.skip(db, regno(3), "", NOW))
    out = run(reads.today(db, NOW))
    assert (out["budget"], out["saved"], out["refused"], out["skipped"], out["waiting"]) == (4, 1, 1, 1, 1)
    assert [i["regno"] for i in out["items"]] == [regno(1), regno(2), regno(3), regno(4)]
    assert out["open_gap_s"] == 20


def test_the_summary_counts_the_last_three_days(monkeypatch):
    db = desk(8, per_day=5, monkeypatch=monkeypatch)
    run(reads.fill(db, NOW))
    run(reads.save_through(db, regno(1), page(1), "amit", NOW))
    run(reads.save_through(db, regno(2), page(2), "amit", NOW))
    with pytest.raises(landsheet.SheetError):
        run(reads.save_through(db, regno(3), "no page", "amit", NOW))
    s = run(reads.summary(db, NOW + timedelta(days=1)))
    assert (s["saved_today"], s["saved_3d"], s["refused_3d"], s["waiting"]) == (0, 2, 1, 2)
    assert s["on"] and s["budget"] == 5 and s["oldest_waiting_days"] == 1
    assert run(reads.summary(db, NOW + timedelta(days=5)))["saved_3d"] == 0
