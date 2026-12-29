"""Our own page for every register project: stable slugs, facts-only paragraph, noindex until the details are in, the lookup."""
from datetime import date, datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.modules.areastats import pages
from app.modules.areastats.cautions import cautions
from app.modules.areastats import router as ar
from app.modules.newsroom.store import Store

from ..fakes import FakeDb

READ = datetime(2026, 10, 3, 9, 0, tzinfo=timezone.utc)


def test_plotted_project_type_is_not_homes_and_names_plots():
    plotted = {"project_type": "Plotted Development", "units_total": 12}
    assert not pages.homes(plotted) and pages.unit_words(plotted) == "plots"
    assert pages.home_count(plotted) is None and pages.pace([plotted], date(2026, 12, 16)) is None


def test_mixed_project_without_a_residential_split_does_not_call_all_units_homes():
    mixed = {"project_type": "Mixed Use", "units_total": 200, "units_booked": 40}
    assert pages.home_count(mixed) is None
    assert pages.booked_homes(mixed) is None
    assert pages.unit_words(mixed) == "units (homes, shops and offices)"
FULL = {"promoter": "Rohan Builders", "completion_now": "2029-10-30", "completion_at_registration": "2028-12-31", "units_total": 416,
        "units_booked": 244, "details_checked_at": READ, "details_ok": True, "last_modified": "2026-09-28",
        "source_url": "https://maharerait.maharashtra.gov.in/public/project/view/80076"}


async def seeded(*docs):
    db = FakeDb()
    store = Store(db)
    for regno, name, locality, extra in docs:
        await store.projects.insert_one({"_id": regno, "regno": regno, "name": name, "locality": locality, "pincode": "412207", "news": [], **extra})
    return db, store


async def test_slugs_are_readable_given_once_and_unique():
    db, store = await seeded(("P1", "Rohan Abhilasha 4", "wagholi", {}), ("P2", "Rohan Abhilasha 4", "wagholi", {}),
                             ("P3", "Wagholi Heights", "wagholi", {}), ("P4", "Far Away", None, {}))
    assert await pages.assign_all(store) == 3   # P4 is not ours and not watched: no page
    assert (await store.project("P1"))["page_slug"] == "rohan-abhilasha-4-wagholi"
    assert (await store.project("P2"))["page_slug"] == "rohan-abhilasha-4-wagholi-p2"   # clash: registration number's tail
    assert (await store.project("P3"))["page_slug"] == "wagholi-heights"               # the area word is not repeated
    await store.set_project("P1", name="Renamed Later")
    assert await pages.assign_all(store) == 0 and (await store.project("P1"))["page_slug"] == "rohan-abhilasha-4-wagholi"


async def test_the_paragraph_says_only_what_the_record_says():
    db, store = await seeded(("P52100080076", "Rohan Abhilasha 4", "wagholi", FULL))
    text = pages.paragraph(await store.project("P52100080076"))
    assert text.startswith("Rohan Abhilasha 4 is a project by Rohan Builders in Wagholi, Pune, registered with MahaRERA as P52100080076.")
    assert "filed completion date is 30 Oct 2029; at registration it was 31 Dec 2028" in text
    assert "244 of 416 homes were booked when we read the record on 3 Oct 2026" in text
    assert "₹" not in text and "lakh" not in text and "best" not in text.lower()
    thin = pages.paragraph({"_id": "P9", "name": "New One", "locality": "baner"})
    assert thin.startswith("New One is a project in Baner, Pune") and "booked" not in thin and "completion" not in thin


async def test_indexable_needs_a_date_and_a_promoter_or_pincode():
    assert pages.indexable(FULL)
    assert pages.indexable({**FULL, "units_total": None, "units_booked": None})   # bookings optional
    assert pages.indexable({**FULL, "completion_now": "2015-01-01"})               # finished projects stay in
    assert pages.indexable({**FULL, "promoter": None, "pincode": "412207"})
    assert not pages.indexable({**FULL, "completion_now": None})
    assert not pages.indexable({**FULL, "promoter": None, "pincode": None})


async def test_search_sees_only_pages_with_content_beyond_the_register():
    assert not pages.searchable(FULL)                                    # register facts alone: listed, kept out of search
    written = {**FULL, "page_text": "About the project."}
    assert not pages.searchable(written)                                 # a paragraph alone is thin (owner 2026-10-31)
    assert not pages.searchable({**FULL, "prices": {"rows": [{"bhk": 2}]}})   # a fact without written text is thin too
    assert pages.searchable({**written, "prices": {"rows": [{"bhk": 2}]}})
    assert pages.searchable({**written, "web_facts": {"facts": [{"key": "towers"}]}})
    assert pages.searchable({**written, "profile": {"highlights": ["Clubhouse"]}})
    assert pages.searchable({**written, "profile": {"highlights": [], "photos": [{"url": "x"}]}})
    assert not pages.searchable({**written, "profile": {"highlights": [], "photos": [], "plans": []}, "web_facts": {"facts": []}})
    assert not pages.searchable({**written, "prices": {"rows": [{"bhk": 2}]}, "completion_now": None})   # still needs what a listable page needs
    done = {**written, "prices": {"rows": [{"bhk": 2}]}, "completion_now": "2015-01-01"}
    assert pages.searchable(done)                                        # finished with content: in search (owner 2026-12-14)
    assert not pages.searchable({**FULL, "completion_now": "2015-01-01"})   # finished and thin: out, like any thin page


