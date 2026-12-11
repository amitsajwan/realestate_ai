"""Brochures a builder's own project page links (The Strand, 2026-12-01: the "Download Brochure" form hands over a plain file):
found by the project-page reader, read once by the brochure reader, and on the page only for the project's own number."""
from datetime import datetime, timedelta

import httpx

from app.modules.areastats import profile, webfacts
from app.modules.propertyfacts import brochure as br
from app.modules.propertyfacts import brochure_once as once

from ..fakes import FakeDb

NOW = datetime(2026, 12, 1, 12, 0)
REGNO = "P52100050923"
BROCHURE = "https://abodes.thestrand.in/SSPL-2023-Sep-Brochure_V2.pdf"
PAGE = (f'<p>The Strand Abodes. MahaRERA Reg. No.: {REGNO}</p><a href="/SSPL-2023-Sep-Brochure_V2.pdf" title="Brochure">B</a>'
        '<a href="/files/SSPL-Corporate-Profile.pdf">Profile</a><a href="https://cdn.other.net/Brochure.pdf">Elsewhere</a>')
OWN = {"url": "https://abodes.thestrand.in/", "site": "abodes.thestrand.in", "official": True, "own_site": True}


def test_the_builders_page_gives_its_brochure_not_its_company_profile_or_another_sites_file():
    assert profile.brochure_links([OWN], {OWN["url"]: PAGE}, "The Strand", REGNO) == [BROCHURE]


def test_a_portals_brochure_link_is_not_taken():
    portal = {"url": "https://housiey.com/projects/sspl-the-strand", "site": "housiey.com", "official": False}
    assert profile.brochure_links([portal], {portal["url"]: PAGE.replace("/SSPL", "https://housiey.com/SSPL")}, "The Strand", REGNO) == []


def reading(numbers=(REGNO,)):
    return {"pages": 20, "image_only_pages": [], "labels": {"16": {"kind": "floor_plan"}}, "numbers": list(numbers),
            "images": [{"id": "i16", "page": 16, "kind": "floor_plan", "state": "pending", "configs": ["3 BHK"], "label": ""}],
            "facts": [{"key": "carpet_area", "value": "1336-1400 sq ft", "page": 16, "quote": "3 BHK 1336 SQ.FT. CARPET",
                       "label": "Carpet area", "config": "3 BHK", "by": "text"}]}


async def verified(clients, rera, name="", now=None, others=()):
    return {"status": "verified", "rera_no": rera, "note": "ok"}


async def prepare(tmp_path, numbers=(REGNO,), pdf=b"%PDF-1.7 the strand"):
    db = FakeDb()
    await db.get_collection("projects").insert_one({"_id": REGNO, "regno": REGNO, "name": "The Strand",
                                                    "profile": {"brochure_links": [BROCHURE]}})
    got = []

    async def download(url):
        got.append(url)
        return pdf

    async def read(data, folder, ask):
        return reading(numbers)
    kits = br.Brochures(db, tmp_path, now=lambda: NOW)
    return db, got, once.BrochureReads(db, tmp_path, kits, now=lambda: NOW + timedelta(minutes=1), read=read, download=download)


async def test_a_builders_brochure_is_queued_once_read_and_its_plans_go_to_the_project(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "check_registration", verified)
    db, got, reads = await prepare(tmp_path)
    assert await reads.sweep() == 1 and await reads.sweep() == 0
    assert await reads.run_once()
    assert got == [BROCHURE]
    kit = await db.get_collection("brochures").find_one({"listing_id": f"site:{REGNO}"})
    assert kit["registration"] == {"status": "verified", "rera_no": REGNO, "note": "ok"} and kit["agent_id"] is None
    assert (tmp_path / "brochures" / f"site{REGNO}").is_dir()


async def test_a_builders_brochure_for_another_number_stays_off_the_page(tmp_path, monkeypatch):
    monkeypatch.setattr(br, "check_registration", verified)
    db, _, reads = await prepare(tmp_path, numbers=("P52100099999",))
    await reads.sweep()
    await reads.run_once()
    kit = await db.get_collection("brochures").find_one({})
    assert kit["registration"]["status"] == "unverified"


async def test_a_brochure_that_cannot_be_downloaded_is_closed_without_a_model_call(tmp_path):
    db, _, reads = await prepare(tmp_path, pdf=None)
    await reads.sweep()
    assert await reads.run_once()
    job = await db.get_collection("brochure_jobs").find_one({})
    assert job["status"] == "failed" and await db.get_collection("brochure_reads").count_documents({}) == 0


