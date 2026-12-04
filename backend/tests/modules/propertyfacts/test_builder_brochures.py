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
