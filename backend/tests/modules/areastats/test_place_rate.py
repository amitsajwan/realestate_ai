"""A place's ₹ per sq ft of carpet area (areastats.pagefacts.place_rate), as the place hub states it (owner 2026-12-16: "I need
mathematics and data"). Each project counts once, at the median of its sizes' rates; the place's rate is the median of the
projects', its spread the middle half by quartiles; only carpet-area prices are used, and the working comes back with the figure.
Every expected number below is worked by hand in its comment."""
from datetime import datetime, timedelta, timezone

import pytest

from app.modules.areastats import pagefacts
from app.modules.seo import facets

NOW = datetime(2026, 12, 16, tzinfo=timezone.utc)


def _row(bhk, inr, sqft=None, kind="carpet area"):
    return {"bhk": bhk, "from_inr": inr, "to_inr": None, "all_in": True, "sqft": sqft, "area_kind": kind if sqft else None,
            "per_sqft": round(inr / sqft) if sqft else None, "sources": []}


def _shown(*rows, read_at="2026-12-10"):
    return {"read_at": read_at, "rows": list(rows)}


@pytest.mark.parametrize("base,sqft", [(8_000_000, 760), (2_000_000, 400), (4_000_000, 900), (4_000_000, 1200), (3_000_000, None),
                                       (25_000_000, 2100), (2_900_000, 500)])
def test_before_taxes_undoes_the_all_inclusive_footing_to_the_rupee(base, sqft):
    assert abs(pagefacts.before_taxes(pagefacts.add_taxes(base, sqft), sqft) - base) <= 1


def test_a_before_taxes_rate_is_the_all_inclusive_one_without_gst_stamp_duty_and_registration():
    # ₹80 L before taxes = 80,00,000 x 1.12 + 30,000 (registration capped) = ₹89,90,000 all in; on 760 sq ft carpet:
    # 89,90,000 / 760 = ₹11,829 all in, 80,00,000 / 760 = ₹10,526 before taxes
    [s] = pagefacts.carpet_sizes(_shown(_row("2 BHK", 8_990_000, 760)))
    assert s == {"bhk": "2 BHK", "sqft": 760, "from_inr": 8_990_000, "per_sqft": 11_829, "before_taxes": 10_526}


def test_only_carpet_area_counts_and_the_rest_is_counted_as_left_out():
    out = pagefacts.place_rate([
        ("A", "a", _shown(_row("2 BHK", 9_000_000, 750))),
        ("B", "b", _shown(_row("2 BHK", 9_000_000, 1_050, kind="saleable area"))),       # saleable: 30-40% over carpet, left out
        ("C", "c", _shown(_row("2 BHK", 9_000_000, 900, kind="area kind not stated"))),  # kind unknown, left out
        ("D", "d", _shown(_row("3 BHK", 12_000_000))),                                   # no size at all
        ("E", "e", _shown(_row("All homes", 5_000_000, 500))),                           # not one home's price: not priced
        ("F", "f", None),
    ])
    assert (out["projects"], out["priced"], out["other_kind"], out["no_size"]) == (1, 4, 2, 1)
    assert out["per_sqft"] is None                     # one project is not a place's rate
    assert [u["slug"] for u in out["used"]] == ["a"]   # the working is there all the same


def _place(rates):
    """Projects with one 2 BHK of 1,000 sq ft carpet each, at these all-inclusive rates per sq ft."""
    return [(f"P{i}", f"p{i}", _shown(_row("2 BHK", r * 1_000, 1_000))) for i, r in enumerate(rates)]


def test_the_place_rate_is_the_median_project_and_its_spread_the_middle_half():
    out = pagefacts.place_rate(_place([9_000, 10_000, 11_000, 12_000, 13_000]))
    # median of 9, 10, 11, 12, 13 thousand = 11,000; inclusive quartiles at positions 1 and 3 of 0..4 = 10,000 and 12,000
    assert (out["per_sqft"], out["q1"], out["q3"], out["low"], out["high"]) == (11_000, 10_000, 12_000, 9_000, 13_000)
    assert out["projects"] == 5 and out["unusual"] == []


def test_under_five_projects_the_place_has_no_rate():
    out = pagefacts.place_rate(_place([9_000, 10_000, 11_000, 12_000]))
    assert out["per_sqft"] is None and out["projects"] == 4 and out["min_projects"] == 5


def test_a_project_with_many_sizes_counts_once_at_its_own_median():
    many = ("Big", "big", _shown(_row("1 BHK", 7_000_000, 500), _row("2 BHK", 16_000_000, 1_000), _row("3 BHK", 30_000_000, 1_500)))
    out = pagefacts.place_rate(_place([10_000, 10_000, 11_000, 11_000]) + [many])
    big = next(u for u in out["used"] if u["slug"] == "big")
    # its sizes: 14,000, 16,000 and 20,000 per sq ft -> its own rate 16,000; the place: median of 10, 10, 11, 11, 16 thousand
    assert big["per_sqft"] == 16_000 and len(big["sizes"]) == 3
    assert out["per_sqft"] == 11_000 and out["projects"] == 5


