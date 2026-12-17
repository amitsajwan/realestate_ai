"""Our check beside an outside report: projects being built near the place or the tracked road, drive times from the place's
research, and what MahaRERA's record says about a project the report names. The item becomes an analysis; the outlet stays its source."""
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.newsroom import our_check, public
from app.modules.newsroom.config import NewsroomConfig
from app.modules.newsroom.original import Register
from app.modules.newsroom.pipeline import run_once
from app.modules.newsroom.store import Store
from app.modules.newsroom.types import CheckResult, Draft, Fact, Facts, RawItem, Relevance

from ..fakes import FakeDb
from .helpers import FakePublisher, FakeSource

NOW = datetime(2026, 11, 28, 6, 0, tzinfo=timezone.utc)
CENTRE = (18.5800, 73.9800)


def proj(n: int, dlat: float, homes: int = 200, done: str = "2029-06-30", **kw) -> dict:
    d = {"_id": f"P5210000{n:04d}", "name": f"Green Acres {n}", "page_slug": f"green-acres-{n}", "units_total": homes,
         "completion_now": done, "project_type": "Residential", "pune_place": "wagholi",
         "map_pin": {"status": "auto", "lat": CENTRE[0] + dlat, "lon": CENTRE[1]},
         "source_url": f"https://maharerait.maharashtra.gov.in/public/project/view/{n}"}
    d.update(kw)
    return d


def item_doc(title: str, text: str = "", pillar: str = "infrastructure", areas=("wagholi",)) -> dict:
    return {"_id": "r1", "raw": {"title": title, "text": text, "source": "Pune Mirror", "url": "https://news.test/1"},
            "relevance": {"keep": True, "pillar": pillar, "areas": list(areas)}}


async def centre(db, place):
    return CENTRE


async def area_view(db, place):
    return {"place_name": "Wagholi", "blocks": {"commute": {"from": "the Wagholi centre", "updated": "2026-11-20",
                                                           "rows": [{"hub": "EON IT Park", "hub_slug": "eon", "am": [25, 40], "pm": [30, 45], "km": 9.1}]}}}


def store_with(docs) -> Store:
    s = Store(FakeDb(), clock=lambda: NOW)
    s.projects.docs.extend(docs)
    return s


async def test_a_place_report_gets_the_projects_being_built_within_two_km_and_the_drive_times():
    docs = [proj(1, 0.005), proj(2, 0.010, homes=300), proj(3, 0.0, done="2025-12-31"), proj(4, 0.03), proj(5, 0.002, page_slug=None),
            proj(6, 0.001, cluster_primary="P52100000001"), proj(7, 0.004, units_total=150)]
    store = store_with(docs)
    got = await our_check.build(store, item_doc("Wagholi road widening work starts on the main junction"), NOW, Register(), centre, area_view)
    p = got["places"][0]
    assert p["place"] == "wagholi" and p["radius_km"] == 2.0 and p["projects"] == 3 and p["homes"] == 650
    assert [r["slug"] for r in p["nearest"]] == ["green-acres-7", "green-acres-1", "green-acres-2"]
    assert p["nearest"][0] == {"name": "Green Acres 7", "slug": "green-acres-7", "path": "/pune/wagholi/green-acres-7", "km": 0.4, "homes": 150, "possession": "2029-06-30",
                               "possession_to": None}
    assert p["drive"]["rows"][0]["am"] == [25, 40]
    assert got["lines"][0] == "3 projects being built within 2 km of the Wagholi centre, 650 homes, on our MahaRERA register."
    assert "EON IT Park is 25 to 40 minutes" in got["lines"][1] and got["tracker"] is None


async def test_a_tracked_road_report_checks_the_trackers_places():
    store = store_with([proj(1, 0.005)])
    seen = []

    async def where(db, place):
        seen.append(place)
        return CENTRE
    got = await our_check.build(store, item_doc("Vishrantwadi flyover work to finish by March", areas=()), NOW, Register(), where, None)
    assert got["tracker"]["slug"] == "vishrantwadi-flyover" and seen == ["vishrantwadi", "dhanori", "lohegaon"]
    assert all(p["drive"] is None for p in got["places"])