def test_a_finished_project_offers_the_projects_still_being_built_soonest_first():
    def doc(_id, done, **extra):
        return {"_id": _id, "name": _id, "locality": "wagholi", "page_slug": _id.lower(), "promoter": "R", "completion_now": done, **extra}
    old = doc("OLD", "2015-01-01")
    peers = [old, doc("LATE", "2031-06-30"), doc("SOON", "2027-03-31"), doc("ALSO_OLD", "2016-05-01")]
    assert [d["_id"] for d in pages._similar(old, peers)] == ["SOON", "LATE"]   # finished ones are never offered
    assert pages.view(old, [])["finished"] and not pages.view(old, [])["indexable"]
    assert not pages.view(peers[1], [])["finished"]


async def test_page_updated_is_our_own_change_never_maharera():
    # a full datetime, not a date: IndexNow must see the hour a page changed, or two edits the same day look identical
    assert pages.page_updated({"last_modified": "2026-09-28"}) is None
    assert pages.page_updated({**FULL, "page_text_at": datetime(2026, 10, 5, tzinfo=timezone.utc)}) == "2026-10-05T00:00:00+00:00"
    assert pages.page_updated(FULL) == "2026-10-03T09:00:00+00:00"
    # a round that found the same facts changed nothing a reader sees: the date stays
    assert pages.page_updated({**FULL, "enriched_at": datetime(2026, 10, 5, tzinfo=timezone.utc)}) == "2026-10-03T09:00:00+00:00"


def test_going_into_search_dates_the_page_and_leaving_does_not():
    went_in = datetime(2026, 11, 19, 7, tzinfo=timezone.utc)
    assert pages.page_updated({**FULL, "search_state": {"in": True, "at": went_in}}) == "2026-11-19T07:00:00+00:00"
    assert pages.page_updated({**FULL, "search_state": {"in": False, "at": went_in}}) == "2026-10-03T09:00:00+00:00"


async def test_an_ai_illustration_is_not_content_of_the_projects_own():
    drawn = {"photos": [{"path": "a.webp", "source": "ai"}]}
    written = {**FULL, "page_text": "About the project."}
    assert not pages.searchable({**written, "profile": drawn})
    assert pages.searchable({**written, "profile": {"photos": [{"path": "b.webp", "source": "builder"}]}})


async def test_no_page_or_card_shows_an_ai_illustration():
    # owner 2026-12-01: "no AI illustration"; the Kharadi Top list's first card showed one, as pages out of search and cards did
    from app.modules.areastats import areamap, profile
    pics = {"photos": [{"path": "a.webp", "source": "ai"}, {"path": "b.webp", "source": "builder", "site": "x.com"}]}
    assert [p["source"] for p in profile.public(pics)["photos"]] == ["builder"]
    assert profile.public({"photos": [{"path": "a.webp", "source": "ai"}]}) is None
    assert [p["source"] for p in pages.shown_pictures(pics["photos"])] == ["builder"]
    assert areamap._photos([{"profile": {"photos": [{"path": "a.webp", "source": "ai"}]}}]) == []
    assert len(pics["photos"]) == 2   # the drawn one stays on the record, only not shown


async def test_web_photos_do_not_make_a_page_searchable():
    copied = {"photos": [{"path": "a.webp", "source": "web", "site": "housiey.com"}],
              "plans": [{"path": "p.webp", "source": "web", "site": "magicbricks.com"}]}
    assert not pages.has_own_content({**FULL, "profile": copied})
    written = {**FULL, "page_text": "About the project."}
    assert not pages.searchable({**written, "profile": copied})
    # the builder's or the brochure's picture, or plan, still counts
    assert pages.searchable({**written, "profile": {"photos": [{"path": "b.webp", "source": "brochure"}]}})
    assert pages.searchable({**written, "profile": {"plans": [{"path": "p.webp", "source": "builder"}]}})
    assert pages.searchable({**written, "profile": {"photos": [{"path": "c.webp"}]}})   # saved before sources: the builder's


async def test_photos_copied_from_other_sites_are_never_shown_but_stay_on_the_record():
    from app.modules.areastats import profile
    stored = {"highlights": [], "photos": [{"path": "a.webp", "source": "web", "site": "housiey.com"},
                                           {"path": "b.webp", "source": "builder", "site": "lodhagroup.com"}],
              "plans": [{"path": "p.webp", "source": "web", "site": "magicbricks.com"}, {"path": "q.webp", "source": "brochure"}]}
    shown = profile.public(stored)
    assert [p["url"] for p in shown["photos"]] == ["/uploads/b.webp"]
    assert [p["url"] for p in shown["plans"]] == ["/uploads/q.webp"]
    assert len(stored["photos"]) == 2 and len(stored["plans"]) == 2   # the reading is kept, only not shown
    # nothing else to show: no profile at all, so the page shows its no-picture fallback
    assert profile.public({"highlights": [], "photos": [{"path": "a.webp", "source": "web"}], "plans": []}) is None


async def test_marketed_name_and_aliases():
    doc = {"name": "Geras World of Joy M", "promoter": "Gera Developments Pvt. Ltd."}
    marketed, aliases = pages.names(doc)
    assert marketed == "Gera World of Joy M"
    assert aliases == ["Gera World of Joy M", "Gera World of Joy", "Gera's World of Joy M", "Gera's World of Joy",
                       "Geras World of Joy M"]
    # conservative: no promoter match, no stripping
    assert pages.names({"name": "Kumars Park II", "promoter": "Rohan Builders"}) == ("Kumars Park II", ["Kumars Park II", "Kumars Park"])
    assert pages.names({"name": "Rohan Abhilasha 4", "promoter": "Rohan Builders"})[1] == ["Rohan Abhilasha 4"]
    assert pages.names({**doc, "marketed_name_override": "World of Joy"})[0] == "World of Joy"


