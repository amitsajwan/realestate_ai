"""The page cutter (owner, 2026-12-25: "Build the page cutter"): a page of a trial read that the assistant checked by eye goes
on the project page as a floor plan, cut from the very file that was read, through the photo change ledger."""
import hashlib
from datetime import datetime

import pytest
from fastapi import HTTPException

from app.modules.assistant import allowlist, brochures, remote
from app.modules.propertyfacts import TrialError, plan_page
from app.modules.propertyfacts import brochure_once as once

from ..fakes import FakeDb

NOW = datetime(2026, 12, 25, 9, 0)
REGNO = "PR1261012601206"
URL = "https://www.venkateshbuildcon.com/brochures/VENKATESH-VANAYA-Floor-Plan-H-J.pdf"
PDF = b"%PDF-1.7 vanaya wings H and J"
SHA = hashlib.sha256(PDF).hexdigest()


class Req:
    headers = {"x-assistant-name": "remote"}


def vanaya(numbers=()):
    return {"pages": 3, "image_only_pages": [1, 2], "numbers": list(numbers), "number_source": "vision",
            "labels": {"1": {"kind": "floor_plan", "other_project": False, "note": "wing H typical floor"},
                       "2": {"kind": "floor_plan", "other_project": False, "note": "refuge floor"},
                       "3": {"kind": "elevation", "other_project": False, "note": ""}},
            "images": [], "area_rows": [], "headings": [], "location_claims": [], "facts": []}


async def trial_db(numbers=(), status="done"):
    db = FakeDb()
    await db.get_collection("projects").insert_one({"_id": REGNO, "regno": REGNO, "name": "Venkatesh Vanaya", "profile": {}})
    await db.get_collection(once.JOBS).insert_one({"_id": f"{once.TRIAL}{REGNO}:{URL}", "url": URL, "trial": True,
                                                   "listing_id": f"trial:{REGNO}", "status": status, "sha256": SHA,
                                                   "created_at": NOW, "updated_at": NOW})
    await db.get_collection(once.READS).insert_one({"_id": SHA, "status": "done", "reading": vanaya(numbers)})
    return db


@pytest.fixture
def drawn(monkeypatch):
    """Downloads give the read file back and pages draw as small JPEGs, so no network and no PDF engine."""
    pages = []

    async def download(url):
        return PDF
    monkeypatch.setattr(once, "download_pdf", download)

    def page_jpeg(pdf, n, side, box=None):
        pages.append((n, side))
        return b"\xff\xd8 page %d" % n
    monkeypatch.setattr(once, "page_jpeg", page_jpeg)
    return pages


@pytest.fixture
def uploads(monkeypatch):
    added = []

    async def upload(db, regno, body, by, now):
        added.append((regno, body, by))
        return {"photo": {"id": "ph1", "kind": body["kind"]}, "change_id": "chg1"}
    monkeypatch.setattr(brochures, "upload", upload)
    return added


async def verdict(db, page, said="right", field="plan", note=""):
    body = brochures.VerdictBody(page=page, verdict=said, field=field, note=note, url=URL)
    await brochures.brochure_verdict(REGNO, body, Req(), user=None, db=db)


def plan(page=1, **extra):
    return brochures.PlanBody(url=URL, page=page, caption="Floor plan: 3 BHK, wing H and J typical floor",
                              unit_type="3 BHK", tower="Wing H and J", plan_type="typical_floor", **extra)


async def test_a_plan_page_is_cut_from_the_file_that_was_read_at_full_size(drawn):
    db = await trial_db([REGNO])
    out = await plan_page(db, REGNO, URL, 2)
    assert out["image"] == b"\xff\xd8 page 2" and out["sha256"] == SHA and out["numbers"] == [REGNO]
    assert drawn == [(2, once.PLAN_SIDE)]


