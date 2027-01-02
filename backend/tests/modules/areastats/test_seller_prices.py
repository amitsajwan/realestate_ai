"""A list quotes the price its project's page leads with: the seller's own where an agent sells the project."""
from app.modules.areastats.pages import mark_seller_prices, with_seller_prices

from ..fakes import FakeDb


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
