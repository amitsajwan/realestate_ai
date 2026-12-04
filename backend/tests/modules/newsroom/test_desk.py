"""The news desk: stories from our own records (launches, filed completion dates moved, the week's numbers), written through the
draft and check stages with a fixed text from code when the model's fails, and never told twice."""
from datetime import datetime, timedelta, timezone

import pytest

from app.modules.newsroom import desk, original
from app.modules.newsroom.original import Register
from app.modules.newsroom.stages.check import check
from app.modules.newsroom.store import Store

from ..fakes import FakeDb

NOW = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)   # Monday 08:30 IST


def rec(n: int, homes: int, on: str = "2026-11-29", **kw) -> dict:
    d = {"_id": f"PR12600026010{n:02d}", "name": f"Skyline Heights {n}", "promoter": "Skyline Realty LLP", "pune_place": "wagholi",
         "pune_place_name": "Wagholi", "locality": "wagholi", "page_slug": f"skyline-heights-{n}", "registered_on": on,
         "units_total": homes, "completion_now": "2030-12-31", "project_type": "Residential",
         "source_url": f"https://maharerait.maharashtra.gov.in/public/project/view/{n}", "buildings": [{"floors": 22}, {"floors": 18}]}
    d.update(kw)
    return d


def moved(n: int, homes: int = 116, frm: str = "2027-06-30", to: str = "2028-12-31", seen: datetime = NOW - timedelta(days=2),
          place: str = "wagholi", name: str = "Melliza Towers", **kw) -> dict:
    return rec(n, homes, on="2023-01-01", name=f"{name} {n}", completion_now=to, units_booked=93, pune_place=place,
               pune_place_name=place.replace("_", " ").title(), page_slug=f"{name.lower().replace(' ', '-')}-{n}",
               completion_history=[{"from": frm, "to": to, "seen_at": seen}], **kw)


class FakeLlm:
    def __init__(self, parts=None):
        self.parts, self.calls = parts, 0

    async def json(self, system, user):
        self.calls += 1
        return self.parts

    async def text(self, system, user, timeout=None):
        return None


def good_parts(story) -> dict:
    """A model answer that says only what the facts say."""
    return {"title": story.title, "standfirst": story.paras[0], "body": story.paras[1:] + ["The record is on MahaRERA."],
            "background": "", "why": "A buyer may want the filed date in writing.", "check": [story.check], "question": "Have you checked it?"}


def store_with(docs) -> Store:
    store = Store(FakeDb(), clock=lambda: NOW)
    store.projects.docs.extend(docs)
    return store


async def checker(d, f, r):
    return check(d, f, r, now=NOW)


@pytest.fixture(autouse=True)
def plain_register():
    desk.configure(register=Register(), research=desk.Research())
    yield
    desk.configure(register=Register(), research=desk.Research())


# --- launches -------------------------------------------------------------------------------------------------------------------

def test_launches_are_pune_registrations_of_fifty_homes_with_a_page_registered_in_the_last_three_days_biggest_first():
    docs = [rec(1, 240), rec(2, 49), rec(3, 120, on="2026-11-20"), rec(4, 300, page_slug=None), rec(5, 80, pune_place=None),
            rec(6, 90, project_type="Commercial"), rec(7, 500, cluster_primary="PR1260002601001"), rec(8, 60, on="2026-11-27"),
            rec(9, 400, maharera_deregistered=True), rec(10, 107, name="Signature Park Building M Mhada")]
    got = original.launches(docs, Register(), NOW, set())
    assert [s.regnos[0][-2:] for s in got] == ["01", "08"]
    assert got[0].homes == 240 and got[0].kind == "launch" and got[0].link.endswith("/pune/wagholi/skyline-heights-1")