def test_an_unusual_project_is_named_and_kept_and_barely_moves_the_median():
    out = pagefacts.place_rate(_place([10_000, 10_500, 11_000, 11_500, 12_000, 30_000]))
    # median of six = (11,000 + 11,500) / 2 = 11,250; quartiles 10,625 and 11,875 (IQR 1,250), upper fence 11,875 + 1.5 x 1,250
    # = 13,750: 30,000 is past it. A mean would have said 14,167.
    assert out["per_sqft"] == 11_250 and (out["q1"], out["q3"]) == (10_625, 11_875)
    assert out["unusual"] == ["p5"] and out["high"] == 30_000 and out["projects"] == 6


def test_a_size_gets_its_own_rate_once_three_projects_price_it_on_carpet():
    rows = [("P1", "p1", _shown(_row("2 BHK", 10_000_000, 1_000), _row("3 BHK", 18_000_000, 1_500))),
            ("P2", "p2", _shown(_row("2 BHK", 11_000_000, 1_000), _row("3 BHK", 19_500_000, 1_500))),
            ("P3", "p3", _shown(_row("2 BHK", 12_000_000, 1_000))),
            ("P4", "p4", _shown(_row("2 BHK", 9_000_000, 1_000))),
            ("P5", "p5", _shown(_row("2 BHK", 9_500_000, 1_000), _row("3 BHK", 16_500_000, 1_500)))]
    out = pagefacts.place_rate(rows)
    # 2 BHK: 9,000 9,500 10,000 11,000 12,000 -> 10,000; 3 BHK: 11,000 12,000 13,000 -> 12,000; 4 BHK: none
    assert [(s["bhk"], s["projects"], s["per_sqft"], s["low"], s["high"]) for s in out["sizes"]] == [
        ("2 BHK", 5, 10_000, 9_000, 12_000), ("3 BHK", 3, 12_000, 11_000, 13_000)]


def test_the_reading_dates_span_the_projects_used():
    rows = [(f"P{i}", f"p{i}", _shown(_row("2 BHK", 10_000_000, 1_000), read_at=d)) for i, d in
            enumerate(["2026-12-01", "2026-11-20", "2026-12-12", "2026-12-05", "2026-12-08"])]
    out = pagefacts.place_rate(rows)
    assert (out["read_from"], out["read_to"]) == ("2026-11-20", "2026-12-12")


def _doc(i, quote, inr, all_in=True):
    src = {"site": "s.com", "url": None, "official": False, "quote": quote}
    row = {"bhk": "2 BHK", "from_inr": inr, "to_inr": None, "official": False, "all_in": all_in, "sources": [src]}
    return {"_id": f"P{i}", "regno": f"P{i}", "name": f"Project {i}", "page_slug": f"project-{i}", "pune_place": "upper_kharadi",
            "promoter": f"Builder {i}", "completion_now": "2029-06-30", "registered_on": "2025-03-01", "units_total": 100,
            "page_text": "Written.", "search_state": {"in": True, "at": NOW - timedelta(days=60)},
            "prices": {"at": NOW - timedelta(days=2), "rows": [row]}}


def test_the_place_prices_answer_carries_the_rate_from_what_the_sites_said():
    docs = [_doc(i, f"2 BHK {sqft} sq ft carpet area from ₹{inr / 100_000:.0f} lakh all inclusive", inr)
            for i, (sqft, inr) in enumerate([(700, 7_700_000), (750, 8_625_000), (760, 9_120_000), (800, 10_000_000), (720, 9_360_000)])]
    # a before-taxes ₹80 L on 760 sq ft carpet is ₹89.9 L all in: 11,829 per sq ft (the footing every price is shown on)
    docs.append(_doc(9, "2 BHK 760 sq ft carpet ₹80 lakh onwards + taxes", 8_000_000, all_in=False))
    docs.append(_doc(10, "2 BHK 1,050 sq ft saleable area ₹95 lakh", 9_500_000))
    rate = facets.place_prices("upper_kharadi", docs, NOW)["rate"]
    # rates: 11,000 11,500 12,000 12,500 13,000 and 11,829; median of six = (11,829 + 12,000) / 2 = 11,914.5 -> 11,914
    # (Python rounds half to even)
    assert (rate["projects"], rate["priced"], rate["other_kind"]) == (6, 7, 1)
    assert rate["per_sqft"] == 11_914
    assert sorted(u["per_sqft"] for u in rate["used"]) == [11_000, 11_500, 11_829, 12_000, 12_500, 13_000]
