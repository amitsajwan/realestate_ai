"""Price sheets read by code from a property site's project pages, matched by MahaRERA number (areastats.sheets, 2026-11-30).

590 of 1,272 project pages in search had no price: the site with most of them was read only when Google showed it, and then
needed a second site. AI chats asked for ten of its projects copied wrong prices and missed sizes; code reads the page."""
from datetime import datetime, timedelta, timezone

from app.modules.areastats import prices, sheets
from app.modules.newsroom.store import Store

from ..fakes import FakeDb

NOW = datetime(2026, 11, 30, 10, 0, tzinfo=timezone.utc)
URL = "https://housiey.com/projects/kolte-patil-springshire"
PAGE = """<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"RealEstateListing",
"name":"Kolte Patil Springshire Wagholi","url":"https://housiey.com/projects/kolte-patil-springshire"}</script></head><body>
<h1>Kolte Patil Springshire</h1><p>Last updated: Sep 4, 2026</p>
<div>Price Sheet 2BHK 3BHK Carpet Area All Inc. Price (Inc. of Taxes &amp; Charges)</div>
<div>782 sqft Sold Out - -</div><div>870 sqft 88.78 Lacs All In 13.00 Lacs EMI 1</div><div>827 sqft 84.05 Lacs All In</div>
<p>What is the price of a 2BHK in Kolte Patil Springshire? The all-inclusive price of a 2BHK in Kolte Patil Springshire
starts from ₹76.46 Lacs. • 782 sq. ft. – ₹76.46 Lacs (all-inclusive) • 827 sq. ft. – ₹84.05 Lacs (all-inclusive)
• 870 sq. ft. – ₹88.78 Lacs (all-inclusive) The price includes the base cost, applicable stamp duty, registration charges.</p>
<p>What is the price of a 3BHK Duplex in Kolte Patil Springshire? The all-inclusive price of a 3BHK Duplex in Kolte Patil
Springshire starts from ₹1.02 Cr. • 1028 sq. ft. – ₹1.02 Cr (all-inclusive) • 1100 sq. ft. – ₹9.90 Cr (all-inclusive)</p>
<p>Documents For Kolte Patil Springshire P52100076743 Commencement Certificate</p>
<h2>Explore Related Projects</h2><p>Triaa Kosmic kourtyard P52100055341 The all-inclusive price of a 2BHK in Triaa
Kosmic kourtyard starts • 765 sq. ft. – ₹80.57 Lacs (all-inclusive)</p></body></html>"""


def test_a_sheet_is_read_by_code_with_its_number_sizes_and_sold_out_homes_and_nothing_from_other_projects():
    s = sheets.parse(PAGE, URL, NOW)
    assert s["name"] == "Kolte Patil Springshire Wagholi" and s["page_updated"] == "2026-09-04"
    assert s["regnos"] == ["P52100076743"]                                   # not the related project's number
    assert [(h["label"], h["carpet_sqft"], h["price_inr"], h["sold_out"]) for h in s["homes"]] == [
        ("2 BHK", 782, 7_646_000, True), ("2 BHK", 827, 8_405_000, False), ("2 BHK", 870, 8_878_000, False),
        ("3 BHK Duplex", 1028, 10_200_000, False)]                           # ₹9.9 Cr for 1,100 sq ft is a misread: dropped


def test_its_rows_are_all_inclusive_from_the_cheapest_home_still_on_sale():
    rows = sheets.rows(sheets.parse(PAGE, URL, NOW))
    assert [(r["bhk"], r["from_inr"], r["to_inr"], r["all_in"]) for r in rows] == [
        ("2 BHK", 8_405_000, 8_878_000, True), ("3 BHK", 10_200_000, None, True)]
    assert rows[0]["sources"] == [{"site": "housiey.com", "url": URL, "official": False,
                                   "quote": "• 827 sq. ft. – ₹84.05 Lacs (all-inclusive)"}]


async def _db(*docs):
    db = FakeDb()
    for d in docs:
        await db.get_collection("projects").insert_one(d)
    return db


