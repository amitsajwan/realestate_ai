"""The owner's brochure trial tools (FLOOR_PLANS.md 7c; owner, 2026-12-25: "we said we will do using exposed mcp tools"): a
test read is queued through the assistant, read and stored like any brochure, and kept off every page."""
from datetime import datetime, timedelta

import pytest

from app.modules.assistant import allowlist, brochures, remote
from app.modules.propertyfacts import TrialError, queue_trial, trial_results
from app.modules.propertyfacts import brochure as br
from app.modules.propertyfacts import brochure_once as once

from ..fakes import FakeDb

NOW = datetime(2026, 12, 25, 6, 30)
REGNO = "P52100019639"
URL = "https://d1jys7grhimvze.cloudfront.net/backoffice/data_content/projects/godrej_park_greens_pune/pdf/PARK-GREENS-UNIT-PLAN.pdf"


def reading():
    return {"pages": 2, "image_only_pages": [], "numbers": [REGNO], "number_source": "text",
            "labels": {"1": {"kind": "floor_plan", "other_project": False, "cgi": False, "note": "2 BHK unit plan"}},
            "images": [{"id": "i1", "page": 1, "kind": "floor_plan", "state": "pending", "configs": ["2 BHK"], "label": ""}],
            "area_rows": [{"units": "", "type": "[2 BHK]", "sqm": 45.36, "sqft": 488.3, "label": "AREA AS PER RERA"}],
            "headings": [], "location_claims": [],
            "facts": [{"key": "carpet_area", "value": "488 sq ft", "page": 1, "quote": "AREA AS PER RERA: 488 sq ft",
                       "label": "Carpet area", "config": "2 BHK", "by": "vision"}]}


async def test_a_trial_read_is_queued_once_and_needs_a_number_and_a_pdf_address():
    db = FakeDb()
    first = await queue_trial(db, REGNO, URL, NOW)
    assert first["status"] == "queued" and first["new"]
    again = await queue_trial(db, REGNO, URL, NOW)
    assert again["job_id"] == first["job_id"] and not again["new"]
    for regno, url in (("not a number", URL), (REGNO, "http://example.com/a.pdf"), (REGNO, "https://example.com/page")):
        with pytest.raises(TrialError):
            await queue_trial(db, regno, url, NOW)
    job = await db.get_collection("brochure_jobs").find_one({})
    assert job["trial"] and job["listing_id"] == f"trial:{REGNO}" and job["url"] == URL


async def test_a_trial_read_is_stored_and_never_becomes_a_kit(tmp_path, monkeypatch):
    db = FakeDb()
    adopted = []

    async def no_adopt(*a, **k):
        adopted.append(a)

    async def download(url):
        return b"%PDF-1.7 park greens"

    async def read(data, folder, ask):
        return reading()
    kits = br.Brochures(db, tmp_path, now=lambda: NOW)
    monkeypatch.setattr(kits, "adopt", no_adopt)
    reads = once.BrochureReads(db, tmp_path, kits, now=lambda: NOW + timedelta(minutes=1), read=read, download=download)
    await queue_trial(db, REGNO, URL, NOW)
    assert await reads.run_once()
    assert adopted == [] and await db.get_collection("brochures").count_documents({}) == 0
    out = await trial_results(db, REGNO)
    row = out["reads"][0]
    assert row["status"] == "done" and row["note"] == "Trial read: kept off every page." and row["read_status"] == "done"
    got = row["reading"]
    assert got["own_number_printed"] and got["area_rows"][0]["label"] == "AREA AS PER RERA"
    assert got["facts"][0]["quote"] == "AREA AS PER RERA: 488 sq ft"


async def test_a_trial_file_read_by_an_older_reader_is_read_again_once_and_a_current_one_never(tmp_path, monkeypatch):
    """The server trial of 2026-12-25 read six files with reader version 1; its fixes are only seen if the same files can
    be read again by the newer reader. A real brochure's stored reading is reused whatever its version."""
    db = FakeDb()
    calls = []

    async def no_adopt(*a, **k):
        return None

    async def download(url):
        return b"%PDF-1.7 park greens"

    async def read(data, folder, ask):
        calls.append(1)
        return reading()
    kits = br.Brochures(db, tmp_path, now=lambda: NOW)
    monkeypatch.setattr(kits, "adopt", no_adopt)
    reads = once.BrochureReads(db, tmp_path, kits, now=lambda: NOW + timedelta(minutes=1), read=read, download=download)
    await queue_trial(db, REGNO, URL, NOW)
    assert await reads.run_once() and len(calls) == 1
    await db.get_collection("brochure_reads").update_one({}, {"$set": {"version": once.VERSION - 1}})
    again = await queue_trial(db, REGNO, URL, NOW)
    assert again["new"] and again["status"] == "queued"
    assert await reads.run_once() and len(calls) == 2
    assert (await db.get_collection("brochure_reads").find_one({}))["version"] == once.VERSION
    third = await queue_trial(db, REGNO, URL, NOW)
    assert not third["new"] and third["status"] == "done"


async def test_the_tools_find_the_builders_links_and_keep_the_verdicts(tmp_path):
    db = FakeDb()
    await db.get_collection("projects").insert_one({"_id": REGNO, "regno": REGNO, "name": "Godrej Park Greens",
                                                    "profile": {"brochure_links": [URL]}})

    class Req:
        headers = {"x-assistant-name": "remote"}
    queued = await brochures.brochure_read(REGNO, brochures.ReadBody(url=URL), Req(), user=None, db=db)
    assert queued["kept_off_pages"] and queued["status"] == "queued"
    found = await brochures.brochure_find(REGNO, user=None, db=db)
    assert found["builder_page_links"] == [URL] and found["trial_reads"][0]["status"] == "queued"
    body = brochures.VerdictBody(page=1, verdict="right", field="area", note="AREA AS PER RERA 45.36 sq m, printed")
    assert (await brochures.brochure_verdict(REGNO, body, Req(), user=None, db=db))["saved"]
    result = await brochures.brochure_result(REGNO, user=None, db=db)
    assert [(v["page"], v["verdict"], v["by"]) for v in result["verdicts"]] == [(1, "right", "remote")]


def test_the_trial_tools_are_on_the_allowlist_and_offered_to_the_remote_client():
    acts = {r.action: (r.method, r.tier) for r in allowlist.RULES
            if r.action.startswith("brochure_") and not r.action.startswith("brochure_check")}   # the checks: test_brochure_checks
    assert acts == {"brochure_find": ("GET", "read"), "brochure_read": ("POST", "act"),
                    "brochure_result": ("GET", "read"), "brochure_verdict": ("POST", "act"),
                    "brochure_plan": ("POST", "act")}
    assert allowlist.find("POST", f"/assistant/brochures/{REGNO}/read").action == "brochure_read"
    names = {t["name"]: t for t in remote.tools()}
    assert {"brochure_find", "brochure_read", "brochure_result", "brochure_verdict"} <= set(names)
    assert names["brochure_read"]["inputSchema"]["required"] == ["path_args", "url"]
