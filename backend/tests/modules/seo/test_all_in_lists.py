"""Lists rank and filter every price on the all-inclusive footing (owner 2026-11-30): a price sheet quoting GST, stamp duty
and registration in sat beside builders' prices quoted before taxes, which look about 12% cheaper than they are.

The footing (areastats.pagefacts.all_in): an all-inclusive price as quoted; a before-taxes price P becomes
P x 1.12 (GST 5% on a home being built + stamp duty 7%) + registration (1% of P, at most ₹30,000).
Each row still shows the project's own quoted price, saying "all in" or "+ taxes"."""
from datetime import datetime, timedelta, timezone

from app.modules.areastats import pagefacts, pages
from app.modules.seo import facets
from app.modules.seo.facets import Facet

NOW = datetime(2026, 11, 30, tzinfo=timezone.utc)


def _doc(i, bhk, inr, all_in, name=None, sheet_url=None):
    src = {"site": "s.com", "url": sheet_url, "official": False, "quote": ""}
    row = {"bhk": bhk, "from_inr": inr, "to_inr": None, "official": False, "all_in": all_in, "sources": [src]}
    if sheet_url:
        row["sheet"] = NOW
    return {"_id": f"P{i}", "regno": f"P{i}", "name": name or f"Project {i}", "page_slug": f"project-{i}", "pune_place": "wagholi",
            "promoter": f"Builder {i}", "completion_now": "2029-06-30", "registered_on": "2025-03-01", "units_total": 100,
            "page_text": "Written.", "search_state": {"in": True, "at": NOW - timedelta(days=60)},
            "prices": {"at": NOW - timedelta(days=2), "rows": [row]}}


def test_the_footing_formula():
    assert pagefacts.all_in(10_000_000, True) == 10_000_000
    assert pagefacts.all_in(10_000_000, False) == 11_200_000 + 30_000          # registration capped at ₹30,000
    assert pagefacts.all_in(2_000_000, False) == 2_240_000 + 20_000            # 1% when under the cap


def test_a_size_list_ranks_on_the_footing_and_says_what_each_price_holds():
    docs = [_doc(1, "2 BHK", 8_000_000, False), _doc(2, "2 BHK", 8_600_000, True)]
    listed = facets.members(Facet("wagholi", "all", bhk=2), docs, NOW)
    # ₹80 L before taxes is ₹89.9 L all in, and the list says that figure (2026-12-11): the ₹86 L all-in flat is the cheaper one to buy
    assert [(d["_id"], why) for d, why in listed] == [("P2", "2 BHK from ₹86 lakh all in"), ("P1", "2 BHK from ₹89.9 lakh all in")]


def test_a_budget_list_filters_on_what_the_buyer_pays():
    docs = [_doc(1, "2 BHK", 9_500_000, False), _doc(2, "2 BHK", 9_700_000, True)]
    under = [d["_id"] for d, _ in facets.members(Facet("wagholi", "all", budget="50-lakh-to-1-crore"), docs, NOW)]
    assert under == ["P2"]                    # ₹95 L + taxes is about ₹1.07 Cr, so it is not under 1 crore


def test_a_project_whose_sheet_names_four_registrations_counts_once():
    url = "https://example.test/projects/solitaire-world"
    docs = [_doc(i, "3 BHK", 32_800_000, True, name=f"World {n} Solitaire World", sheet_url=url) for i, n in ((1, "One"), (2, "Two"), (3, "Three"), (4, "Four"))]
    docs += [_doc(5, "3 BHK", 29_300_000, True), _doc(6, "3 BHK", 31_500_000, True)]
    assert len(pages.one_price_each(docs)) == 3
    listed = facets.members(Facet("wagholi", "all", bhk=3), docs, NOW)
    ids = [d["_id"] for d, _ in listed]
    assert ids[:2] == ["P5", "P6"] and len(ids) == 3 and ids[2] in {"P1", "P2", "P3", "P4"}   # Solitaire World once
    table = facets.place_prices("wagholi", docs, NOW)
    assert table["sizes"][0]["projects"] == 3


def test_a_nearby_card_says_its_footing_and_compares_on_it():
    shown = {"rows": [{"bhk": "2 BHK", "from_inr": 8_000_000, "all_in": False}, {"bhk": "3 BHK", "from_inr": 9_500_000, "all_in": True}]}
    assert pagefacts.card_price(shown) == {"price_from": 8_000_000, "price_all_in": False, "price_cmp": 8_990_000}
    assert pagefacts.card_price(None) == {"price_from": None, "price_all_in": None, "price_cmp": None}


def test_of_one_priced_project_the_list_keeps_the_record_google_shows_most():
    url = "https://example.test/projects/rohan-abhilasha"
    a = _doc(1, "2 BHK", 7_400_000, True, name="Abhilasha 2", sheet_url=url)
    b = {**_doc(2, "2 BHK", 7_400_000, True, name="Rohan Abhilasha 4 Phase 1", sheet_url=url), "gsc_impressions": 120}
    assert [d["_id"] for d, _ in facets.members(Facet("wagholi", "all", bhk=2), [a, b], NOW)] == ["P2"]
    assert [d["_id"] for d in pages.one_price_each([a, b])] == ["P2"]
