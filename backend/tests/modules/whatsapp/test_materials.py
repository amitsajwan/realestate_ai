"""The price sheet and floor plans a WhatsApp buyer asks for go at once when we have them (whatsapp/materials.py, 5 Dec 2026 review:
about 12 buyers were promised "Our team will send ... shortly" and 5 check-ins came back "No, nobody called")."""
import json
from datetime import timedelta

import pytest

from app.core import brand
from app.modules.newsroom.store import Store

from .helpers import BUYER, NOW, PID, cfg, make, say

pytestmark = pytest.mark.asyncio

ASK = "Hi, please send today's price sheet and floor plans for Gera Island (page gera-island-kharadi)"


def project(plans=True, priced=True, **kw):
    doc = {"_id": "P52100000001", "regno": "P52100000001", "name": "GERA ISLAND", "promoter": "Gera", "locality": "kharadi",
           "page_slug": "gera-island-kharadi", "completion_now": "2029-10-30", "units_total": 400, "units_booked": 100, **kw}
    if plans:
        doc["profile"] = {"at": NOW, "highlights": [], "photos": [],
                          "plans": [{"path": "profiles/gera/plan-2bhk.jpg", "source": "builder", "alt": "2 BHK plan"},
                                    {"path": "profiles/gera/plan-3bhk.jpg", "source": "brochure", "alt": "3 BHK plan"},
                                    {"path": "profiles/gera/ai.jpg", "source": "ai", "alt": "never sent"}]}
    if priced:
        doc["prices"] = {"at": NOW, "rows": [{"bhk": "2 BHK", "from_inr": 6_200_000, "sources": [{"site": "a.test", "quote": "2 BHK from 6200000"}]}]}
    return doc


async def setup(doc=None, **kw):
    svc, db, rec, clock = make(**kw)
    if doc:
        await Store(db).projects.insert_one(doc)
    return svc, db, rec, clock


async def conv_of(db):
    return await db.get_collection("whatsapp_conversations").find_one({"_id": f"{PID}:{BUYER}"})


async def test_plans_and_prices_we_keep_go_in_the_chat_at_once_and_no_person_is_needed_for_them():
    svc, db, _, _ = await setup(project())
    r = await say(svc, ASK)
    assert "Our consultant will send" not in r["reply"]
    assert "2 BHK from" in r["reply"] and "floor plans of Gera Island above" in r["reply"] and "/gera-island-kharadi" in r["reply"]
    sent = [m for m in db.get_collection("whatsapp_messages").docs if m.get("direction") == "out" and m.get("type") == "image"]
    assert [m["link"] for m in sent] == [f"{brand.SITE}/uploads/profiles/gera/plan-2bhk.jpg", f"{brand.SITE}/uploads/profiles/gera/plan-3bhk.jpg"]
    assert all(m["status"] == "dry_run" for m in sent)   # dry run outside production: recorded, nothing sent
    conv = await conv_of(db)
    assert not conv["needs_human"] and not conv.get("promise")


async def test_what_we_do_not_have_becomes_a_follow_up_due_in_two_hours():
    svc, db, _, _ = await setup(project(plans=False))
    r = await say(svc, ASK)
    assert "2 BHK from" in r["reply"] and "Our consultant will send the floor plans here shortly." in r["reply"]
    conv = await conv_of(db)
    assert conv["needs_human"] and conv["promise"]["what"] == "Send the floor plans of Gera Island"
    assert conv["promise"]["due_at"] == NOW + timedelta(hours=2)
    assert conv["data"]["questions"][-1] == "Send the floor plans of Gera Island"


async def test_a_page_we_cannot_read_keeps_the_old_promise_and_leaves_a_follow_up():
    svc, db, _, _ = await setup()
    r = await say(svc, ASK)
    assert "Our team will send today's price sheet and floor plans for Gera Island here shortly" in r["reply"]
    conv = await conv_of(db)
    assert conv["needs_human"] and conv["promise"]["due_at"] == NOW + timedelta(hours=2)


async def test_a_floor_plan_goes_to_whatsapp_as_an_image_by_its_public_address():
    svc, db, rec, _ = await setup(project(priced=False), c=cfg(dry_run=False))
    await say(svc, ASK)
    images = [json.loads(q.content) for q in rec.requests if q.method == "POST" and json.loads(q.content).get("type") == "image"]
    assert len(images) == 2 and images[0]["to"] == BUYER
    assert images[0]["image"]["link"].endswith("/uploads/profiles/gera/plan-2bhk.jpg") and "Gera Island" in images[0]["image"]["caption"]
    assert "Our consultant will send today's price sheet here shortly." in (await conv_of(db))["messages"][-1]["text"]


