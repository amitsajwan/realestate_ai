"""One rule for what a project sells (areastats.pages.use), after Raisoni Tech Tower, Kharadi (17 shops and offices, no home) was
described as homes, warned about "homes booked" and its buyer asked for a BHK (owner, 2026-12-29)."""
from datetime import date

import pytest

from app.modules.areastats import pages
from app.modules.areastats.cautions import cautions

SHOPS_ONLY = {"regno": "P52100054776", "building_totals": {"units_residential": 0, "units_other": 17}}
BOTH = {"building_totals": {"units_residential": 108, "units_other": 34}}


@pytest.mark.parametrize("doc,use", [
    (SHOPS_ONLY, pages.COMMERCIAL), ({"project_type": "Commercial"}, pages.COMMERCIAL), ({"regno": "PC1260002602605"}, pages.COMMERCIAL),
    (BOTH, pages.MIXED), ({"project_type": "Mixed Use"}, pages.MIXED), ({"project_type": "Residential"}, pages.HOMES),
    ({"building_totals": {"units_residential": 80, "units_other": 0}}, pages.HOMES), ({"home_sizes": [{"bhk": "2 BHK"}]}, pages.HOMES),
    ({"project_type": "Others"}, pages.UNKNOWN), ({}, pages.HOMES), ({"project_type": "Plotted Development"}, pages.PLOTS),
])
def test_the_filing_says_what_is_sold(doc, use):
    assert pages.use(doc) == use


def test_homes_in_one_registration_and_shops_in_another_is_mixed():
    assert pages.project_use([{"project_type": "Residential"}, SHOPS_ONLY]) == pages.MIXED


def test_a_slow_sales_line_never_calls_shops_homes():
    doc = {**SHOPS_ONLY, "registered_on": "2024-01-10", "completion_now": "2029-12-31", "units_total": 17, "units_booked": 3}
    slow = next(c for c in cautions(doc, today=date(2026, 12, 29)) if c["key"] == "slow")
    assert slow["text"] == "Only 18% of shops and offices are booked 2 years after registration."


def test_a_search_description_that_calls_shops_homes_is_not_used():
    text = "Homes of 450 sq ft in Kharadi."
    assert pages.search_description({**SHOPS_ONLY, "page_summary": text}) is None
    assert pages.search_description({"project_type": "Residential", "page_summary": text}) == text
