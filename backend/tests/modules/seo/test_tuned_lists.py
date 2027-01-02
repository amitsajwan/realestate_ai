"""The size lists whose title and first lines lead with the checked price, and the similar ones left as they were."""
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


def test_a_compared_list_is_left_as_it_was():
    v = facets.facet_view(Facet("baner", "all", bhk=2), _three("baner"), NOW)
    assert v["tuned"] is False
    assert v["answer"].startswith("As of ")
    assert all("price_checked" not in r for r in v["rows"])


def test_a_tuned_list_with_too_few_prices_keeps_the_plain_words():
    v = facets.facet_view(Facet("wagholi", "all", bhk=2), _three("wagholi")[:2], NOW)
    assert v["tuned"] is False and v["answer"].startswith("As of ")


def test_as_many_lists_are_tuned_as_are_compared_and_none_is_both():
    assert len(facets.TUNED) == len(facets.COMPARED) == 20
    assert not facets.TUNED & facets.COMPARED
    assert "/pune/wagholi/2-bhk" in facets.TUNED and "/pune/keshav-nagar/3-bhk" in facets.TUNED
    assert Facet("keshav_nagar", "all", bhk=3).path == "/pune/keshav-nagar/3-bhk"


def test_a_long_place_name_still_gets_a_title_that_fits():
    t = facets.tuned_title(Facet("pimple_saudagar", "all", bhk=2), "Pimple Saudagar", 128, 12_500_000)
    assert len(t) <= 62 and "₹1.25 Crore" in t
