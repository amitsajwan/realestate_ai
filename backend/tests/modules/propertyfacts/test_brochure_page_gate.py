"""What an uploaded brochure puts on the project page waits for a person's tick (owner, 2026-12-25: "what we already have was
not checked at all"). The reader's own reading, pending, stays off; a plan, render, carpet area, amenity or specification an
agent ticks in Studio goes on, and the tick asks the project page to read the kit again."""
from datetime import datetime

from PIL import Image

from app.modules.areastats import profile
from app.modules.propertyfacts import brochure as br

from ..fakes import FakeDb

NOW = datetime(2026, 12, 25, 9, 0)
REGNO = "P52100026875"
SHA = "ab" * 32


def kit(image_state="pending", fact_state="pending"):
    return {"_id": "k1", "listing_id": "L1", "agent_id": "a1", "sha256": SHA, "status": "done", "uploaded_at": NOW,
            "registration": {"status": "verified", "rera_no": REGNO},
            "images": [{"id": "i5", "page": 5, "kind": "floor_plan", "configs": ["3 BHK"], "state": image_state},
                       {"id": "i1", "page": 1, "kind": "render", "configs": [], "state": image_state}],
            "facts": [{"id": "f1", "key": "carpet_area", "value": "1336 sq ft", "page": 5, "quote": "3 BHK 1336 SQ.FT. CARPET",
                       "config": "3 BHK", "by": "vision", "state": fact_state},
                      {"id": "f2", "key": "amenities", "value": ["Swimming Pool", "Gym"], "page": 9, "quote": "", "by": "vision",
                       "state": fact_state}]}


async def stored(tmp_path, doc):
    db = FakeDb()
    await db.get_collection("listings").insert_one({"_id": "L1", "agent_id": "a1", "rera_no": REGNO})
    await db.get_collection("brochures").insert_one(doc)
    folder = tmp_path / "uploads" / "brochures" / "L1" / SHA
    folder.mkdir(parents=True)
    for im in doc["images"]:
        Image.new("RGB", (40, 30), "white").save(folder / f"{im['id']}.jpg")
    return db


async def test_an_unticked_brochures_plans_and_renders_stay_off_the_project_page(tmp_path):
    db = await stored(tmp_path, kit())
    photos, plans, why = await profile.brochure_pictures(db, REGNO, "Green Cove", tmp_path / "media", tmp_path / "uploads")
    assert photos == [] and plans == [] and why == "brochure has no plans or renders"


async def test_ticked_plans_and_renders_go_on_the_project_page(tmp_path):
    db = await stored(tmp_path, kit(image_state="confirmed"))
    photos, plans, _ = await profile.brochure_pictures(db, REGNO, "Green Cove", tmp_path / "media", tmp_path / "uploads")
    assert len(plans) == 1 and plans[0]["source"] == "brochure" and "3 BHK floor plan" in plans[0]["alt"]
    assert len(photos) == 1 and "artist's impression" in photos[0]["alt"]


def test_an_unticked_carpet_area_or_amenity_list_is_not_said_on_the_page():
    said = profile.brochure_facts(kit(), {"name": "Green Cove"})
    assert said == {"carpet": [], "amenities": None, "specs": None, "held": []}


def test_a_ticked_carpet_area_and_amenity_list_are_said_on_the_page():
    said = profile.brochure_facts(kit(fact_state="confirmed"), {"name": "Green Cove"})
    assert said["carpet"] == [{"bhk": "3 BHK", "low": 1336, "high": 1336, "page": 5}]
    assert said["amenities"] == {"items": ["Swimming Pool", "Gym"], "page": 9}


async def ticks(tmp_path, monkeypatch, doc):
    db = await stored(tmp_path, doc)
    asked = []

    async def refresh(self, reg):
        asked.append(reg.get("rera_no"))
    monkeypatch.setattr(br.Brochures, "_refresh_page", refresh)
    return br.Brochures(db, tmp_path / "uploads", now=lambda: NOW), asked


async def test_ticking_or_unticking_a_picture_asks_the_project_page_to_read_it_again(tmp_path, monkeypatch):
    kits, asked = await ticks(tmp_path, monkeypatch, kit())
    await kits.set_image("a1", "L1", "i5", "dropped")      # pending to dropped: the page never had it
    assert asked == []
    await kits.set_image("a1", "L1", "i1", "confirmed")
    await kits.set_image("a1", "L1", "i1", "pending")
    assert asked == [REGNO, REGNO]


async def test_ticking_a_carpet_area_asks_the_project_page_to_read_it_again(tmp_path, monkeypatch):
    kits, asked = await ticks(tmp_path, monkeypatch, kit())
    await kits.set_fact("a1", "L1", "f2", "dropped")
    assert asked == []
    await kits.set_fact("a1", "L1", "f1", "confirmed")
    assert asked == [REGNO]


async def test_a_brochure_page_of_words_never_leads_the_photos(tmp_path):
    # "Welcome to Skylines", a page of words, was Sukhwani Skylines' card on the Wakad page (2026-12-27)
    doc = kit(image_state="confirmed")
    doc["images"] = [{"id": i, "page": n, "kind": "render", "configs": [], "state": "confirmed"} for n, i in ((3, "i3"), (9, "i9"))]
    db = await stored(tmp_path, doc)
    folder = tmp_path / "uploads" / "brochures" / "L1" / SHA
    words = Image.new("RGB", (90, 160), "white")
    words.paste((60, 90, 60), (0, 120, 90, 160))        # a small drawing at the foot of the page
    words.save(folder / "i3.jpg")
    Image.new("RGB", (90, 160), (90, 120, 160)).save(folder / "i9.jpg")
    photos, _, _ = await profile.brochure_pictures(db, REGNO, "Skylines", tmp_path / "media", tmp_path / "uploads")
    assert [p["path"].rsplit("/", 1)[-1] for p in photos] == ["i9.webp", "i3.webp"]