def test_a_launch_counts_the_whole_projects_homes_and_never_repeats_a_registration_of_it():
    docs = [rec(1, 30)]
    scope = {"regnos": ["PR1260002601001", "PR1260002601099"], "units_total": 70, "completion_first": "2029-06-30",
             "completion_last": "2030-12-31"}
    reg = Register(scope=lambda d, ds: scope)
    got = original.launches(docs, reg, NOW, set())
    assert len(got) == 1 and got[0].homes == 70 and "MahaRERA registrations in this project: 2." in got[0].facts
    assert original.launches(docs, reg, NOW, {"PR1260002601099"}) == []


def test_the_launch_text_from_code_passes_the_check_and_names_promoter_place_homes_buildings_and_dates():
    s = original.launches([rec(1, 240)], Register(brand=lambda d: "Skyline"), NOW, set())[0]
    d = desk.fixed_draft(s, NOW)
    raw, facts, _ = desk.materials(s, NOW)
    res = check(d, facts, raw, now=NOW)
    assert res.ok, res.problems
    assert "240 homes in 2 buildings, up to 22 floors high" in d.text and "31 December 2030" in d.text
    assert "29 November 2026" in d.text and "PR1260002601001" in d.text and "Wagholi" in d.text
    assert "maharerait.maharashtra.gov.in" in d.text and "/pune/wagholi/skyline-heights-1" in d.text
    assert d.source_names == ["MahaRERA", "Avasetu project page"]


# --- filed completion dates moved -----------------------------------------------------------------------------------------------

def test_a_moved_date_is_three_months_or_more_later_seen_this_week_and_never_mahareras_own_extension():
    docs = [moved(1), moved(2, frm="2027-06-30", to="2027-08-31"), moved(3, seen=NOW - timedelta(days=10)), moved(4, homes=30),
            moved(5, frm="2028-12-31", to="2027-06-30"), moved(6, to="2026-10-31", frm="2026-01-31")]
    reg = Register(moves=lambda d: [{**m, "blanket": d["_id"].endswith("07")} for m in original._moves(d)])
    docs += [moved(7), moved(8, seen=NOW + timedelta(days=1)),   # 8: read after this moment (a replay of the past)
             moved(9, name="Signature Park Mhada")]               # MHADA stays out of the newsroom
    rows = original.moved_dates(docs, reg, NOW, set())
    assert [r["regno"][-2:] for r in rows] == ["01"]
    assert rows[0]["months"] == 18 and rows[0]["booked"] == 93
    assert original.moved_dates(docs, reg, NOW, {rows[0]["key"]}) == []


def test_three_moves_in_one_place_in_one_week_are_one_story_and_two_are_two():
    docs = [moved(1), moved(2, homes=200), moved(3, homes=60), moved(4, place="moshi"), moved(5, place="moshi")]
    stories = original.delay_stories(original.moved_dates(docs, Register(), NOW, set()))
    kinds = sorted(s.kind for s in stories)
    assert kinds == ["delay", "delay", "delays"]
    group = next(s for s in stories if s.kind == "delays")
    assert group.homes == 376 and len(group.table["rows"]) == 3 and group.title.startswith("3 projects in Wagholi")
    d = desk.fixed_draft(group, NOW)
    raw, facts, _ = desk.materials(group, NOW)
    assert check(d, facts, raw, now=NOW).ok


def test_the_date_story_says_filed_a_later_date_and_names_the_registration_never_blame():
    page = rec(50, 745, name="Venkatesh Vanaya")
    reg = Register(page=lambda d, docs: page, name=lambda d: d["name"])
    s = original.delay_stories(original.moved_dates([moved(1, name="Vanaya Wing")], reg, NOW, set()))[0]
    d = desk.fixed_draft(s, NOW)
    raw, facts, _ = desk.materials(s, NOW)
    assert check(d, facts, raw, now=NOW).ok
    assert "filed a later completion date with MahaRERA" in d.text and "Vanaya Wing 1, a registration of Venkatesh Vanaya" in d.text
    assert "This registration (PR1260002601001) has 116 homes, and 93 of them are booked" in d.text
    for word in ("delayed by", "fault", "illegal", "violat", "penalt", "compensation"):
        assert word not in d.text.lower()


