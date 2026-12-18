"""The page doctor records each fix it applies in the platform's decision log, and its 14- and 28-day readings (and an undo) as
that decision's outcomes, while `seo_actions` stays the log it reads (docs/ARCHITECTURE.md §3, decisions)."""
from datetime import datetime, timedelta, timezone

from app.core import paths
from app.modules.newsroom.store import Store
from app.modules.seo import doctor
from app.modules.seo.actions import ACTIONS, log_fix
from app.platform import decisions

from ..fakes import FakeDb

NOW = datetime(2026, 12, 18, 9, 0, tzinfo=timezone.utc)


def page(**more):
    return {"_id": "P52100012345", "regno": "P52100012345", "page_slug": "gera-island-kharadi", "locality": "kharadi",
            "gsc_position": 9.0, "gsc_impressions": 300, "gsc_clicks": 0, "seo_description": "old words", **more}


async def _store(doc):
    db = FakeDb()
    await db.get_collection("projects").insert_one(doc)
    return db, Store(db)


async def test_a_fix_is_one_seo_fix_decision_with_its_options_in_menu_order_and_the_numbers_before():
    doc = page()
    db, store = await _store(doc)
    menu = ["faq", "description", "links", "refresh", "rival"]
    await doctor.treat(store, doc, "description", {"new": "new words"}, NOW, "seen, not clicked",
                       options=["links", "description"], menu=menu)
    [d] = await decisions.decisions_of(db, "seo_fix")
    assert d["subject"] == paths.project_path(doc) and d["choice"] == "description"
    assert d["options"] == ["description", "links"] and d["version"] == "menu:" + ",".join(menu)
    assert d["inputs"] == {"position": 9.0, "impressions": 300, "clicks": 0, "reason": "seen, not clicked"}
    [a] = db.get_collection(ACTIONS).docs
    assert a["decision_id"] == d["_id"] and a["fix"] == "description" and a["new"] == "new words"


async def test_a_fix_logged_without_a_decision_has_no_decision_id_on_its_row():
    doc = page()
    db, store = await _store(doc)
    await log_fix(store, doc, "title", NOW, old="a", new="b")
    assert "decision_id" not in db.get_collection(ACTIONS).docs[0]


async def test_the_14_and_28_day_readings_are_the_decisions_outcomes():
    doc = page()
    db, store = await _store(doc)
    await doctor.treat(store, doc, "faq", {"new": [{"topic": "price"}]}, NOW, "near page one", options=["faq"], menu=["faq"])
    await store.set_project(doc["_id"], gsc_position=7.5, gsc_impressions=420, gsc_clicks=3)
    await doctor.measure(store, NOW + timedelta(days=14))
    await doctor.measure(store, NOW + timedelta(days=28))
    [d] = await decisions.decisions_of(db, "seo_fix")
    got = [(o["metric"], o["value"]) for o in await decisions.outcomes_of(db, d["_id"])]
    assert got == [("after14", {"position": 7.5, "impressions": 420, "clicks": 3}),
                   ("after28", {"position": 7.5, "impressions": 420, "clicks": 3})]


async def test_a_fix_undone_after_28_days_says_so_on_its_decision():
    doc = page()
    db, store = await _store(doc)
    await doctor.treat(store, doc, "description", {"new": "new words"}, NOW, "seen, not clicked",
                       options=["description"], menu=["description"])
    await store.set_project(doc["_id"], gsc_position=9.0 + doctor.WORSE_BY + 3)
    out = await doctor.measure(store, NOW + timedelta(days=28))
    assert out["undone"] == 1
    [d] = await decisions.decisions_of(db, "seo_fix")
    assert ("undone", True) in [(o["metric"], o["value"]) for o in await decisions.outcomes_of(db, d["_id"])]


async def test_an_older_fix_with_no_decision_is_measured_as_before():
    doc = page()
    db, store = await _store(doc)
    await log_fix(store, doc, "faq", NOW, new=[{"topic": "price"}])
    await doctor.measure(store, NOW + timedelta(days=14))
    assert db.get_collection(ACTIONS).docs[0]["after14"]["position"] == 9.0
    assert db.get_collection(decisions.OUTCOMES).docs == []