async def test_search_ranking_and_same_promoter():
    pages.clear_search_cache()
    gera = {**FULL, "promoter": "Gera Developments"}
    db, store = await seeded(("P52100012345", "Geras World of Joy M", "wagholi", gera),
                             ("P52100099999", "Joy Homes", "wagholi", FULL),
                             ("P52100055555", "Geras Island of Joy", "wagholi", gera))
    await pages.assign_all(store)
    app = FastAPI()
    app.include_router(ar.public_router, prefix="/public")
    app.dependency_overrides[ar.get_db] = lambda: db
    c = TestClient(app)
    get = lambda q: [r["regno"] for r in c.get("/public/register/search", params={"q": q}).json()]
    assert get("P52100012345") == ["P52100012345"]
    assert get("12345")[0] == "P52100012345"
    assert get("gera world")[0] == "P52100012345"                    # alias startswith
    assert get("joy") == ["P52100099999", "P52100055555", "P52100012345"]   # startswith 60 beats contains 50
    assert get("joy gera")[:2] and set(get("joy gera")) == {"P52100012345", "P52100055555"}   # all words
    assert get("j") == [] and get("  ") == []
    row = c.get("/public/register/search", params={"q": "World of Joy"}).json()[0]
    assert set(row) == {"slug", "path", "name", "marketed_name", "regno", "promoter", "area", "place_name", "completion_now",
                        "units_total", "units_booked", "checked", "checks_total", "active", "months_later"}
    assert row["marketed_name"] == "Gera World of Joy M" and row["area"] == "wagholi"
    page = c.get(f"/public/register/projects/{row['slug']}").json()
    assert [s["name"] for s in page["same_promoter"]] == ["Geras Island of Joy"] and "Gera's World of Joy" in page["aliases"]
    item = c.get("/public/register/projects").json()[0]
    assert {"marketed_name", "units_total", "units_booked", "page_updated"} <= set(item)
    pages.clear_search_cache()


async def test_page_for_and_the_public_api():
    written = {**FULL, "page_text": "About the project.", "page_text_version": 4,   # text and a fact of its own: search sees it
               "prices": {"rows": [{"bhk": 2}]}}
    db, store = await seeded(("P52100080076", "Rohan Abhilasha 4", "wagholi", written), ("P2", "Kesnand Greens", "wagholi", {**FULL, "completion_now": "2029-03-31"}),
                             ("P3", "Thin One", "wagholi", {}), ("GULM", "Gulmohar City", None, {"watched_by": ["agent_projects"]}),
                             ("NOTOURS", "Somewhere", None, {}))
    hit = await pages.page_for(db, "p52100080076")
    assert hit == {"slug": "rohan-abhilasha-4-wagholi", "path": "/pune/wagholi/rohan-abhilasha-4-wagholi",
                   "url": hit["url"], "indexable": True} and hit["url"].endswith("/pune/wagholi/rohan-abhilasha-4-wagholi")
    assert (await pages.page_for(db, "GULM"))["slug"] == "gulmohar-city-pune" and await pages.page_for(db, "NOTOURS") is None
    await pages.assign_all(store)

    app = FastAPI()
    app.include_router(ar.public_router, prefix="/public")
    app.dependency_overrides[ar.get_db] = lambda: db
    c = TestClient(app)
    page = c.get("/public/register/projects/rohan-abhilasha-4-wagholi").json()
    assert page["area"] == {"key": "wagholi", "slug": "wagholi", "name": "Wagholi"} and page["units_booked"] == 244
    assert page["details_read_at"] == "2026-10-03" and page["indexable"] and page["maharera_url"].endswith("/80076")
    assert [s["slug"] for s in page["same_area"]] == ["kesnand-greens-wagholi"]   # thin pages are not suggested
    # each one links its own page, not /projects/<slug>, which only forwards (Karve Nagar's lists, 2026-12-18)
    assert [s["path"] for s in page["same_area"]] == ["/pune/wagholi/kesnand-greens-wagholi"]
    assert c.get("/public/register/projects/thin-one-wagholi").json()["indexable"] is False
    assert c.get("/public/register/projects/nope").status_code == 404
    assert c.get("/public/register/by-regno/GULM").json() == {"slug": "gulmohar-city-pune", "path": "/projects/gulmohar-city-pune", "indexable": False}
    assert c.get("/public/register/by-regno/NOTOURS").status_code == 404
    assert [p["slug"] for p in c.get("/public/register/projects?area=wagholi").json()] == ["kesnand-greens-wagholi", "rohan-abhilasha-4-wagholi"] or \
        sorted(p["slug"] for p in c.get("/public/register/projects?area=wagholi").json()) == ["kesnand-greens-wagholi", "rohan-abhilasha-4-wagholi"]
    assert len(c.get("/public/register/projects?all=true").json()) == 4


