"""The trackers' reference facts (core/pune_infra): every fact and place names its source, positions are whole and in Pune
district, the check date is real, and a village we could not place is listed without a position, never pinned at a guess."""
from datetime import date

import pytest

from app.core import pune_infra

TODAY = date(2026, 12, 4)


@pytest.mark.parametrize("slug", ["pune-ring-road", "purandar-airport", "pune-metro-line-3"])
def test_each_tracker_reference_loads_with_sources_and_a_check_date(slug):
    d = pune_infra.get(slug)
    assert d is not None and pune_infra.check(d, TODAY) is d
    out = pune_infra.public(slug)
    assert out["facts"] and all(f["source"] for f in out["facts"]) and out["sources"]


def test_the_ring_road_lists_msrdcs_22_villages_and_places_only_the_checked_ones():
    d = pune_infra.get("pune-ring-road")
    villages = [p for p in d["points"] if p["kind"] == "village"]
    assert len(villages) == 22
    assert round(sum(p["value"] for p in villages), 2) == 475.72   # MSRDC's own total for the stretch
    assert {p["name"] for p in pune_infra.placed(d) if p["kind"] == "village"} == {"Parandwadi", "Urse", "Talegaon", "Wadgaon", "Indori", "Alandi"}


def test_the_airport_site_centre_is_the_middle_of_its_placed_villages():
    c = pune_infra.centre(pune_infra.get("purandar-airport"))
    assert c is not None and 18.35 < c[0] < 18.38 and 74.06 < c[1] < 74.13


@pytest.mark.parametrize("bad, why", [
    ({"checked_on": "2026-12-05"}, "future"),
    ({"facts": [{"label": "x", "value": "1", "source": "nobody"}]}, "no known source"),
    ({"points": [{"name": "Somewhere", "kind": "village", "lat": 18.6, "source": "s"}]}, "half a position"),
    ({"points": [{"name": "Mumbai", "kind": "village", "lat": 19.07, "lng": 72.87, "source": "s"}]}, "outside Pune"),
])
def test_a_bad_edit_is_refused(bad, why):
    d = {"slug": "x", "checked_on": "2026-12-01", "sources": [{"id": "s", "name": "S", "url": "https://example.com"}],
         "facts": [], "points": [], **bad}
    with pytest.raises(pune_infra.InfraError, match=why):
        pune_infra.check(d, TODAY)


def test_facts_older_than_ninety_days_are_named_stale():
    assert not pune_infra.stale({"checked_on": "2026-12-04"}, TODAY)
    assert pune_infra.stale({"checked_on": "2026-08-01"}, TODAY)
