"""The gentle register refresh behind the area stats: the pincode sweep, relabelling, and details from MahaRERA's project API."""
import copy
import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app.modules.agentprojects.maharera import MahaReraError
from app.modules.areastats import pages, refresh
from app.modules.areastats.service import area_stats
from app.modules.newsroom.store import Store

from ..fakes import FakeDb

NOW = datetime(2026, 10, 4, 6, 0, tzinfo=timezone.utc)
FIX = Path(__file__).parents[1] / "newsroom" / "fixtures" / "sources"
LAST = (FIX / "maharera_pune_last.html").read_text(encoding="utf-8")  # 10 real cards; we set their pincodes per test
EMPTY = "<html><body>Registered Projects Search Record No Records Found</body></html>"
PINS = refresh.pincodes()  # ['411014', '411036', '411045', '411047', '411057', '412207']


def page_of(pincode: str, total: int, name_suffix: str = "") -> str:
    """The fixture page as a pincode listing: every card in `pincode`, the count set to `total`."""
    body = re.sub(r"(<div class=\"greyColor\">Pincode</div>\s*<p>)\d{6}(</p>)", rf"\g<1>{pincode}\g<2>", LAST)
    body = body.replace(">12920<", f">{total}<", 1)
    return body.replace("</strong></h4>", f"{name_suffix}</strong></h4>") if name_suffix else body


def site(pages: dict, calls: list):
    """pages: (pincode, page) -> body; anything else is the flaky empty answer."""
    async def get(url):
        calls.append(url)
        pin = re.search(r"project_location=(\d*)&", url).group(1)
        page = int(re.search(r"[?&]page=(\d+)&", url).group(1))
        return pages.get((pin, page), EMPTY)
    return get


def asked(calls):
    return [(re.search(r"project_location=(\d*)&", u).group(1), int(re.search(r"[?&]page=(\d+)&", u).group(1))) for u in calls]


def test_sweep_covers_every_area_pincode():
    # our areas' pincodes first, then the rest of Pune district (app/core/pune_places.py)
    assert PINS[:6] == ["411014", "411036", "411045", "411047", "411057", "412207"]
    assert len(PINS) == len(set(PINS)) == 141 and "412307" in PINS and "412220" in PINS


async def test_sweep_reads_pages_in_turn_and_moves_to_the_next_pincode():
    store, calls = Store(FakeDb()), []
    pages = {("411014", 1): page_of("411014", 15), ("411014", 2): page_of("411014", 15), ("411036", 1): page_of("411036", 3)}
    out = await refresh.sweep(store, site(pages, calls), NOW, pages=3)
    assert asked(calls) == [("411014", 1), ("411014", 2), ("411036", 1)]
    # page 2 is the same cards again; 411036's page (same test cards) refreshes them too: the register keeps all of Pune
    assert out["pages"] == 3 and out["new"] == 10 and out["updated"] == 20
    # 411036 is shared with Mundhwa: none of these names says Keshav Nagar, so none is stored for it
    # the test pages reuse the same cards, so 411036's read is the last word on them: none says Keshav Nagar, so none is
    # stored for that area; the register keeps them as the rest of Pune (Mundhwa)
    docs = await store.all_projects()
    assert not any(d["locality"] == "keshav_nagar" for d in docs) and {d["pune_place"] for d in docs} == {"mundhwa"}
    mark = await store.get_mark(refresh.MARK)
    assert (mark["pincode"], mark["page"]) == ("411045", 1)


async def test_shared_pincode_keeps_only_named_projects():
    store, calls = Store(FakeDb()), []
    await store.set_mark(refresh.MARK, pincode="411057", page=1, last=0)
    named = page_of("411057", 5).replace("VIKRAM MARQUEE", "VIKRAM MARQUEE WAKAD", 1).replace("Satvam Hills C5", "Hinjewadi Hills", 1)
    await refresh.sweep(store, site({("411057", 1): named}, calls), NOW, pages=1)
    got = {d["name"]: d["locality"] for d in await store.all_projects() if d["locality"]}
    assert got == {"VIKRAM MARQUEE WAKAD": "wakad", "Hinjewadi Hills": "hinjawadi"}