async def test_zero_booked_after_completion_means_not_reported_and_the_page_says_the_date_passed():
    past = {**FULL, "completion_now": "2023-12-29", "completion_at_registration": "2022-12-30", "units_total": 1185, "units_booked": 0}
    assert pages.booked(past) is None and pages.indexable(past)
    text = pages.paragraph({**past, "_id": "P1", "name": "Ivy Estate-Nia", "locality": "wagholi", "regno": "P1"})
    assert "0 of 1185" not in text and "bookings were not reported" in text and "occupancy certificate (OC)" in text
    future_new = {**FULL, "units_booked": 0}   # a new project with nothing sold yet: 0 is a real number
    assert pages.booked(future_new) == 0 and pages.indexable(future_new)


def test_a_page_is_dated_by_its_last_change():
    from datetime import datetime, timezone
    doc = {"last_modified": "2026-09-01", "details_checked_at": datetime(2026, 10, 3, tzinfo=timezone.utc), "details_ok": True}
    assert pages.page_updated(doc) == "2026-10-03T00:00:00+00:00"
    assert pages.page_updated({**doc, "page_text_at": datetime(2026, 10, 12, tzinfo=timezone.utc)}) == "2026-10-12T00:00:00+00:00"
    assert pages.page_updated({**doc, "details_ok": False}) is None          # a failed read changed nothing; MahaRERA's own date never counts
    assert pages.page_updated({}) is None


def test_a_page_is_dated_by_when_its_facts_changed_not_by_every_read():
    checked, changed = datetime(2026, 11, 5, tzinfo=timezone.utc), datetime(2026, 10, 3, tzinfo=timezone.utc)
    doc = {"details_checked_at": checked, "details_changed_at": changed, "details_ok": True}
    assert pages.page_updated(doc) == changed.isoformat()
    assert pages.last_checked(doc) == checked.isoformat()
    assert pages.page_updated({**doc, "details_ok": False}) == changed.isoformat()   # a failed read since keeps the date


async def test_a_place_counts_its_current_projects_apart_from_every_registration():
    db, store = await seeded(("P1", "New One", "wagholi", {**FULL, "pune_place": "wagholi"}),
                             ("P2", "Old One", "wagholi", {**FULL, "pune_place": "wagholi", "completion_now": "2019-03-31"}))
    await pages.assign_all(store)
    got = {p["key"]: p for p in await pages.places(db)}["wagholi"]
    assert (got["projects"], got["current"]) == (2, 1)   # the old one stays on the page, not in "being built or just finished"


async def test_a_place_is_in_search_only_with_a_project_page_in_search():
    async def wagholi(first: dict) -> dict:
        db, store = await seeded(("P1", "New One", "wagholi", {**FULL, "pune_place": "wagholi", **first}),
                                 ("P2", "Other One", "wagholi", {**FULL, "pune_place": "wagholi"}))
        await pages.assign_all(store)
        return {p["key"]: p for p in await pages.places(db)}["wagholi"]
    got = await wagholi({})
    assert (got["projects"], got["indexable"]) == (2, 0)    # register-only pages: the place page stays out of search
    assert (await wagholi({"page_text": "Written from the record."}))["indexable"] == 0   # a paragraph alone is thin
    assert (await wagholi({"page_text": "Written from the record.", "prices": {"rows": [{"bhk": 2}]}}))["indexable"] == 1


async def test_a_word_of_the_name_ranks_before_letters_inside_another_word():
    pages.clear_search_cache()
    db, store = await seeded(("P52100011111", "Bhide Nivara", "wagholi", FULL), ("P52100022222", "Godrej Ivara", "kharadi", FULL))
    await pages.assign_all(store)
    assert [r["regno"] for r in await pages.search(db, "ivara")] == ["P52100022222", "P52100011111"]


# ---- offices and shops (2026-11-03: 24 of 174 project pages in search in Kharadi, Upper Kharadi and Wagholi) ----------------

OFFICES = {"building_totals": {"units_residential": 0, "units_other": 104}}


def test_a_project_with_no_homes_is_offices_whatever_its_type_says():
    assert not pages.homes({**FULL, "project_type": "Commercial"})
    assert pages.home_count({"project_type": "Commercial", "units_total": 104}) is None
    assert not pages.homes({**FULL, "project_type": "Others", **OFFICES})                     # AP4 Tech Park
    assert not pages.homes({**FULL, "regno": "PC1260002602605"})                              # Ganga Altus Building G
    assert pages.homes({**FULL, "project_type": "Mixed", "building_totals": {"units_residential": 60, "units_other": 16}})
    assert pages.homes({**FULL, "project_type": "Residential / Group Housing"})


def test_mixed_use_counts_as_homes_only_at_its_residential_count():
    mixed = {**FULL, "_id": "MIXED", "registered_on": "2025-01-01", "units_total": 607, "units_booked": 209,
             "building_totals": {"units_residential": 403, "units_other": 204}}
    assert pages.home_count(mixed) == 403 and pages.booked_homes(mixed) is None
    assert pages.open_homes(mixed) is None and not pages.nearly_sold(mixed) and not pages.sold_out(mixed)
    assert pages.pace([mixed], date(2026, 12, 16)) is None
    assert "209 of 607 units (403 homes, 204 shops or offices) were booked" in pages.paragraph(mixed)
    public = pages.view(mixed, [])
    assert (public["units_total"], public["units_booked"]) == (403, None)
    assert (public["mixed_unit_bookings"]["units_booked"], public["mixed_unit_bookings"]["booked_of"]) == (209, 607)
    assert pages.card_counts(mixed, None) == {"units_total": 403, "units_booked": None}


