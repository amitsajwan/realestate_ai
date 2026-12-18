"""Callbacks the composition root passes in (docs/ARCHITECTURE.md §2); tests/conftest.py applies the wiring for every test."""
from app.modules.concierge.attribution import attribution_text, register_hub_item
def test_the_quality_route_lets_the_operator_review_any_listing(monkeypatch):
    from types import SimpleNamespace
    from app.modules.photoquality import router as quality_routes

    monkeypatch.setenv("CONCIERGE_OWNER_IDS", "op1")
    assert quality_routes._operator(SimpleNamespace(id="op1", is_superuser=False))
    assert not quality_routes._operator(SimpleNamespace(id="agent7", is_superuser=False))
    assert quality_routes._operator(SimpleNamespace(id="agent7", is_superuser=True))


def test_the_interest_hub_has_no_sample_catalogue():
    from app.modules.interest import router as interest_routes

    assert not hasattr(interest_routes, "configure") and not hasattr(interest_routes, "_sample_home")


def test_social_posts_use_marketings_link_line_in_the_packs_language():
    from app.modules.social.service import build_payload

    pack = {"language": "hi", "share_url": "https://site.test/l/1", "facebook": {"post": "पोस्ट"}, "images": {}}
    text = build_payload(pack, "facebook_page", "")["text"]
    assert text.endswith("🔗 विवरण और फोटो: https://site.test/l/1")


async def test_a_website_invite_request_becomes_an_alert_for_each_owner(monkeypatch):
    from app import wiring
    from app.modules.waitlist import router as waitlist_routes
    from tests.modules.fakes import FakeDb

    assert waitlist_routes._on_new_request is wiring._tell_owner_about_invite_request
    db = FakeDb()
    monkeypatch.setattr("app.core.database.get_database", lambda: db)
    monkeypatch.setenv("CONCIERGE_OWNER_IDS", "owner1, owner2")
    await wiring._tell_owner_about_invite_request("Asha", "Pune")
    alerts = db.get_collection("notifications").docs
    assert [(a["agent_id"], a["kind"], a["summary"]) for a in alerts] == [
        ("owner1", "invite_request", "Asha (Pune) asked to join on the website"),
        ("owner2", "invite_request", "Asha (Pune) asked to join on the website"),
    ]
    assert alerts[0]["ref"] == {"screen": "/studio/admin"}


def test_comment_replies_get_the_calendars_audience_rule():
    from app.modules.calendar.reach import audience
    from app.modules.engage import service as engage_service

    assert engage_service._audience_of["fn"] is audience
    assert engage_service._audience({"slug": "promo-agents-1"}) == "agents"


def test_every_ai_gateway_call_is_logged_once_wired():
    from app.platform import llm, llm_calls

    current = llm.observe(None)
    llm.observe(current)
    assert isinstance(current, llm_calls.Recorder)
