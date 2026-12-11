"""Who a project is, settled from the pages that print its MahaRERA number (areastats.identity; owner 2026-12-11). The cases are
real: Lodha Sylvan's number search as Google gave it on 2026-12-05."""
from app.modules.areastats import identity

SYLVAN = {"_id": "PR1260002502408", "regno": "PR1260002502408", "name": "Hinjewadi Phase 3 - Tower 15",
          "promoter": "BELLISSIMO INFRATECH PRIVATE LIMITED", "locality": "hinjawadi", "page_slug": "hinjewadi-phase-3-tower-15-hinjawadi"}
N = "PR1260002502408"


def r(link, title, snippet=f"MahaRERA {N}"):
    return {"link": link, "title": title, "snippet": snippet, "type": "organic"}


SYLVAN_RESULTS = [
    r("https://www.realestateindia.com/projects/lodha-sylvan-phase-3-in-hinjewadi-phase-3-pune-pjid-62791/",
      "Lodha Sylvan Phase 3 in Hinjewadi Phase 3, Pune by Lodha Group"),
    r("https://260launches.info/lodha-sylvan-hinjewadi-phase-3-vs-premium-residential-projects-pune/",
      "Lodha Sylvan Hinjewadi Phase 3 vs Other Premium Residential Projects"),
    r("https://gopropify.com/project-details/lodha-sylvan-hinjewadi-mulshi-taluka-pune-maharashtra", "Lodha Sylvan - Pune Maharashtra"),
    r("https://www.hhomy.in/buy/lodha-sylvan-property-hinjewadi-pune-735", "Lodha Sylvan Hinjewadi Phase 3, Pune | 2 & 3 BHK Apartments."),
    r("https://investorsavenue.co.in/pune/lodha-sylvan-hinjewadi-pune", "Lodha Sylvan Hinjewadi, Pune | Price List & Brochure"),
    r("https://realtypromoo.com/projects/lodha-sylvan", "Lodha Sylvan Review: Price"),
    r("https://www.lodhagroup.com/projects/residential-property-in-pune/lodha-sylvan-hinjewadi-phase-3",
      "Lodha Sylvan: 2 & 3 BHK Flats In Hinjewadi, Pune", f"Lodha Sylvan has been registered via MahaRERA registration number: {N}"),
]


def test_a_placeholder_name_takes_the_name_the_pages_printing_its_number_agree_on():
    got = identity.read(SYLVAN, SYLVAN_RESULTS)
    assert got["placeholder"] and got["name"] == "Lodha Sylvan" and got["name_sites"] == 7


def test_the_builders_own_page_printing_the_number_confirms_it_whatever_the_promoter_company_is_called():
    got = identity.read(SYLVAN, SYLVAN_RESULTS)
    assert got["brand"] == "lodha"
    assert got["builder_page"] == "https://www.lodhagroup.com/projects/residential-property-in-pune/lodha-sylvan-hinjewadi-phase-3"
    assert got["state"] == "confirmed"


def test_without_the_builders_page_the_same_vote_is_probable():
    got = identity.read(SYLVAN, SYLVAN_RESULTS[:-1])
    assert got["state"] == "probable" and got["name"] == "Lodha Sylvan" and got["builder_page"] is None


def test_pages_that_do_not_print_the_number_are_no_evidence():
    others = [r(x["link"], x["title"], "no number here") for x in SYLVAN_RESULTS]
    for o in others:
        o["link"] = o["link"].replace(N.lower(), "")
    got = identity.read(SYLVAN, others)
    assert got["sites"] == 0 and got["state"] == "unknown"


def test_two_names_with_two_sites_each_are_a_conflict_not_a_guess():
    mixed = [r("https://a.test/1", "Lodha Sylvan Pune"), r("https://b.test/2", "Lodha Sylvan, Hinjewadi"),
             r("https://c.test/3", "Lodha Panache Hinjewadi"), r("https://d.test/4", "Lodha Panache | Price")]
    got = identity.read(SYLVAN, mixed)
    assert got["state"] == "conflict" and got["name"] is None


