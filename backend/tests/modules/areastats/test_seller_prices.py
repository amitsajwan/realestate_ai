"""What a list card says agrees with its project's page: the seller's price, and homes counted apart from shops."""
from datetime import datetime, timezone

from app.modules.areastats import landview
from app.modules.areastats.pages import mark_seller_prices, with_seller_prices
from app.modules.seo import facets

from ..fakes import FakeDb

NOW = datetime(2027, 1, 2, tzinfo=timezone.utc)


def _listing(regno, price, **extra):
    return {"_id": f"l-{regno}", "rera_no": regno, "status": "live", "bhk": 2, "price_inr": price, **extra}


async def _marked(docs, *listings):
    db = FakeDb()
    for x in listings:
        await db.get_collection("listings").insert_one(x)
    await mark_seller_prices(db, docs)
    return docs


async def test_a_record_an_agent_sells_carries_the_agents_prices():
    docs = await _marked([{"_id": "P1", "regno": "P1"}, {"_id": "P2", "regno": "P2"}], _listing("P1", 5_999_000, price_all_in=True))
    assert docs[0]["seller_rows"] == [{"bhk": "2 BHK", "from_inr": 5_999_000, "all_in": True, "sqft": None, "seller": True}]
    assert "seller_rows" not in docs[1]


async def test_a_listing_taken_down_takes_its_price_off_the_record():
    docs = await _marked([{"_id": "P1", "regno": "P1", "seller_rows": [{"bhk": "2 BHK", "from_inr": 1}]}])
    assert "seller_rows" not in docs[0]


async def test_a_rent_is_not_a_price():
    docs = await _marked([{"_id": "P1", "regno": "P1"}], _listing("P1", 25_000, transaction="rent"))
    assert "seller_rows" not in docs[0]


def test_shop_and_whole_project_rows_are_left_out_beside_a_sellers_homes():
    published = [{"bhk": "All homes", "from_inr": 1}, {"bhk": "2 BHK", "from_inr": 2}, {"bhk": "3 BHK", "from_inr": 3}]
    d = {"seller_rows": [{"bhk": "2 BHK", "from_inr": 4}]}
    assert [r["from_inr"] for r in with_seller_prices(published, d)] == [3, 4]
    assert with_seller_prices(published, {}) == published


def test_a_building_of_mostly_shops_has_no_homes_an_acre():
    sheet = {"land_sqm": 700.0, "open_space_sqm": 100.0, "sanctioned_sqm": 1500.0}
    reg = {"regno": "P1", "project_type": "Mixed", "building_totals": {"units_residential": 2, "units_other": 31}}
    land = landview.project_land([reg], {"P1": sheet}, "P1")
    assert land["homes"] == 2 and land["land_acres"]
    assert land["homes_per_acre"] is None and land["open_space_per_home_sqm"] is None

    homes = {**reg, "building_totals": {"units_residential": 40, "units_other": 5}}
    assert landview.project_land([homes], {"P1": sheet}, "P1")["homes_per_acre"]


def test_a_list_card_counts_homes_not_shops():
    d = {"_id": "P1", "regno": "P1", "page_slug": "raajwada", "name": "Raajwada", "project_type": "Mixed", "units_total": 33,
         "units_booked": 1, "building_totals": {"units_residential": 2, "units_other": 31}}
    row = facets._row(d, "why", 1, NOW)
    assert row["units_total"] == 2 and row["units_booked"] is None
