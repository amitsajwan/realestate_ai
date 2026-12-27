"""The page doctor learns from its own results: a fix that does worse than leaving a page alone is rested, one that did nothing on
a page is not repeated there, and every fifth page is left alone so there is something to compare with."""
from datetime import datetime, timezone

from app.core import paths
from app.modules.newsroom.store import Store
from app.modules.seo import doctor
from app.modules.seo.actions import ACTIONS

from ..fakes import FakeDb

NOW = datetime(2026, 12, 27, 9, 0, tzinfo=timezone.utc)


def row(fix, tried, measured, median, improved):
    return {"fix": fix, "tried": tried, "measured": measured, "median_gain": median, "improved_pct": improved, "reverted": 0}


# the table as it stood on 2026-12-26
TODAY = [row("rival", 3, 1, 2.0, 100), row("links", 193, 67, -0.5, 37), row("refresh", 19, 6, -1.45, 0),
         row("description", 44, 0, None, None), row("title", 498, 271, 0.0, 48)]


def test_links_rest_on_todays_numbers_and_refresh_has_too_few_to_say():
    assert doctor.resting(TODAY) == {"links"}
    menu = doctor.order(TODAY)
    assert menu[:2] == ["rival", "faq"] and menu[-1] == "links"
    assert menu.index("description") < menu.index("refresh")   # 44 are waiting for their reading: not "under-tried" any more


def test_a_fix_no_worse_than_leaving_the_page_alone_does_not_rest():
    assert doctor.resting(TODAY + [row("none", 60, 40, -1.0, 30)]) == set()
    assert doctor.resting(TODAY + [row("none", 60, 40, 0.5, 55)]) == {"links"}
    assert doctor.resting(TODAY + [row("none", 6, 3, -5.0, 0)]) == {"links"}   # too few left alone to be the bar


async def test_a_link_slot_that_did_not_move_a_page_is_not_given_to_it_again():
    db = FakeDb()
    before = {"position": 12.0, "impressions": 40, "clicks": 0}
    for regno, fix, after in (("A", "links", 13.0), ("B", "links", 9.0), ("C", "refresh", 12.0), ("D", "links", None)):
        await db.get_collection(ACTIONS).insert_one({"regno": regno, "fix": fix, "before": before, "reverted": False,
                                                     "after14": {"position": after} if after else None, "after28": None})
    assert await doctor.did_not_move(Store(db)) == {"A": {"links"}, "C": {"refresh"}}


def page(n):
    return {"_id": f"P{n}", "regno": f"P{n}", "page_slug": f"page-{n}", "locality": "wakad", "gsc_position": 12.0,
            "gsc_impressions": 100, "gsc_clicks": 0}


async def _round(monkeypatch, db, pages, fixes, table=()):
    async def pick(store, docs, now, limit=doctor.PER_DAY, rivals=None):
        return [(d, "near page one") for d in pages]

    async def applicable(*a, **k):
        return {f: dict(info) for f, info in fixes.items()}

    async def results(store):
        return list(table)

    async def nothing(*a, **k):
        return {}

    async def active(*a, **k):
        return []

    for name, fn in (("pick", pick), ("applicable", applicable), ("results", results), ("_index_states", nothing),
                     ("log_templates", nothing), ("active", active)):
        monkeypatch.setattr(doctor, name, fn)
    monkeypatch.setattr(doctor.rival, "targets", nothing)
    monkeypatch.setattr(doctor, "on_hold", lambda now: False)
    for d in pages:
        await db.get_collection("projects").insert_one(dict(d))
    return await doctor.run_once(Store(db), NOW, force=True)


async def test_every_fifth_page_is_left_alone_and_logged(monkeypatch):
    db = FakeDb()
    out = await _round(monkeypatch, db, [page(n) for n in range(10)], {"links": {}})
    logged = [a["fix"] for a in db.get_collection(ACTIONS).docs]
    assert out["treated"] == 8 and logged.count("links") == 8 and logged.count("none") == 2
    left = next(a for a in db.get_collection(ACTIONS).docs if a["fix"] == "none")
    doc = await Store(db).project(left["regno"])
    assert doc.get("page_fix_at") == NOW and not doc.get("seo_link_slot_until")
    assert left["path"] == paths.project_path(doc) and left["before"]["position"] == 12.0


async def test_a_resting_fix_is_applied_once_a_day(monkeypatch):
    db = FakeDb()
    out = await _round(monkeypatch, db, [page(n) for n in range(4)], {"links": {}}, TODAY)
    assert out["treated"] == 1 and [a["fix"] for a in db.get_collection(ACTIONS).docs] == ["links"]
