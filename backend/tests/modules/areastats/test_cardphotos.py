"""A project card leads with the picture its project page leads with: the owner's chosen photo, then the selling agent's listing
photos, then the builder's; the map only when the page has no picture at all.

Kohinoor Riverdale's page opened on House Deal's seven pictures while its card in Kharadi's "Top 5 you can still buy" drew the
street map (owner, 2026-12-18: "Still don't have card image")."""
from app.modules.areastats import cardphotos, pages
from app.modules.newsroom import store as shared

from ..fakes import FakeDb

KOHINOOR = "P52100056021"
ZEN = "P52100033357"
MAP = {"url": "/uploads/project_maps/p52100056021.webp", "width": 640, "height": 400}


def listing(regno: str, agent: str, n: int = 3, **extra) -> dict:
    return {"_id": f"l-{regno}-{agent}", "rera_no": regno, "status": "live", "agent_id": agent, "price_inr": 15_000_000,
            "media": [{"url": f"/uploads/images/hd-{regno.lower()}-{i:02d}.jpg", "order": i} for i in range(1, n + 1)], **extra}


def agent(agent_id: str, slug: str, **branding) -> dict:
    return {"_id": f"a-{agent_id}", "agent_id": agent_id, "slug": slug, "is_public": True, "branding_data": branding}


def card(regno: str, photos=None) -> dict:
    """A list card as seo.facets._row sends it: its builder's pictures, else the page's stand-ins."""
    photos = photos or []
    return {"regno": regno, "photos": photos, "photo": photos[0] if photos else None,
            "location_picture": MAP, "logo": None}


def db_with(listings=(), agents=(), curated=(), photos=()) -> FakeDb:
    db = FakeDb()
    db.get_collection("listings").docs = list(listings)
    db.get_collection("agent_public_profiles").docs = list(agents)
    db.get_collection("project_photo_settings").docs = [{"_id": r, "curated": True} for r in curated]
    db.get_collection("project_photos").docs = list(photos)
    return db


async def test_a_card_leads_with_the_selling_agents_photo_its_page_shows():
    db = db_with([listing(KOHINOOR, "hd")], [agent("hd", "house-deal", business_name="House Deal")])
    rows = [card(KOHINOOR)]
    await cardphotos.lead_cards(db, rows)
    assert rows[0]["photo"]["url"] == "/uploads/images/hd-p52100056021-01.jpg"
    assert [p["url"] for p in rows[0]["photos"]] == [f"/uploads/images/hd-p52100056021-0{i}.jpg" for i in (1, 2, 3)]


async def test_a_card_with_no_picture_anywhere_keeps_the_map():
    db = db_with([listing(KOHINOOR, "hd")], [agent("hd", "house-deal")])
    rows = [card(ZEN)]
    await cardphotos.lead_cards(db, rows)
    assert rows[0]["photos"] == [] and rows[0]["photo"] is None and rows[0]["location_picture"] == MAP


async def test_the_owners_chosen_photo_comes_before_the_agents_and_the_builders_after():
    builder = [{"url": "/uploads/project_media/p52100056021/b1.webp", "alt": "", "source": "builder"}]
    photos = [{"regno": KOHINOOR, "status": "live", "url": "/uploads/project_photos/x2.jpg", "order": 2},
              {"regno": KOHINOOR, "status": "live", "url": "/uploads/project_photos/main.jpg", "order": 5, "main": True},
              {"regno": KOHINOOR, "status": "removed", "url": "/uploads/project_photos/gone.jpg", "order": 1}]
    db = db_with([listing(KOHINOOR, "hd", n=1)], [agent("hd", "house-deal")], curated=[KOHINOOR], photos=photos)
    rows = [card(KOHINOOR, builder)]
    await cardphotos.lead_cards(db, rows)
    assert [p["url"] for p in rows[0]["photos"]] == [
        "/uploads/project_photos/main.jpg", "/uploads/project_photos/x2.jpg", "/uploads/images/hd-p52100056021-01.jpg",
        "/uploads/project_media/p52100056021/b1.webp"]
    assert rows[0]["photo"]["url"] == "/uploads/project_photos/main.jpg"


async def test_photos_of_a_project_the_owner_has_not_curated_are_not_its_pages():
    photos = [{"regno": KOHINOOR, "status": "live", "url": "/uploads/project_photos/draft.jpg", "main": True}]
    db = db_with(photos=photos)
    rows = [card(KOHINOOR)]
    await cardphotos.lead_cards(db, rows)
    assert rows[0]["photo"] is None


