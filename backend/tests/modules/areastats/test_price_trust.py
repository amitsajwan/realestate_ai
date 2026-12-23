"""Prices the page says are the price (2026-12-18). Namrata Vasudha's page and chat said the 1 BHK was ₹17.15 to ₹19.95 Lakh
"all-inclusive": one listing site's price sheet gave 343 sq ft at ₹5,000 a sq ft, the bare agreement price, and the sheet reader
took every price on that site to include GST and stamp duty. The builder's own site asks ₹33.88 Lakh all inclusive for its
455 sq ft 1 BHK, but its price table puts the size and the price in two cells, so the price reader never saw them together."""
from datetime import datetime, timedelta, timezone

from app.modules.areastats import pagefacts, prices, sheets, webfacts
from app.modules.newsroom.store import Store

from ..fakes import FakeDb

NOW = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
BW = "https://www.beyondwalls.com/property/pune/talegaon/namrata-vasudha"
BUILDER = "https://www.namratagroup.com/residential-projects/talegaon/namrata-vasudha"


def _sheet_row(bhk, low, high, quote, all_in=True):
    return {"bhk": bhk, "from_inr": low, "to_inr": high, "official": False, "all_in": all_in, "sheet": NOW - timedelta(days=4),
            "sources": [{"site": "beyondwalls.com", "url": BW, "official": False, "quote": quote}]}


def _prices(rows, seen=()):
    return {"at": NOW - timedelta(days=4), "rows": list(rows), "read": [], "seen": list(seen)}


def test_a_price_that_is_a_round_rate_times_the_size_is_the_agreement_price_alone():
    assert prices.base_price(1_715_000, 343)                     # 343 sq ft x ₹5,000
    assert not prices.base_price(8_508_000, 647)                 # a sheet's total with the taxes in it
    assert not prices.base_price(1_715_000, None)
    assert not prices.is_all_in("1 BHK 343 sq.ft. ₹ 17.15 Lakh", "beyondwalls.com", 1_715_000, 343)
    assert prices.is_all_in("2 BHK 647 sq.ft. ₹ 85.08 Lakh", "beyondwalls.com", 8_508_000, 647)
    assert prices.is_all_in("₹ 17.15 Lakh all inclusive", "beyondwalls.com", 1_715_000, 343)   # the line says so


def test_a_listing_sheet_s_agreement_price_is_not_read_as_all_inclusive():
    page = sheets_page(carpet=343, price=1_715_000)
    sheet = sheets.parse_bw(page, BW, NOW)
    home = sheet["homes"][0]
    assert home["all_in"] is False and "(agreement price, before GST and stamp duty)" in home["quote"]
    rows = sheets.rows(sheet)
    assert rows[0]["all_in"] is False


def test_a_stored_sheet_row_with_a_bare_agreement_price_shows_with_the_taxes_added():
    # rows written before the fix carry all_in True and the old quote; the page adds the taxes all the same
    row = _sheet_row("1 BHK", 1_715_000, 1_995_000, "1 BHK 343 sq.ft. ₹ 17.15 Lakh (Total Price = Agreement Price + SDR + GST)")
    shown = prices.public(_prices([row]), NOW)["rows"][0]
    assert shown["quoted_inr"] == 1_715_000
    assert shown["from_inr"] == pagefacts.add_taxes(1_715_000, 343) > 1_715_000


def test_one_site_s_price_far_from_another_site_s_price_for_the_size_is_held_back():
    row = _sheet_row("1 BHK", 1_715_000, None, "1 BHK 343 sq.ft. ₹ 17.15 Lakh (agreement price, before GST and stamp duty)",
                     all_in=False)
    two = _sheet_row("2 BHK", 3_602_500, None, "2 BHK 655 sq.ft. ₹ 36.03 Lakh (agreement price, before GST and stamp duty)",
                     all_in=False)
    seen = [{"bhk": "1 BHK", "from_inr": 3_388_000, "to_inr": None, "site": "squareyards.com", "url": "https://sq/x",
             "quote": "1 BHK 455 sq ft ₹33.88 Lakh all inclusive"}]
    shown = prices.public(_prices([row, two], seen), NOW)
    assert [r["bhk"] for r in shown["rows"]] == ["2 BHK"]
    held = prices.disputes(_prices([row, two], seen), NOW)
    assert [(d["bhk"], d["other_low"]) for d in held] == [("1 BHK", 3_388_000)]