async def test_sweep_wraps_round_and_marks_it():
    store, calls = Store(FakeDb()), []
    await store.set_mark(refresh.MARK, pincode=PINS[-1], page=2, last=2)  # the last pincode of the round
    out = await refresh.sweep(store, site({(PINS[-1], 2): page_of("412207", 20)}, calls), NOW, pages=1)
    assert out["round_done"] and (await store.get_mark(refresh.MARK))["round_done_at"] == NOW
    mark = await store.get_mark(refresh.MARK)
    assert (mark["pincode"], mark["page"]) == ("411014", 1)
    assert {d["locality"] for d in await store.all_projects() if d["locality"]} == {"wagholi"}


async def test_a_flaky_page_is_asked_again_then_skipped():
    store, calls = Store(FakeDb()), []
    await store.set_mark(refresh.MARK, pincode="411047", page=4, last=20)
    for _ in range(refresh.SKIP_AFTER_MISSES - 1):
        out = await refresh.sweep(store, site({}, calls), NOW, pages=3)
        assert out["pages"] == 1 and out["empty"] == 1  # it stops at once: the site is struggling
        assert (await store.get_mark(refresh.MARK))["page"] == 4
    await refresh.sweep(store, site({}, calls), NOW, pages=3)
    mark = await store.get_mark(refresh.MARK)
    assert (mark["pincode"], mark["page"], mark["misses"]) == ("411047", 5, 0)  # skipped; the next round reads it again


async def test_relabel_moves_411047_from_wagholi_to_lohegaon():
    store = Store(FakeDb())
    base = {"pincode": "411047", "locality": "wagholi", "locality_from": "pincode", "news": []}
    await store.projects.insert_one({**base, "_id": "P1", "name": "Belmont Skyone"})
    await store.projects.insert_one({**base, "_id": "P2", "name": "Solitaire Business Hub Viman Nagar Phase 1"})
    await store.projects.insert_one({**base, "_id": "P3", "name": "Kharadi Pune P1", "pincode": "412207"})
    assert await refresh.relabel(store) == 3  # each also gets its Pune place
    got = {d["_id"]: (d["locality"], d["locality_from"]) for d in await store.all_projects()}
    assert got == {"P1": ("lohegaon", "pincode"), "P2": (None, "not in our areas"), "P3": ("wagholi", "pincode")}
    assert await refresh.relabel(store) == 0
    assert (await area_stats(store.db, "lohegaon", NOW.date()))["projects"] == 1
    assert (await area_stats(store.db, "wagholi", NOW.date()))["projects"] == 1


async def test_a_khed_record_on_moshis_pincode_moves_to_alandi_and_its_moshi_text_is_written_again():
    """PRK Miracle (2026-12-11): MahaRERA files it in Khed taluka, the sites in Alandi; pincode 412105 alone put it in Moshi's
    lists and price bands, where its ₹32 L 2 BHK sat under Moshi's ₹40 - 65 L."""
    store = Store(FakeDb())
    base = {"pincode": "412105", "locality": None, "locality_from": "not in our areas", "news": [],
            "pune_place": "moshi", "pune_place_name": "Moshi"}
    await store.projects.insert_one({**base, "_id": "P1", "name": "PRK Miracle", "taluka": "Khed",
                                     "page_text": "PRK Miracle is a project in Moshi.", "page_text_version": 7})
    await store.projects.insert_one({**base, "_id": "P2", "name": "Moshi Heights", "taluka": "Haveli"})
    await store.projects.insert_one({**base, "_id": "P3", "name": "Green Vista", "taluka": "Mulshi"})   # a slip in the filing
    await refresh.relabel(store)
    got = {d["_id"]: (d["pune_place"], d["pune_place_name"], d.get("page_text_version")) for d in await store.all_projects()}
    assert got == {"P1": ("alandi", "Alandi", 1), "P2": ("moshi", "Moshi", None), "P3": ("moshi", "Moshi", None)}


def general(regno, units=120, sold=70):
    return {"status": "1", "responseObject": {
        "projectRegistartionNo": regno, "projectName": "X", "projectTypeName": "Residential / Group Housing",
        "reraRegistrationDate": "2026-09-01", "originalProjectProposeCompletionDate": "2029-06-30",
        "projectProposeComplitionDate": "2029-12-31", "totalNumberOfUnits": units, "totalNumberOfSoldUnits": sold}}


async def seeded(*specs):
    store = Store(FakeDb())
    for regno, locality, mid, extra in specs:
        await store.projects.insert_one({"_id": regno, "regno": regno, "name": regno, "locality": locality, "news": [],
                                         "source_url": f"https://maharerait.maharashtra.gov.in/public/project/view/{mid}" if mid else
                                         "https://www.maharera.maharashtra.gov.in/projects-search-result?regno=" + regno, **extra})
    return store


