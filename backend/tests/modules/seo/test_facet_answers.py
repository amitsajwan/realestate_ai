"""What a list page's answer says, against what the list holds (docs/plan/page-facts.md): an "earliest" date is one still ahead,
and a count is the whole list's, not the rows a page has room for (app/modules/seo/facets.py)."""
from datetime import datetime, timedelta, timezone

from app.modules.seo import facets
from app.modules.seo.facets import Facet

NOW = datetime(2026, 11, 15, tzinfo=timezone.utc)


def _doc(i, completion="2028-06-30", registered="2025-03-01", rows=(("2 BHK", 5_600_000),), name=None):
    return {"_id": f"P{i}", "regno": f"P{i}", "name": name or f"Project {i}", "page_slug": f"project-{i}", "pune_place": "wagholi",
            "promoter": f"Builder {i}", "completion_now": completion, "registered_on": registered, "units_total": 100,
            "units_booked": 40, "page_text": "Written.", "search_state": {"in": True, "at": NOW - timedelta(days=60)},
            "prices": {"at": NOW - timedelta(days=3), "rows": [
                {"bhk": b, "from_inr": lo + i, "to_inr": None, "official": True, "all_in": True, "sources": [{"site": "builder.in"}]}
                for b, lo in rows]}}


def test_the_earliest_possession_named_is_one_still_ahead_never_a_date_that_has_passed():
    # Wagholi's answers named Mainland Valencia (filed for Dec 2018) as the earliest completion (2026-12-12): late, not early
    docs = [_doc(1, completion="2026-03-31", name="Late One"), _doc(2, completion="2026-12-31", name="Next One")]
    v = facets.facet_view(Facet("wagholi", "all", possession=2026), docs, NOW)
    assert "The earliest still ahead is Next One (31 Dec 2026)." in v["answer"]
    assert "Late One" not in v["answer"]


def test_a_list_whose_dates_have_all_passed_names_no_earliest():
    v = facets.facet_view(Facet("wagholi", "all", possession=2026), [_doc(1, completion="2026-03-31")], NOW)
    assert "earliest" not in v["answer"].lower()


def test_new_launches_name_the_earliest_completion_still_ahead():
    docs = [_doc(1, completion="2026-06-30", registered="2026-01-10"), _doc(2, completion="2027-09-30", registered="2026-02-10")]
    v = facets.facet_view(Facet("wagholi", "new-launches"), docs, NOW)
    assert "The earliest filed completion date among them is 30 Sep 2027." in v["answer"]


def test_a_list_answer_counts_the_whole_list_as_its_title_does_not_the_rows_shown():
    docs = [_doc(i) for i in range(1, facets.MAX_ROWS + 6)]
    v = facets.facet_view(Facet("wagholi", "all", possession=2028), docs, NOW)
    n = facets.MAX_ROWS + 5
    assert len(v["rows"]) == facets.MAX_ROWS and v["count"] == n
    assert f"{n} on MahaRERA" in v["title"] and f"{n} projects" in v["answer"]


def test_a_size_list_sends_every_project_it_counts():
    # Bavdhan's 3 BHK page said 49 projects and showed 30; some of the rest came back under "no checked price" (2026-12-28)
    docs = [_doc(i) for i in range(1, facets.MAX_ROWS + 20)]
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), docs, NOW)
    assert len(v["rows"]) == v["count"] == facets.MAX_ROWS + 19
    assert "₹56 lakh to ₹56 lakh" in v["answer"] or "to ₹" in v["answer"]


def test_the_place_price_table_counts_what_its_size_link_opens():
    # a sold-out project has a 2 BHK price but no place on the 2 BHK list: the table counted it (Wagholi: 44 against 42)
    sold = {**_doc(9, name="Sold Out"), "units_booked": 100}
    docs = [_doc(1), _doc(2), _doc(3), sold]
    table = next(s for s in facets.place_prices("wagholi", docs, NOW)["sizes"] if s["bhk"] == 2)
    listed = facets.facet_view(Facet("wagholi", "all", bhk=2), docs, NOW)
    assert table["projects"] == listed["count"] == 3
    assert table["cheapest"]["name"] == listed["rows"][0]["name"] and table["low"] == listed["rows"][0]["price_from"]