async def test_a_sheet_prices_the_group_page_its_number_names_and_keeps_the_builders_own_price_first():
    builder = {"bhk": "3 BHK", "from_inr": 9_900_000, "to_inr": None, "official": True,
               "sources": [{"site": "koltepatil.com", "url": "https://koltepatil.com/x", "official": True, "quote": "3 BHK ₹99 L"}]}
    db = await _db({"_id": "P52100076743", "cluster_primary": "P1"},
                   {"_id": "P1", "prices": {"at": NOW - timedelta(days=3), "rows": [builder], "read": [], "seen": []}})
    sheet = sheets.parse(PAGE, URL, NOW)
    assert await sheets.apply(Store(db), sheet, NOW) == 1
    doc = await db.get_collection("projects").find_one({"_id": "P1"})
    assert [(r["bhk"], r["from_inr"], r.get("official")) for r in doc["prices"]["rows"]] == [("2 BHK", 8_405_000, False), ("3 BHK", 9_900_000, True)]
    shown = prices.public(doc["prices"], NOW)
    # the builder's before-taxes price is shown with the taxes added, as every published price (2026-12-11)
    assert [(r["bhk"], r["from_inr"], r["all_in"], r.get("quoted_inr")) for r in shown["rows"]] == [
        ("2 BHK", 8_405_000, True, None), ("3 BHK", 9_900_000 + 1_188_000 + 30_000, True, 9_900_000)]
    assert shown["rows"][0]["area_kind"] == "carpet area"                   # a price sheet lists carpet areas
    assert all(s["url"] is None for s in shown["rows"][0]["sources"])         # the site is never linked from our page
    assert doc["price_history"][0]["bhk"] == "2 BHK"
    assert (await db.get_collection("projects").find_one({"_id": "P52100076743"})).get("prices") is None


async def test_a_page_naming_no_record_of_ours_changes_nothing_and_a_sold_out_sheet_prices_nothing():
    db = await _db({"_id": "P52100000001"})
    assert await sheets.apply(Store(db), sheets.parse(PAGE, URL, NOW), NOW) == 0
    sold = PAGE.replace("827 sqft 84.05 Lacs All In", "827 sqft Sold Out").replace("870 sqft 88.78", "870 sqft Sold Out 88.78")
    gone = sheets.parse(sold.replace("• 1028 sq. ft. – ₹1.02 Cr (all-inclusive)", ""), URL, NOW)
    assert sheets.rows(gone) == []


async def test_a_cycle_reads_the_list_then_the_pages_due_and_applies_them_once():
    db = await _db({"_id": "P52100076743"})
    other = "https://housiey.com/projects/no-sheet"
    xml = f"<urlset><url><loc>https://housiey.com/in/pune</loc></url><url><loc>{URL}</loc></url><url><loc>{other}</loc></url></urlset>"
    pages = {URL: PAGE, other: None}
    read = []

    async def fetch(u):
        read.append(u)
        return pages[u]

    async def fetch_xml(u):
        return xml

    out = await sheets.cycle(db, NOW, fetch=fetch, fetch_xml=fetch_xml)
    assert out == {"list": 2, "due": 2, "read": 1, "priced": 1, "applied": 1, "failed": 1}
    assert (await db.get_collection("price_sheets").find_one({"_id": URL}))["regnos"] == ["P52100076743"]
    read.clear()
    out = await sheets.cycle(db, NOW + timedelta(hours=1), fetch=fetch, fetch_xml=fetch_xml)
    assert read == [other] and out["read"] == 0                          # the read page waits REFRESH_DAYS; the failed one is retried
    read.clear()
    await sheets.cycle(db, NOW + timedelta(days=sheets.REFRESH_DAYS + 1), fetch=fetch, fetch_xml=fetch_xml)
    assert URL in read


async def test_a_model_round_keeps_fresh_sheet_rows_and_fills_the_other_sizes():
    sheet_rows = sheets.rows(sheets.parse(PAGE, URL, NOW))
    agreed = [{"bhk": "2 BHK", "from_inr": 7_500_000, "official": False, "sources": []},
              {"bhk": "4 BHK", "from_inr": 15_000_000, "official": False, "sources": []}]
    assert [(r["bhk"], r["from_inr"]) for r in prices.overlay(agreed, sheet_rows)] == [
        ("2 BHK", 8_405_000), ("3 BHK", 10_200_000), ("4 BHK", 15_000_000)]


