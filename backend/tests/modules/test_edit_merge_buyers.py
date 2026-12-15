"""Studio's Edit buyer and merging two leads that are the same buyer (docs/plan/studio-crm.md step 3)."""
from datetime import timedelta

import pytest
from pydantic import ValidationError

from app.modules.tracking import merging, service as tracking_service
from app.modules.tracking.schemas import LeadEdit, MergeIn, StageUpdate
from app.modules.tracking.service import TrackingError

from .test_tracking import hand, inquiry, make

pytestmark = pytest.mark.asyncio


async def test_an_edit_changes_only_what_was_sent_and_what_the_agent_types_is_stated():
    svc, db, clock = await make()
    lead = await svc.add_by_hand("A1", "U7", hand(bhk=2, budget_max_inr=9_000_000, locality="Baner"))
    out = await svc.edit_lead("A1", lead["id"], LeadEdit(name="Sunita  Kulkarni-Rao", budget_max_inr=11_000_000, localities=["Wakad", "Hinjewadi"]), "U8")
    assert out == {"saved": True, "same_number": None}
    doc = await db.get_collection("contacts").find_one({"_id": lead["id"]})
    req = doc["requirement"]
    assert doc["name"] == "Sunita Kulkarni-Rao" and doc["edited"] == {"at": clock.t, "by": "U8"}
    assert (req["bhk"], req["budget_max_inr"], req["localities"]) == (2, 11_000_000, ["Wakad", "Hinjewadi"])
    assert req["field_sources"]["budget"] == "stated" and req["field_sources"]["localities"] == "stated"
    await svc.edit_lead("A1", lead["id"], LeadEdit(bhk=None), "U8")
    req = (await db.get_collection("contacts").find_one({"_id": lead["id"]}))["requirement"]
    assert req["bhk"] is None and "bhk" not in req["field_sources"] and req["budget_max_inr"] == 11_000_000


async def test_a_new_main_number_keeps_the_old_one_as_a_second_number():
    svc, db, _ = await make()
    lead = await svc.add_by_hand("A1", "U7", hand(phone="9822011223"))
    await svc.edit_lead("A1", lead["id"], LeadEdit(phone="98220 99887"), "U7")
    doc = await db.get_collection("contacts").find_one({"_id": lead["id"]})
    assert doc["phone"] == "+919822099887" and doc["other_phones"] == ["+919822011223"]
    detail = await svc.lead_detail("A1", lead["id"])
    assert detail["other_phones"] == ["+919822011223"]
    await svc.edit_lead("A1", lead["id"], LeadEdit(other_phones=[]), "U7")
    assert (await db.get_collection("contacts").find_one({"_id": lead["id"]}))["other_phones"] == []


async def test_a_number_that_is_already_another_lead_changes_nothing_and_names_that_lead():
    svc, db, _ = await make()
    web = await svc.capture_inquiry(inquiry(name="Amit Joshi", phone="98765 43210"))
    web_id = (await db.get_collection("contacts").find_one({"phone": "+919876543210"}))["_id"]
    lead = await svc.add_by_hand("A1", "U7", hand(phone="9822011223"))
    out = await svc.edit_lead("A1", lead["id"], LeadEdit(phone="9876543210", name="Amit J"), "U7")
    assert out == {"saved": False, "same_number": {"id": web_id, "name": "Amit Joshi"}}
    doc = await db.get_collection("contacts").find_one({"_id": lead["id"]})
    assert doc["phone"] == "+919822011223" and doc["name"] == "Sunita Kulkarni"
    assert web


async def test_an_edit_needs_a_real_name_and_mobile():
    with pytest.raises(ValidationError):
        LeadEdit(name=" A ")
    with pytest.raises(ValidationError):
        LeadEdit(phone="12345")
    with pytest.raises(ValidationError):
        LeadEdit(budget_min_inr=9, budget_max_inr=5)


