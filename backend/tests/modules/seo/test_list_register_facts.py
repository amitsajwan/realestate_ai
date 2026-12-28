"""What a list card and a size list's "at a glance" say from the MahaRERA land sheets (seo/facets.py, areastats/landview.py)."""
from datetime import datetime, timedelta, timezone

from app.modules.seo import facets
from app.modules.seo.facets import Facet

NOW = datetime(2026, 11, 15, tzinfo=timezone.utc)


def _doc(i, completion="2028-06-30", size=900):
    return {"home_sizes": [{"bhk": "2 BHK", "low": size, "high": size, "kind": "carpet area"}],
            "_id": f"P{i}", "regno": f"P{i}", "name": f"Project {i}", "page_slug": f"project-{i}", "pune_place": "wagholi",
            "promoter": f"Builder {i}", "completion_now": completion, "registered_on": "2025-03-01", "units_total": 100,
            "units_booked": 40, "prices": {"at": NOW - timedelta(days=3), "rows": [
                {"bhk": "2 BHK", "from_inr": 5_600_000 + i, "to_inr": None, "official": True, "all_in": True, "sources": [{"site": "builder.in"}]}]}}


def _sheet(cases=None):
    facts = {} if cases is None else {"court_cases": {"answer": bool(cases), "cases": cases}}
    return {"land_sqm": 8094, "layout_sqm": 8094, "open_space_sqm": 2000, "captured_at": "2026-11-01", "facts": facts}


def test_a_list_card_says_the_land_and_court_cases_its_project_page_does():
    ongoing = [{"court": "Civil Court, Pune", "number": "12", "year": 2024, "status": "ongoing"}]
    sheets = {"P1": _sheet(ongoing), "P2": _sheet([])}
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), [_doc(1), _doc(2), _doc(3)], NOW, sheets=sheets)
    one, two, three = v["rows"]
    assert one["land"]["acres"] == 2 and one["land"]["regno"] is None
    assert one["court"] == {"text": "MahaRERA lists 1 court case for this project: 1 ongoing.", "listed": True}
    assert two["court"]["listed"] is False
    assert three["land"] is None and three["court"] is None     # no sheet read: nothing said, never "no cases"


def test_a_size_list_at_a_glance_counts_carpet_areas_possession_years_and_court_cases():
    docs = [_doc(1, size=850), _doc(2, completion="2027-03-31", size=1010), _doc(3, completion="2027-12-31", size=900)]
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), docs, NOW, sheets={"P1": _sheet([]), "P2": _sheet()})
    assert v["glance"] == {"projects": 3, "pace_median": None, "carpet": {"low": 850, "high": 1010, "projects": 3},
                           "possession": [{"year": 2027, "projects": 2}, {"year": 2028, "projects": 1}],
                           "court": {"read": 1, "listed": 0}}


def test_a_list_without_sheets_or_areas_leaves_those_parts_out():
    doc = _doc(1)
    del doc["home_sizes"]
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), [doc], NOW)
    assert v["glance"]["carpet"] is None and v["glance"]["court"] is None
    assert facets.facet_view(Facet("wagholi", "all", possession=2028), [doc], NOW)["glance"] is None


def test_a_list_card_says_selling_pace_and_the_builders_dates_as_its_project_page_does():
    # nine projects booking 40% over the twenty months since registration: enough peers for the area's middle to be said
    docs = [{**_doc(i), "units_total": 100, "units_booked": 40, "completion_at_registration": "2028-06-30"} for i in range(1, 11)]
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), docs, NOW)
    row = v["rows"][0]
    assert row["selling_pace"].endswith("% of its homes booked a year (40 of 100 so far)")
    assert row["builder_record"] and "kept their date" in row["builder_record"]
    assert v["glance"]["pace_median"].lower().startswith("the middle wagholi project:")