def _site(robots="User-agent: *\nAllow: /", body=b"%PDF-1.7 x", ctype="application/pdf"):
    def answer(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        return httpx.Response(200, headers={"content-type": ctype}, content=body)
    return httpx.MockTransport(answer)


async def test_a_download_keeps_to_robots_txt_and_takes_only_a_pdf(monkeypatch):
    monkeypatch.setattr(webfacts, "_robots", {})
    assert await once.download_pdf(BROCHURE, _site()) == b"%PDF-1.7 x"
    monkeypatch.setattr(webfacts, "_robots", {})
    assert await once.download_pdf(BROCHURE, _site(robots="User-agent: *\nDisallow: /")) is None
    monkeypatch.setattr(webfacts, "_robots", {})
    assert await once.download_pdf(BROCHURE, _site(body=b"<html>form</html>", ctype="text/html")) is None


# ---- finding more of them (owner 2026-12-11: hot projects, 2027+, homes left, 80 lakh plus) --------------------------------

SITE = "https://www.example-builder.com/projects/aurum-heights"


def test_a_link_that_says_download_brochure_on_the_projects_plans_page_is_found():
    main = {"url": SITE, "site": "www.example-builder.com", "official": True, "pinned": True}
    raw_of = {SITE: "<p>Aurum Heights</p>",
              f"{SITE}/plans": '<a class="btn" href="/assets/pdf/ah-2025.pdf"><span>Download Brochure</span></a>'
                               '<a href="/assets/pdf/csr-report.pdf">Our CSR report</a>'}
    assert profile.brochure_links([main], raw_of, "Aurum Heights", REGNO) == ["https://www.example-builder.com/assets/pdf/ah-2025.pdf"]


def test_a_brochure_opened_by_script_and_windows_slashes_and_spaces_in_its_address_are_read():
    main = {"url": SITE, "site": "www.example-builder.com", "official": True, "pinned": True}
    raw = ("<button onclick=\"window.open('/files/Aurum Heights Brochure.pdf')\">Get it</button>"
           '<a href="images\\pdf\\aurum-floor-plans.pdf">Plans</a>')
    assert profile.brochure_links([main], {SITE: raw}, "Aurum Heights", REGNO) == [
        "https://www.example-builder.com/projects/images/pdf/aurum-floor-plans.pdf",
        "https://www.example-builder.com/files/Aurum%20Heights%20Brochure.pdf"]


def target(**over):
    doc = {"hot_score": 40, "completion_now": "2028-06-30", "units_total": 200, "units_booked": 120,
           "prices": {"rows": [{"bhk": "2 BHK", "from_inr": 6_500_000, "to_inr": 7_200_000},
                               {"bhk": "3 BHK", "from_inr": 9_800_000, "to_inr": None}]}}
    return {**doc, **over}


def test_the_brochure_search_is_for_hot_2027_projects_with_homes_left_and_homes_at_80_lakh_or_more():
    assert profile.brochure_target(target(), NOW)
    assert not profile.brochure_target(target(hot_score=10), NOW)
    assert not profile.brochure_target(target(completion_now="2026-12-31"), NOW)
    assert not profile.brochure_target(target(units_booked=200), NOW)
    assert not profile.brochure_target(target(prices={"rows": [{"bhk": "1 BHK", "from_inr": 4_500_000, "to_inr": 7_900_000}]}), NOW)
    assert not profile.brochure_target(target(prices={}), NOW)


async def test_a_searched_brochure_must_be_on_the_builders_site_and_name_the_project():
    asked = []

    async def search(q):
        asked.append(q)
        return [{"link": "https://www.example-builder.com/uploads/Aurum-Heights-Brochure.pdf", "title": "Aurum Heights"},
                {"link": "https://www.example-builder.com/uploads/Silver-Oaks-Brochure.pdf", "title": "Silver Oaks"},
                {"link": "https://housiey.com/pdf/aurum-heights-brochure.pdf", "title": "Aurum Heights brochure"},
                {"link": "https://www.example-builder.com/projects/aurum-heights", "title": "Aurum Heights brochure"}]
    got = await profile.searched_brochures(search, "www.example-builder.com", "Aurum Heights")
    assert got == ["https://www.example-builder.com/uploads/Aurum-Heights-Brochure.pdf"]
    assert asked == ["site:www.example-builder.com Aurum Heights brochure pdf"]


async def test_gather_searches_for_a_target_projects_brochure_once_when_its_pages_link_none(tmp_path):
    from app.modules.newsroom.store import Store
    from ..fakes import FakeDb
    asked = []
    pdf = "https://www.example-builder.com/uploads/Aurum-Heights-Brochure.pdf"

    async def search(q):
        asked.append(q)
        return [{"link": pdf, "title": "Aurum Heights"}] if "brochure pdf" in q else []

    async def page(url):
        return f"<p>Aurum Heights, MahaRERA {REGNO}, 3 BHK homes in Kharadi, Pune.</p>" if url == SITE else None

    async def image(url):
        return None

    async def nothing_drawn(prompt):
        return None
    doc = {"_id": REGNO, "regno": REGNO, "name": "Aurum Heights", "locality": "kharadi", "builder_pages": [SITE], **target()}
    _, fields = await profile.gather(Store(FakeDb()), doc, None, NOW, fetch=page, image=image, search=search,
                                     media_dir=tmp_path / "project_media", draw=nothing_drawn)
    assert fields["profile"]["brochure_links"] == [pdf]
    assert [q for q in asked if "brochure pdf" in q] == ["site:www.example-builder.com Aurum Heights brochure pdf"]
    # the next round within 30 days, with the link kept, does not search again
    asked.clear()
    doc["profile"] = fields["profile"]
    _, again = await profile.gather(Store(FakeDb()), doc, None, NOW + timedelta(days=3), fetch=page, image=image, search=search,
                                    media_dir=tmp_path / "project_media", draw=nothing_drawn)
    assert [q for q in asked if "brochure pdf" in q] == [] and again["profile"]["brochure_links"] == [pdf]


async def test_a_long_builders_brochure_is_read_up_to_64_pages(monkeypatch, tmp_path):
    seen = {}

    def read_pdf(data, folder, max_pages=0, budget_s=0):
        seen["max_pages"] = max_pages
        return br.PdfRead(error="stop here")
    monkeypatch.setattr(br, "read_pdf", read_pdf)
    try:
        await once.read_file(b"%PDF", tmp_path, None)
    except once.ReadFailed:
        pass
    assert seen["max_pages"] == 64