def test_a_price_line_that_says_the_taxes_are_in_it_is_all_inclusive():
    for q in ("870 sqft 88.78 Lacs All In", "₹ 80.57 Lacs - 1.26 Cr (All inc)", "₹1.2 Cr incl. of taxes", "All Inclusive ₹ 95 L"):
        assert prices.ALL_IN.search(q), q
    for q in ("3 BHK ₹1.2 Cr onwards", "₹95 L + charges", "install in 2 BHK"):
        assert not prices.ALL_IN.search(q), q


def test_an_areas_bands_and_rate_set_every_project_on_the_all_inclusive_footing():
    """Bibwewadi (2026-11-30): its band mixed all-inclusive sheets with before-taxes prices, which looked 12% cheaper."""
    from app.modules.areastats import pagefacts
    sheet = {"at": NOW, "rows": [{"bhk": "3 BHK", "from_inr": 19_900_000, "official": False, "all_in": True,
                                  "sources": [{"site": "s", "url": "u", "official": False, "quote": "• 1101 sq. ft. – ₹1.99 Cr (all-inclusive)"}]}]}
    base = {"at": NOW, "rows": [{"bhk": "3 BHK", "from_inr": 17_000_000, "official": True,
                                 "sources": [{"site": "b", "url": "u", "official": True, "quote": "3 BHK 1101 sq ft ₹1.70 Cr onwards"}]}]}
    assert prices.starts(sheet, NOW, on_all_in=True) == {"3 BHK": 19_900_000}
    assert prices.starts(base, NOW, on_all_in=True) == {"3 BHK": 17_000_000 + 2_040_000 + 30_000}
    assert prices.starts(base, NOW) == {"3 BHK": 17_000_000 + 2_040_000 + 30_000}   # one footing for the floor check too (2026-12-11)
    seen = {"at": NOW, "rows": [], "seen": [{"bhk": "2 BHK", "from_inr": 9_000_000, "quote": "2 BHK 760 sq ft 90 L All In"}]}
    assert prices.ideas(seen, NOW) == [{"bhk": "2 BHK", "from_inr": 9_000_000, "to_inr": None, "all_in": True}]
    assert prices.starts(seen, NOW, on_all_in=True) == {"2 BHK": 9_000_000}
    shown = prices.public(base, NOW)
    assert pagefacts.rate_of(shown) == round((17_000_000 + 2_040_000 + 30_000) / 1101)   # the published rate is all in already
    assert pagefacts.rate_of(prices.public(sheet, NOW)) == round(19_900_000 / 1101)


BW_URL = "https://www.beyondwalls.com/property/pune/pimple-nilakh/yashada-epic-phase-2"
BW_PAGE = ('<html><head><title>Yashada Epic Phase 2 Price, Floor Plans | BeyondWalls</title></head><body>'
           '<script>self.__next_f.push([1,"{\\"project\\":{\\"id\\":4683,\\"name\\":\\"Yashada Epic Phase 2\\",\\"slug\\":\\"yashada-epic-phase-2\\",'
           '\\"towers\\":[{\\"configurations\\":['
           '{\\"id\\":1,\\"name\\":\\"2 BHK\\",\\"project_id\\":4683,\\"bedrooms\\":2,\\"property_type\\":\\"\\",\\"carpet\\":\\"647\\",\\"final_price\\":\\"8508000\\",\\"quoted_price\\":\\"8508000\\",\\"type\\":\\"bhk\\",\\"is_active\\":true},'
           '{\\"id\\":2,\\"name\\":\\"2 BHK\\",\\"project_id\\":4683,\\"bedrooms\\":2,\\"property_type\\":\\"\\",\\"carpet\\":\\"855\\",\\"final_price\\":\\"11200000\\",\\"quoted_price\\":\\"11200000\\",\\"type\\":\\"bhk\\",\\"is_active\\":true},'
           '{\\"id\\":3,\\"name\\":\\"3 BHK\\",\\"project_id\\":4683,\\"bedrooms\\":3,\\"property_type\\":null,\\"carpet\\":\\"980\\",\\"final_price\\":\\"12800000\\",\\"quoted_price\\":\\"12800000\\",\\"type\\":\\"bhk\\",\\"is_active\\":false}]}]},'
           '\\"nearby\\":{\\"id\\":5000,\\"name\\":\\"Next Door\\",\\"slug\\":\\"next-door\\",\\"configurations\\":['
           '{\\"id\\":9,\\"name\\":\\"2 BHK\\",\\"project_id\\":5000,\\"bedrooms\\":2,\\"property_type\\":\\"\\",\\"carpet\\":\\"750\\",\\"final_price\\":\\"9996000\\",\\"quoted_price\\":\\"9996000\\",\\"type\\":\\"bhk\\",\\"is_active\\":true}]}"])</script>'
           '<script type="application/ld+json">{"@type":"FAQPage","mainEntity":[{"@type":"Question","acceptedAnswer":{"@type":"Answer",'
           '"text":"The MahaRERA number is P52100028322. You can verify it at maharera.maharashtra.gov.in."}}]}</script>'
           '<p>Nearby: Next Door P52100099999</p></body></html>')