async def test_details_fill_completion_and_homes_never_read_first():
    store = await seeded(("PR1", "wagholi", 11, {"details_checked_at": NOW - timedelta(days=40), "details_ok": True}),
                         ("PR2", "wagholi", 12, {}),
                         ("PR3", None, 13, {}),  # not in our areas: never read
                         ("PR4", "baner", 14, {"details_checked_at": NOW - timedelta(days=3), "details_ok": True}))  # fresh
    asked_ids = []

    async def fetch(mid):
        asked_ids.append(mid)
        return general({11: "PR1", 12: "PR2"}[mid])

    out = await refresh.details(store, fetch, NOW, limit=5)
    assert asked_ids == [12, 11] and out == {"read": 2, "failed": 0}
    p2 = await store.project("PR2")
    assert (p2["completion_now"], p2["completion_at_registration"], p2["units_total"], p2["units_booked"]) == \
        ("2029-12-31", "2029-06-30", 120, 70)
    assert p2["details_ok"] and p2["details_checked_at"] == NOW and p2["name"] == "PR2"  # the register's name is kept
    assert "completion_now" not in await store.project("PR3")
    assert await refresh.details(store, fetch, NOW + timedelta(hours=3)) == {"read": 0, "failed": 0}  # nothing due


async def test_a_re_read_that_finds_the_same_facts_leaves_the_sitemap_date_alone():
    store = await seeded(("PR2", "wagholi", 12, {}))
    sold = {"n": 70}

    async def fetch(mid):
        return general("PR2", sold=sold["n"])

    await refresh.details(store, fetch, NOW)
    first = await store.project("PR2")
    assert first["details_changed_at"] == NOW and pages.page_updated(first) == NOW.isoformat()
    later = NOW + timedelta(days=31)
    await refresh.details(store, fetch, later)                       # due again, same facts
    same = await store.project("PR2")
    assert same["details_checked_at"] == later and pages.page_updated(same) == NOW.isoformat()
    assert pages.last_checked(same) == later.isoformat()             # the freshness count still sees the read
    sold["n"] = 75
    await refresh.details(store, fetch, later + timedelta(days=31))  # homes booked moved: the page changed
    assert pages.page_updated(await store.project("PR2")) == (later + timedelta(days=31)).isoformat()


async def test_a_record_read_before_the_change_date_existed_settles_on_its_last_read():
    before = NOW - timedelta(days=40)
    store = await seeded(("PR2", "wagholi", 12, {"details_checked_at": before, "details_ok": True, "project_type":
                          "Residential / Group Housing", "registered_on": "2026-09-01", "completion_at_registration":
                          "2029-06-30", "completion_now": "2029-12-31", "units_total": 120, "units_booked": 70}))

    async def fetch(mid):
        return general("PR2")

    await refresh.details(store, fetch, NOW)
    doc = await store.project("PR2")
    assert doc["details_checked_at"] == NOW and pages.page_updated(doc) == before.isoformat()


def test_a_selling_project_is_re_read_weekly_not_monthly():
    """A project with homes still to sell is due a week after its last read; a sold-out or finished one waits the usual month."""
    ok = {"details_ok": True}
    selling = {"units_total": 120, "units_booked": 70, **ok}       # 50 still to sell
    sold_out = {"units_total": 120, "units_booked": 120, **ok}     # nothing left: no pace to record
    week = NOW - timedelta(days=refresh.SELLING_MAX_AGE_DAYS + 1)
    assert refresh._due({"details_checked_at": week, **selling}, NOW) is True
    assert refresh._due({"details_checked_at": NOW - timedelta(days=5), **selling}, NOW) is False
    assert refresh._due({"details_checked_at": week, **sold_out}, NOW) is False
    # finished (completion long past) stays on the slow cadence even with unsold stock
    done = {"details_checked_at": week, "completion_now": "2020-01-01", **selling}
    assert refresh._due(done, NOW) is False


