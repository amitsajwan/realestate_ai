"""What may stand under "Floor plans": Sun Emerald showed six adverts, an icon and a yoga picture there because the builder's alt
text said "2 bhk flats in kharadi" (2026-12-29)."""
import io
import random
from datetime import date, timedelta

from PIL import Image, ImageDraw

from app.modules.areastats import enrich, profile

BASE = "https://www.mittalbuilders.com/sun-emerald/"
REGNO = "P52100055372"
BANNER = BASE + "asset/images/slider/Banner_Sun-emerald-02.jpg"
YOGA = BASE + "asset/images/amenities/Outdoor Yoga and Meditation area.png"
UNIT = BASE + "asset/images/floor_plan/2 Bhk unit plan 1047.jpg"


def _jpeg(seed: str, size: tuple = (1600, 900)) -> bytes:
    rnd = random.Random(seed)
    cells = Image.new("L", (12, 8))
    cells.putdata([rnd.randrange(256) for _ in range(96)])
    out = io.BytesIO()
    cells.resize(size, Image.BILINEAR).convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


async def _read(tmp_path, pictures: dict, look=None, **kw):
    """pictures: {address: (alt, bytes)} on the builder's page."""
    raw = "<p>Sun Emerald, Kharadi, Pune.</p>" + "".join(f'<img src="{u}" alt="{alt}">' for u, (alt, _) in pictures.items())

    async def fetch(url):
        return pictures.get(url, (None, None))[1]

    return await profile.pictures([{"url": BASE, "official": True, "site": "mittalbuilders.com"}], {BASE: raw}, "Sun Emerald",
                                  REGNO, fetch, tmp_path / "project_media", look=look, **kw)


PAGE = {BANNER: ("3 bhk flats in kharadi pune", _jpeg("banner")),
        YOGA: ("ongoing projects in kharadi, 3 bhk flat for sale in kharadi", _jpeg("yoga")),
        UNIT: ("2 bhk flats in kharadi", _jpeg("unit", (1000, 1200)))}


def test_a_home_size_alone_is_not_plan_words():
    def kind(url, alt=""):
        return profile.kind_of({"url": BASE + url, "alt": alt})
    assert kind("slider/Banner_Sun-emerald-02.jpg", "3 bhk flats in kharadi pune") == "maybe"
    assert kind("img/video-poster.webp", "Sun Garnet walkthrough video: 2 & 3 BHK homes") == "maybe"
    assert kind("asset/images/floor_plan/2%20Bhk%20unit%20plan%201047.jpg", "2 bhk flats in kharadi") == "plan"
    assert kind("img/plan-2bhk-1200.webp", "Cutaway plan of the 2 BHK home") == "plan"
    assert kind("img/2BHK-plan.jpg") == "plan"
    assert kind("img/tower.jpg", "Sun Emerald towers") == "photo"


async def test_without_a_verdict_only_the_picture_that_says_it_is_a_plan_is_a_plan(tmp_path):
    photos, plans, why = await _read(tmp_path, PAGE)
    assert [p["image_url"] for p in plans] == [UNIT] and plans[0]["vouched"]
    assert plans[0]["alt"] == "Sun Emerald 2 BHK floor plan"
    assert not photos and "2 new pictures wait" in why
    assert [f.name for f in (tmp_path / "project_media" / "p52100055372").iterdir()] == [plans[0]["path"].rsplit("/", 1)[-1]]


async def test_a_look_drops_the_advert_and_places_the_others(tmp_path):
    rejected, checked = {}, {}

    async def look(images):   # the plan first, then the two that only carry a home size, in page order
        return {0: "unit_plan", 1: "advert", 2: "building"}
    photos, plans, _ = await _read(tmp_path, PAGE, look, rejected=rejected, checked=checked)
    assert [p["image_url"] for p in plans] == [UNIT]
    assert [p["image_url"] for p in photos] == [YOGA]
    assert rejected == {BANNER: "advert"} and checked == {UNIT: "plan", YOGA: "photo"}
    assert not any("plan_alt" in p for p in photos + plans)


async def test_a_look_can_call_a_home_size_picture_a_plan_and_a_tall_one_is_never_a_photo(tmp_path):
    page = {BANNER: ("3 bhk", _jpeg("banner", (900, 1600))), YOGA: ("2 bhk", _jpeg("yoga", (1200, 1200)))}

    async def look(images):
        return {0: "building", 1: "unit_plan"}
    photos, plans, _ = await _read(tmp_path, page, look)
    assert not photos
    assert [p["alt"] for p in plans] == ["Sun Emerald floor plan"]