def test_a_real_registered_name_is_not_replaced_by_a_name_with_no_word_of_it():
    doc = {**SYLVAN, "name": "GODREJ IVARA"}
    assert identity.read(doc, SYLVAN_RESULTS)["state"] == "conflict"


def test_a_list_of_many_numbers_proves_nothing():
    many = " ".join(f"P5210000{i:04d}" for i in range(12)) + f" {N}"
    got = identity.read(SYLVAN, [r(f"https://list{i}.test/x", "Lodha Sylvan", many) for i in range(4)])
    assert got["sites"] == 0


def test_title_names_end_at_places_towers_and_filler():
    assert identity.title_name("Lodha Sylvan Phase 3 in Hinjewadi Phase 3, Pune by Lodha Group") == ["Lodha", "Sylvan"]
    assert identity.title_name("VTP Altamira Kharadi Pune | Book 3 BHK") == ["VTP", "Altamira"]
    assert identity.placeholder({"name": "Kharadi New Project - Tower 1"}) and not identity.placeholder({"name": "Godrej Ivara"})


# ---- the analyst ---------------------------------------------------------------------------------------------------------
import pytest  # noqa: E402


class Model:
    def __init__(self, answer=None, fails=False):
        self.answer, self.fails, self.asked = answer, fails, []

    async def json(self, system, user):
        self.asked.append(user)
        if self.fails:
            raise TimeoutError()
        return self.answer


LODHA = "https://www.lodhagroup.com/projects/residential-property-in-pune/lodha-sylvan-hinjewadi-phase-3"
GOOD = {"marketed_name": {"value": "Lodha Sylvan", "evidence": ["E1", "E3"], "quotes": ["Lodha Sylvan Phase 3", "Lodha Sylvan - Pune"]},
        "brand": {"value": "Lodha", "evidence": ["E1"], "quotes": ["by Lodha Group"]},
        "builder_page": {"value": LODHA, "evidence": ["E7"]},
        "same_project": [{"regno": "PR1260002502131", "evidence": ["E1"], "quotes": ["PR1260002502131"]}],
        "doubts": ""}


@pytest.mark.asyncio
async def test_the_analyst_reads_every_page_printing_the_number_and_its_quoted_answer_confirms_the_vote():
    m = Model(GOOD)
    got = await identity.settle(SYLVAN, SYLVAN_RESULTS, m)
    assert "[E7] " + LODHA in m.asked[0] and "Hinjewadi Phase 3 - Tower 15" in m.asked[0]
    assert got["state"] == "confirmed" and got["name"] == "Lodha Sylvan" and got["builder_page"] == LODHA
    # PR...2131 is not quoted in E1 (its snippet prints only our number): a claimed sibling needs its number in the evidence
    assert got["same_project"] == [] and any("PR1260002502131" in x for x in got["analyst"]["refused"])


@pytest.mark.asyncio
async def test_a_name_the_evidence_does_not_carry_is_refused_and_the_vote_stands():
    made_up = {**GOOD, "marketed_name": {"value": "Lodha Bellagio", "evidence": ["E1", "E2"], "quotes": ["Lodha Bellagio"]}}
    got = await identity.settle(SYLVAN, SYLVAN_RESULTS, Model(made_up))
    assert got["name"] == "Lodha Sylvan" and "name 'Lodha Bellagio'" in got["analyst"]["refused"][0]


@pytest.mark.asyncio
async def test_the_analyst_and_the_vote_naming_different_projects_is_a_conflict_for_the_owner():
    other = {**GOOD, "marketed_name": {"value": "Lodha Panache", "evidence": ["E1", "E2"], "quotes": ["Lodha", "Lodha"]}}
    results = SYLVAN_RESULTS + [r("https://x.test/a", "Lodha Panache Hinjewadi", f"Lodha Panache {N}"),
                                r("https://y.test/b", "Lodha Panache | Price", f"Lodha Panache {N}")]
    other["marketed_name"] = {"value": "Lodha Panache", "evidence": ["E8", "E9"], "quotes": ["Lodha Panache"]}
    got = await identity.settle(SYLVAN, results, Model(other))
    assert got["state"] == "conflict" and got["rival"] == "Lodha Panache"