async def test_details_keeps_maharera_status_when_a_status_fetcher_is_given():
    """Deregistered and Lapsed statuses are flagged; an Active one is not. No fetcher: no status read."""
    store = await seeded(("PR1", "wagholi", 11, {}), ("PR2", "wagholi", 12, {}), ("PR3", "wagholi", 13, {}))

    async def fetch(mid):
        return general({11: "PR1", 12: "PR2", 13: "PR3"}[mid])

    async def fetch_status(mid):
        gone, lapsed = mid == 11, mid == 12
        return {"status": "1", "responseObject": {"projectId": mid, "coreStatus": {
            "statusName": "De-Registered" if gone else "Lapsed" if lapsed else "Active",
            "isDeregistered": int(gone), "isAbeyance": 0}}}

    out = await refresh.details(store, fetch, NOW, limit=5, fetch_status=fetch_status)
    assert out["read"] == 3 and out["flagged"] == 2
    p1, p2, p3 = await store.project("PR1"), await store.project("PR2"), await store.project("PR3")
    assert p1["maharera_deregistered"] is True and p1["maharera_status"] == "De-Registered" and p1["maharera_status_at"] == NOW
    assert p2["maharera_deregistered"] is False and p2["maharera_status"] == "Lapsed"
    assert p3["maharera_deregistered"] is False and p3["maharera_status"] == "Active"
    assert pages.status_flag(p1) == "deregistered" and pages.status_flag(p2) == "lapsed" and pages.status_flag(p3) is None
    # without a status fetcher the read still works and writes no status field
    store2 = await seeded(("PR3", "wagholi", 13, {}))

    async def fetch3(mid):
        return general("PR3")

    await refresh.details(store2, fetch3, NOW, limit=5)
    assert "maharera_status" not in await store2.project("PR3")


async def test_details_limit_and_failures_retry_next_day():
    store = await seeded(("PR1", "wagholi", 11, {}), ("PR2", "wagholi", 12, {}), ("PR3", "wagholi", None, {}))

    async def fetch(mid):
        return None if mid == 11 else general("SOMEONE-ELSE")  # down, and a different registration

    out = await refresh.details(store, fetch, NOW, limit=2)
    assert out == {"read": 0, "failed": 2}
    out = await refresh.details(store, fetch, NOW, limit=5)
    assert out == {"read": 0, "failed": 1}  # PR3 (no project id in its link); the other two wait a day
    assert all(d["details_ok"] is False for d in await store.all_projects())
    assert (await refresh.details(store, fetch, NOW + timedelta(days=1), limit=5))["failed"] == 3


async def test_details_sets_error_field_on_failure_and_clears_it_on_success():
    """details_error records the reason; cleared when the next read succeeds."""
    store = await seeded(
        ("PR1", "wagholi", 11, {}),   # fetch returns None → no_answer
        ("PR2", "wagholi", None, {}),  # no MahaRERA id in url → no_id
    )

    async def fetch(mid):
        return None  # always down

    await refresh.details(store, fetch, NOW, limit=5)
    p1 = await store.project("PR1")
    p2 = await store.project("PR2")
    assert p1["details_error"] == "no_answer" and p1["details_ok"] is False
    assert p2["details_error"] == "no_id" and p2["details_ok"] is False

    # now fix the fetch: PR1 should have error cleared on success, PR2 still no_id (no mid)
    async def fixed(mid):
        return general("PR1")

    await refresh.details(store, fixed, NOW + timedelta(days=1), limit=5)
    p1 = await store.project("PR1")
    assert p1["details_ok"] is True and p1.get("details_error") is None


async def test_details_error_refused_keeps_maharera_message():
    """When parse_general raises MahaReraError the short message is stored, not just 'refused'."""
    store = await seeded(("PR1", "wagholi", 11, {}))

    async def fetch(mid):
        return {"status": "1", "responseObject": None}  # parse_general will raise MahaReraError

    await refresh.details(store, fetch, NOW, limit=5)
    p1 = await store.project("PR1")
    assert p1["details_ok"] is False
    # error is a non-empty string describing why MahaRERA refused (not just "refused")
    assert isinstance(p1.get("details_error"), str) and p1["details_error"]


async def test_details_logs_trace_per_read(caplog):
    """One trace.event per project read: ok on success, failed with reason on failure."""
    store = await seeded(
        ("PR1", "wagholi", 11, {}),   # will succeed
        ("PR2", "wagholi", 12, {}),   # will fail (fetch returns None)
        ("PR3", "wagholi", None, {}),  # no_id
    )

    async def fetch(mid):
        if mid == 11:
            return general("PR1")
        return None

    with caplog.at_level(logging.ERROR, logger=refresh.log.name):
        # also capture INFO (ok) and WARNING (failed) levels
        pass
    with caplog.at_level(logging.INFO, logger=refresh.log.name):
        await refresh.details(store, fetch, NOW, limit=5)

    per_read = [r for r in caplog.records if "pipeline=register" in r.getMessage() and "step=details" in r.getMessage()]
    outcomes = {r.getMessage().split("ref=")[1].split()[0]: r.getMessage() for r in per_read}
    assert "PR1" in outcomes and "outcome=ok" in outcomes["PR1"]
    assert "PR2" in outcomes and "outcome=failed" in outcomes["PR2"] and "no_answer" in outcomes["PR2"]
    assert "PR3" in outcomes and "outcome=failed" in outcomes["PR3"] and "no_id" in outcomes["PR3"]