# --- the week's numbers ---------------------------------------------------------------------------------------------------------

def test_the_week_story_is_due_on_monday_morning_ist_and_counts_last_weeks_registrations_and_moves_by_place():
    assert original.week_due(NOW) and not original.week_due(NOW - timedelta(hours=3)) and not original.week_due(NOW + timedelta(days=1))
    docs = [rec(1, 240, on="2026-11-24"), rec(2, 60, on="2026-11-29", pune_place="moshi", pune_place_name="Moshi"),
            rec(3, 90, on="2026-11-30"), rec(4, 70, on="2026-11-22"), moved(5)]
    nums = original.week_numbers(docs, Register(), NOW)
    assert (nums["start"], nums["end"]) == ("2026-11-23", "2026-11-29")
    assert [(r["place_name"], r["projects"], r["homes"], r["moved"]) for r in nums["rows"]] == [("Wagholi", 1, 240, 1), ("Moshi", 1, 60, 0)]
    s = original.week_story(nums, [], NOW)
    assert s.id == "data-week-2026-w48" and s.table["total"] == {"place_name": "All of Pune", "projects": 2, "homes": 300, "moved": 1}
    d = desk.fixed_draft(s, NOW)
    raw, facts, _ = desk.materials(s, NOW)
    assert check(d, facts, raw, now=NOW).ok


def test_rent_and_drive_times_are_compared_only_with_an_earlier_reading_of_the_place():
    view = lambda month, rent, on, am: {"place_name": "Kharadi", "blocks": {  # noqa: E731
        "rent": {"month": month, "rows": [{"bhk": "2 BHK", "median": rent, "listings": 40}]},
        "commute": {"updated": on, "rows": [{"hub": "Hinjawadi", "am": am, "pm": [60, 90]}]}}}
    h = original.remember({}, "kharadi", original.research_reading(view("2026-10", 38000, "2026-10-20", [55, 80])))
    assert original.research_changes(h, {"kharadi": "Kharadi"}) == []
    h = original.remember(h, "kharadi", original.research_reading(view("2026-11", 39500, "2026-11-20", [60, 85])))
    rows = original.research_changes(h, {"kharadi": "Kharadi"})
    assert [(r["what"], r["before"], r["now"]) for r in rows] == [("2 BHK asked rent, median", 38000, 39500),
                                                                 ("9 am drive to Hinjawadi", "55 to 80 min", "60 to 85 min")]


async def test_the_week_story_carries_research_changes_when_wired_and_skips_them_when_not():
    docs = [rec(1, 240, on="2026-11-24")]
    store = store_with(docs)
    readings = iter([("2026-10", 38000, "2026-10-20", [55, 80]), ("2026-11", 39500, "2026-11-20", [60, 85])])

    async def area_view(db, place):
        month, rent, on, am = current
        return {"place_name": "Kharadi", "blocks": {"rent": {"month": month, "rows": [{"bhk": "2 BHK", "median": rent}]},
                                                    "commute": {"updated": on, "rows": [{"hub": "Hinjawadi", "am": am}]}}}

    async def places(db):
        return ["kharadi"]
    desk.configure(research=desk.Research(area_view=area_view, places=places))
    current = next(readings)
    assert await desk._research_changes(store, NOW - timedelta(days=30)) == []   # last month's reading, stored
    current = next(readings)
    got = await desk.run(store, None, checker, NOW, cap=3)
    week = await store.get(desk.item_id("data-week-2026-w48"))
    assert got["data"] == 1 and week["table"]["more"][0]["rows"][0]["now"] == 39500
    assert "In Kharadi the median asked rent for a 2 BHK moved from Rs 38,000 to Rs 39,500 a month." in week["draft"]["text"]
    store2 = store_with([rec(1, 240, on="2026-11-24")])
    desk.configure(research=desk.Research())
    await desk.run(store2, None, checker, NOW, cap=3)
    assert "more" not in (await store2.get(desk.item_id("data-week-2026-w48")))["table"]