def test_offices_and_shops_go_into_search_by_the_same_rule_as_homes():
    full = {**FULL, "page_text": "About the project.", "profile": {"photos": [{"path": "b.webp", "source": "builder"}]}}
    assert pages.searchable(full)
    assert pages.searchable({**full, "project_type": "Commercial"})
    assert pages.searchable({**full, "project_type": "Others", **OFFICES})
    assert not pages.searchable({**full, "project_type": "Commercial", "page_text": ""})


def test_offices_called_homes_stay_out_until_written_again():
    full = {**FULL, "page_text": "About the project.", "project_type": "Commercial", "profile": {"photos": [{"path": "b.webp", "source": "builder"}]}}
    assert not pages.searchable({**full, "page_summary": "AP4 Tech Park in Wagholi offers residential units."})
    assert not pages.searchable({**full, "page_text": "The homes and the building: one tower."})
    assert pages.searchable({**full, "page_summary": "Gateway, Kharadi: commercial units, 29 in all."})


def test_a_held_page_of_offices_called_homes_leaves_at_once():
    assert pages.must_leave({**FULL, "page_text": "Fine homes.", "project_type": "Commercial"})
    assert not pages.must_leave({**FULL, "page_text": "Fine offices.", "project_type": "Commercial"})


def test_a_flat_price_is_no_fact_of_its_own_on_a_page_of_offices():
    priced = {**FULL, "prices": {"rows": [{"bhk": "2 BHK", "from_inr": 8_500_000}]}}
    assert pages.own_facts(priced)
    assert not pages.own_facts({**priced, "project_type": "Commercial"})


async def test_an_offices_page_shows_no_flat_prices_and_says_it_has_no_homes():
    read = datetime(2026, 11, 1, tzinfo=timezone.utc)
    flats = {"at": read, "rows": [{"bhk": "2 BHK", "from_inr": 8_500_000, "official": True, "sources": []}]}
    db, _ = await seeded(("P1", "Aastha Business Bay", "kharadi", {**FULL, "project_type": "Commercial", "page_slug": "aastha-business-bay-kharadi",
                                                                  "prices": flats, **OFFICES}))
    page = await pages.project_page(db, "aastha-business-bay-kharadi", now=read)
    assert page["homes"] is False and page["indexable"] is False
    assert page["prices"] is None and page["price_idea"] is None and page["area_rate"] is None and page["area_compare"] is None


def test_the_shops_caution_is_for_homes_beside_shops_not_for_an_office_building():
    mixed = {**FULL, "building_totals": {"units_residential": 108, "units_other": 34}}
    assert "shops" in [c["key"] for c in cautions(mixed)]
    assert "shops" not in [c["key"] for c in cautions({**FULL, **OFFICES})]


def test_content_counts_say_what_the_pages_in_search_hold():
    base = {"completion_now": "2031-01-01", "promoter": "Rose LLP", "project_type": "Residential", "page_text": "x" * 300}
    full = {**base, "prices": {"rows": [{}]}, "web_facts": {"facts": [{}]},
            "profile": {"highlights": ["Clubhouse"], "photos": [{"source": "builder"}], "plans": [{"source": "brochure"}]}}
    thin = {**base, "prices": {"rows": [{}]}, "profile": {"photos": [{"source": "ai"}, {"source": "web"}]}}
    out = pages.content_counts([full, thin, {**base}, {**full, "cluster_primary": "P9"}])
    assert (out["pages"], out["prices"], out["photos"], out["plans"], out["full"], out["median_text"]) == (2, 2, 1, 1, 1, 300)


def test_content_counts_with_no_pages():
    assert pages.content_counts([])["median_text"] == 0


def test_an_apostrophe_s_stays_small_in_a_name_filed_in_capitals():
    assert pages.nice_case("KINGS’S GRACE") == "Kings’s Grace"
    assert pages.nice_case("KING'S COURT") == "King's Court"


async def test_same_promoter_links_a_merged_project_by_its_page_never_its_towers():
    """A tower answers 301 to its project's page: the project's own page listed its towers, Google read each as a redirect."""
    kp = {**FULL, "promoter": "Venkatesh Buildcon"}
    main = {"_id": "P1", "name": "Vanaya Phase 2", "page_slug": "vanaya-phase-2", "locality": "kharadi", **kp}
    tower_a = {"_id": "P2", "name": "Vanaya Phase 5", "page_slug": "vanaya-phase-5", "locality": "kharadi", "cluster_primary": "P1", **kp}
    tower_b = {"_id": "P3", "name": "Vanaya Phase 1", "page_slug": "vanaya-phase-1", "locality": "kharadi", "cluster_primary": "P1", **kp}
    other = {"_id": "P4", "name": "Venkatesh Graffiti", "page_slug": "venkatesh-graffiti", "locality": "kharadi", **kp}
    other_tower = {"_id": "P5", "name": "Venkatesh Graffiti B", "page_slug": "venkatesh-graffiti-b", "locality": "kharadi",
                   "cluster_primary": "P4", **kp}
    docs = [main, tower_a, tower_b, other, other_tower]
    assert [s["slug"] for s in pages.same_promoter(main, docs)] == ["venkatesh-graffiti"]
    assert [s["slug"] for s in pages.same_promoter(other, docs)] == ["vanaya-phase-2"]
    ix = pages.load_index(docs)
    assert pages.same_promoter(main, docs, ix) == pages.same_promoter(main, docs)


