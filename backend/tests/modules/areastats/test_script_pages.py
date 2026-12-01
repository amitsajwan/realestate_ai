"""Builder sites that draw themselves by script, and a project's own site under its own name (The Strand, 2026-12-01): its page
gave 63 characters to a plain read while its script held the homes, sizes, price, amenities, MahaRERA number, pictures and
brochure. Cut-down copies of what abodes.thestrand.in served that day."""
import httpx
import pytest

from app.modules.areastats import enrich, pages, profile, webfacts

REGNO = "P52100050923"
STRAND = {"_id": REGNO, "regno": REGNO, "name": "The Strand", "promoter": "SSPL Landmarks LLP", "locality": "kharadi",
          "project_type": "Others", "units_total": 285, "units_booked": 163,
          "building_totals": {"towers": 4, "max_floors": 28, "units_total": 285, "units_residential": 160, "units_other": 125}}
PAGE = ('<!doctype html><html><head><title>4.5 Bed Duplex Residences in Kharadi Pune | The Strand Abodes</title>'
        '<script type="module" crossorigin src="/assets/index-DubxjDfh.js"></script></head><body><div id="root"></div></body></html>')
ARTICLE = "Natural light and ventilation in homes improve health, enhance comfort and reduce energy use in every season of the year."
SCRIPT = ";".join([
    'const a="flex items-center md:flex-row md:mt-6",b="link",c="modulepreload"',
    'function f(e){return e===null?"":e}',
    'const blog=["Why Natural Light Matters",' + ",".join(f'"{ARTICLE} Part {i} of a long post about homes."' for i in range(6)) + "]",
    'u.jsx("p",{children:"Experience thoughtfully designed 3 & 4 Bed Apartments"})',
    'u.jsx("p",{children:"ranging from 1336 to 2909 sq. ft. of carpet areas that feature bespoke, spacious layouts that connect you to the world outside."})',
    'u.jsx("span",{children:"₹ 3.75 Cr* Onwards"})',
    'u.jsx("p",{children:"Enjoy a temperature-controlled infinity pool, fitness center and business lounge."})',
    'u.jsx("span",{children:"MahaRERA Reg. No.:"}),u.jsx("span",{children:"P52100050923"})',
    'const p1="/assets/TheStrandAbodes-LivingROom-DQdslH2s.webp",p2="/assets/1d-R4-GSPBz.webp",p3="/assets/SSPL_Logo-CGO0Rv0U.webp"',
    'const q="/assets/QRfooter-ZZQMDVvZ.webp",m="/assets/map-D4aCJk8o.webp",lg="/assets/The Strand abodes Logo-1-3eAgyF4O.webp"',
    'p.href="/SSPL-2023-Sep-Brochure_V2.pdf",p.download="Brochure.pdf"',
])


@pytest.fixture
def fresh(monkeypatch):
    monkeypatch.setattr(webfacts, "_robots", {})
    monkeypatch.setattr(webfacts, "_last_read", {})
    monkeypatch.setattr(webfacts, "SITE_GAP_S", 0)


def _site(page=PAGE, script=SCRIPT, robots="User-agent: *\nAllow: /"):
    seen = []

    def answer(request):
        seen.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        if request.url.path.endswith(".js"):
            return httpx.Response(200, headers={"content-type": "application/javascript"}, text=script)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=page)
    return httpx.MockTransport(answer), seen


async def test_a_page_drawn_by_script_is_read_from_its_script(fresh):
    transport, seen = _site()
    raw = await webfacts.read_page("https://abodes.thestrand.in/", transport)
    text = webfacts.page_text(raw)
    assert "https://abodes.thestrand.in/assets/index-DubxjDfh.js" in seen
    for line in ("Experience thoughtfully designed 3 & 4 Bed Apartments", "₹ 3.75 Cr* Onwards", REGNO,
                 "Enjoy a temperature-controlled infinity pool, fitness center and business lounge."):
        assert line in text.split("\n")
    assert "modulepreload" not in text and "md:flex-row" not in text and "e===null" not in text
    assert not any("/assets/" in ln for ln in text.split("\n"))   # a file name with spaces is a file, not a line


async def test_the_scripts_pictures_and_brochure_reach_the_readers(fresh):
    transport, _ = _site()
    raw = await webfacts.read_page("https://abodes.thestrand.in/", transport)
    pics = profile.candidates(raw, "https://abodes.thestrand.in/")
    assert [p["url"] for p in pics] == ["https://abodes.thestrand.in/assets/TheStrandAbodes-LivingROom-DQdslH2s.webp",
                                         "https://abodes.thestrand.in/assets/1d-R4-GSPBz.webp"]   # named first; logo, QR and map out
    assert pics[0]["alt"] == "TheStrandAbodes LivingROom"
    assert 'href="/SSPL-2023-Sep-Brochure_V2.pdf"' in raw