async def test_step_runs_all_parts_and_survives_a_broken_one():
    store, calls = Store(FakeDb()), []
    await store.projects.insert_one({"_id": "P1", "name": "Belmont Skyone", "pincode": "411047", "locality": "wagholi", "news": []})

    async def fetch(mid):
        raise RuntimeError("boom")

    out = await refresh.step(store, site({("411014", 1): page_of("411014", 10)}, calls), fetch, NOW, pages=1, limit=5)
    assert out["sweep"]["new"] == 10 and out["relabel"] == 1 and out["details"] is None
    assert (await store.project("P1"))["locality"] == "lohegaon"
    # every new in-area record gets its page in the same step (the batch size `pages` must not hide the pages module)
    assert out["pages"] == 11 and (await store.project("P1"))["page_slug"]


def test_homes_booked_readings_are_kept_for_years_not_cut_at_two():
    doc = {"booked_history": [{"at": NOW, "booked": i} for i in range(30)]}   # 30 changes: more than the old limit of 24
    out = refresh._booked(doc, {"units_booked": 99}, NOW)["booked_history"]
    assert len(out) == 31 and out[0]["booked"] == 0


async def test_a_passed_possession_date_is_read_again_first_and_weekly():
    # its page says "possession was due, check status" (project-page-leads change 3): MahaRERA's newer date matters most there
    store = await seeded(("PR1", "wagholi", 11, {}),
                         ("PR2", "wagholi", 12, {"details_checked_at": NOW - timedelta(days=8), "details_ok": True,
                                                 "completion_now": "2026-03-31", "units_total": 100, "units_booked": 100}))
    asked_ids = []

    async def fetch(mid):
        asked_ids.append(mid)
        return general({11: "PR1", 12: "PR2"}[mid])

    await refresh.details(store, fetch, NOW, limit=5)
    assert asked_ids == [12, 11]


async def test_details_keep_maharera_s_newest_certificate_date_for_the_land_sheets():
    store = await seeded(("PR1", "wagholi", 11, {}))

    async def fetch(mid):
        body = general("PR1")
        body["responseObject"]["latestCertificateGenerationDate"] = "2026-11-13 17:45:51"
        return body

    await refresh.details(store, fetch, NOW, limit=5)
    assert (await store.project("PR1"))["maharera_certificate_at"] == "2026-11-13"


# ---- MahaRERA's extensions and complaints (open answers; complaints kept, not shown) ---------------------------------------
LAND_FIX = Path(__file__).parent / "fixtures"
EXT = json.loads((LAND_FIX / "maharera_extensions_ivara.json").read_text(encoding="utf-8"))
COMPLAINTS = json.loads((LAND_FIX / "maharera_complaints_ivara.json").read_text(encoding="utf-8"))


def extensions_for(regno, mid):
    body = copy.deepcopy(EXT)
    body["responseObject"][0].update(projectRegistartionNo=regno, projectId=mid)
    return body


async def _read_extras(store, now, ext=None, complaints=None, asked=None, **kw):
    async def fetch(mid):
        return general(f"PR{mid - 10}")

    async def fetch_ext(mid):
        (asked if asked is not None else []).append(("ext", mid))
        return ext(mid) if ext else extensions_for(f"PR{mid - 10}", mid)

    async def fetch_complaints(mid):
        (asked if asked is not None else []).append(("complaints", mid))
        return complaints(mid) if complaints else COMPLAINTS

    return await refresh.details(store, fetch, now, fetch_extensions=fetch_ext, fetch_complaints=fetch_complaints, **kw)


async def test_extensions_and_complaints_are_kept_without_a_name():
    store = await seeded(("PR1", "wagholi", 11, {}))
    await _read_extras(store, NOW)
    doc = await store.project("PR1")
    assert doc["maharera_extensions"] == [{"from": "2032-08-16", "to": "2032-12-16", "on": None, "kind": "blanket", "reason": None}]
    c = doc["maharera_complaints"]
    assert (c["count"], c["decided"], c["heard"], c["other"]) == (3, 1, 2, 0) and len(c["items"]) == 3
    assert doc["extensions_read_at"] == doc["complaints_read_at"] == NOW
    assert "Buyer" not in repr(doc) and "Manjari" not in repr(doc)