async def test_an_agents_brochure_pdf_goes_as_a_document_and_stands_in_for_the_plans():
    svc, db, rec, _ = await setup(project(plans=False), c=cfg(dry_run=False))
    await db.get_collection("listings").insert_one({"_id": "L1", "agent_id": "AG", "rera_no": "P52100000001", "status": "live",
                                                    "media": [{"url": "/uploads/listings/L1/brochure.pdf", "kind": "document", "order": 0}]})
    r = await say(svc, ASK)
    docs = [json.loads(q.content) for q in rec.requests if q.method == "POST" and json.loads(q.content).get("type") == "document"]
    assert docs and docs[0]["document"]["link"].endswith("/uploads/listings/L1/brochure.pdf")
    assert "brochure is above" in r["reply"] and not (await conv_of(db)).get("promise")


async def test_the_follow_up_lands_on_the_lead_due_when_promised():
    svc, db, _, _ = await setup(project(plans=False))
    await say(svc, ASK)
    conv = await conv_of(db)
    lead = await db.get_collection("contacts").find_one({"_id": conv["lead_id"]})
    assert lead["follow_up_due_at"] == NOW + timedelta(hours=2)
    assert "promised to send" in lead["notes"][-1]["text"] and "floor plans of Gera Island" in lead["notes"][-1]["text"]


# ---- brochures (owner 2026-12-11: of 35 buyers who asked for plans or a brochure, 1 was sent anything) -------------------

def with_builder_brochure(doc):
    doc["profile"] = {"at": NOW, "highlights": [], "photos": [], "plans": [],
                      "brochure": {"path": "project_media/p52100000001-brochure/gera-island-brochure-144c1a01.pdf", "pages": 24}}
    return doc


async def test_the_builders_brochure_we_keep_goes_as_a_pdf_when_the_page_has_no_plan_pictures():
    svc, db, rec, _ = await setup(with_builder_brochure(project(plans=False)), c=cfg(dry_run=False))
    r = await say(svc, ASK)
    docs = [json.loads(q.content) for q in rec.requests if q.method == "POST" and json.loads(q.content).get("type") == "document"]
    assert docs and docs[0]["document"]["link"] == f"{brand.SITE}/uploads/project_media/p52100000001-brochure/gera-island-brochure-144c1a01.pdf"
    assert "brochure is above" in r["reply"] and not (await conv_of(db)).get("promise")


async def test_a_project_we_have_no_plans_for_is_marked_wanted_and_read_again_now():
    svc, db, _, _ = await setup(project(plans=False))
    await say(svc, ASK)
    doc = await Store(db).projects.find_one({"_id": "P52100000001"})
    assert doc["brochure_wanted_at"] == NOW
    assert await db.get_collection("project_enrich_requests").find_one({"_id": "P52100000001"}) or \
        await db.get_collection("enrich_requests").find_one({"_id": "P52100000001"})


async def test_a_project_whose_plans_we_send_is_not_marked_wanted():
    svc, db, _, _ = await setup(project())
    await say(svc, ASK)
    assert "brochure_wanted_at" not in await Store(db).projects.find_one({"_id": "P52100000001"})


def test_brochure_as_buyers_type_it_is_understood():
    from app.modules.whatsapp import materials
    for typed in ("Broucher", "Broached", "brocher", "Brocure", "broshure", "brochure pls", "ब्रोशर पाठवा", "pdf"):
        assert materials.requested_materials(typed) == ["brochure"], typed
    for other in ("brother", "broker", "broccoli", "hi"):
        assert materials.requested_materials(other) == [], other


async def test_estrellas_buyer_who_typed_broucher_after_the_opener_is_sent_the_brochure():
    # 2026-12-10: "Hi, I am looking at Estrella (page ...)", then "Broucher": the bot said a person would answer, and none did
    svc, db, rec, _ = await setup(with_builder_brochure(project(plans=False)), c=cfg(dry_run=False))
    await say(svc, "Hi, I am looking at Gera Island (page gera-island-kharadi)")
    r = await say(svc, "Broucher")
    docs = [json.loads(q.content) for q in rec.requests if q.method == "POST" and json.loads(q.content).get("type") == "document"]
    assert docs and "brochure is above" in r["reply"]


async def test_without_the_builders_plans_no_sheet_goes_and_the_team_owes_the_plans():
    # owner 2026-12-11: "without floor plans sheet makes no sense"
    svc, db, _, _ = await setup(project(plans=False))
    r = await say(svc, ASK)
    assert not [m for m in db.get_collection("whatsapp_messages").docs if m.get("direction") == "out" and m.get("type") == "document"]
    assert "project sheet" not in r["reply"] and "Our consultant will send the floor plans here shortly." in r["reply"]