async def test_only_a_finished_read_of_this_projects_floor_plan_page_is_cut(drawn):
    with pytest.raises(TrialError, match="not finished"):
        await plan_page(await trial_db(status="reading"), REGNO, URL, 1)
    db = await trial_db()
    with pytest.raises(TrialError, match="not read as a floor plan"):
        await plan_page(db, REGNO, URL, 3)
    with pytest.raises(TrialError, match="has 3 pages"):
        await plan_page(db, REGNO, URL, 4)
    with pytest.raises(TrialError, match="no trial read"):
        await plan_page(db, REGNO, "https://www.venkateshbuildcon.com/other.pdf", 1)
    assert drawn == []


async def test_a_file_that_changed_since_it_was_read_is_never_cut(monkeypatch):
    db = await trial_db([REGNO])

    async def download(url):
        return b"%PDF-1.7 a newer brochure"
    with pytest.raises(TrialError, match="changed since it was read"):
        await plan_page(db, REGNO, URL, 1, download=download)


async def test_a_checked_page_goes_on_as_a_floor_plan_credited_to_the_builders_brochure(drawn, uploads):
    db = await trial_db([REGNO])
    await verdict(db, 1, note="Typical floor, four 3 BHK homes, RERA carpet 94.82 to 98.66 sq m")
    out = await brochures.brochure_plan(REGNO, plan(1), Req(), user=None, db=db)
    assert out["change_id"] == "chg1" and out["from_page"] == 1 and out["sha256"] == SHA
    regno, body, by = uploads[0]
    assert regno == REGNO and by == "remote"
    assert body["kind"] == "floor_plan" and body["source"] == "builder_site" and body["source_url"] == URL
    assert body["credit"] == "Builder's brochure" and body["unit_type"] == "3 BHK" and body["plan_type"] == "typical_floor"
    assert body["caption"].startswith("Floor plan:") and "size_sqft" not in body
    assert body["image_base64"]


async def test_a_page_needs_a_right_verdict_and_none_wrong_on_its_kind(drawn, uploads):
    db = await trial_db([REGNO])
    with pytest.raises(HTTPException, match="no \"right\" verdict"):
        await brochures.brochure_plan(REGNO, plan(1), Req(), user=None, db=db)
    await verdict(db, 1, note="plan of wing H")
    await verdict(db, 1, said="wrong", field="kind", note="this is the clubhouse, not a home")
    with pytest.raises(HTTPException, match="marked wrong on its kind"):
        await brochures.brochure_plan(REGNO, plan(1), Req(), user=None, db=db)
    assert uploads == []


async def test_the_projects_own_number_must_be_printed_read_or_quoted(drawn, uploads):
    """Vanaya's plan prints phase 3's and phase 2's numbers in one box and the reader found neither: the eye check that
    quotes this project's number on the page is what lets it on."""
    db = await trial_db([])
    await verdict(db, 1, note="Typical floor plan, four 3 BHK homes")
    with pytest.raises(HTTPException, match="not shown as printed"):
        await brochures.brochure_plan(REGNO, plan(1), Req(), user=None, db=db)
    await verdict(db, 1, field="number", note=f"Prints PHASE 3 - PR1261012601229 and PHASE 2 - {REGNO}")
    assert (await brochures.brochure_plan(REGNO, plan(1), Req(), user=None, db=db))["change_id"] == "chg1"


async def test_a_plan_caption_starts_with_floor_plan(drawn, uploads):
    db = await trial_db([REGNO])
    await verdict(db, 1)
    body = brochures.PlanBody(url=URL, page=1, caption="Wing H typical floor layout")
    with pytest.raises(HTTPException, match="starts with"):
        await brochures.brochure_plan(REGNO, body, Req(), user=None, db=db)


def test_the_page_cutter_is_an_act_on_the_allowlist_and_offered_to_the_remote_client():
    rule = allowlist.find("POST", f"/assistant/brochures/{REGNO}/plan")
    assert rule.action == "brochure_plan" and rule.tier == "act"
    names = {t["name"]: t for t in remote.tools()}
    assert names["brochure_plan"]["inputSchema"]["required"] == ["path_args", "url", "page", "caption"]