def test_two_sites_or_the_builder_behind_a_price_are_never_held_back():
    seen = [{"bhk": "1 BHK", "from_inr": 3_388_000, "site": "squareyards.com", "url": "https://sq/x",
             "quote": "1 BHK 455 sq ft ₹33.88 Lakh all inclusive"}]
    own = {"bhk": "1 BHK", "from_inr": 1_900_000, "to_inr": None, "official": True,
           "sources": [{"site": "namratagroup.com", "url": BUILDER, "official": True, "quote": "1 BHK ₹19 Lakh all inclusive"}]}
    assert [r["bhk"] for r in prices.public(_prices([own], seen), NOW)["rows"]] == ["1 BHK"]
    near = _sheet_row("1 BHK", 3_100_000, None, "1 BHK 455 sq.ft. ₹ 31 Lakh all inclusive")
    assert [r["bhk"] for r in prices.public(_prices([near], seen), NOW)["rows"]] == ["1 BHK"]


def _read(bhk, lakh, site, to=None, official=False, quote=None):
    return {"bhk": bhk, "from_inr": lakh * 100_000, "to_inr": to and to * 100_000, "site": site, "url": f"https://{site}/x",
            "official": official, "quote": quote or f"{bhk} ₹{lakh} L"}


def _picked(*readings):
    return [(r["bhk"], r["from_inr"] // 100_000, sorted(s["site"] for s in r["sources"])) for r in prices.agree(list(readings))]


def test_a_smaller_home_s_price_or_the_project_s_starting_price_does_not_stand_behind_a_bigger_home():
    assert _picked(_read("1 BHK", 45, "a.com"), _read("3 BHK", 45, "b.com")) == []
    got = _picked(_read("All homes", 45, "a.com"), _read("1 BHK", 45, "b.com"), _read("3 BHK", 45, "b.com"))
    assert got == [("1 BHK", 45, ["a.com", "b.com"])]


def test_a_range_or_a_neighbouring_size_in_order_still_stands_behind_a_price():
    assert _picked(_read("All homes", 45, "a.com", to=120), _read("3 BHK", 100, "b.com")) == [("3 BHK", 100, ["a.com", "b.com"])]
    assert _picked(_read("2 BHK", 80, "a.com", to=100), _read("3 BHK", 105, "b.com")) == [("3 BHK", 105, ["a.com", "b.com"])]


def test_the_price_most_sites_agree_on_wins_over_the_first_two_that_agree():
    got = _picked(_read("2 BHK", 50, "a.com"), _read("2 BHK", 52, "b.com"), _read("2 BHK", 81, "c.com"), _read("2 BHK", 80, "d.com"),
                  _read("2 BHK", 82, "e.com"))
    assert got == [("2 BHK", 80, ["c.com", "d.com", "e.com"])]
    # one site saying a price twice is one site
    assert _picked(_read("2 BHK", 50, "a.com"), _read("2 BHK", 51, "a.com")) == []


def test_two_sites_are_compared_with_the_taxes_counted_alike():
    before, all_in = _read("2 BHK", 80, "a.com"), _read("2 BHK", 95, "b.com", quote="2 BHK ₹95 L all inclusive")
    assert _picked(before, all_in) == [("2 BHK", 80, ["a.com", "b.com"])]                     # ₹80 L is about ₹90 L all in
    assert _picked(_read("2 BHK", 80, "a.com", quote="2 BHK ₹80 L all inclusive"), _read("2 BHK", 90, "b.com")) == []


def test_the_builder_s_lowest_price_for_a_size_is_where_it_starts():
    own = [_read("3 BHK", n, "builder.com", official=True) for n in (150, 120)]
    assert _picked(*own, _read("3 BHK", 90, "a.com"), _read("3 BHK", 91, "b.com")) == [("3 BHK", 120, ["builder.com"])]


def _agreed(bhk, inr, quote, official=False):
    return {"bhk": bhk, "from_inr": inr, "to_inr": None, "official": official,
            "sources": [{"site": "a.com", "url": "https://a/x", "official": official, "quote": quote},
                        {"site": "b.com", "url": "https://b/x", "official": official, "quote": quote}]}


def test_a_bigger_home_at_the_smaller_one_s_price_is_held_back():
    # Ekaant, Ravet (2026-12-23): the project's one starting price stood against both its sizes, two sites or not
    rows = [_agreed("1 BHK", 4_500_000, "1 BHK ₹45 L"), _agreed("3 BHK", 4_500_000, "3 BHK ₹45 L")]
    seen = [{"bhk": b, "from_inr": 4_500_000, "to_inr": None, "site": s, "url": f"https://{s}/x", "quote": f"{b} ₹45 L"}
            for b in ("1 BHK", "3 BHK") for s in ("a.com", "b.com")]
    p = _prices(rows, seen)
    assert [r["bhk"] for r in prices.public(p, NOW)["rows"]] == ["1 BHK"]
    assert [(d["bhk"], d["same_as"]) for d in prices.disputes(p, NOW)] == [("3 BHK", "1 BHK")]
    assert prices.ideas(p, NOW) == [] and list(prices.starts(p, NOW)) == ["1 BHK"]   # nor in the rough guide or the area's bands
    # another site's own price for the bigger home is still an idea of it
    p["seen"].append({"bhk": "3 BHK", "from_inr": 9_500_000, "to_inr": None, "site": "c.com", "url": "https://c/x", "quote": "3 BHK ₹95 L"})
    assert [r["bhk"] for r in prices.ideas(p, NOW)] == ["3 BHK"] and prices.ideas(p, NOW)[0]["from_inr"] > 9_500_000
    doc = {"_id": "P1", "name": "Ekaant", "page_slug": "ekaant-ravet", "prices": p}
    assert prices.audit([doc], NOW)["held_back_sites_disagree"]["examples"][0]["sizes"] == ["3 BHK: we had ₹50.7 Lakh, the same as the 1 BHK"]
    assert prices.held_list([doc], NOW)[0]["same_as"] == "1 BHK"


def test_an_equal_price_stands_from_the_builder_or_with_a_larger_home_on_its_line():
    one = _agreed("1 BHK", 4_500_000, "1 BHK 450 sq ft ₹45 L")
    for two in (_agreed("2 BHK", 4_500_000, "2 BHK ₹45 L", official=True), _agreed("2 BHK", 4_500_000, "2 BHK 600 sq ft ₹45 L")):
        assert [r["bhk"] for r in prices.public(_prices([one, two]), NOW)["rows"]] == ["1 BHK", "2 BHK"]


async def test_the_chat_says_a_size_without_its_own_price_will_be_confirmed():
    db = FakeDb()
    rows = [_agreed("1 BHK", 4_500_000, "1 BHK ₹45 L"), _agreed("3 BHK", 4_500_000, "3 BHK ₹45 L")]
    await db.get_collection("projects").insert_one({"_id": "P1", "name": "Ekaant", "page_slug": "ekaant-ravet", "prices": _prices(rows)})
    got = await prices.for_chat(db, "ekaant-ravet", NOW)
    assert len(got["lines"]) == 1 and got["disputed"] == ["3 BHK"]
    assert "sites give no separate price for the 3 BHK, so the team will confirm that price" in got["said"]


def test_a_builder_price_table_keeps_each_row_s_size_and_price_on_one_line():
    raw = ("<table><tr><th>Type</th><th>Price</th></tr><tr><td>1BHK</td><td><span>33.88 Lakh*</span></td></tr>"
           "<tr><td>2BHK</td><td>57 Lakh*</td></tr></table><p>Call now</p>")
    text = webfacts.page_text(raw, cells=True)
    assert text.split("\n") == ["Type | Price", "1BHK | 33.88 Lakh*", "2BHK | 57 Lakh*", "Call now"]
    assert "1BHK | 33.88 Lakh*" in prices.price_lines(text)
    got = prices.row_ok({"size": "1 BHK", "from_inr": 3_388_000, "from_quote": "1BHK | 33.88 Lakh*"}, text)
    assert got and got["from_inr"] == 3_388_000
    # the other readers keep one cell to a line, as before
    assert webfacts.page_text(raw).split("\n")[:3] == ["Type", "Price", "1BHK"]


CHECKED = {"PR1": {"regno": "PR1", "url": BUILDER, "checked_at": "2026-12-18",
                   "rows": [{"bhk": "1 BHK", "from_inr": 3_388_000, "quote": "1BHK | 33.88 Lakh* (all inclusive) | 1 BHK - 455 Sq.ft."}]}}


def test_an_owner_checked_builder_price_replaces_the_sites_price_for_that_size_until_it_is_old():
    listed = _sheet_row("1 BHK", 1_715_000, None, "1 BHK 343 sq.ft. ₹ 17.15 Lakh")
    two = _sheet_row("2 BHK", 3_602_500, None, "2 BHK 655 sq.ft. ₹ 36.03 Lakh")
    rows = prices.lay_checked("PR1", [listed, two], NOW, CHECKED)
    assert [(r["bhk"], r["from_inr"], r["official"]) for r in rows] == [("1 BHK", 3_388_000, True), ("2 BHK", 3_602_500, False)]
    shown = prices.public(_prices(rows), NOW)["rows"][0]
    assert (shown["from_inr"], shown["sqft"], shown["sources"]) == (3_388_000, 455, [{"site": "namratagroup.com", "url": BUILDER}])
    assert "quoted_inr" not in shown                             # all inclusive as checked: no taxes added on top
    later = NOW + timedelta(days=prices.CHECKED_DAYS)
    assert prices.lay_checked("PR1", [listed], later, CHECKED) == [listed]


def test_the_shipped_checked_prices_are_namrata_vasudha_s_builder_prices():
    rows = prices.checked_rows("PR1260002502044", NOW)
    assert [(r["bhk"], r["from_inr"]) for r in rows] == [("1 BHK", 3_388_000), ("2 BHK", 5_700_000), ("3 BHK", 9_000_000)]
    assert all(r["official"] and r["sources"][0]["site"] == "namratagroup.com" for r in rows)


async def test_checked_prices_reach_their_record_once_and_a_sheet_does_not_undo_them():
    db = FakeDb()
    listed = _sheet_row("1 BHK", 1_715_000, None, "1 BHK 343 sq.ft. ₹ 17.15 Lakh")
    await db.get_collection("projects").insert_one({"_id": "PR1", "name": "Namrata Vasudha", "prices": _prices([listed])})
    store = Store(db)
    assert await sheets.apply_checked(store, NOW, CHECKED) == 1
    assert await sheets.apply_checked(store, NOW, CHECKED) == 0
    doc = await db.get_collection("projects").find_one({"_id": "PR1"})
    assert [(r["bhk"], r["from_inr"]) for r in doc["prices"]["rows"]] == [("1 BHK", 3_388_000)]
    assert [(h["bhk"], h["from_inr"], h["official"]) for h in doc["price_history"]] == [("1 BHK", 3_388_000, True)]


def sheets_page(carpet: int, price: int) -> str:
    """A beyondwalls.com page with one 1 BHK, as the site prints its data."""
    return ('<html><head><title>Namrata Vasudha Price, Floor Plans | BeyondWalls</title></head><body>'
            '<script>self.__next_f.push([1,"{\\"project\\":{\\"id\\":77,\\"name\\":\\"Namrata Vasudha\\",\\"slug\\":\\"namrata-vasudha\\",'
            '\\"towers\\":[{\\"configurations\\":['
            '{\\"id\\":1,\\"name\\":\\"1 BHK\\",\\"project_id\\":77,\\"bedrooms\\":1,\\"property_type\\":\\"\\",\\"carpet\\":\\"'
            f'{carpet}\\",\\"final_price\\":\\"{price}\\",\\"quoted_price\\":\\"{price}\\",'
            '\\"type\\":\\"bhk\\",\\"is_active\\":true}]}]}}"])</script>'
            '<p>MahaRERA PR1260002502044</p></body></html>')


def test_the_price_check_counts_where_prices_came_from_and_what_was_wrong():
    bare = _sheet_row("1 BHK", 1_715_000, None, "1 BHK 343 sq.ft. ₹ 17.15 Lakh (Total Price = Agreement Price + SDR + GST)")
    total = _sheet_row("2 BHK", 8_508_000, None, "2 BHK 647 sq.ft. ₹ 85.08 Lakh (Total Price = Agreement Price + SDR + GST)")
    seen = [{"bhk": "1 BHK", "from_inr": 3_388_000, "site": "squareyards.com", "url": "https://sq/x",
             "quote": "1 BHK 455 sq ft ₹33.88 Lakh all inclusive"}]
    own = {"bhk": "3 BHK", "from_inr": 9_000_000, "to_inr": None, "official": True,
           "sources": [{"site": "builder.example", "url": "https://builder.example", "official": True, "quote": "3 BHK ₹90 Lakh"}]}
    docs = [{"_id": "A", "name": "Namrata Vasudha", "page_slug": "namrata", "prices": _prices([bare, total], seen)},
            {"_id": "B", "name": "Builder Priced", "page_slug": "builder", "prices": _prices([own])},
            {"_id": "C", "name": "Tower of B", "page_slug": "c", "cluster_primary": "B", "prices": _prices([own])},
            {"_id": "D", "name": "No page", "prices": _prices([own])}]
    got = prices.audit(docs, NOW)
    assert got["pages_with_prices"] == 2
    assert got["sizes_by_source"] == {"one listing site's price sheet (beyondwalls.com)": 1, "builder's own site": 1}
    assert got["agreement_price_said_all_in"]["pages"] == 1
    assert got["agreement_price_said_all_in"]["examples"][0]["sizes"] == ["1 BHK ₹17.15 Lakh"]
    assert got["held_back_sites_disagree"] == {"pages": 1, "sizes": 1, "examples": [
        {"name": "Namrata Vasudha", "page": "namrata", "sizes": ["1 BHK: we had ₹18.69 Lakh, other sites ₹33.88 Lakh"]}]}


def test_the_held_list_names_every_held_size_with_both_sides_and_whether_the_page_keeps_a_price():
    bare = _sheet_row("1 BHK", 1_715_000, None, "1 BHK 343 sq.ft. ₹ 17.15 Lakh (Total Price = Agreement Price + SDR + GST)")
    total = _sheet_row("2 BHK", 8_508_000, None, "2 BHK 647 sq.ft. ₹ 85.08 Lakh (Total Price = Agreement Price + SDR + GST)")
    seen = [{"bhk": "1 BHK", "from_inr": 3_388_000, "site": "squareyards.com", "url": "https://sq/x",
             "quote": "1 BHK 455 sq ft ₹33.88 Lakh all inclusive"}]
    only = _sheet_row("1 BHK", 1_715_000, None, "1 BHK 343 sq.ft. ₹ 17.15 Lakh (Total Price = Agreement Price + SDR + GST)")
    docs = [{"_id": "A", "name": "Namrata Vasudha", "page_slug": "namrata", "prices": _prices([bare, total], seen)},
            {"_id": "B", "name": "Nothing Left", "page_slug": "left", "prices": _prices([only], seen)},
            {"_id": "C", "name": "Tower of A", "page_slug": "c", "cluster_primary": "A", "prices": _prices([bare], seen)}]
    got = prices.held_list(docs, NOW)
    assert [(i["name"], i["size"], i["page_still_shows_a_price"]) for i in got] == [
        ("Namrata Vasudha", "1 BHK", True), ("Nothing Left", "1 BHK", False)]
    assert got[0]["our_sites"] == ["beyondwalls.com"] and got[0]["other_sites"] == ["squareyards.com"]
    assert got[0]["other_low_inr"] == got[0]["other_high_inr"] == 3_388_000


def _priced(name, *rows, **more):
    return {"_id": name, "name": name, "page_slug": name.lower(), "pune_place": "ravet", "pune_place_name": "Ravet", "promoter": name,
            "prices": _prices(rows), **more}


def _flat(bhk, lakh, sqft=None):
    size = f"carpet {sqft} sq ft " if sqft else ""
    return {"bhk": bhk, "from_inr": lakh * 100_000, "to_inr": None, "official": False,
            "sources": [{"site": s, "url": f"https://{s}/x", "official": False, "quote": f"{bhk} {size}₹{lakh} Lakh all inclusive"}
                        for s in ("a.com", "b.com")]}


def _odd(docs, why):
    return [(o["name"], o["size"], o["says"]) for o in prices.odd_list(docs, NOW) if o["why"] == why]


def test_a_bigger_home_cheaper_than_a_smaller_one_is_listed_and_still_shown():
    doc = _priced("Upside", _flat("2 BHK", 80), _flat("3 BHK", 60))
    assert _odd([doc, _priced("Fine", _flat("2 BHK", 80), _flat("3 BHK", 110))], prices.CHEAPER_THAN_SMALLER) == [
        ("Upside", "3 BHK", "3 BHK ₹60 Lakh, cheaper than the 2 BHK at ₹80 Lakh")]
    assert [r["bhk"] for r in prices.public(doc["prices"], NOW)["rows"]] == ["2 BHK", "3 BHK"]


def test_a_price_far_below_the_area_is_listed_when_enough_projects_are_priced():
    area = [_priced(f"P{i}", _flat("3 BHK", 100 + i)) for i in range(8)]
    low = _priced("Low", _flat("3 BHK", 50))
    assert _odd([*area, low], prices.FAR_BELOW_AREA) == [
        ("Low", "3 BHK", "3 BHK ₹50 Lakh, the middle of 8 other projects in Ravet is ₹1.03 Cr")]
    assert _odd([*area[:7], low], prices.FAR_BELOW_AREA) == []                          # seven projects are not an area
    assert _odd([*area, _priced("Near", _flat("3 BHK", 70))], prices.FAR_BELOW_AREA) == []
    elsewhere = {**low, "pune_place": "baner", "pune_place_name": "Baner"}
    assert _odd([*area, elsewhere], prices.FAR_BELOW_AREA) == []


def test_a_small_flat_at_the_area_s_usual_rate_is_not_far_below_it():
    area = [_priced(f"P{i}", _flat("2 BHK", 80 + i, 800)) for i in range(8)]
    assert _odd([*area, _priced("Small", _flat("2 BHK", 45, 450))], prices.FAR_BELOW_AREA) == []
    assert [o[0] for o in _odd([*area, _priced("Cheap", _flat("2 BHK", 45, 800))], prices.FAR_BELOW_AREA)] == ["Cheap"]


def test_the_price_check_counts_the_prices_that_look_wrong():
    got = prices.audit([_priced("Upside", _flat("2 BHK", 80), _flat("3 BHK", 60))], NOW)
    assert (got["bigger_home_cheaper"]["pages"], got["bigger_home_cheaper"]["sizes"]) == (1, 1)
    assert got["far_below_area"] == {"pages": 0, "sizes": 0, "examples": []}


def _hidden(docs):
    return [(o["name"], o["size"]) for o in prices.odd_list(docs, NOW) if o["hide"]]


def test_only_a_hugely_low_price_is_hidden_and_never_the_builder_s_own():
    area = [_priced(f"P{i}", _flat("2 BHK", 100 + i, 800)) for i in range(8)]
    assert _hidden([*area, _priced("Huge", _flat("2 BHK", 35, 800))]) == [("Huge", "2 BHK")]
    assert _hidden([*area, _priced("Unsized", _flat("2 BHK", 35))]) == [("Unsized", "2 BHK")]
    assert _hidden([*area, _priced("Low", _flat("2 BHK", 58, 800))]) == []                 # listed only
    assert _hidden([*area, _priced("SmallCheap", _flat("2 BHK", 45, 620))]) == []          # its rate is over half the area's
    assert _hidden([*area, _priced("Builder", {**_flat("2 BHK", 35, 800), "official": True})]) == []


def test_a_project_s_other_low_prices_from_the_same_site_go_with_its_hugely_low_one():
    area = [_priced(f"P{i}", _flat("2 BHK", 100 + i, 800), _flat("3 BHK", 150 + i, 1100)) for i in range(8)]
    both = _priced("Both", _flat("2 BHK", 55, 800), _flat("3 BHK", 60, 1100))
    assert sorted(_hidden([*area, both])) == [("Both", "2 BHK"), ("Both", "3 BHK")]


async def test_a_hugely_low_price_leaves_the_page_and_comes_back_when_it_is_right():
    store = Store(FakeDb())
    for d in [*(_priced(f"P{i}", _flat("2 BHK", 100 + i)) for i in range(8)), _priced("Huge", _flat("1 BHK", 40), _flat("2 BHK", 35))]:
        await store.projects.insert_one(d)

    async def shown():
        d = await store.projects.find_one({"_id": "Huge"})
        return [r["bhk"] for r in (prices.public(d["prices"], NOW) or {}).get("rows") or []], d
    assert await sheets.mark_far_off(store, NOW) == 1
    rows, d = await shown()
    assert rows == ["1 BHK"] and d["shown_changed_at"] == NOW                               # its kept page is remade
    seen = {**d["prices"], "seen": [{"bhk": "2 BHK", "from_inr": 3_500_000, "site": "a.com", "quote": "2 BHK ₹35 Lakh all inclusive"}]}
    assert "2 BHK" not in prices.starts(seen, NOW)                                          # nor in the guide or the area's bands
    assert "does not look right" in (await prices.for_chat(store.db, "huge", NOW))["said"]
    assert prices.held_list([d], NOW)[0]["area_middle_inr"] == 10_350_000
    assert await sheets.mark_far_off(store, NOW + timedelta(minutes=10)) == 0               # once an hour
    assert await sheets.mark_far_off(store, NOW + timedelta(hours=1)) == 0                  # still hidden, nothing to write
    await store.projects.update_one({"_id": "Huge"}, {"$set": {"prices.rows": [_flat("2 BHK", 95)]}})
    assert (await shown())[0] == ["2 BHK"]                                                  # a new price is judged anew
    assert await sheets.mark_far_off(store, NOW + timedelta(hours=2)) == 1
    assert (await shown())[1]["prices"]["far_off"] == []