def test_other_projects_show_each_name_once_and_never_the_page_itself():
    # Godrej Ivara's page, 2026-11-13: two registrations of Lodha Camelot no cluster merged showed as two cards, two prices
    me = {"_id": "P1", "name": "Godrej Ivara", "search_name": "Godrej Ivara"}
    others = [{"_id": "P2", "name": "Lodha Camelot", "search_name": "Lodha Camelot"},
              {"_id": "P3", "name": "Lodha Camelot", "search_name": "lodha camelot "},
              {"_id": "P4", "name": "Majestique Tower East Phase-8", "search_name": "Majestique Tower East Phase-8"},
              {"_id": "P5", "name": "Godrej Ivara", "search_name": "Godrej Ivara"}]
    assert [d["_id"] for d in pages._one_per_name(others, me)] == ["P2", "P4"]


def test_the_owners_name_leads_the_page_over_the_search_and_market_names():
    d = {"_id": "PR1260002502408", "regno": "PR1260002502408", "name": "Hinjewadi Phase 3 - Tower 15", "page_slug": "x",
         "search_name": "Hinjewadi Phase 3", "market_name": "Hinjewadi Tower", "marketed_name_override": "Lodha Sylvan"}
    assert pages.shown_name(d) == "Lodha Sylvan"
    # the site's displayName reads search_name and market_name first: none is sent while the owner's name is set
    assert pages.lead(d, "search_name") is None and pages.lead(d, "market_name") is None
    assert pages.names(d)[0] == "Lodha Sylvan"
    plain = {k: v for k, v in d.items() if k != "marketed_name_override"}
    assert pages.shown_name(plain) == "Hinjewadi Phase 3" and pages.lead(plain, "search_name") == "Hinjewadi Phase 3"


# ---- MahaRERA land sheets on the page (docs/plan/maharera-sheets.md) ------------------------------------------------------
LAND_NOW = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
IVARA_SHEET = {"land_sqm": 52104.74, "layout_sqm": 53171.0, "sanctioned_sqm": 322509.97, "open_space_sqm": 5322.46,
               "authority": "Pune Metropolitan Region Development Authority",
               "roads": [{"side": "West", "width_m": 6.0}, {"side": "East", "width_m": 15.0}],
               "buildings": {"towers": 11, "homes": 2792, "floors_max": 38}, "captured_at": LAND_NOW,
               "url": "https://maharerait.maharashtra.gov.in/public/project/view/61337"}
WEB_LAND = {"at": READ, "facts": [
    {"key": "land_acres", "label": "Land", "value": 13, "text": "13 acres", "official": True, "sources": [{"site": "godrejproperties.com"}]},
    {"key": "open_space_pct", "label": "Open space", "value": 70, "text": "70%", "official": True, "sources": [{"site": "godrejproperties.com"}]},
    {"key": "clubhouse", "label": "Clubhouse", "value": None, "text": "40,000 sq ft", "official": True, "sources": [{"site": "godrejproperties.com"}]}]}


async def _ivara_page(sheet: bool = True, **extra):
    ivara = {**FULL, "completion_now": "2032-12-16", "completion_at_registration": "2032-08-16", "registered_on": "2026-02-20",
             "units_total": 2792, "units_booked": 489, "promoter": "Manjari Housing Projects LLP", "web_facts": WEB_LAND,
             "pune_place": "manjari", "pune_place_name": "Manjari", **extra}
    db, store = await seeded(("PR1260002502426", "Godrej Ivara", None, ivara))
    await pages.assign_all(store)
    if sheet:
        await db.get_collection("maharera_sheets").insert_one({"_id": "PR1260002502426", **IVARA_SHEET})
    slug = (await store.project("PR1260002502426"))["page_slug"]
    return db, await pages.project_page(db, slug, LAND_NOW)


def test_a_new_land_sheet_dates_the_page():
    doc = {"details_changed_at": READ, "details_ok": True}
    assert pages.page_updated({**doc, "land_sheet_at": LAND_NOW}) == LAND_NOW.isoformat()


def test_a_towers_land_sheet_dates_its_projects_page():
    primary = {"_id": "A", "cluster_id": "c", "details_changed_at": READ, "details_ok": True}
    tower = {"_id": "B", "cluster_id": "c", "cluster_primary": "A", "land_sheet_at": LAND_NOW}
    assert pages.cluster_updated(primary, [primary, tower]) == LAND_NOW.isoformat()


async def test_ivaras_page_carries_its_land_and_roads_from_mahareras_sheet():
    _, page = await _ivara_page()
    land = page["maharera_land"]
    assert (land["scope"], land["regno"], land["open_space_per_home_sqm"], land["homes_per_acre"]) == \
        ("registration", "PR1260002502426", 1.9, 217)
    assert page["roads"]["rows"] == [{"side": "East", "width_m": 15.0}, {"side": "West", "width_m": 6.0}]


async def test_the_sites_land_gives_way_to_mahareras():
    _, page = await _ivara_page()
    assert [f["key"] for f in page["web_facts"]["facts"]] == ["clubhouse"]
    _, without = await _ivara_page(sheet=False)
    assert without["maharera_land"] is None and {"land_acres", "open_space_pct"} <= {f["key"] for f in without["web_facts"]["facts"]}


async def test_public_complaint_counts_are_sent_without_names_or_case_details():
    complaints = {"count": 3, "decided": 1, "heard": 2, "other": 0, "items": []}
    _, page = await _ivara_page(maharera_complaints=complaints, complaints_read_at=LAND_NOW)
    assert page["complaints"]["count"] == 3
    assert "items" not in repr(page["complaints"]) and "CC1" not in repr(page)