async def test_a_brochure_asked_for_with_no_brochure_kept_gets_our_sheet_of_the_builders_plans():
    svc, db, _, _ = await setup(project())
    await say(svc, "Hi, I am looking at Gera Island (page gera-island-kharadi)")
    r = await say(svc, "Broucher")
    docs = [m for m in db.get_collection("whatsapp_messages").docs if m.get("direction") == "out" and m.get("type") == "document"]
    assert [m["link"] for m in docs] == [f"{brand.SITE}/api/v1/public/register/sheet/gera-island-kharadi.pdf"]
    assert "our project sheet of Gera Island" in r["reply"] and "not the builder's brochure" in r["reply"]
    assert "Our consultant will send the brochure here shortly." in r["reply"]
    assert (await conv_of(db))["materials_sent"][-1]["sheet"] is True


async def test_a_page_with_plans_sends_no_sheet():
    svc, db, _, _ = await setup(project())
    await say(svc, ASK)
    assert not [m for m in db.get_collection("whatsapp_messages").docs if m.get("direction") == "out" and m.get("type") == "document"]


# ---- which size (owner 2026-12-27: the page's button says "(all sizes)", so the reply asks) ----------------------------------------

BAR = "Hi Avasetu, please send the price sheet and floor plans for Gera Island (all sizes). (page gera-island-kharadi)"


def two_sizes():
    doc = project()
    doc["prices"]["rows"].append({"bhk": "3 BHK", "from_inr": 9_100_000, "sources": [{"site": "a.test", "quote": "3 BHK from 9100000"}]})
    return doc


async def test_the_page_buttons_all_sizes_ask_is_answered_with_which_size_and_a_tap_lands_on_the_lead():
    svc, db, _, _ = await setup(two_sizes())
    r = await say(svc, BAR)
    assert "2 BHK from" in r["reply"] and "Which size are you looking for? We reply here, and call only if you ask." in r["reply"]
    out = [m for m in db.get_collection("whatsapp_messages").docs if m.get("direction") == "out" and m.get("buttons")]
    assert out[-1]["buttons"] == ["2 BHK", "3 BHK", "Site visit"]
    r = await say(svc, "3 BHK")
    assert "3 BHK at Gera Island" in r["reply"]
    assert (await conv_of(db))["data"]["bhk"] == 3
    assert db.get_collection("contacts").docs[0]["requirement"]["bhk"] == 3


async def test_a_project_of_one_size_is_not_asked_which_size():
    svc, db, _, _ = await setup(project())
    r = await say(svc, BAR)
    assert "Which size" not in r["reply"] and "We reply here, and call only if you ask." in r["reply"]


async def test_the_size_cards_ask_names_its_size_so_it_is_kept_and_not_asked_again():
    svc, db, _, _ = await setup(two_sizes())
    r = await say(svc, "Hi Avasetu, please send today's price and cost sheet for the 3 BHK, 989 sq ft carpet at Gera Island. (page gera-island-kharadi)")
    assert "Which size" not in r["reply"]
    assert db.get_collection("contacts").docs[0]["requirement"]["bhk"] == 3


async def test_site_visit_tapped_under_the_size_question_starts_the_booking():
    svc, db, _, _ = await setup(two_sizes())
    await say(svc, BAR)
    r = await say(svc, "Site visit")
    assert "day" in r["reply"].lower()


PRICES_ONLY = "Hi Avasetu, please send today's prices for Gera Island (all sizes). https://avasetu.in/pune/kharadi/gera-island-kharadi (page gera-island-kharadi)"


async def test_a_page_that_shows_no_plan_asks_for_prices_and_we_owe_no_plan():
    svc, db, _, _ = await setup(project(plans=False))
    r = await say(svc, PRICES_ONLY)
    assert "2 BHK from" in r["reply"] and "floor plans" not in r["reply"].split("Full details")[0]
    conv = await conv_of(db)
    assert not conv["needs_human"] and not conv.get("promise")


async def test_a_price_only_ask_we_cannot_answer_owes_the_prices_alone():
    svc, db, _, _ = await setup(project(plans=False, priced=False))
    r = await say(svc, PRICES_ONLY)
    assert "Our consultant will send today's price sheet here shortly." in r["reply"]
    assert (await conv_of(db))["promise"]["what"] == "Send the price sheet of Gera Island"


async def test_a_price_only_ask_for_a_page_we_cannot_read_promises_no_plan():
    svc, db, _, _ = await setup()
    r = await say(svc, PRICES_ONLY)
    assert "floor plan" not in r["reply"].lower()
    # with no page to read, the name is the message's own words, so only its start is checked
    assert (await conv_of(db))["promise"]["what"].startswith("Send the price sheet of Gera Island")