async def test_the_house_sites_listing_and_a_private_or_demo_agent_lend_no_photo():
    # the project page shows listing photos only of a public agent site other than the house's own (RegisterProjectPage, with_sheet)
    db = db_with([listing(KOHINOOR, "house"), listing(ZEN, "demo"), listing("P52100000003", "private")],
                 [agent("house", cardphotos.HOUSE_AGENT), agent("demo", "demo-homes", demo=True),
                  {**agent("private", "someone"), "is_public": False}])
    rows = [card(KOHINOOR), card(ZEN), card("P52100000003")]
    await cardphotos.lead_cards(db, rows)
    assert [r["photo"] for r in rows] == [None, None, None]


async def test_the_most_complete_listing_lends_its_photos_as_on_the_page():
    db = db_with([listing(KOHINOOR, "a", n=1), listing(KOHINOOR, "b", n=4)], [agent("a", "agent-a"), agent("b", "agent-b")])
    rows = [card(KOHINOOR)]
    await cardphotos.lead_cards(db, rows)
    assert len(rows[0]["photos"]) == 4


def test_a_cards_pictures_are_each_once_never_ai_and_at_most_five():
    lead = [{"url": f"/u/{i}.jpg", "source": "agent"} for i in range(4)]
    rest = [{"url": "/u/0.jpg", "source": "builder"}, {"url": "/u/ai.jpg", "source": "ai"},
            {"url": "/u/b1.jpg", "source": "builder"}, {"url": "/u/b2.jpg", "source": "builder"}]
    assert [p["url"] for p in cardphotos.led_by(lead, rest)] == ["/u/0.jpg", "/u/1.jpg", "/u/2.jpg", "/u/3.jpg", "/u/b1.jpg"]


async def test_the_place_lists_one_picture_field_takes_the_agents_photo_when_the_owner_chose_none():
    reg = {"_id": KOHINOOR, "regno": KOHINOOR, "name": "Kohinoor Riverdale", "locality": "kharadi", "page_slug": "kohinoor-riverdale",
           "completion_now": "2029-06-30", "promoter": "Intofinity Promoters", "pincode": "411014", "last_modified": "2026-12-01"}
    db = db_with([listing(KOHINOOR, "hd")], [agent("hd", "house-deal")])
    db.get_collection("projects").docs = [reg]
    shared._SHARED.clear()
    rows = await pages.listing(db, area="kharadi")
    shared._SHARED.clear()
    assert [r["photo"] for r in rows if r["regno"] == KOHINOOR] == ["/uploads/images/hd-p52100056021-01.jpg"]


async def test_the_top_list_card_and_the_place_lists_card_show_one_picture():
    # Kharadi showed Kohinoor Riverdale twice, the Top 5 card on the map and the Explore card on House Deal's photo (2026-12-18)
    reg = {"_id": KOHINOOR, "regno": KOHINOOR, "name": "Kohinoor Riverdale", "locality": "kharadi", "page_slug": "kohinoor-riverdale",
           "completion_now": "2029-06-30", "promoter": "Intofinity Promoters", "pincode": "411014", "last_modified": "2026-12-01"}
    for photos in ([], [{"regno": KOHINOOR, "status": "live", "url": "/uploads/project_photos/main.jpg", "main": True}]):
        db = db_with([listing(KOHINOOR, "hd")], [agent("hd", "house-deal")], curated=[KOHINOOR] if photos else [], photos=photos)
        db.get_collection("projects").docs = [reg]
        top = [card(KOHINOOR)]
        await cardphotos.lead_cards(db, top)
        shared._SHARED.clear()
        explore = [r for r in await pages.listing(db, area="kharadi") if r["regno"] == KOHINOOR]
        shared._SHARED.clear()
        assert explore[0]["photo"] == top[0]["photo"]["url"]


async def test_a_builders_photo_the_owner_hid_leaves_the_card_and_a_card_left_with_none_draws_the_map():
    # My Home Sanctuary's three hidden builder photos still showed (2026-12-18): the card read the record's own pictures
    shown = {"url": "/uploads/project_media/p52100056021/b1.webp", "alt": "", "source": "builder"}
    hidden = {"url": "/uploads/project_media/p52100056021/qr.webp", "alt": "", "source": "builder"}
    photos = [{"regno": KOHINOOR, "status": "removed", "url": hidden["url"], "order": 0},
              {"regno": KOHINOOR, "status": "live", "url": shown["url"], "order": 0, "main": True}]
    db = db_with(curated=[KOHINOOR], photos=photos)
    rows = [card(KOHINOOR, [hidden, shown])]
    await cardphotos.lead_cards(db, rows)
    assert [p["url"] for p in rows[0]["photos"]] == [shown["url"]] and rows[0]["photo"]["url"] == shown["url"]

    db = db_with(curated=[KOHINOOR], photos=[photos[0]])
    rows = [card(KOHINOOR, [hidden])]
    await cardphotos.lead_cards(db, rows)
    assert rows[0]["photos"] == [] and rows[0]["photo"] is None and rows[0]["location_picture"] == MAP


