"""The pipeline's cards say where a buyer wants to buy and who holds them, and the house's desk sees the buyers it passed on."""
import pytest

from app.modules.tracking import service as tracking

from .test_tracking import hand, make

pytestmark = pytest.mark.asyncio


async def test_a_lead_says_its_area_from_what_they_asked_for_else_from_the_project(monkeypatch):
    svc, db, _ = await make()
    named = await svc.add_by_hand("A1", "U7", hand(phone="9822011223", locality="Wakad"))
    plain = await svc.add_by_hand("A1", "U7", hand(phone="9822011224"))
    await db.get_collection("contacts").update_one({"_id": plain["id"]}, {"$set": {"project_slug": "meridian-bay"}})

    async def links(db_, slugs):
        return {"meridian-bay": {"name": "Meridian Business Bay", "url": "https://avasetu.in/p", "area": "Kharadi"}}
    monkeypatch.setattr(tracking, "_project_links", links)
    got = {v["id"]: v for v in await svc.list_leads("A1")}
    assert got[named["id"]]["area"] == "Wakad" and got[plain["id"]]["area"] == "Kharadi"
    assert got[plain["id"]]["place"] == {"key": "kharadi", "name": "Kharadi", "zone": "East Pune"}
    assert got[named["id"]]["holder"] is None


async def test_the_desk_sees_the_buyers_it_passed_on_with_who_holds_them():
    svc, db, _ = await make()
    await db.get_collection("agent_public_profiles").update_one({"agent_id": "A2"}, {"$set": {"agent_name": "House Deal"}})
    mine = await svc.add_by_hand("A1", "U7", hand(phone="9822011223"))
    given = await svc.add_by_hand("A1", "U7", hand(name="Ravi Patil", phone="9822011224"))
    await db.get_collection("contacts").update_one({"_id": given["id"]}, {"$set": {"agent_id": "A2", "passed_by": "A1", "stage": "site_visit"}})
    assert [v["id"] for v in await svc.list_leads("A1")] == [mine["id"]]
    both = {v["id"]: v for v in await svc.list_leads("A1", passed=True)}
    assert both[given["id"]]["holder"] == {"id": "A2", "name": "House Deal"} and both[mine["id"]]["holder"] is None
    assert (await svc.pipeline("A1"))["open"]["count"] == 1
    totals = await svc.pipeline("A1", passed=True)
    assert totals["open"]["count"] == 2 and next(r for r in totals["stages"] if r["stage"] == "site_visit")["count"] == 1
    # the agent's own list is unchanged: the lead is theirs, held by nobody else
    theirs = await svc.list_leads("A2")
    assert [v["id"] for v in theirs] == [given["id"]] and theirs[0]["holder"] is None