def test_a_second_site_is_read_by_its_own_project_and_number_only():
    s = sheets.parse_bw(BW_PAGE, BW_URL, NOW)
    assert s["site"] == "beyondwalls.com" and s["name"] == "Yashada Epic Phase 2" and s["regnos"] == ["P52100028322"]
    assert [(h["bhk"], h["carpet_sqft"], h["price_inr"], h["sold_out"]) for h in s["homes"]] == [
        ("2 BHK", 647, 8_508_000, False), ("2 BHK", 855, 11_200_000, False), ("3 BHK", 980, 12_800_000, True)]   # not Next Door's
    rows = sheets.rows(s)
    assert [(r["bhk"], r["from_inr"], r["to_inr"], r["all_in"]) for r in rows] == [("2 BHK", 8_508_000, 11_200_000, True)]
    assert rows[0]["sources"][0]["site"] == "beyondwalls.com" and prices.sqft_of(rows[0], rows[0]["sources"][0]["quote"]) == 647


async def test_the_first_sites_price_for_a_size_stays_and_the_second_fills_the_others():
    db = await _db({"_id": "P52100028322"})
    first = sheets.parse(PAGE.replace("P52100076743", "P52100028322"), URL, NOW)
    assert await sheets.apply(Store(db), first, NOW) == 1
    second = sheets.parse_bw(BW_PAGE.replace('\\"is_active\\":false', '\\"is_active\\":true'), BW_URL, NOW)
    assert await sheets.apply(Store(db), second, NOW) == 0                # both sizes are the first site's: nothing to fill
    rows = (await db.get_collection("projects").find_one({"_id": "P52100028322"}))["prices"]["rows"]
    assert [(r["bhk"], r["from_inr"], r["sources"][0]["site"]) for r in rows] == [
        ("2 BHK", 8_405_000, "housiey.com"), ("3 BHK", 10_200_000, "housiey.com")]
    only_second = await _db({"_id": "P52100028322"})
    assert await sheets.apply(Store(only_second), second, NOW) == 1      # a project only the second site prices gets its sheet


def test_a_price_from_a_site_that_always_quotes_all_in_is_all_in_whatever_its_line_says():
    """Ritzz City (2026-12-01): "Total Price: ₹39.83 L - 46.97 L" from beyondwalls.com had GST and stamp duty added again."""
    row = {"bhk": "All homes", "from_inr": 3_983_000, "to_inr": 4_697_000, "official": False,
           "sources": [{"site": "beyondwalls.com", "url": "u", "official": False, "quote": "Total Price: ₹ 39.83 L - 46.97 L"},
                       {"site": "magicbricks.com", "url": "m", "official": False, "quote": "₹ 43.1 Lac - 73.4 Lac"}]}
    assert prices.public({"at": NOW, "rows": [row]}, NOW)["rows"][0]["all_in"] is True
    other = {**row, "sources": list(reversed(row["sources"]))}             # the price picked is the second site's: before taxes
    raised = prices.public({"at": NOW, "rows": [other]}, NOW)["rows"][0]
    assert (raised["all_in"], raised["quoted_inr"], raised["from_inr"]) == (True, 3_983_000, 3_983_000 + 477_960 + 30_000)
    seen = {"at": NOW, "rows": [], "seen": [{"bhk": "2 BHK", "from_inr": 6_700_000, "site": "beyondwalls.com", "quote": "2 BHK ₹ 67 L"}]}
    assert prices.ideas(seen, NOW)[0]["all_in"] is True