def _stored(url: str, alt: str, path: str = "project_media/p1/0000000000000000.webp", **kw) -> dict:
    return {"path": path, "image_url": url, "alt": alt, "source": "builder", "site": "mittalbuilders.com",
            "width": 900, "height": 900, **kw}


def test_stored_plans_show_only_when_something_says_they_are_plans():
    advert = _stored(BANNER, "3 bhk flats in kharadi pune")
    our_caption = _stored(BASE + "img/2bhk.jpg", "Sun Emerald 2 BHK floor plan")
    stored = {"name": "Sun Emerald", "plans": [
        advert, our_caption,
        _stored(BASE + "img/plan-2bhk-1200.webp", "Sun Emerald 2 BHK floor plan"),
        _stored(BASE + "img/a1.webp", "UNIT PLANS"),
        _stored(BASE + "img/a2.webp", "Sun Emerald", vouched=True),
        _stored(BASE + "img/a3.webp", "Sun Emerald"),
        {"path": "brochures/x/page-1.webp", "alt": "Sun Emerald floor plan", "source": "brochure"}],
        "checked_pictures": [{"url": BASE + "img/a3.webp", "kind": "plan"}]}
    shown = profile.vouched_plans(stored)
    assert advert not in shown and our_caption not in shown and len(shown) == 5
    assert [p["url"] for p in profile.public(stored)["plans"]].count("/uploads/project_media/p1/0000000000000000.webp") == 4


def _lines(colour: tuple) -> bytes:
    """Long straight strokes on white: a plan's walls, or in one bright colour a line icon."""
    im = Image.new("RGB", (900, 900), "white")
    d = ImageDraw.Draw(im)
    for box in [(40, 40, 440, 330), (440, 40, 860, 330), (40, 330, 300, 860), (300, 330, 860, 860), (150, 100, 300, 200)]:
        d.rectangle(box, outline=colour, width=6)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue()


def test_orange_line_art_is_no_floor_plan_but_black_walls_are():
    assert profile.drawn_plan(_lines((20, 20, 20)))
    assert not profile.drawn_plan(_lines((242, 101, 34)))   # Sun Emerald's jumping-child icon, 2026-12-29


async def test_a_home_size_picture_that_looks_drawn_still_waits_for_a_look(tmp_path, monkeypatch):
    monkeypatch.setattr(profile, "drawn_plan", lambda body: True)
    page = {BASE + "asset/images/amenities/Sun Emerald Web Page-05.png": ("2 bhk flats in kharadi", _jpeg("icon", (833, 833)))}
    photos, plans, why = await _read(tmp_path, page)
    assert not photos and not plans and "1 new pictures wait" in why

    async def look(images):
        return {0: "unit_plan"}
    _, plans, _ = await _read(tmp_path, page, look)
    assert [p["alt"] for p in plans] == ["Sun Emerald floor plan"]


def test_a_stored_plan_shows_by_its_drawing_only_without_a_bare_home_size(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(profile, "drawn_plan", lambda body: True)
    (tmp_path / "uploads" / "project_media" / "p9").mkdir(parents=True)
    for name in ("icon.webp", "drawing.webp"):
        (tmp_path / "uploads" / "project_media" / "p9" / name).write_bytes(b"x")
    icon = _stored(BASE + "asset/images/amenities/Sun Emerald Web Page-05.png", "flats in kharadi, 2 bhk flats in kharadi",
                   "project_media/p9/icon.webp")
    drawing = _stored(BASE + "img/x9.webp", "Sun Emerald floor plan", "project_media/p9/drawing.webp")
    assert profile.vouched_plans({"name": "Sun Emerald", "plans": [icon, drawing]}) == [drawing]


def test_a_project_holding_an_unvouched_plan_is_read_again_once():
    later = (date.today() + timedelta(days=900)).isoformat()
    doc = {"_id": REGNO, "completion_now": later, "enrichment": {"steps": {}},
           "profile": {"name": "Sun Emerald", "plans": [_stored(BANNER, "3 bhk flats in kharadi pune")]}}
    assert enrich.outdated(doc) == ["profile"]
    assert enrich.outdated({**doc, "cluster_primary": "P0"}) == []   # a tower is read on its group's record
    done = {**doc, "profile": {"name": "Sun Emerald", "plans": [_stored(UNIT, "Sun Emerald 2 BHK floor plan", vouched=True)]}}
    assert enrich.outdated(done) == []
