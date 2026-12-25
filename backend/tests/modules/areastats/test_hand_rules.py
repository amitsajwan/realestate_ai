"""What the hand check of 2026-12-25 turned down, the pipeline turns down by itself: parked and marketer-run sites, another
project's or another city's page, adverts and model shoots among the pictures, and none of it comes back the next round."""
import io
import random
from datetime import datetime, timezone

from PIL import Image

from app.modules.areastats import picturejudge, profile, webfacts
from app.modules.newsroom.store import Store
from app.modules.projectphotos import service as photos_service
from app.modules.propertyfacts import brochure, health as facts_health

from ..fakes import FakeDb

NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
REGNO = "P52100011111"
OTHER = "P52100022222"
BASE = "https://www.saiserenity.example/sai-serenity"


def _jpeg(pattern: str) -> bytes:
    rnd = random.Random(pattern)
    cells = Image.new("L", (12, 8))
    cells.putdata([rnd.randrange(256) for _ in range(96)])
    out = io.BytesIO()
    cells.resize((1600, 900), Image.BILINEAR).convert("RGB").save(out, "JPEG", quality=90)
    return out.getvalue()


def _src(url=BASE, **kw):
    return {"url": url, "site": webfacts.websearch.site(url), "official": True, **kw}


def _page(*names, words="Sai Serenity, 2 BHK homes in Wakad, Pune."):
    return f"<p>{words}</p>" + "".join(f'<img src="{BASE}/{n}.jpg" alt="Sai Serenity {n}">' for n in names)


def _problem(words, url=BASE, own=frozenset(), doc=None, **kw):
    return profile.page_problem(_src(url, **kw), f"<p>{words}</p>", "Sai Serenity", REGNO, own, doc or {"promoter": "Sai Serenity LLP"})


def test_an_address_that_is_for_sale_is_nobodys_page():
    words = f"Sai Serenity Wakad Pune {REGNO}. This domain is for sale."
    assert _problem(words) == "the address is for sale or parked"
    assert _problem(words, pinned=True, learned=True) == "the address is for sale or parked"
    assert webfacts.about_project({"regno": REGNO}, "Sai Serenity", words) == (False, "parked domain")


def test_a_site_run_by_a_marketer_is_not_the_builders():
    for words in ("This website is managed by a RERA authorized partner.", "Marketed by BeyondWalls"):
        assert _problem(f"Sai Serenity Wakad Pune {words}") == "the site is a marketer's, not the builder's"


def test_a_builder_saying_it_markets_its_own_project_keeps_its_page():
    for words in ("Developed and marketed by Kumar Ventures", "Marketed by Sai Serenity LLP",
                  "Marketed by Saiserenity"):
        assert _problem(f"Sai Serenity Wakad Pune {words}") is None


def test_a_page_printing_only_another_maharera_number_is_another_project_or_phase():
    assert _problem(f"Sai Serenity Wakad Pune RERA {OTHER}") == f"the page prints another MahaRERA number ({OTHER})"
    # a sibling phase this page also stands for is its own
    assert _problem(f"Sai Serenity Wakad Pune RERA {OTHER}", own=frozenset({OTHER})) is None
    assert _problem(f"Sai Serenity Wakad Pune RERA {REGNO} and {OTHER}") is None


def test_a_namesake_in_another_city_is_told_by_the_page_never_saying_pune():
    said = _problem("Sai Serenity, 2 BHK homes in Jamshedpur.")
    assert said == "the page never says Pune: it may be another firm's project of the same name"
    assert _problem("Sai Serenity, 2 BHK homes in Wakad.") is None          # a Pune area says it too
    assert _problem(f"Sai Serenity, 2 BHK homes. {REGNO}") is None          # the number settles it
    assert _problem("Sai Serenity, 2 BHK homes in Jamshedpur.", pinned=True) is None   # checked by hand