# --- writing, the cap and repeats ----------------------------------------------------------------------------------------------

async def test_stories_are_capped_a_day_biggest_first_and_never_written_twice():
    store = store_with([rec(1, 240), rec(2, 120), rec(3, 80), rec(4, 60)])
    later = NOW + timedelta(hours=3)   # still Monday morning: the week story is not written again (its id)
    got = await desk.run(store, None, checker, NOW, cap=2)
    launches = [d for d in store.items.docs if d["desk"]["story"] == "launch"]
    assert got["data"] == 3 and sorted(d["desk"]["regnos"][0][-2:] for d in launches) == ["01", "02"]
    assert all(d["kind"] == "data" and d["status"] == "pending_review" for d in store.items.docs)
    again = await desk.run(store, None, checker, later, cap=2)
    assert again["data"] == 0 and len(store.items.docs) == 3
    nextday = await desk.run(store, None, checker, NOW + timedelta(hours=25), cap=2)
    assert nextday["data"] == 2 and len(store.items.docs) == 5


async def test_a_checked_story_is_auto_approved_like_a_checked_report_and_has_its_records_and_table():
    store = store_with([rec(1, 240)])
    await desk.run(store, None, checker, NOW + timedelta(days=1), cap=3, auto_approve=True)
    doc = store.items.docs[0]
    assert doc["status"] == "approved" and doc["table"]["rows"][0] == {"label": "Registration number", "value": "PR1260002601001"}
    assert {r["kind"] for r in doc["records"]} == {"maharera", "page"}
    assert doc["records"][0]["url"].startswith("https://maharerait") and doc["desk"]["written_by"] == "code"


async def test_the_models_text_is_used_when_it_passes_the_check():
    s = original.launches([rec(1, 240)], Register(), NOW, set())[0]
    llm = FakeLlm(good_parts(s))
    d, res, by = await desk.write(s, llm, checker, NOW)
    assert by == "model" and res.ok and "A buyer may want the filed date in writing." in d.text
    assert d.source_names == ["MahaRERA", "Avasetu project page"] and d.link.endswith("/pune/wagholi/skyline-heights-1")


async def test_a_model_text_with_an_invented_figure_or_name_falls_back_to_the_text_from_code():
    s = original.launches([rec(1, 240)], Register(), NOW, set())[0]
    bad = {**good_parts(s), "body": ["Prices start at Rs 85 lakh, says Rajesh Kumar of the sales team.", "It has 300 homes."]}
    d, res, by = await desk.write(s, FakeLlm(bad), checker, NOW)
    assert by == "code" and res.ok and "Rajesh" not in d.text
    d2, _, by2 = await desk.write(s, FakeLlm(None), checker, NOW)   # the model gave nothing
    assert by2 == "code" and d2.text == d.text


async def test_a_story_whose_texts_all_fail_is_not_written_and_waits_before_it_is_tried_again():
    store = store_with([rec(1, 240)])

    async def refuse(d, f, r):
        from app.modules.newsroom.types import CheckResult
        return CheckResult(ok=False, problems=["no"])
    got = await desk.run(store, None, refuse, NOW + timedelta(days=1), cap=3)
    assert got == {"data": 0, "data_failed": 1} and store.items.docs == []
    assert (await desk.run(store, None, refuse, NOW + timedelta(days=1, hours=3), cap=3))["data_failed"] == 0


async def test_the_runner_step_is_off_with_the_switch(monkeypatch):
    from app.modules.newsroom import runner
    from app.modules.newsroom.config import NewsroomConfig
    store = store_with([rec(1, 240)])
    counts = {}
    await runner._desk(store, {"check": checker}, None, NOW, NewsroomConfig(data_stories=False), counts)
    assert counts == {} and store.items.docs == []
    await runner._desk(store, {"check": checker}, None, NOW + timedelta(days=1), NewsroomConfig(data_stories=True, data_daily_cap=3), counts)
    assert counts["data"] == 1