@pytest.mark.asyncio
async def test_when_the_model_fails_the_code_vote_decides():
    got = await identity.settle(SYLVAN, SYLVAN_RESULTS, Model(fails=True))
    assert got["state"] == "confirmed" and got["analyst"] == {"failed": "TimeoutError"}


@pytest.mark.asyncio
async def test_the_analyst_names_a_project_the_titles_alone_could_not():
    # only two sites, one being the builder's: too few for the vote, enough for a quoted answer with the builder's page
    two = [SYLVAN_RESULTS[0], SYLVAN_RESULTS[-1]]
    ans = {**GOOD, "marketed_name": {"value": "Lodha Sylvan", "evidence": ["E1", "E2"], "quotes": ["Lodha Sylvan"]},
           "builder_page": {"value": LODHA, "evidence": ["E2"]}, "same_project": []}
    assert identity.read(SYLVAN, two)["name"] is None
    got = await identity.settle(SYLVAN, two, Model(ans))
    assert got["name"] == "Lodha Sylvan" and got["state"] == "confirmed"


# ---- in the round: identity first, the readers trust what it settled -------------------------------------------------------
from datetime import datetime, timezone  # noqa: E402

from app.modules.areastats import pages, webfacts  # noqa: E402
from app.modules.newsroom.store import Store  # noqa: E402

from ..fakes import FakeDb  # noqa: E402

NOW = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)


async def _db_with_search():
    db = FakeDb()
    await db.get_collection("web_search_results").insert_one({"_id": N, "kind": "regno", "regno": N, "at": NOW, "results": SYLVAN_RESULTS})
    await Store(db).projects.insert_one(dict(SYLVAN))
    return db


@pytest.mark.asyncio
async def test_the_round_settles_identity_from_the_kept_number_search_and_names_the_page(monkeypatch):
    monkeypatch.setattr(identity, "NAMES", True)
    db = await _db_with_search()
    step, fields = await identity.gather(Store(db), SYLVAN, Model(GOOD), NOW)
    assert step["ok"] and step["checked"].startswith("confirmed: Lodha Sylvan")
    assert fields["market_name"] == "Lodha Sylvan" and fields["identity"]["builder_page"] == LODHA


@pytest.mark.asyncio
async def test_a_name_the_owner_set_is_never_replaced(monkeypatch):
    monkeypatch.setattr(identity, "NAMES", True)
    db = await _db_with_search()
    _, fields = await identity.gather(Store(db), {**SYLVAN, "marketed_name_override": "Sylvan by Lodha"}, Model(GOOD), NOW)
    assert "market_name" not in fields


@pytest.mark.asyncio
async def test_while_names_are_off_the_round_stores_the_identity_but_leaves_the_page_name():
    db = await _db_with_search()
    step, fields = await identity.gather(Store(db), SYLVAN, Model(GOOD), NOW)
    assert fields["identity"]["name"] == "Lodha Sylvan" and "market_name" not in fields


def test_the_readers_take_the_confirmed_builders_page_first_and_its_brand_as_the_builders_domain():
    doc = {**SYLVAN, "identity": {"state": "confirmed", "brand": "lodha", "builder_page": LODHA}}
    srcs = webfacts.sources_for(doc, [], "Lodha Sylvan")
    assert srcs[0] == {"url": LODHA, "site": "lodhagroup.com", "official": True, "pinned": True}
    assert webfacts.official("https://www.lodhagroup.com/projects/x/floor-plans", webfacts.builder_words(doc))
    assert not webfacts.official("https://www.lodhagroup.com/x", webfacts.builder_words(SYLVAN))   # as before identity