async def test_merging_keeps_one_lead_with_both_histories_and_removes_the_other():
    svc, db, clock = await make()
    await svc.capture_inquiry(inquiry(name="Amit Joshi", phone="98765 43210", message="2BHK in Baner under 90 lakh?"))
    web = await db.get_collection("contacts").find_one({"phone": "+919876543210"})
    await svc.update_stage("A1", web["_id"], StageUpdate(stage="site_visit", note="Saw Baner Greens"), by="U7")
    clock.t += timedelta(days=3)
    walk = await svc.add_by_hand("A1", "U8", hand(name="Amit", phone="9822011223", note="Came to the office with his wife"))
    clock.t += timedelta(hours=1)
    out = await svc.merge_leads("A1", walk["id"], MergeIn(other_id=web["_id"]), "U8")
    assert out == {"id": walk["id"], "merged": web["_id"]}
    contacts = db.get_collection("contacts")
    assert await contacts.find_one({"_id": web["_id"]}) is None
    kept = await contacts.find_one({"_id": walk["id"]})
    texts = [n["text"] for n in kept["notes"]]
    assert texts[0] == "Saw Baner Greens" and texts[1] == "Came to the office with his wife"
    assert texts[-1] == "Merged with Amit Joshi (+919876543210): same buyer."
    assert kept["stage"] == "site_visit" and kept["other_phones"] == ["+919876543210"]
    assert kept["created_at"] == web["created_at"] and kept["anon_ids"] == web["anon_ids"]
    assert kept["requirement"]["localities"] == ["Baner"] and kept["merged_from"] == [web["_id"]]
    assert await db.get_collection("events").count_documents({"contact_id": web["_id"]}) == 0
    assert await db.get_collection("events").count_documents({"contact_id": walk["id"]}) >= 1
    assert [l["id"] for l in await svc.list_leads("A1")] == [walk["id"]]


async def test_an_old_link_to_a_merged_lead_opens_the_one_it_became():
    svc, db, _ = await make()
    a = await svc.add_by_hand("A1", "U7", hand(name="Ravi Patil", phone="9822011223"))
    b = await svc.add_by_hand("A1", "U7", hand(name="Ravi P", phone="9822011224"))
    c = await svc.add_by_hand("A1", "U7", hand(name="Ravi", phone="9822011225"))
    await svc.merge_leads("A1", b["id"], MergeIn(other_id=a["id"]), "U7")
    await svc.merge_leads("A1", c["id"], MergeIn(other_id=b["id"]), "U7")
    assert (await svc.lead_detail("A1", a["id"]))["id"] == c["id"]
    assert (await svc.lead_detail("A1", b["id"]))["id"] == c["id"]
    with pytest.raises(TrackingError):
        await svc.lead_detail("A2", a["id"])   # another account's merged lead is still not found


async def test_merging_needs_two_different_leads_on_the_same_account():
    svc, db, _ = await make()
    a = await svc.add_by_hand("A1", "U7", hand(phone="9822011223"))
    b = await svc.add_by_hand("A2", "U7", hand(phone="9822011224"))
    with pytest.raises(TrackingError) as same:
        await svc.merge_leads("A1", a["id"], MergeIn(other_id=a["id"]), "U7")
    assert same.value.status_code == 422
    with pytest.raises(TrackingError) as other:
        await svc.merge_leads("A1", a["id"], MergeIn(other_id=b["id"]), "U7")
    assert other.value.status_code == 404
    assert await db.get_collection("contacts").count_documents({}) == 2


async def test_merging_relinks_the_chats_through_wiring():
    seen = []

    async def relink(db, old, new):
        seen.append((old, new))
    tracking_service.configure(on_merged=relink)
    try:
        svc, _, _ = await make()
        a = await svc.add_by_hand("A1", "U7", hand(phone="9822011223"))
        b = await svc.add_by_hand("A1", "U7", hand(phone="9822011224"))
        await svc.merge_leads("A1", a["id"], MergeIn(other_id=b["id"]), "U7")
        assert seen == [(b["id"], a["id"])]
    finally:
        tracking_service.configure()


def test_the_kept_stage_moves_on_only_when_both_are_open():
    assert merging.stage_of({"stage": "new"}, {"stage": "negotiating"}) == "negotiating"
    assert merging.stage_of({"stage": "site_visit"}, {"stage": "contacted"}) == "site_visit"
    assert merging.stage_of({"stage": "lost"}, {"stage": "negotiating"}) == "lost"
    assert merging.stage_of({"stage": "contacted"}, {"stage": "won"}) == "contacted"


async def test_the_chats_of_a_merged_lead_name_the_kept_one():
    from app.modules.chat import carry
    from app.modules.whatsapp import adapters

    from .fakes import FakeDb
    db = FakeDb()
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "w1", "lead_id": "OLD"})
    await db.get_collection("dm_conversations").insert_one({"_id": "d1", "lead_id": "OLD"})
    await db.get_collection("chat_sessions").insert_one({"_id": "c1", "lead_id": "OLD"})
    await db.get_collection("chat_sessions").insert_one({"_id": "c2", "lead_id": "OTHER"})
    await adapters.relink_lead(db, "OLD", "NEW")
    await carry.relink_lead(db, "OLD", "NEW")
    assert (await db.get_collection("whatsapp_conversations").find_one({"_id": "w1"}))["lead_id"] == "NEW"
    assert (await db.get_collection("dm_conversations").find_one({"_id": "d1"}))["lead_id"] == "NEW"
    assert [(await db.get_collection("chat_sessions").find_one({"_id": i}))["lead_id"] for i in ("c1", "c2")] == ["NEW", "OTHER"]