async def test_a_failed_extras_read_keeps_the_record_and_the_details_read():
    kept = [{"from": "2030-01-01", "to": "2030-05-01", "on": None, "kind": "builder", "reason": None}]
    store = await seeded(("PR1", "wagholi", 11, {"maharera_extensions": kept, "extensions_read_at": NOW - timedelta(days=60)}))

    out = await _read_extras(store, NOW, ext=lambda mid: None, complaints=lambda mid: {"status": "0"})
    doc = await store.project("PR1")
    assert out["extras_failed"] == 2 and out["read"] == 1 and doc["details_ok"] is True
    assert doc["maharera_extensions"] == kept and doc["extensions_read_at"] == NOW - timedelta(days=60)
    assert "maharera_complaints" not in doc and "complaints_read_at" not in doc


async def test_extras_are_read_for_at_most_a_steps_share_of_records(monkeypatch):
    monkeypatch.setattr(refresh, "EXTRAS_PER_STEP", 2)
    store = await seeded(*[(f"PR{i}", "wagholi", 10 + i, {}) for i in range(1, 5)])
    asked = []
    out = await _read_extras(store, NOW, asked=asked, limit=10)
    assert out["read"] == 4 and len({mid for _, mid in asked}) == 2


async def test_a_new_complaint_moves_the_pages_date_now_that_counts_are_shown():
    store = await seeded(("PR1", "wagholi", 11, {}))
    await _read_extras(store, NOW)
    first = await store.project("PR1")
    later = NOW + timedelta(days=31)
    more = copy.deepcopy(COMPLAINTS)
    more["responseObject"].append({**more["responseObject"][0], "complaintRegistrationNo": "CC12699999",
                                   "complaintRegistrationDate": "2026-11-01 10:00:00"})
    await _read_extras(store, later, complaints=lambda mid: more)
    doc = await store.project("PR1")
    assert doc["maharera_complaints"]["count"] == 4 and doc["complaints_read_at"] == later
    assert pages.page_updated(doc) != pages.page_updated(first)


async def test_an_extension_already_seen_in_our_reads_does_not_move_the_pages_date():
    seen = [{"from": "2032-08-16", "to": "2032-12-16", "seen_at": NOW - timedelta(days=60)}]
    before = NOW - timedelta(days=40)
    facts = {"details_checked_at": before, "details_ok": True, "details_changed_at": before, "project_type":
             "Residential / Group Housing", "registered_on": "2026-09-01", "completion_at_registration": "2029-06-30",
             "completion_now": "2029-12-31", "units_total": 120, "units_booked": 70, "completion_history": seen,
             "maharera_complaints": {"count": 3, "decided": 1, "heard": 2, "other": 0}, "complaints_read_at": before}
    store = await seeded(("PR1", "wagholi", 11, facts))
    await _read_extras(store, NOW)
    doc = await store.project("PR1")
    assert doc["maharera_extensions"] and doc["details_changed_at"] == before
    fresh = await seeded(("PR1", "wagholi", 11, {**facts, "completion_history": []}))
    await _read_extras(fresh, NOW)
    assert (await fresh.project("PR1"))["details_changed_at"] == NOW   # MahaRERA's move we never saw: the history is new


async def test_a_new_certificate_reads_the_extensions_again():
    read = {"extensions_read_at": NOW - timedelta(days=40), "maharera_extensions": [], "complaints_read_at": NOW,
            "maharera_certificate_at": "2026-09-01", "details_checked_at": NOW - timedelta(days=40), "details_ok": True,
            "completion_now": "2029-12-31"}
    store = await seeded(("PR1", "wagholi", 11, read))
    asked = []
    await _read_extras(store, NOW, asked=asked)
    assert asked == []                                  # nothing new on MahaRERA's record: not read again

    async def fetch(mid):
        body = general("PR1")
        body["responseObject"]["latestCertificateGenerationDate"] = "2026-11-13"
        return body

    async def fetch_ext(mid):
        asked.append(mid)
        return extensions_for("PR1", mid)

    await store.set_project("PR1", details_checked_at=NOW - timedelta(days=40))
    await refresh.details(store, fetch, NOW, fetch_extensions=fetch_ext)
    assert asked == [11] and (await store.project("PR1"))["maharera_extensions"]
