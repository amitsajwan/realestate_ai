"""Which stored description a project page sends for search, and which far places are in search (owner's SEO list, 2026-12-24)."""
from app.modules.areastats import demand, pages, searchconsole

from .test_pages import FULL, seeded

VJ = "VJ IndiLife Wakad in Wakad, Pune offers 475 homes (470 booked) with completion by 30 Jun 2027."


def test_a_stored_line_without_a_home_type_or_size_is_not_sent():
    assert pages.search_description({"page_summary": VJ}) is None
    for said in ("Studios in Wakad.", "2 BHK in Wakad.", "1 RK homes.", "Homes of 650 sq ft.", "Plots in Talegaon.", "Office spaces and offices."):
        assert pages.search_description({"page_summary": said}) == said


def test_the_doctors_line_comes_first_unless_only_the_summary_says_the_homes():
    assert pages.search_description({"seo_description": "3 BHK in Baner.", "page_summary": "2 BHK."}) == "3 BHK in Baner."
    assert pages.search_description({"seo_description": VJ, "page_summary": "Studios in Wakad."}) == "Studios in Wakad."


GOOD = {**FULL, "page_text": "Written from the record.", "prices": {"rows": [{"bhk": 2}]}}


async def far_and_near():
    db, store = await seeded(("P1", "Far One", None, {**GOOD, "pune_place": "junnar"}), ("P2", "Near One", "wagholi", {**GOOD, "pune_place": "wagholi"}),
                             ("P3", "Taluka One", None, {**GOOD, "pune_place": "taluka_velhe", "pune_place_name": "Velhe taluka"}))
    await pages.assign_all(store)
    async def out():
        return {p["slug"]: p["indexable"] for p in await pages.places(db)}
    return db, store, out


async def test_a_far_place_nobody_searches_for_leaves_search_and_a_near_one_never_does():
    db, store, out = await far_and_near()
    assert await out() == {"junnar": 1, "wagholi": 1, "taluka-velhe": 1}          # no reading yet: nothing changes
    await store.set_mark(searchconsole.MARK, place_searches={"baner": 40, "junnar": 0})
    assert await out() == {"junnar": 0, "wagholi": 1, "taluka-velhe": 0}
    assert {p["slug"] for p in await pages.places(db) if p.get("unsearched")} == {"junnar", "taluka-velhe"}
    await store.set_mark(searchconsole.MARK, place_searches={"taluka-velhe": 3})
    assert await out() == {"junnar": 0, "wagholi": 1, "taluka-velhe": 1}


async def test_a_far_place_comes_back_with_a_search_that_names_it():
    db, store, out = await far_and_near()
    await store.set_mark(searchconsole.MARK, place_searches={"baner": 40})
    await db.get_collection(demand.DEMAND).insert_one({"_id": "flats in junnar", "phrase": "flats in junnar", "gsc": {"impressions": 5}})
    assert (await out())["junnar"] == 1


def test_a_places_searches_are_its_page_and_lists_not_its_projects():
    n = lambda i: {"impressions": i, "clicks": 0, "position": 9.0}
    counts = {"/pune/shirur": n(2), "/pune/shirur/2-bhk": n(3), "/projects/area/shirur": n(1), "/pune/shirur/green-park": n(50), "/localities/baner": n(9)}
    assert searchconsole.place_searches(counts, {"/pune/shirur/green-park"}) == {"shirur": 6}
