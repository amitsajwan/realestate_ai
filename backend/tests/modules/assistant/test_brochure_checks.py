"""The owner's check of brochure items (owner, 2026-12-25: "what if agent don't tick. Agent will not see all the listings"; "Ok so
you also take the power"): every pending item of a verified brochure is listed, the owner or the assistant ticks one after
looking at the page, the tick is in the change ledger, and undo puts it back."""
from datetime import datetime, timedelta

import pytest
from fastapi import HTTPException
from PIL import Image

from app.modules.areastats import profile
from app.modules.assistant import allowlist, brochure_checks, remote
from app.modules.propertyfacts import BrochureError
from app.modules.propertyfacts import brochure as br

from ..fakes import FakeDb

NOW = datetime(2026, 12, 25, 9, 40)
REGNO = "P52100026875"
URL = "https://www.godrejproperties.com/digitalcollateral/riverhills/RIVERHILLS_FLOOR_PLANS.pdf"


class Req:
    headers = {"x-assistant-name": "remote"}


def kit(_id, listing_id, sha, at, status="verified", sold=False):
    return {"_id": _id, "listing_id": listing_id, "agent_id": None if listing_id.startswith("site:") else "a1", "sha256": sha,
            "status": "done", "uploaded_at": at, "filename": "plans.pdf", "registration": {"status": status, "rera_no": REGNO},
            "images": [{"id": "i5", "page": 5, "kind": "floor_plan", "configs": ["3 BHK"], "state": "confirmed" if sold else "pending"},
                       {"id": "i9", "page": 9, "kind": "location_map", "configs": [], "state": "pending"}],
            "facts": [{"id": "f1", "key": "carpet_area", "value": "1336 sq ft", "page": 5, "quote": "3 BHK 1336 SQ.FT. CARPET",
                       "config": "3 BHK", "by": "vision", "state": "pending"},
                      {"id": "f2", "key": "promoter", "value": "Godrej", "page": 1, "quote": "", "by": "rules", "state": "pending"}]}


async def prepared(tmp_path, monkeypatch):
    db = FakeDb()
    await db.get_collection("projects").insert_one({"_id": REGNO, "regno": REGNO, "name": "Godrej Green Cove"})
    await db.get_collection("brochures").insert_one(kit("site-new", f"site:{REGNO}", "aa" * 32, NOW))
    await db.get_collection("brochures").insert_one(kit("site-old", f"site:{REGNO}", "bb" * 32, NOW - timedelta(days=9)))
    await db.get_collection("brochures").insert_one(kit("agent", "L1", "cc" * 32, NOW - timedelta(hours=1)))
    await db.get_collection("brochures").insert_one(kit("wrong-number", "L2", "dd" * 32, NOW, status="unverified"))
    await db.get_collection("brochure_jobs").insert_one({"_id": "j1", "sha256": "aa" * 32, "url": URL})
    for k in ("site-new", "agent"):
        doc = await db.get_collection("brochures").find_one({"_id": k})
        folder = tmp_path / "uploads" / "brochures" / br._safe(doc["listing_id"]) / doc["sha256"]
        folder.mkdir(parents=True)
        Image.new("RGB", (40, 30), "white").save(folder / "i5.jpg")
    asked = []

    async def refresh(self, reg):
        asked.append(reg.get("rera_no"))
    monkeypatch.setattr(br.Brochures, "_refresh_page", refresh)
    return db, br.Brochures(db, tmp_path / "uploads", now=lambda: NOW), asked


async def test_the_list_holds_every_verified_brochures_page_items_waiting_and_nothing_else(tmp_path, monkeypatch):
    _, kits, _ = await prepared(tmp_path, monkeypatch)
    out = (await brochure_checks.brochure_checks(100, None, kits))["items"]
    # the builder-site brochure's newest file first, then the agent's; not the older file, the wrong number's, a map or the promoter
    assert [(x["kit_id"], x["item"], x["id"]) for x in out] == [
        ("site-new", "image", "i5"), ("site-new", "fact", "f1"), ("agent", "image", "i5"), ("agent", "fact", "f1")]
    assert out[0]["from"] == "builder_site" and out[0]["pdf_url"] == URL and out[0]["project"] == "Godrej Green Cove"
    assert out[2]["from"] == "agent" and out[2]["pdf_url"] is None
    assert out[0]["url"] == "/api/v1/assistant/brochure-checks/site-new/images/i5.jpg"


