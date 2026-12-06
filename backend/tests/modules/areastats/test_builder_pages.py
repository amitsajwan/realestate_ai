"""The builder's own page for a project: found under the brand property sites print, and reached from the builder's home page."""
from datetime import datetime, timedelta, timezone

from app.modules.areastats import webfacts
from tests.modules.fakes import FakeDb

NOW = datetime(2026, 12, 4, 9, 0, tzinfo=timezone.utc)
VRAJA = {"_id": "P52100077465", "regno": "P52100077465", "name": "VRAJA VILAS TOWER", "promoter": "SUPRA HOME PRIVATE LIMITED"}
ARIES = {"_id": "P52100099001", "regno": "P52100099001", "name": "Aries Heights", "promoter": "Kolte Patil Developers Ltd"}


class FakeStore:
    def __init__(self):
        self.db = FakeDb()


def result(link, title, position):
    return {"type": "organic", "link": link, "title": title, "snippet": "", "position": position}


# what Google gave for Vraja Vilas Tower's MahaRERA number (2026-11-08): the builder's site tenth, under a brand MahaRERA never names
VRAJA_RESULTS = [
    result("https://www.squareyards.com/pune-residential-property/suma-shilp-vraja-vilas-tower/307872/project",
           "P52100077465, Pune - Suma Shilp Vraja Vilas Tower", 1),
    result("https://keystonerealestateadvisory.com/buy/new/supra-vraja-vilas-tower-project-pashan-pune/3416",
           "Supra Vraja Vilas Tower Pashan | Latest Price, Floor Plans", 2),
    result("https://housing.com/in/buy/projects/page/329716-suma-vraja-vilas-tower-by-suma-shilp-ltd-in-pashan",
           "Suma Vraja Vilas Tower by Suma Shilp Ltd in Pashan, Pune", 3),
    result("https://www.aurumproptech.in/pulse/properties/pune/pashan/suma-shilp-vraja-vilas-tower-3482500",
           "Suma Shilp Vraja Vilas Tower in Pashan, Pune", 4),
    result("https://sumashilp.com/vraja-vilas-tower", "Vraja Vilas Tower", 10),
]


def test_the_brand_property_sites_print_beside_the_name_finds_the_builders_site():
    assert "sumashilp" in webfacts.title_brands(VRAJA_RESULTS, ["Vraja Vilas Tower"])
    assert "sumashilp" not in webfacts.builder_words(VRAJA)              # MahaRERA's company for the project says nothing of it
    sources = webfacts.sources_for(VRAJA, VRAJA_RESULTS, "Vraja Vilas Tower")
    assert sources[0]["url"] == "https://sumashilp.com/vraja-vilas-tower" and sources[0]["official"]


def test_a_brand_one_title_prints_is_not_enough():
    assert webfacts.title_brands(VRAJA_RESULTS[:2], ["Vraja Vilas Tower"]) == ()


def test_a_site_taken_as_the_builders_by_title_alone_is_dropped_when_its_page_is_an_agents():
    src = webfacts.sources_for(VRAJA, VRAJA_RESULTS, "Vraja Vilas Tower")[0]
    webfacts.confirm_own_site(VRAJA, src, "Vraja Vilas Tower, Pashan. MahaRERA P52100077465. Agent MahaRERA A51700000043")
    assert src["official"] is False
    kept = webfacts.sources_for(VRAJA, VRAJA_RESULTS, "Vraja Vilas Tower")[0]
    webfacts.confirm_own_site(VRAJA, kept, "Vraja Vilas Tower, Pashan. RERA No.: P52100077465. Floor Plans")
    assert kept["official"] is True


HOME = """<html><nav><a href="/projects">Projects</a><a href="/pune/aries-heights">Aries Heights</a>
<a href="/pune/aries-heights/gallery">Gallery</a><a href="https://agent.example/aries-heights">Elsewhere</a></nav></html>"""


async def test_a_builders_home_page_leads_to_the_projects_own_page_found_once_a_month():
    store, read = FakeStore(), []

    async def fetch(url):
        read.append(url)
        return HOME if url == "https://www.koltepatil.com/" else None

    found = [result("https://www.koltepatil.com/", "Kolte Patil Developers: homes in Pune", 3),
             result("https://www.magicbricks.com/aries-heights", "Aries Heights Wagholi", 1)]
    page = await webfacts.builder_page(store, ARIES, found, NOW, fetch)
    assert [r["link"] for r in page] == ["https://www.koltepatil.com/pune/aries-heights"]
    sources = webfacts.sources_for(ARIES, page + found, "Aries Heights")
    assert sources[0] == {"url": "https://www.koltepatil.com/pune/aries-heights", "site": "koltepatil.com", "official": True}
    assert len([s for s in sources if s["site"] == "koltepatil.com"]) == 1          # the home page is not read as well
    await webfacts.builder_page(store, ARIES, found, NOW + timedelta(days=29), fetch)
    assert read == ["https://www.koltepatil.com/"]
    await webfacts.builder_page(store, ARIES, found, NOW + timedelta(days=31), fetch)
    assert len(read) == 2


async def test_the_front_page_is_tried_after_the_page_google_gave_and_a_miss_is_kept_too():
    store, read = FakeStore(), []

    async def fetch(url):
        read.append(url)
        return HOME if url == "https://www.koltepatil.com/" else "<html><a href='/about'>About</a></html>"

    found = [result("https://www.koltepatil.com/contact-us", "Kolte Patil Developers: contact", 2)]
    page = await webfacts.builder_page(store, ARIES, found, NOW, fetch)
    assert read == ["https://www.koltepatil.com/contact-us", "https://www.koltepatil.com/"]
    assert page[0]["link"] == "https://www.koltepatil.com/pune/aries-heights"

    store, read = FakeStore(), []

    async def nothing(url):
        read.append(url)
        return "<html></html>"

    assert await webfacts.builder_page(store, ARIES, found, NOW, nothing) == []
    assert await webfacts.builder_page(store, ARIES, found, NOW + timedelta(days=1), nothing) == []
    assert len(read) == 2                                                          # both pages once, then the miss is kept


async def test_nothing_is_fetched_when_google_already_gave_the_projects_own_page():
    async def fetch(url):
        raise AssertionError(f"fetched {url}")

    found = [result("https://www.koltepatil.com/pune/aries-heights", "Aries Heights by Kolte Patil", 1)]
    assert await webfacts.builder_page(FakeStore(), ARIES, found, NOW, fetch) == []


# what a listing portal's titles look like when they print their own name beside the project's (Yashodha East Rise, 2026-12-06):
# housiey.com was taken as the builder's own site and Housiey's logo shown on the page as the builder's
YASHODHA = {"_id": "PR1260002501967", "regno": "PR1260002501967", "name": "YASHODHA EAST RISE", "promoter": "YASHODHA REALITY"}
PORTAL_RESULTS = [
    result("https://housiey.com/projects/yashodha-east-rise-wagholi", "Housiey Yashodha East Rise Wagholi | Price, Floor Plans", 1),
    result("https://housiey.com/projects/yashodha-east-rise", "Yashodha East Rise by Housiey - 2 BHK in Wagholi", 2),
]


def test_a_listing_portal_is_never_the_builders_site_even_when_its_titles_print_its_name_like_a_brand():
    assert "housiey" not in webfacts.title_brands(PORTAL_RESULTS, ["Yashodha East Rise"])
    assert not webfacts.official("https://housiey.com/projects/yashodha-east-rise", ("yashodha", "housiey"))
    assert not any(s["official"] for s in webfacts.sources_for(YASHODHA, PORTAL_RESULTS, "Yashodha East Rise"))