async def test_mixed_use_pages_do_not_publish_combined_booking_reads_as_home_sales():
    history = [{"at": LAND_NOW.replace(day=1), "booked": 180}, {"at": LAND_NOW, "booked": 209}]
    _, page = await _ivara_page(building_totals={"units_residential": 403, "units_other": 204},
                                units_total=607, units_booked=209, booked_history=history)
    assert page["units_total"] == 403 and page["units_booked"] is None
    assert page["booked_readings"] == [] and page["booked_dated"] is None and page["sales"] is None


def test_complaints_are_said_for_the_whole_project_only_when_every_registration_was_read():
    a = {"_id": "A", "regno": "A", "units_total": 100, "units_booked": 40, "complaints_read_at": LAND_NOW,
         "maharera_complaints": {"count": 3, "decided": 1, "heard": 2, "other": 0}}
    b = {"_id": "B", "regno": "B", "units_total": 100, "units_booked": 10}
    assert pages.complaints_view([a]) == {"scope": "registration", "regno": "A", "registered_on": None, "count": 3, "decided": 1, "heard": 2, "other": 0,
                                          "read_on": "2026-12-16", "booked": 40}
    assert pages.complaints_view([a, b], "A")["scope"] == "registration"
    both = pages.complaints_view([a, {**b, "maharera_complaints": {"count": 1, "heard": 1}}], "A")
    assert (both["scope"], both["count"], both["heard"], both["booked"]) == ("project", 4, 3, 50)


def test_one_registrations_complaints_carry_its_own_number_and_date():
    # Kohinoor Riverdale's page printed Phase II's 7 complaints under Phase I's number (2026-12-22)
    main = {"_id": "A", "regno": "A", "registered_on": "2024-05-06", "units_total": 100, "units_booked": 40}
    phase2 = {"_id": "B", "regno": "B", "registered_on": "2025-02-01", "units_total": 100, "units_booked": 10, "maharera_complaints": {"count": 7}}
    one = pages.complaints_view([main, phase2], "A")
    assert (one["scope"], one["regno"], one["registered_on"], one["count"], one["booked"]) == ("registration", "B", "2025-02-01", 7, 10)
    both = pages.complaints_view([{**main, "maharera_complaints": {"count": 1}}, phase2], "A")
    assert (both["scope"], both["regno"], both["registered_on"], both["count"]) == ("project", None, "2024-05-06", 8)


async def test_a_stored_read_shows_only_while_it_agrees_with_the_page():
    def read(text):
        return {"page_read": {"text": text, "on": "2026-11-03"}}
    _, page = await _ivara_page(**read("Of its homes, 489 of 2,792 homes are booked, against 10 similar Manjari projects at about 40%."))
    assert page["read"]["on"] == "2026-11-03"
    _, page = await _ivara_page(**read("At 72% booked, this project has sold 466 of 648 homes."))
    assert page["read"] is None
    _, page = await _ivara_page(**read("The project is ahead of 23 similar Wagholi projects at about 60%."))
    assert page["read"] is None


async def test_a_point_or_search_line_with_another_home_count_is_left_out():
    # Palm Drive said 106 homes in its record and "200 homes across 2 buildings" in its points (2026-12-22)
    points = [{"heading": "Two buildings", "text": "The registration includes 200 homes across 2 buildings.", "facts": ["homes"]},
              {"heading": "Its size", "text": "The registration has 2,792 homes.", "facts": ["homes"]}]
    _, page = await _ivara_page(page_text="x", page_text_version=6, page_sections=points, page_summary="Godrej Ivara has 200 homes in Manjari")
    assert [x["label"] for x in page["points"]] == ["Its size"] and page["search_description"] is None


async def test_a_filed_total_the_page_does_not_show_is_another_home_count():
    # Palm Drive files 200 units, its two buildings hold 106 homes, and the page counts the 106 (2026-12-22)
    points = [{"heading": "Its size", "text": "The registration includes 200 homes across 2 buildings.", "facts": ["homes"]}]
    _, page = await _ivara_page(units_total=200, units_booked=38, building_totals={"units_residential": 106, "units_other": 0},
                                page_text="x", page_text_version=6, page_sections=points, page_summary="Godrej Ivara features 200 homes across 2 buildings")
    assert page["units_total"] == 106 and page["points"] == [] and page["search_description"] is None


def test_a_notes_abbreviation_keeps_its_capitals():
    assert pages._first_upper(pages._months_text(0, 4)) == "Builder has not moved it (MahaRERA added 4 months)"


def test_lapsed_status_is_a_buyer_warning():
    assert pages.status_flag({"maharera_status": "Lapsed"}) == "lapsed"
    assert pages.status_flag({"maharera_status": "De-Registered"}) == "deregistered"
    assert pages.status_flag({"maharera_status": "Abeyance"}) == "abeyance"
    assert pages.status_flag({"maharera_status": "Active"}) is None


def test_mahareras_extensions_fill_the_possession_history_once():
    ext = [{"from": "2032-08-16", "to": "2032-12-16", "on": None, "kind": "blanket", "reason": None}]
    doc = {"registered_on": "2026-02-20", "maharera_extensions": ext}
    assert pages.completion_moves(doc) == [{"seen_on": None, "from": "2032-08-16", "to": "2032-12-16", "blanket": True,
                                           "source": "maharera", "on": None}]
    read = {**doc, "completion_history": [{"from": "2032-08-16", "to": "2032-12-16", "seen_at": READ}]}
    assert [(m["source"], m["seen_on"]) for m in pages.completion_moves(read)] == [("read", "2026-10-03")]