async def test_a_tick_needs_a_note_of_what_the_page_prints(tmp_path, monkeypatch):
    _, kits, _ = await prepared(tmp_path, monkeypatch)
    with pytest.raises(HTTPException) as e:
        await brochure_checks.brochure_check("site-new", brochure_checks.CheckBody(item="image", id="i5", state="confirmed"), Req(), None, kits)
    assert e.value.status_code == 400


async def test_the_assistants_tick_puts_a_builder_site_plan_on_the_page_and_is_in_the_ledger(tmp_path, monkeypatch):
    db, kits, asked = await prepared(tmp_path, monkeypatch)
    body = brochure_checks.CheckBody(item="image", id="i5", state="confirmed", note="Page 5: 3 BHK unit plan, P52100026875")
    out = await brochure_checks.brochure_check("site-new", body, Req(), None, kits)
    assert (out["before"], out["after"]) == ("pending", "confirmed") and asked == [REGNO]
    doc = await db.get_collection("brochures").find_one({"_id": "site-new"})
    im = doc["images"][0]
    assert im["state"] == "confirmed" and im["checked_by"] == "remote" and im["check_note"].startswith("Page 5")
    row = await db.get_collection(br.CHECKS).find_one({"_id": out["change_id"]})
    assert row["by"] == "remote" and row["before"] == "pending" and row["after"] == "confirmed"
    _, plans, _ = await profile.brochure_pictures(db, REGNO, "Godrej Green Cove", tmp_path / "media", tmp_path / "uploads")
    assert len(plans) == 1


async def test_undo_puts_the_item_back_and_takes_it_off_the_page(tmp_path, monkeypatch):
    db, kits, asked = await prepared(tmp_path, monkeypatch)
    body = brochure_checks.CheckBody(item="fact", id="f1", state="confirmed", note="3 BHK 1336 SQ.FT. CARPET")
    done = await brochure_checks.brochure_check("agent", body, Req(), None, kits)
    undone = await brochure_checks.brochure_check_undo(done["change_id"], Req(), None, kits)
    assert undone["undid"] == done["change_id"] and undone["after"] == "pending" and asked == [REGNO, REGNO]
    doc = await db.get_collection("brochures").find_one({"_id": "agent"})
    assert doc["facts"][0]["state"] == "pending"
    with pytest.raises(HTTPException) as e:
        await brochure_checks.brochure_check_undo(done["change_id"], Req(), None, kits)
    assert e.value.status_code == 409


async def test_an_older_change_is_not_undone_over_a_newer_one(tmp_path, monkeypatch):
    _, kits, _ = await prepared(tmp_path, monkeypatch)
    first = await kits.check("agent", "image", "i5", "confirmed", "owner", "3 BHK plan")
    kits.now = lambda: NOW + timedelta(minutes=1)
    await kits.check("agent", "image", "i5", "dropped", "owner")
    with pytest.raises(BrochureError) as e:
        await kits.undo_check(first["change_id"], "owner")
    assert e.value.status_code == 409


async def test_nothing_of_a_brochure_with_another_number_or_never_shown_can_be_ticked(tmp_path, monkeypatch):
    _, kits, _ = await prepared(tmp_path, monkeypatch)
    with pytest.raises(BrochureError) as e:
        await kits.check("wrong-number", "image", "i5", "confirmed", "owner", "x")
    assert e.value.status_code == 409
    for item, item_id in (("image", "i9"), ("fact", "f2")):
        with pytest.raises(BrochureError):
            await kits.check("site-new", item, item_id, "confirmed", "owner", "x")


def test_the_assistant_may_list_tick_and_undo_and_nothing_else_new():
    acts = {r.action: (r.method, r.tier) for r in allowlist.RULES if r.action.startswith("brochure_check")}
    # brochure_checks_auto: the automatic check's decisions, read for a spot check (owner, 2026-12-29)
    assert acts == {"brochure_checks": ("GET", "read"), "brochure_check": ("POST", "act"), "brochure_check_undo": ("POST", "act"),
                    "brochure_checks_auto": ("GET", "read")}
    assert allowlist.find("POST", "/assistant/brochure-checks/undo/c1").action == "brochure_check_undo"
    assert allowlist.find("POST", "/assistant/brochure-checks/k1").action == "brochure_check"
    names = {t["name"] for t in remote.tools()}
    assert {"brochure_checks", "brochure_check", "brochure_check_undo"} <= names
    tick = next(t for t in remote.tools() if t["name"] == "brochure_check")
    assert "PDF" in tick["description"] and tick["inputSchema"]["required"] == ["path_args", "item", "id", "state"]