def test_a_place_in_another_spelling_is_never_the_name_searched_for():
    assert pages.family_name({"name": "Hinjewadi Phase 3 - Tower 15", "pune_place_name": "Hinjawadi"}) == "Hinjewadi Phase 3 - Tower 15"
    assert pages.family_name({"name": "Pristine O2 World Part 3"}) == "Pristine O2 World"


def _titles(*ts):
    return [{"title": t, "link": f"https://site{i}.com/x"} for i, t in enumerate(ts)]


def test_one_faq_page_does_not_take_everyone_elses_votes_and_no_count_passes_the_sites():
    # production 2026-12-11: "Neoworld" -> "Sparkle Neoworld FAQs", "Alfa Premio" -> 14 votes from 8 sites
    vote = identity.name_vote({"name": "Neoworld"}, _titles(
        "Sparkle Neoworld Wakad | Price", "Sparkle Neoworld, Pune", "Sparkle Neoworld in Wakad", "Neoworld by Sparkle",
        "Sparkle Neoworld FAQs", "Sparkle Neoworld Reviews - Wakad"))
    assert vote["name"] == "Sparkle Neoworld" and vote["sites"] <= vote["named"] == 6


def test_a_tower_word_ends_the_name_only_when_it_names_a_part():
    assert identity.title_name("August Towers Kharadi | Bramhacorp") == ["August", "Towers"]
    assert identity.title_name("Lodha Sylvan Tower 15, Hinjewadi") == ["Lodha", "Sylvan"]
    assert identity.title_name("Ganga Altus Wing F Kharadi") == ["Ganga", "Altus"]


def test_a_word_of_our_own_name_never_ends_the_name():
    own = frozenset({"well", "home", "riverside"})
    assert identity.title_name("Well Home Riverside Wagholi | Price", own) == ["Well", "Home", "Riverside"]
    assert identity.title_name("Well Home Riverside Wagholi | Price") == ["Well"]


# ---- the brand's site that does not print the number, the strong gate, names with a place word, the score -------------------

def _without_number(url):
    return [x for x in SYLVAN_RESULTS if x["link"] != LODHA] + [
        {"link": url, "title": "Lodha Sylvan: 2 & 3 BHK Flats In Hinjewadi, Pune", "snippet": "Luxury homes by Lodha", "type": "organic"}]


def test_a_brand_site_naming_the_voted_name_is_the_builders_page_though_it_does_not_print_the_number():
    got = identity.read(SYLVAN, _without_number(LODHA))
    assert got["builder_page"] == LODHA and got["state"] == "confirmed" and got["rules"] == 2


def test_a_brand_site_printing_another_number_or_another_name_is_not_the_builders_page():
    other = _without_number(LODHA)
    other[-1]["snippet"] = "RERA P52100012345"
    assert identity.read(SYLVAN, other)["builder_page"] is None
    named = _without_number(LODHA)
    named[-1]["title"] = "Lodha Panache: 2 BHK Flats"
    assert identity.read(SYLVAN, named)["builder_page"] is None


def test_a_page_printing_the_number_is_preferred_to_a_brand_site_that_does_not():
    results = _without_number("https://www.lodhagroup.com/projects/sylvan-home") + [
        {**SYLVAN_RESULTS[-1], "link": "https://www.lodhagroup.in/projects/sylvan-printing"}]
    assert identity.read(SYLVAN, results)["builder_page"] == "https://www.lodhagroup.in/projects/sylvan-printing"


def _got(**kw):
    base = {"state": "confirmed", "name": "Lodha Sylvan", "brand": "lodha", "sites": 6, "name_sites": 6,
            "analyst": {"name": "Lodha Sylvan", "doubts": ""}}
    return {**base, **kw}


