"""The rounded price idea (app/modules/areastats/priceidea.py, prices.ideas/starts, pricing.no_seen)."""
from datetime import datetime, timedelta, timezone

from app.modules.areastats import priceidea, prices, pricing

NOW = datetime(2026, 10, 31, 9, 0, tzinfo=timezone.utc)


def seen(bhk, from_inr, to_inr=None, site="a.example", quote=None):
    return {"bhk": bhk, "from_inr": from_inr, "to_inr": to_inr, "site": site, "url": f"https://{site}/p",
            "quote": quote or f"{bhk} from {from_inr}"}


def agreed(bhk, from_inr):
    return {"bhk": bhk, "from_inr": from_inr, "to_inr": None, "official": False,
            "sources": [{"site": "a.example", "url": "https://a.example/p", "official": False, "quote": f"{bhk} line"},
                        {"site": "b.example", "url": "https://b.example/p", "official": False, "quote": "other"}]}


def test_one_price_becomes_a_rounded_band_never_the_site_figure():
    assert priceidea.band(23_400_000) == (22_000_000, 26_000_000)        # ₹2.34 Cr -> about ₹2.2 - 2.6 Cr
    assert priceidea.band(7_250_000) == (7_000_000, 8_000_000)           # ₹72.5 L -> about ₹70 - 80 L
    assert priceidea.band(27_700_000, 45_000_000) == (26_000_000, 45_000_000)


def test_a_size_one_site_prices_is_an_idea_and_a_published_size_is_not():
    p = {"at": NOW - timedelta(days=2), "rows": [agreed("4 BHK", 27_700_000)],
         "seen": [seen("3 BHK", 23_400_000), seen("4 BHK", 27_700_000), seen("3 BHK", 24_000_000, 26_000_000, site="b.example")]}
    # before-taxes readings, so each is shown with the taxes added (2026-12-11)
    assert prices.ideas(p, NOW) == [{"bhk": "3 BHK", "from_inr": 26_238_000, "to_inr": 29_150_000, "all_in": True}]
    assert prices.starts(p, NOW) == {"3 BHK": 26_238_000, "4 BHK": 27_700_000 + 3_324_000 + 30_000}


def test_an_old_reading_and_a_price_too_high_for_its_size_give_no_idea():
    assert prices.ideas({"at": NOW - timedelta(days=60), "rows": [], "seen": [seen("2 BHK", 7_000_000)]}, NOW) == []
    bad = seen("2 BHK", 96_000_000, quote="2 BHK 750 sq ft ₹9.6 Cr")
    assert prices.ideas({"at": NOW, "rows": [], "seen": [bad]}, NOW) == []


def test_the_area_band_needs_three_projects_and_a_far_off_project_price_is_dropped():
    starts = [{"2 BHK": 6_500_000, "3 BHK": 9_000_000}, {"2 BHK": 7_200_000}, {"2 BHK": 8_000_000, "3 BHK": 9_500_000}]
    area = priceidea.area_bands(starts)
    assert [a["bhk"] for a in area] == ["2 BHK"]
    assert area[0]["projects"] == 3 and area[0]["low"] <= 6_500_000 and area[0]["high"] >= 7_600_000
    rows = priceidea.project_bands([{"bhk": "2 BHK", "from_inr": 30_000_000, "to_inr": None},
                                    {"bhk": "3 BHK", "from_inr": 9_000_000, "to_inr": None}], area)
    assert [r["bhk"] for r in rows] == ["3 BHK"]     # ₹3 Cr for a 2 BHK where the middle is ₹72 L is a misread


def test_upper_kharadi_and_wagholi_prices_read_before_seen_are_due_once_more():
    base = {"_id": "P1", "regno": "P1", "name": "P", "page_slug": "p", "promoter": "B", "completion_now": "2028-06-30",
            "registered_on": "2025-01-01", "units_total": 100, "units_booked": 10}
    read = {"at": NOW - timedelta(days=3), "rows": [], "read": [{"site": "a.example", "ok": True}]}
    d = {**base, "pune_place": "wagholi", "prices": read, "prices_tried_at": NOW - timedelta(days=3)}
    assert pricing.priority(d, NOW) is not None
    assert pricing.priority({**d, "pune_place": "baner"}, NOW) is None
    assert pricing.priority({**d, "prices": {**read, "seen": []}}, NOW) is None
    # a read tried since that failed (no `prices` written) waits its normal turn instead of coming up every round
    assert pricing.priority({**d, "prices_tried_at": NOW - timedelta(hours=1)}, NOW) is None


# Vraja Vilas Tower as read on 2026-11-20: one site's 4 BHK price, sites naming 1 to 5 BHK homes
VRAJA = {"home_sizes": [{"bhk": "5 BHK"}],
         "prices": {"seen": [{"bhk": "4 BHK", "from_inr": 75_300_000, "quote": "7.53 Cr Onwards 4 BHK Apartment"}]},
         "profile": {"highlights": [{"topic": "homes", "text": "1 BHK", "sources": [
             {"quote": "Configuration Distribution 1 BHK"}, {"quote": "The project offers 1, 2, 3, 5 BHK homes."}]}]}}


def test_a_guide_pricing_only_the_bigger_homes_says_so():
    said = priceidea.sizes_said(VRAJA)
    assert said == {1.0, 2.0, 3.0, 4.0, 5.0}
    assert priceidea.larger_only([{"bhk": "4 BHK", "low": 72_500_000, "high": 82_500_000}], said)
    assert not priceidea.larger_only([{"bhk": "1 BHK", "low": 6_000_000, "high": 7_000_000}], said)
    assert not priceidea.larger_only([], said)
    assert not priceidea.larger_only([{"bhk": "3 BHK", "low": 1, "high": 2}], priceidea.sizes_said({"home_sizes": [{"bhk": "3 BHK"}]}))