async def test_a_hidden_photo_of_a_project_the_owner_stopped_curating_shows_again():
    # an undone first change turns curation off: the builder's pictures are the page's again, as before it
    hidden = {"url": "/uploads/project_media/p52100056021/qr.webp", "alt": "", "source": "builder"}
    db = db_with(photos=[{"regno": KOHINOOR, "status": "removed", "url": hidden["url"]}])
    rows = [card(KOHINOOR, [hidden])]
    await cardphotos.lead_cards(db, rows)
    assert rows[0]["photo"]["url"] == hidden["url"]


async def test_a_builders_photo_the_owner_hid_is_not_on_the_project_page():
    a, b = "project_media/p52100056021/0000000000000000.webp", "project_media/p52100056021/ffffffffffffffff.webp"
    reg = {"_id": KOHINOOR, "regno": KOHINOOR, "name": "Kohinoor Riverdale",
           "profile": {"photos": [{"path": a, "source": "builder"}, {"path": b, "source": "builder"}]}}
    photos = [{"id": "1", "regno": KOHINOOR, "status": "live", "url": "/uploads/" + a, "order": 0, "main": True},
              {"id": "2", "regno": KOHINOOR, "status": "removed", "url": "/uploads/" + b, "order": 1}]
    db = db_with(curated=[KOHINOOR], photos=photos)
    db.get_collection("projects").docs = [reg]
    got = await pages.profile_for(db, KOHINOOR)
    assert [p["url"] for p in got["photos"]] == ["/uploads/" + a, "/uploads/" + a]   # the owner's copy, then the record's
    assert "/uploads/" + b not in [p["url"] for p in got["photos"]]


def test_a_photo_change_dates_the_page():
    from datetime import datetime, timezone
    at = datetime(2026, 12, 18, 0, 20, tzinfo=timezone.utc)
    doc = {"page_text_at": datetime(2026, 12, 1, tzinfo=timezone.utc), "photos_changed_at": at}
    assert pages.page_updated(doc) == pages.page_updated({"page_text_at": at})


async def test_a_listing_photo_the_owner_hid_or_moved_in_the_photo_tool_follows_the_tool():
    # the tool holds House Deal's pictures once the owner manages them (projectphotos._listing_pictures, 2026-12-18)
    hd = "/uploads/images/hd-p52100056021-0{}.jpg"
    photos = [{"regno": KOHINOOR, "status": "live", "url": hd.format(2), "order": 0, "main": True},
              {"regno": KOHINOOR, "status": "removed", "url": hd.format(1), "order": 1},
              {"regno": KOHINOOR, "status": "live", "url": hd.format(3), "order": 1}]
    db = db_with([listing(KOHINOOR, "hd")], [agent("hd", "house-deal")], curated=[KOHINOOR], photos=photos)
    rows = [card(KOHINOOR)]
    await cardphotos.lead_cards(db, rows)
    assert [p["url"] for p in rows[0]["photos"]] == [hd.format(2), hd.format(3)]


def test_a_card_never_steps_to_a_picture_whose_file_is_gone(monkeypatch):
    # Pavilion 2, Kharadi: three of its card's pictures were 404s while its page left them out (2026-12-27)
    from app.modules.areastats import areamap
    monkeypatch.setattr(areamap, "gone", lambda url: url.endswith("/gone.webp"))
    doc = {"profile": {"photos": [{"path": "project_media/x/gone.webp", "source": "builder"}, {"path": "project_media/x/here.webp", "source": "builder"}]}}
    assert [p["url"] for p in areamap._photos([doc])] == ["/uploads/project_media/x/here.webp"]


async def test_the_owners_photos_whose_file_is_gone_are_left_off_cards(monkeypatch):
    from app.modules.projectphotos import service
    monkeypatch.setattr(service, "gone", lambda url: url.endswith("/gone.webp"))
    rows = [{"_id": n, "id": n, "regno": ZEN, "status": "live", "kind": "render", "main": n == "gone", "order": i, "url": f"/uploads/{n}.webp"}
            for i, n in enumerate(("gone", "here"))]
    got = await service.main_photos(db_with(curated=[ZEN], photos=rows), [ZEN])
    assert [p["url"] for p in got[ZEN]] == ["/uploads/here.webp"]