def test_the_density_caution_reads_mahareras_land_first():
    doc = {"_id": "P1", "units_total": 2792, "completion_now": "2032-12-16"}
    land = {"scope": "registration", "registrations": 1, "homes_per_acre": 217, "homes": 2792, "land_acres": 12.88}
    web = {"facts": [{"key": "land_acres", "value": 100, "official": True}]}   # a site's figure: 28 an acre, not dense
    dense = next(c for c in cautions(doc, web=web, land=land) if c["key"] == "dense")
    assert dense["source"] == "rera" and "217 homes per acre" in dense["text"] and "12.88 acres" in dense["text"]


def test_one_registrations_land_is_never_set_against_the_whole_projects_homes():
    doc = {"_id": "P1", "units_total": 500, "completion_now": "2032-12-16"}
    towers = [{"units_total": 500}, {"units_total": 2000}]
    one_of_two = {"scope": "registration", "registrations": 2, "homes_per_acre": 200, "homes": 500, "land_acres": 2.5}
    assert not [c for c in cautions(doc, towers, land=one_of_two) if c["key"] == "dense"]
    web = {"facts": [{"key": "land_acres", "value": 10, "official": True}]}   # the whole project's land from the builder: 250 an acre
    dense = next(c for c in cautions(doc, towers, web, land=one_of_two) if c["key"] == "dense")
    assert dense["source"] == "web" and "2,500 homes on 10 acres" in dense["text"]


def test_the_areas_figures_never_move_a_pages_own_fingerprint():
    page = {"name": "X", "compare_stars": {"rows": [1]}, "maharera_land": {"land_sqm": 1, "area": {"projects": 9}}}
    moved = {"name": "X", "compare_stars": {"rows": [2]}, "maharera_land": {"land_sqm": 1, "area": {"projects": 10}}}
    assert pages._own(page) == pages._own(moved) == {"name": "X", "maharera_land": {"land_sqm": 1}}


def test_each_point_says_which_facts_it_used():
    doc = {"_id": "P1", "regno": "P1", "name": "X", "page_text": "t", "page_text_version": 6,
           "page_sections": [{"heading": "Room", "text": "About 217 homes per acre.", "facts": ["homes_per_acre", "web_land_acres"]},
                             {"heading": "Dates", "text": "Filed for Dec 2032."}]}
    assert [p["facts"] for p in pages.view(doc, [])["points"]] == [["homes_per_acre", "web_land_acres"], []]
def test_months_text_names_maharera_blanket_extension():
    assert pages._months_text(0, 4) == "builder has not moved it (MahaRERA added 4 months)"


async def test_a_plotted_layouts_page_opens_with_and_without_web_facts():
    # Kaleidoscope R3, R4 and R5 Misty Greens and The Glades Viva in Pirangut answered 500 (2026-12-18): the plotted branch read
    # the page's web facts before they were set, an UnboundLocalError on every plotted page
    for extra in ({}, {"web_facts": {"at": READ, "facts": [
            {"key": "land_acres", "label": "Land", "value": 13, "text": "13 acres", "official": True, "sources": [{"site": "a.com"}]},
            {"key": "clubhouse", "label": "Clubhouse", "value": None, "text": "A clubhouse", "official": True, "sources": [{"site": "a.com"}]}]}}):
        db, store = await seeded(("P1", "Kaleidoscope R4 Misty Greens", None, {**FULL, "project_type": "Plotted Development",
                                                                           "pune_place": "pirangut", "pune_place_name": "Pirangut", **extra}))
        await pages.assign_all(store)
        page = await pages.project_page(db, (await store.project("P1"))["page_slug"], LAND_NOW)
        assert page["plotted"] is True and page["homes"] is False and page["prices"] is None
        keys = [f["key"] for f in (page["web_facts"] or {}).get("facts", [])]
        assert "land_acres" not in keys

def test_held_land_takes_the_words_written_from_it_off_the_page():
    out = {"points": [{"label": "Density", "text": "217 homes per acre.", "facts": ["homes_per_acre"]},
                      {"label": "Land", "text": "It sits on 3.4 acres.", "facts": []},
                      {"label": "Bookings", "text": "489 of 2,792 homes are booked.", "facts": ["booked"]}],
           "sections": [{"heading": "The plot", "text": "Open space is kept."}], "read": {"text": "A 3.4 acre plot.", "on": "2026-12-26"},
           "search_description": "2 & 3 BHK in Ravet"}
    pages._without_land_words(out)
    assert [x["label"] for x in out["points"]] == ["Bookings"] and out["sections"] == [] and out["read"] is None
    assert out["search_description"] == "2 & 3 BHK in Ravet"


async def test_an_offices_page_drops_written_words_that_call_them_homes():
    written = {**FULL, "project_type": "Commercial", "page_slug": "aastha-business-bay-kharadi", "page_text": "About.",
               "page_text_version": 6, "page_sections": [{"heading": "The homes and the building", "text": "One tower."},
                                                         {"heading": "Location", "text": "On the Kharadi road."}], **OFFICES}
    db, _ = await seeded(("P1", "Aastha Business Bay", "kharadi", written))
    page = await pages.project_page(db, "aastha-business-bay-kharadi", now=READ)
    assert [x["label"] for x in page["points"]] == ["Location"]