async def test_mahareras_record_is_set_against_the_figures_the_report_gives():
    store = store_with([proj(1, 0.5, homes=420, done="2029-06-30")])
    text = "Green Acres 1 (MahaRERA P52100000001) will have 420 flats, ready in 2028. Another, P52100009999, is planned."
    got = await our_check.build(store, item_doc("Builder plans towers near Wagholi", text, pillar="new_supply"), NOW, Register(), None, None)
    r = got["maharera"]
    assert r[0]["on_record"] and r[0]["report_matches"] == {"homes": True, "completion_year": False}
    assert r[1] == {"regno": "P52100009999", "on_record": False}
    assert "Green Acres 1 (P52100000001) on MahaRERA: the homes count (420) matches; the filed completion year (2029) is not in the report." in got["lines"]
    assert our_check.records_of(got) == [{"kind": "maharera", "regno": "P52100000001", "name": "Green Acres 1",
                                          "url": "https://maharerait.maharashtra.gov.in/public/project/view/1", "page": "/pune/wagholi/green-acres-1"}]   # the final address, not one that answers 308


async def test_city_wide_rules_and_reports_with_nothing_of_ours_get_no_check():
    store = store_with([proj(1, 0.005)])
    assert await our_check.build(store, item_doc("RBI keeps repo rate unchanged", pillar="rules_money", areas=()), NOW, Register(), centre, area_view) is None
    assert await our_check.build(Store(FakeDb()), item_doc("Wagholi water supply cut on Tuesday", pillar="locality_life"), NOW, Register(), centre, None) is None


def stages_with(found):
    def assess(it, now):
        return Relevance(keep=True, pillar="infrastructure", areas=["wagholi"], reason="road")

    async def extract(it, llm):
        return Facts([Fact(text="Work starts", quote="Work starts.")], as_of=it.published_at)

    async def draft(it, facts, rel, fmt, llm):
        return Draft(format="article", text="Work starts on the Wagholi road.\n\nSource: Pune Mirror, as of 27 Nov 2026.",
                     title="Wagholi road work starts", link=it.url, source_names=["Pune Mirror"])

    def check(d, facts, it):
        return CheckResult(ok=True)

    async def ours(store, doc, now):
        return found
    return {"filter": assess, "extract": extract, "draft": draft, "check": check, "our_check": ours}


async def test_a_checked_report_with_our_check_becomes_an_analysis_and_keeps_the_outlet_as_its_source():
    store = Store(FakeDb(), clock=lambda: NOW)
    it = RawItem(id="r1", source="Pune Mirror", url="https://news.test/1", title="Wagholi road work starts", text="Work starts.",
                 published_at=NOW - timedelta(days=1), fetched_at=NOW)
    found = {"as_of": "2026-11-28", "tracker": None, "places": [], "lines": ["x"],
             "maharera": [{"regno": "P52100000001", "name": "Green Acres 1", "slug": "green-acres-1", "url": "https://m.test/1", "on_record": True}]}
    await run_once(store, [FakeSource([it])], stages_with(found), FakePublisher(), object(), NOW, NewsroomConfig(daily_cap=0, auto_approve=True))
    doc = await store.get("r1")
    assert doc["kind"] == "analysis" and doc["our_check"] == found and doc["records"][0]["page"] == "/projects/green-acres-1"
    app = FastAPI()
    app.include_router(public.router, prefix="/public")
    app.dependency_overrides[public.get_store] = lambda: store
    r = TestClient(app).get("/public/news/r1").json()
    assert r["kind"] == "analysis" and r["our_check"]["lines"] == ["x"] and r["source_name"] == "Pune Mirror"
    assert r["source_url"] == "https://news.test/1" and r["table"] is None and r["corrections"] == []


async def test_without_our_check_a_report_stays_a_report():
    store = Store(FakeDb(), clock=lambda: NOW)
    it = RawItem(id="r1", source="Pune Mirror", url="https://news.test/1", title="Wagholi road work starts", text="Work starts.",
                 published_at=NOW - timedelta(days=1), fetched_at=NOW)
    await run_once(store, [FakeSource([it])], stages_with(None), FakePublisher(), object(), NOW, NewsroomConfig(daily_cap=0, auto_approve=True))
    doc = await store.get("r1")
    assert "kind" not in doc and public.kind(doc) == "report"