def test_a_page_a_person_used_before_is_read_again_as_the_builders():
    doc = {"promoter": "Some LLP", "learned_pages": ["https://othername.example/tower-b"]}
    got = webfacts.sources_for(doc, [], "Sai Serenity")
    assert got[0]["url"] == "https://othername.example/tower-b" and got[0]["official"] and got[0]["learned"]
    assert profile.page_problem(got[0], "<p>Gallery</p>", "Sai Serenity", REGNO) is None


async def test_only_pages_a_person_took_pictures_from_are_remembered():
    db = FakeDb()
    rows = [("u1", "owner", "https://builder.example/serenity", "live", "builder_site"),
            ("u2", "builder_profile", "https://auto.example/serenity", "live", "builder_site"),   # the pipeline's own
            ("u3", "owner", "https://builder.example/img/tower.jpg", "live", "builder_site"),     # a picture, not a page
            ("u4", "owner", "https://gone.example/serenity", "removed", "builder_site"),
            ("u5", "owner", "https://maps.example/post", "live", "builder_maps_post")]
    for _id, who, url, status, source in rows:
        await db.get_collection(photos_service.PHOTOS).insert_one(
            {"_id": _id, "regno": REGNO, "added_by": who, "source_url": url, "status": status, "source": source})
    assert await photos_service.source_pages(db, REGNO) == ["https://builder.example/serenity"]


def test_an_answer_about_too_few_pictures_is_no_answer():
    assert picturejudge.verdicts({"pictures": [{"n": 1, "kind": "building"}]}, 4) is None
    assert picturejudge.verdicts({"pictures": "none"}, 1) is None
    assert picturejudge.verdicts({"pictures": [{"n": 1, "kind": "building"}, {"n": 2, "kind": "advert"}, {"n": 9, "kind": "map"}]},
                                 3) == {0: "building", 1: "advert"}


class _Reader:
    def __init__(self, room, answer):
        self.room, self.answer, self.asked = room, answer, []

    def allowed(self, pool, tier):
        return self.room

    def ask(self, tier, step, usable=None):
        reader = self

        class Ask:
            async def json(self, system, user):
                reader.asked.append((step, system, user))
                return reader.answer
        return Ask()


class _Llm:
    tier = "plain"

    def __init__(self, reader):
        self.reader = reader