def test_a_strong_name_needs_five_sites_four_in_five_the_brand_in_the_name_and_the_analyst_agreeing_without_doubt():
    assert identity.strong(_got())
    assert not identity.strong(_got(name_sites=4, sites=4))
    assert not identity.strong(_got(sites=8))                      # 6 of 8 is under four in five
    assert not identity.strong(_got(brand="godrej"))
    assert not identity.strong(_got(state="unknown"))
    assert not identity.strong(_got(analyst={"name": "Lodha Panache"}))
    assert not identity.strong(_got(analyst={"name": "Lodha Sylvan", "doubts": "two projects"}))
    assert not identity.strong(_got(analyst={}))


@pytest.mark.asyncio
async def test_the_strong_gate_names_the_page_while_names_stay_off(monkeypatch):
    db = await _db_with_search()
    _, fields = await identity.gather(Store(db), SYLVAN, Model(GOOD), NOW)
    assert fields["identity"]["strong"] is True and "market_name" not in fields
    monkeypatch.setattr(identity, "NAMES_STRONG", True)
    _, fields = await identity.gather(Store(db), SYLVAN, Model(GOOD), NOW)
    assert fields["market_name"] == "Lodha Sylvan"
    _, fields = await identity.gather(Store(db), {**SYLVAN, "marketed_name_override": "Sylvan"}, Model(GOOD), NOW)
    assert "market_name" not in fields
    _, fields = await identity.gather(Store(db), SYLVAN, Model({"doubts": "x"}), NOW)
    assert fields["identity"]["strong"] is False and "market_name" not in fields


def test_a_place_word_inside_a_name_does_not_cut_it():
    assert identity.title_name("Sankalp Shanti Anand Wagholi | Price") == ["Sankalp", "Shanti", "Anand"]
    assert identity.title_name("Vasupujya Neco Park Central Hadapsar, Pune") == ["Vasupujya", "Neco", "Park", "Central"]
    assert identity.title_name("VTP Altamira Kharadi Pune | Book") == ["VTP", "Altamira"]
    assert identity.title_name("Lodha Sylvan Hinjewadi Phase 3, Pune") == ["Lodha", "Sylvan"]


def test_the_score_counts_right_wrong_and_no_answer_and_precision_among_names_given():
    answers = {"A": {"right_name": "Lodha Sylvan"}, "B": {"right_name": "Neco Park Central"}, "C": {"right_name": "Altamira"},
               "D": {"right_name": "Ivara"}}
    records = [{"regno": "A", "name": "Sylvan Lodha", "strong": True}, {"regno": "B", "name": "Vasupujya Neco", "strong": False},
               {"regno": "C", "name": None, "strong": False}, {"regno": "D", "name": "Ivara", "strong": False},
               {"regno": "Z", "name": "Not in the key", "strong": True}]
    got = identity.score(records, answers)
    assert got["all"] == {"right": 2, "wrong": 1, "no_answer": 1, "precision": 0.667}
    assert got["strong"] == {"right": 1, "wrong": 0, "no_answer": 0, "precision": 1.0}
    assert got["wrong"] == [{"regno": "B", "name": "Vasupujya Neco", "right_name": "Neco Park Central", "strong": False}]


def test_the_answer_file_holds_sylvan_and_the_studio_rows_win_over_it():
    assert identity.load_answers()[N]["right_name"] == "Lodha Sylvan"
    assert identity.load_answers([{"_id": N, "right_name": "Sylvan"}])[N]["right_name"] == "Sylvan"


def test_an_answer_the_owner_undid_is_left_out_of_the_key():
    rows = [{"_id": "PR1260002502408", "regno": "PR1260002502408", "right_name": "Hinjewadi Tower", "undone": True},
            {"_id": "PR0000000000001", "regno": "PR0000000000001", "right_name": "Some Name"}]
    answers = identity.load_answers(rows)
    assert answers["PR1260002502408"]["right_name"] == "Lodha Sylvan"   # the file's checked answer stands
    assert answers["PR0000000000001"]["right_name"] == "Some Name"
