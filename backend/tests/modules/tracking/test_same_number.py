"""One lead per phone number (owner, 1 Jan 2027: "Duplicate leads that are from same number needs to be same. Merge older if
there"): new enquiries join the lead the number has (tracking/samenumber.py), and the older duplicates are listed for the owner to
merge, with an undo (tracking/duplicates.py)."""
from datetime import timedelta

import pytest

from app.modules.tracking import service as tracking_service
from app.modules.tracking.service import TrackingError

from ..reverse_helpers import add_lead
from ..test_tracking import hand, inquiry, make

pytestmark = pytest.mark.asyncio
NUMBER = "+919876543210"


async def all_leads(db):
    return {d["_id"]: d for d in await db.get_collection("contacts").find({}).to_list(None)}


async def test_an_enquiry_joins_the_lead_the_number_already_has_however_it_was_written():
    svc, db, clock = await make()
    await add_lead(db, clock, "L1", phone="98765 43210", stage="contacted")
    assert (await svc.capture_inquiry(inquiry(phone="9876543210")))["new_lead"] is False
    assert list(await all_leads(db)) == ["L1"]
    assert (await svc.add_by_hand("A1", "U7", hand(phone="09876543210")))["id"] == "L1"


async def test_a_second_number_of_a_lead_counts_as_that_lead():
    svc, db, clock = await make()
    await add_lead(db, clock, "L1", phone="+919822011223")
    await db.get_collection("contacts").update_one({"_id": "L1"}, {"$set": {"other_phones": [NUMBER]}})
    assert (await svc.capture_inquiry(inquiry(phone="98765 43210")))["new_lead"] is False
    assert list(await all_leads(db)) == ["L1"]


async def test_a_buyer_passed_to_an_agent_stays_one_lead_and_the_agent_hears_of_the_repeat():
    told = []

    async def tell(db, who, kind, text, ref, now):
        told.append((who, kind))
    tracking_service.configure(tell=tell)
    try:
        svc, db, clock = await make()
        await add_lead(db, clock, "L1", agent="AG", phone=NUMBER)
        await db.get_collection("contacts").update_one({"_id": "L1"}, {"$set": {"passed_by": "A1", "passed_to": "AG"}})
        assert (await svc.capture_inquiry(inquiry(phone="9876543210")))["new_lead"] is False
        assert list(await all_leads(db)) == ["L1"] and told == [("AG", "lead_update")]
    finally:
        tracking_service.configure()


async def test_an_agents_own_buyer_stays_separate_from_the_houses():
    svc, db, clock = await make()
    await add_lead(db, clock, "L1", agent="AG", phone=NUMBER)   # the agent's own: nobody passed it
    assert (await svc.capture_inquiry(inquiry(phone="9876543210")))["new_lead"] is True
    assert len(await all_leads(db)) == 2 and (await svc.duplicates("A1"))["groups"] == []


async def two_of_one_buyer():
    svc, db, clock = await make()
    await add_lead(db, clock, "OLD", name="WhatsApp buyer", phone=NUMBER, stage="new")
    clock.t += timedelta(days=2)
    await add_lead(db, clock, "NEW", name="Priya Sharma", phone="98765 43210", stage="contacted")
    contacts = db.get_collection("contacts")
    await contacts.update_one({"_id": "OLD"}, {"$set": {"notes": [{"text": "Asked about 3 BHK", "ts": clock.t, "by": "U1"}],
                                                        "whatsapp": {"wa_id": "919876543210", "opted_out": True}}})
    await db.get_collection("events").insert_one({"_id": "E1", "agent_id": "A1", "contact_id": "OLD", "type": "page_view", "ts": clock.t})
    await add_lead(db, clock, "ALONE", phone="+919822011223")
    clock.t += timedelta(days=1)
    return svc, db, clock


async def test_older_duplicates_are_listed_with_the_one_that_stays_first_and_nothing_changes():
    svc, db, _ = await two_of_one_buyer()
    before = await all_leads(db)
    [group] = (await svc.duplicates("A1"))["groups"]
    assert group["keep_id"] == "NEW" and [x["id"] for x in group["leads"]] == ["NEW", "OLD"] and group["two_people"] is False
    assert await all_leads(db) == before


async def test_merging_a_group_keeps_everything_and_undo_puts_both_back():
    svc, db, clock = await two_of_one_buyer()
    before = await all_leads(db)
    await svc.merge_duplicates("A1", "NEW", ["OLD"], "U1")
    after = await all_leads(db)
    assert set(after) == {"NEW", "ALONE"}
    kept = after["NEW"]
    assert kept["name"] == "Priya Sharma" and kept["stage"] == "contacted" and kept["whatsapp"]["opted_out"] is True
    assert "Asked about 3 BHK" in [n["text"] for n in kept["notes"]] and kept["created_at"] == before["OLD"]["created_at"]
    assert (await db.get_collection("events").find_one({"_id": "E1"}))["contact_id"] == "NEW"
    assert (await svc.duplicates("A1"))["groups"] == []
    assert [m["removed_id"] for m in (await svc.duplicates("A1"))["merged"]] == ["OLD"]

    # something written after the merge stays on the kept lead
    await db.get_collection("contacts").update_one({"_id": "NEW"}, {"$push": {"notes": {"text": "Called", "ts": clock.t, "by": "U1"}}})
    await svc.unmerge("OLD")
    back = await all_leads(db)
    assert back["OLD"] == before["OLD"]
    assert [n["text"] for n in back["NEW"]["notes"]] == ["Called"]
    assert back["NEW"]["created_at"] == before["NEW"]["created_at"] and "other_phones" not in back["NEW"]
    assert not (back["NEW"].get("whatsapp") or {}).get("opted_out") and not back["NEW"].get("merged_from")
    assert (await db.get_collection("events").find_one({"_id": "E1"}))["contact_id"] == "OLD"
    assert (await svc.duplicates("A1"))["merged"] == []


async def test_only_leads_that_share_a_number_are_merged():
    svc, db, _ = await two_of_one_buyer()
    with pytest.raises(TrackingError) as e:
        await svc.merge_duplicates("A1", "NEW", ["ALONE"], "U1")
    assert e.value.status_code == 409 and len(await all_leads(db)) == 3