async def test_the_pictures_go_to_the_model_as_one_numbered_sheet_and_only_when_there_is_room():
    images = [Image.new("RGB", (900, 600), "red"), Image.new("RGB", (900, 600), "blue")]
    reader = _Reader(True, {"pictures": [{"n": 1, "kind": "people"}, {"n": 2, "kind": "building"}]})
    assert await picturejudge.looker(_Llm(reader), "Sai Serenity")(images) == {0: "people", 1: "building"}
    step, system, user = reader.asked[0]
    assert step == "builder_pictures" and "model" in system and user[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    full = _Reader(False, None)   # no room today: nothing is asked, so nothing is put off for the page text to wait on
    assert await picturejudge.looker(_Llm(full), "Sai Serenity")(images) is None and not full.asked
    assert picturejudge.looker(None, "Sai Serenity") is None and picturejudge.looker(object(), "Sai Serenity") is None


async def _run(tmp_path, files, look, rejected, checked):
    fetched = []

    async def fetch(url):
        fetched.append(url)
        return files.get(url)

    raw = _page(*[u.rsplit("/", 1)[-1][:-4] for u in files])
    photos, plans, why = await profile.pictures([_src()], {BASE: raw}, "Sai Serenity", REGNO, fetch, tmp_path / "project_media",
                                                look=look, rejected=rejected, checked=checked)
    return [p["image_url"].rsplit("/", 1)[-1] for p in photos], [p["image_url"].rsplit("/", 1)[-1] for p in plans], why, fetched


# the file names say nothing, as most builders' do: only looking tells them apart
FILES = {f"{BASE}/{n}.jpg": _jpeg(n) for n in ("a1", "b2", "c3", "d4")}
KINDS = {"a1": "building", "b2": "advert", "c3": "people", "d4": "unit_plan"}


def _thumb(im):
    return list(im.convert("L").resize((12, 8)).getdata())


def _look(kinds):
    """A stand-in model that knows each picture by how it looks, whatever order they arrive in."""
    known = {n: _thumb(Image.open(io.BytesIO(FILES[f"{BASE}/{n}.jpg"]))) for n in kinds}

    async def look(images):
        return {i: kinds[min(known, key=lambda n: sum(abs(a - b) for a, b in zip(known[n], _thumb(im))))]
                for i, im in enumerate(images)}
    return look


async def test_adverts_and_model_shots_are_turned_down_and_never_fetched_again(tmp_path):
    rejected, checked = {}, {}
    photos, plans, why, _ = await _run(tmp_path, FILES, _look(KINDS), rejected, checked)
    assert photos == ["a1.jpg"] and plans == ["d4.jpg"]
    assert "1 adverts with words across them" in why and "1 model shots" in why
    assert sorted(u.rsplit("/", 1)[-1] for u in rejected) == ["b2.jpg", "c3.jpg"]
    assert sorted(u.rsplit("/", 1)[-1] for u in checked) == ["a1.jpg", "d4.jpg"]

    photos, plans, _, fetched = await _run(tmp_path, FILES, None, rejected, checked)   # next round, no model
    assert photos == ["a1.jpg"] and plans == ["d4.jpg"]
    assert not any(u.endswith(("b2.jpg", "c3.jpg")) for u in fetched)


async def test_a_round_that_cannot_look_takes_only_pictures_already_passed(tmp_path):
    checked = {f"{BASE}/a1.jpg": "photo"}
    photos, plans, why, _ = await _run(tmp_path, FILES, None, {}, checked)
    assert photos == ["a1.jpg"] and not plans and "3 new pictures wait to be looked at" in why


async def test_a_project_never_looked_at_keeps_what_the_code_checks_pass(tmp_path):
    photos, plans, _, _ = await _run(tmp_path, FILES, None, {}, {})
    assert len(photos) + len(plans) == 4


async def test_the_project_remembers_what_was_turned_down(tmp_path, monkeypatch):
    monkeypatch.setattr(profile.picturejudge, "looker", lambda llm, name: _look(KINDS))

    async def page(url):
        return _page("a1", "b2", "c3", "d4") if url == BASE else None

    async def image(url):
        return FILES.get(url)

    async def nothing_drawn(prompt):
        return None
    db = FakeDb()
    doc = {"_id": REGNO, "regno": REGNO, "name": "Sai Serenity", "locality": "wakad", "completion_now": "2032-12-16",
           "builder_pages": [BASE]}
    _, fields = await profile.gather(Store(db), doc, None, NOW, fetch=page, image=image, media_dir=tmp_path / "project_media",
                                     draw=nothing_drawn)
    kept = fields["profile"]
    assert sorted(r["why"] for r in kept["rejected"]) == ["advert", "people"]
    assert len(kept["checked_pictures"]) == 2 and len(kept["photos"]) == 1 and len(kept["plans"]) == 1


async def test_brochure_items_waiting_for_a_tick_show_on_health():
    db = FakeDb()
    kits = db.get_collection(brochure.COLLECTION)
    done = {"status": "done", "registration": {"status": "verified"}}
    await kits.insert_one({"_id": "k1", "listing_id": "L1", "uploaded_at": NOW, **done,
                           "images": [{"id": "1", "kind": "floor_plan"}, {"id": "2", "kind": "floor_plan", "state": "approved"},
                                      {"id": "3", "kind": "other"}],
                           "facts": [{"id": "f", "key": "carpet_area"}]})
    await kits.insert_one({"_id": "k2", "listing_id": "L2", "uploaded_at": NOW, **done, "images": []})
    assert await brochure.Brochures(db, "uploads").waiting_count() == (2, 1)
    said = facts_health.brochure_row(2, 1)
    assert said["status"] == "warn" and said["text"].startswith("2 plans and facts from 1 brochures wait")
    assert facts_health.brochure_row(0, 0)["status"] == "ok"
