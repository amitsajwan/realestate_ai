"""Every "N BHK flats in <place>" list leads with the price: its title, its first lines and the day each price was checked."""
from app.modules.seo import facets
from app.modules.seo.facets import Facet

from .test_bhk_facets import NOW, _doc


def _three(place):
    docs = [_doc(1, [("2 BHK", 4_500_000, None)]), _doc(2, [("2 BHK", 6_000_000, None)]), _doc(3, [("2 BHK", 12_600_000, None)])]
    return [{**d, "pune_place": place} for d in docs]


def test_a_tuned_list_leads_with_the_range_the_middle_price_and_the_day_checked():
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), _three("wagholi"), NOW)
    assert v["tuned"] is True
    assert v["title"] == "2 BHK Flats in Wagholi, Pune from ₹45 Lakh: 3 Projects"
    assert v["answer"].startswith("2 BHK flats in new projects in Wagholi, Pune start from ₹45 lakh to ₹1.26 crore, "
                                  "all inclusive. Half of the 3 projects start at ₹60 lakh or less; the lowest is ")
    day = facets._long(v["rows"][0]["price_checked"])
    assert f"Prices checked {day}." in v["answer"]


def test_every_areas_size_list_leads_with_the_price():
    v = facets.facet_view(Facet("baner", "all", bhk=2), _three("baner"), NOW)
    assert v["tuned"] is True and v["title"] == "2 BHK Flats in Baner, Pune from ₹45 Lakh: 3 Projects"


def test_a_ready_to_move_or_new_launch_size_list_keeps_its_own_words():
    for intent in ("ready-to-move", "new-launches"):
        v = facets.facet_view(Facet("wagholi", intent, bhk=2), _three("wagholi"), NOW)
        assert v["tuned"] is False
        assert all("price_checked" not in r for r in v["rows"])


def test_a_tuned_list_with_too_few_prices_keeps_the_plain_words():
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), _three("wagholi")[:2], NOW)
    assert v["tuned"] is False and v["answer"].startswith("As of ")


def test_a_long_place_name_still_gets_a_title_that_fits():
    t = facets.tuned_title(Facet("pimple_saudagar", "all", bhk=2), "Pimple Saudagar", 128, 12_500_000)
    assert len(t) <= 62 and "₹1.25 Crore" in t


def _sold(docs, n, price, **extra):
    docs[n]["seller_rows"] = [{"bhk": "2 BHK", "from_inr": price, "all_in": True, "sqft": None, "seller": True, **extra}]
    return docs


def test_a_list_quotes_the_sellers_price_as_the_projects_page_does():
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), _sold(_three("wagholi"), 0, 5_999_000), NOW)
    row = next(r for r in v["rows"] if r["price_from"] == 5_999_000)
    assert row["price_all_in"] is True and row["price_checked"] is None   # the seller's own: not checked on a day
    assert all(r["price_from"] != 4_500_000 for r in v["rows"])           # the sites' figure for the same size is gone
    assert v["title"].startswith("2 BHK Flats in Wagholi, Pune from ₹60 Lakh")


def test_the_published_price_of_a_size_the_seller_does_not_sell_stays():
    d = _sold(_three("wagholi"), 0, 5_999_000)[0]
    d["prices"]["rows"].append({**d["prices"]["rows"][0], "bhk": "1 BHK", "from_inr": 3_000_000})
    assert [(s["bhk"], s["from_inr"]) for s in facets.size_prices(d, NOW)] == [(1, 3_000_000), (2, 5_999_000)]
