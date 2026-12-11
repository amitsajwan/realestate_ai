"""A nearly sold-out project's page leads with similar projects nearby that still sell (project-page-leads change 1)."""
from datetime import datetime, timezone

from app.modules.areastats import alternatives, pages
from app.modules.newsroom.store import Store

from ..fakes import FakeDb

NOW = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)
RECORD = {"promoter": "Some Builder", "pincode": "411057", "details_checked_at": NOW, "details_ok": True, "news": []}


def _rows(*pairs):
    return {"at": NOW, "rows": [{"bhk": b, "from_inr": p, "official": True, "sources": []} for b, p in pairs]}


async def _seeded(*docs):
    db = FakeDb()
    store = Store(db)
    for regno, name, place, extra in docs:
        await store.projects.insert_one({"_id": regno, "regno": regno, "name": name, "pune_place": place, "pune_place_name": place.title(),
                                         "page_slug": name.lower().replace(" ", "-"), **RECORD, **extra})
    return db


def test_the_block_shows_from_ninety_percent_booked_or_sold_out():
    assert alternatives.shows(475, 470)
    assert alternatives.shows(100, 90)
    assert not alternatives.shows(327, 45)
    assert not alternatives.shows(69, 0)
    assert not alternatives.shows(None, None)
    assert alternatives.shows(None, None, sold_out=True)


def test_cards_never_nearly_sold_and_same_sizes_similar_price_and_nearest_date_come_first():
    me = {"bhk": "2, 3 BHK", "price_cmp": 8_000_000, "completion_now": "2027-06-30"}
    cards = [
        {"name": "Sold Too", "bhk": "2 BHK", "price_cmp": 8_000_000, "completion_now": "2027-06-30", "units_total": 100, "units_booked": 95},
        {"name": "Far Date", "bhk": "2 BHK", "price_cmp": 8_200_000, "completion_now": "2032-01-31", "units_total": 100, "units_booked": 10},
        {"name": "Near Date", "bhk": "3 BHK", "price_cmp": 7_000_000, "completion_now": "2027-12-31", "units_total": 100, "units_booked": 10},
        {"name": "Dear", "bhk": "2 BHK", "price_cmp": 20_000_000, "completion_now": "2027-06-30", "units_total": 100, "units_booked": 10},
        {"name": "Big Flats", "bhk": "4 BHK", "price_cmp": 8_000_000, "completion_now": "2027-06-30", "units_total": 100, "units_booked": 10},
        {"name": "Next Door", "bhk": "2 BHK", "price_cmp": 8_000_000, "completion_now": "2027-06-30", "units_total": 100, "units_booked": 10, "near": True},
    ]
    assert [c["name"] for c in alternatives.pick(me, cards)] == ["Near Date", "Far Date", "Dear"]
    assert "Sold Too" not in [c["name"] for c in alternatives.pick(me, cards, n=10)]


def test_neighbouring_places_are_from_the_same_zone():
    near = alternatives.near_places("wakad")
    assert near and "wakad" not in near
    assert alternatives.near_places("nowhere") == []


async def test_a_nearly_sold_page_gets_three_open_projects_from_its_area():
    open_ = {"completion_now": "2027-12-31", "units_total": 200, "units_booked": 40}
    db = await _seeded(
        ("P1", "Vj Indilife", "wakad", {"completion_now": "2027-06-30", "units_total": 475, "units_booked": 470, "prices": _rows(("2 BHK", 8_000_000))}),
        ("P2", "Open One", "wakad", {**open_, "prices": _rows(("2 BHK", 8_500_000))}),
        ("P3", "Open Two", "wakad", {**open_, "prices": _rows(("2 BHK", 7_500_000))}),
        ("P4", "Open Three", "wakad", {**open_, "completion_now": "2030-12-31"}),
        ("P5", "Also Sold", "wakad", {**open_, "units_booked": 195}),
    )
    page = await pages.project_page(db, "vj-indilife", now=NOW)
    alt = page["alternatives"]
    assert alt["booked_pct"] == 99 and alt["area"] == "Wakad"
    assert [c["name"] for c in alt["cards"]] == ["Open One", "Open Two", "Open Three"]
    first = alt["cards"][0]
    assert first["bhk"] == "2 BHK" and first["price_from"] == 8_500_000 + 1_020_000 + 30_000 and first["booked_pct"] == 20 and first["path"].endswith("/open-one")


async def test_a_page_with_homes_to_sell_has_no_block():
    db = await _seeded(
        ("P1", "Dream Velmore", "baner", {"completion_now": "2033-04-30", "units_total": 327, "units_booked": 45}),
        ("P2", "Open One", "baner", {"completion_now": "2030-12-31", "units_total": 200, "units_booked": 40}),
    )
    page = await pages.project_page(db, "dream-velmore", now=NOW)
    assert page["alternatives"] is None