async def test_the_list_takes_in_the_sites_pages_the_price_round_found_through_google():
    db = await _db({"_id": "PR1260002500467", "prices": {"read": [
        {"site": "beyondwalls.com", "url": BW_URL, "ok": True}, {"site": "squareyards.com", "url": "https://sq/x", "ok": False}]}})
    assert await sheets.found_pages(Store(db), sheets.SITES[1]) == [BW_URL]


# Kera Tranquil, Wagholi (2026-12-06): the first site priced its 2 BHKs at ₹68.49 L up; the second priced the same 2 BHKs at
# ₹35.97 L and called the 815 sq ft duplex a 3 BHK at ₹53.79 L, which the page showed under the ₹68.49 L 2 BHK.
TRANQUIL = "PR1260002600044"


def _sheet(site: str, homes: list) -> dict:
    return {"_id": f"https://{site}/tranquil", "site": site, "read_at": NOW, "regnos": [TRANQUIL],
            "homes": [{"bhk": b, "label": b, "carpet_sqft": s, "price_inr": p, "sold_out": False, "quote": f"{b} {s} sq.ft. ₹{p}"}
                      for b, s, p in homes]}


FIRST = _sheet("housiey.com", [("2 BHK", 704, 6_849_000), ("2 BHK", 821, 9_216_000)])
OLD_LIST = _sheet("beyondwalls.com", [("2 BHK", 631, 3_596_700), ("3 BHK", 815, 5_379_000)])


async def _shown(db) -> list:
    rows = (await db.get_collection("projects").find_one({"_id": TRANQUIL}))["prices"]["rows"]
    return [(r["bhk"], r["from_inr"], r["sources"][0]["site"]) for r in rows]


async def test_a_second_site_that_disagrees_on_a_size_both_price_fills_nothing_for_that_project():
    db = await _db({"_id": TRANQUIL})
    await sheets.apply(Store(db), FIRST, NOW)
    assert await sheets.apply(Store(db), OLD_LIST, NOW) == 0
    assert await _shown(db) == [("2 BHK", 6_849_000, "housiey.com")]           # no 3 BHK under the 2 BHK


async def test_the_first_sites_sheet_removes_rows_the_second_filled_that_disagree_with_it():
    db = await _db({"_id": TRANQUIL})
    await sheets.apply(Store(db), OLD_LIST, NOW)                                 # read first: the only prices then
    assert await _shown(db) == [("2 BHK", 3_596_700, "beyondwalls.com"), ("3 BHK", 5_379_000, "beyondwalls.com")]
    await sheets.apply(Store(db), FIRST, NOW)
    assert await _shown(db) == [("2 BHK", 6_849_000, "housiey.com")]


async def test_an_agreeing_second_site_fills_a_size_only_in_order_between_the_first_sites_homes():
    db = await _db({"_id": TRANQUIL})
    await sheets.apply(Store(db), FIRST, NOW)
    agreeing = _sheet("beyondwalls.com", [("2 BHK", 700, 6_600_000), ("3 BHK", 980, 9_500_000)])
    assert await sheets.apply(Store(db), agreeing, NOW) == 1
    assert await _shown(db) == [("2 BHK", 6_849_000, "housiey.com"), ("3 BHK", 9_500_000, "beyondwalls.com")]
    cheaper_3 = _sheet("beyondwalls.com", [("2 BHK", 700, 6_600_000), ("3 BHK", 815, 6_000_000)])
    assert await sheets.apply(Store(db), cheaper_3, NOW) == 1                   # its earlier 3 BHK goes with it
    assert await _shown(db) == [("2 BHK", 6_849_000, "housiey.com")]