async def test_a_sites_articles_go_after_its_own_page(fresh):
    transport, _ = _site()
    text = webfacts.page_text(await webfacts.read_page("https://abodes.thestrand.in/", transport))
    lines = text.split("\n")
    assert lines.index("₹ 3.75 Cr* Onwards") < next(i for i, ln in enumerate(lines) if ln.startswith(ARTICLE))
    part = webfacts.relevant(text, "The Strand", regno=REGNO)
    assert "1336 to 2909 sq. ft. of carpet" in part


def test_headings_between_long_paragraphs_keep_one_article():
    long_ = [f"{ARTICLE} Part {i} of a long post about homes." for i in range(4)]
    assert all(len(x) >= webfacts.ARTICLE_LINE for x in long_)
    own = "Our own words about the homes, their sizes and the river they look onto, written for this project alone. " * 2
    lines = ["Home", long_[0], "A heading", long_[1], long_[2], "Another heading", "And one more", long_[3],
             "Price", "Sizes", "Call us", own]
    out = webfacts.articles_last(lines)
    assert out[:5] == ["Home", "Price", "Sizes", "Call us", own]   # three short lines apart: the project's own paragraph stays
    assert out[5:] == lines[1:8]


async def test_a_page_with_its_own_words_does_not_read_its_scripts(fresh):
    words = "<p>" + "The Strand in Kharadi has 3 and 4 bedroom homes on the river. " * 10 + "</p>"
    transport, seen = _site(page=PAGE.replace('<div id="root"></div>', words))
    raw = await webfacts.read_page("https://abodes.thestrand.in/", transport)
    assert not any(u.endswith(".js") for u in seen) and 'data-from="script"' not in raw


async def test_a_script_robots_txt_forbids_is_not_read(fresh):
    transport, seen = _site(robots="User-agent: *\nDisallow: /assets/")
    raw = await webfacts.read_page("https://abodes.thestrand.in/", transport)
    assert raw == PAGE and not any(u.endswith(".js") for u in seen)


async def test_a_script_on_another_site_is_not_read(fresh):
    transport, seen = _site(page=PAGE.replace('src="/assets/index-DubxjDfh.js"', 'src="https://cdn.example.net/app.js"'))
    assert await webfacts.read_page("https://abodes.thestrand.in/", transport) == PAGE.replace(
        'src="/assets/index-DubxjDfh.js"', 'src="https://cdn.example.net/app.js"')
    assert not any("cdn.example.net" in u for u in seen)


def _src(url):
    return {"url": url, "site": url.split("/")[2].removeprefix("www."), "official": False}


def test_a_projects_own_site_counts_as_the_builders():
    src = _src("https://abodes.thestrand.in/")
    webfacts.confirm_own_site(STRAND, src, f"The Strand Abodes. MahaRERA Reg. No.: {REGNO}. This is the Official Website.")
    assert src["official"] and src["own_site"]


@pytest.mark.parametrize("url,text", [
    ("https://www.squareyards.com/pune/sspl-the-strand", f"SSPL The Strand RERA {REGNO}"),                      # a portal's address
    ("https://thestrandkharadi.in/", f"The Strand {REGNO}. Agent MahaRERA No. A51700000043"),                    # an agent's site
    ("https://thestrandkharadi.in/", f"The Strand {REGNO}. Authorised marketing partner"),                       # says it is a marketer
    ("https://abodes.thestrand.in/", "The Strand Abodes, 136 residences"),                                       # no MahaRERA number
    ("https://kharadihomes.in/", f"The Strand {REGNO}"),                                                         # not under its name
])
def test_a_site_that_does_not_prove_it_is_the_projects_stays_unofficial(url, text):
    src = _src(url)
    webfacts.confirm_own_site(STRAND, src, text)
    assert not src["official"]


def test_a_registration_of_homes_and_shops_counts_units():
    assert pages.mixed_units(STRAND) == (160, 125)
    assert pages.unit_words(STRAND) == "units (homes, shops and offices)"
    assert pages.unit_words({**STRAND, "building_totals": {"units_residential": 160, "units_other": 0}}) == "homes"
    text = pages.paragraph(STRAND)
    assert "163 of 285 units (160 homes, 125 shops or offices) were booked" in text and "homes were booked" not in text


def test_the_writers_facts_and_points_say_units_for_homes_and_shops():
    sheet = {f["key"]: f["text"] for f in enrich.fact_sheet(STRAND, None, None, None, False)}
    assert sheet["homes"] == "Units (homes, shops and offices) in this registration: 285 (160 homes, 125 shops or offices)"
    assert sheet["booked"] == "Units (homes, shops and offices) booked: 163 of 285 (57%)"
    points = [{"key": k, "text": v} for k, v in sheet.items()]
    assert "163 of 285 units booked" in enrich.code_points(STRAND, points)["text"]
