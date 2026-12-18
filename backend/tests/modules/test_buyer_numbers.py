"""Who may see a buyer's number in Studio (tracking/numbers.py, inbox/numberdesk.py, onboarding/roles.py).

Owner, 18 Dec 2026: "not show number until user asks for call me, or visit... Admin, presales can see anytime. Agents when assigned
can only chat using Studio, and when they ask for site visit or call me or they request for phone number, admin or presales can
approve that number" and "think for future also, when we have more agents and roles"."""
from datetime import datetime, timedelta

import pytest

from app.modules.inbox.numberdesk import NumberDesk
from app.modules.inbox.service import InboxService, _enc
from app.modules.onboarding import roles
from app.modules.tracking import numbers
from app.modules.tracking.schemas import LeadEdit, MergeIn
from app.modules.tracking.service import TrackingError, TrackingService

from .fakes import FakeDb

NOW = datetime(2026, 12, 18, 6, 0)
HOUSE, AGENT, SALES, PRESALES = "HOUSE", "A1", "S1", "P1"


class User:
    def __init__(self, uid, role=None, superuser=False):
        self.id, self.studio_role, self.is_superuser = uid, role, superuser


class WA:
    class cfg:
        phone_number_id = "P"
        dry_run = False

    def __init__(self):
        self.sent = []

    async def send_template(self, conv, name, lang, params, text, now):
        self.sent.append((conv["wa_id"], name, params))
        return {"_id": f"m{len(self.sent)}", "status": "sent"}


@pytest.fixture(autouse=True)
def house():
    roles.configure(owner_ids=lambda: (), house_id=lambda: HOUSE)
    yield
    roles.configure(owner_ids=lambda: (), house_id=lambda: "")


def lead(_id="L1", **kw):
    return {"_id": _id, "agent_id": HOUSE, "name": "Namrata Vasudha", "phone": "+919876500001", "stage": "new", "channel": "chat",
            "message": "Chat enquiry (buy), area Talegaon.", "created_at": NOW - timedelta(hours=2),
            "last_activity_at": NOW - timedelta(hours=1), "notes": [{"text": "Her other number is 98765 00002", "ts": NOW}],
            "requirement": {"bhk": 1.0, "localities": ["Talegaon"]}, **kw}


async def setup(*leads, users=()):
    db = FakeDb()
    for c in leads or (lead(),):
        await db.get_collection("contacts").insert_one(c)
    for u in users:
        await db.get_collection("users").insert_one(u)
    for uid, slug, name in ((AGENT, "rahul", "Rahul Patil"), (SALES, "sameer", "Sameer"), (PRESALES, "priya", "Priya")):
        await db.get_collection("agent_public_profiles").insert_one({"agent_id": uid, "slug": slug, "phone": "+91900000000" + uid[-1],
                                                                     "branding_data": {"business_name": name}})
    return db


STAFF = ({"_id": PRESALES, "phone": "+919000000003", "first_name": "Priya", "studio_role": "presales"},
         {"_id": SALES, "phone": "+919000000004", "first_name": "Sameer", "studio_role": "sales"},
         {"_id": AGENT, "phone": "+919000000001", "first_name": "Rahul"})


# ---- roles are permissions ---------------------------------------------------------------------------------------------------

def test_admin_and_presales_see_and_approve_numbers_and_sales_and_agents_do_not():
    see = {r: roles.role_can(r, "see_numbers") for r in roles.ROLES}
    approve = {r: roles.role_can(r, "approve_numbers") for r in roles.ROLES}
    assert see == approve == {"admin": True, "presales": True, "sales": False, "agent": False}


def test_everyone_who_works_leads_may_write_to_buyers_and_send_our_templates():
    for r in roles.ROLES:
        assert roles.role_can(r, "whatsapp_reply") and roles.role_can(r, "whatsapp_templates")


def test_every_role_answers_every_permission_and_an_unknown_one_is_no():
    for r in roles.ROLES:
        assert set(roles.CAN[r]) == set(roles.PERMISSIONS)
    assert not roles.can(User("x", "admin", superuser=True), "fly")
    assert not roles.role_can("someone-new", "see_numbers")   # an unknown role reads as an agent


async def test_a_stored_users_role_is_read_for_the_person_a_lead_goes_to():
    db = await setup(users=STAFF)
    assert await roles.stored_role(db, PRESALES) == "presales"
    assert await roles.stored_role(db, AGENT) == "agent"
    assert await roles.stored_role(db, "nobody") == "agent"
    assert set(await roles.with_permission(db, "approve_numbers")) == {PRESALES}


# ---- a pass hides the number from a role without see_numbers ----------------------------------------------------------------

async def test_a_lead_passed_to_an_agent_or_sales_is_hidden_from_them_and_not_from_presales():
    db = await setup(lead("L1"), lead("L2", phone="+919876500003"), lead("L3", phone="+919876500004"), users=STAFF)
    inbox = InboxService(db, WA(), now=lambda: NOW)
    await inbox.pass_lead(HOUSE, "L1", AGENT)
    await inbox.pass_lead(HOUSE, "L2", SALES)
    await inbox.pass_lead(HOUSE, "L3", PRESALES)
    c = db.get_collection("contacts")
    assert (await c.find_one({"_id": "L1"}))["phone_locked"]["for"] == AGENT
    assert (await c.find_one({"_id": "L2"}))["phone_locked"]["for"] == SALES
    assert "phone_locked" not in await c.find_one({"_id": "L3"})


async def test_the_lead_page_hides_the_number_in_every_field_and_keeps_studio_whatsapp():
    db = await setup(users=STAFF)
    await InboxService(db, WA(), now=lambda: NOW).pass_lead(HOUSE, "L1", AGENT)
    d = await TrackingService(db, now=lambda: NOW).lead_detail(AGENT, "L1")
    assert d["phone"] is None and d["phone_locked"] and d["can_whatsapp"] and d["other_phones"] == []
    assert d["notes"][0]["text"] == "Her other number is [number hidden]"
    assert d["number"] == {"hidden": True, "hidden_from": AGENT, "buyer_asked": None, "request": None}


async def test_a_hidden_number_cannot_be_changed_or_merged_by_the_person_it_is_hidden_from():
    db = await setup(lead("L1"), lead("L2", phone="+919876500009"), users=STAFF)
    inbox = InboxService(db, WA(), now=lambda: NOW)
    await inbox.pass_lead(HOUSE, "L1", AGENT)
    await inbox.pass_lead(HOUSE, "L2", AGENT)
    t = TrackingService(db, now=lambda: NOW)
    with pytest.raises(TrackingError) as e:
        await t.edit_lead(AGENT, "L1", LeadEdit(phone="+919999999999"), AGENT)
    assert e.value.status_code == 403
    with pytest.raises(TrackingError):
        await t.merge_leads(AGENT, "L1", MergeIn(other_id="L2"), AGENT)
    assert (await t.edit_lead(AGENT, "L1", LeadEdit(name="Namrata V"), AGENT))["saved"]   # the rest of the lead is theirs to edit


async def test_the_inbox_hides_the_number_from_the_holder_in_the_list_and_the_chat():
    db = await setup(lead(passed_to=AGENT), users=STAFF)
    await db.get_collection("chat_sessions").insert_one({
        "_id": "s1", "agent_slug": "avasetu", "lead_id": "L1", "data": {}, "updated_at": NOW, "passed_to": AGENT,
        "messages": [{"role": "user", "text": "call me on 98765 00001 after 6", "ts": NOW}]})
    await db.get_collection("contacts").update_one({"_id": "L1"}, {"$set": {"agent_id": AGENT, "passed_by": HOUSE,
                                                                            "phone_locked": {"for": AGENT, "at": NOW}}})
    inbox = InboxService(db, WA(), now=lambda: NOW)
    t = await inbox.thread(AGENT, _enc("web", "s1"))
    assert t["number_hidden"] and t["lead_whatsapp"] and t["phone"] == ""
    assert t["thread"][0]["text"] == "call me on [number hidden] after 6"
    [row] = [r for r in await inbox.threads(AGENT) if r["id"] == _enc("web", "s1")]
    assert "98765" not in (row["last_text"] or "") and row["phone"] == ""


# ---- asking and approving ---------------------------------------------------------------------------------------------------

async def passed(db, to=AGENT, lead_id="L1"):
    await InboxService(db, WA(), now=lambda: NOW).pass_lead(HOUSE, lead_id, to)


async def test_the_agent_asks_and_presales_hears_of_it_and_shows_the_number():
    db = await setup(users=STAFF)
    await passed(db)
    told = []

    async def notify(db_, to, kind, text, ref, now):
        told.append((to, kind, text))

    nd = NumberDesk(db, notify=notify, now=lambda: NOW)
    state = await nd.ask(User(AGENT), "L1", "She wants a call after 6 on 98765 00001")
    assert state["request"]["status"] == "waiting"
    assert told == [(PRESALES, "number_asked", "Rahul asked for Namrata's number: She wants a call after 6 on [number hidden]")]
    [w] = (await nd.waiting(User(PRESALES, "presales")))["items"]
    assert (w["lead_id"], w["for"], w["for_name"], w["why"]) == ("L1", AGENT, "Rahul", "asked")
    await nd.decide(User(PRESALES, "presales"), "L1", "approve", "go ahead")
    assert told[-1] == (AGENT, "number_decided", "You can now see Namrata's number on the lead. go ahead")
    d = await TrackingService(db, now=lambda: NOW).lead_detail(AGENT, "L1")
    assert d["phone"] == "+919876500001" and d["notes"][0]["text"] == "Her other number is 98765 00002"
    assert (await nd.waiting(User(PRESALES, "presales")))["items"] == []


async def test_a_buyer_who_asks_for_a_call_or_a_visit_puts_the_number_on_the_approvers_list_without_showing_it():
    db = await setup(lead("L1", callback_time="after 6 pm"), lead("L2", phone="+919876500005", visit_request={"day": "Sunday"}),
                     lead("L3", phone="+919876500006", message="About Site visit: PRIDE WORLD CITY (MahaRERA P1)"),
                     lead("L4", phone="+919876500007"), users=STAFF)
    for i in ("L1", "L2", "L3", "L4"):
        await passed(db, lead_id=i)
    rows = (await NumberDesk(db, now=lambda: NOW).waiting(User(PRESALES, "presales")))["items"]
    assert {r["lead_id"]: r["why"] for r in rows} == {"L1": "buyer_call", "L2": "buyer_visit", "L3": "buyer_visit"}
    assert (await TrackingService(db, now=lambda: NOW).lead_detail(AGENT, "L1"))["phone"] is None   # still the team's decision


async def test_a_no_keeps_it_hidden_and_takes_it_off_the_list_until_they_ask_again():
    db = await setup(lead(callback_time="after 6 pm"), users=STAFF)
    await passed(db)
    nd = NumberDesk(db, now=lambda: NOW)
    await nd.decide(User(PRESALES, "presales"), "L1", "decline", "after the visit is booked")
    assert (await nd.waiting(User(PRESALES, "presales")))["items"] == []
    d = await TrackingService(db, now=lambda: NOW).lead_detail(AGENT, "L1")
    assert d["phone"] is None and d["number"]["request"]["status"] == "declined"
    assert d["number"]["request"]["decided_note"] == "after the visit is booked"
    await nd.ask(User(AGENT), "L1", "visit booked")
    assert [r["lead_id"] for r in (await nd.waiting(User(PRESALES, "presales")))["items"]] == ["L1"]


async def test_an_approved_number_can_be_hidden_again():
    db = await setup(users=STAFF)
    await passed(db)
    nd = NumberDesk(db, now=lambda: NOW)
    await nd.decide(User(PRESALES, "presales"), "L1", "approve")
    await nd.decide(User(PRESALES, "presales"), "L1", "hide", "lead moved")
    assert (await TrackingService(db, now=lambda: NOW).lead_detail(AGENT, "L1"))["phone"] is None


async def test_only_someone_with_approve_numbers_decides_and_only_on_a_lead_the_team_gave_out():
    db = await setup(lead("L1"), lead("OWN", agent_id=AGENT, phone="+919876500008"), users=STAFF)
    await passed(db)
    nd = NumberDesk(db, now=lambda: NOW)
    for who in (User(AGENT), User(SALES, "sales")):
        with pytest.raises(numbers.NumberError) as e:
            await nd.decide(who, "L1", "approve")
        assert e.value.status_code == 403
        with pytest.raises(numbers.NumberError):
            await nd.waiting(who)
    with pytest.raises(numbers.NumberError) as e:
        await nd.decide(User(PRESALES, "presales"), "OWN", "hide")   # an agent's own lead is theirs
    assert e.value.status_code == 404


async def test_only_the_person_it_is_hidden_from_can_ask_and_not_once_they_see_it():
    db = await setup(users=STAFF)
    await passed(db)
    nd = NumberDesk(db, now=lambda: NOW)
    with pytest.raises(numbers.NumberError) as e:
        await nd.ask(User(SALES, "sales"), "L1")
    assert e.value.status_code == 404
    await nd.decide(User(PRESALES, "presales"), "L1", "approve")
    with pytest.raises(numbers.NumberError) as e:
        await nd.ask(User(AGENT), "L1")
    assert e.value.status_code == 409


async def test_the_record_says_who_asked_who_decided_and_who_saw_the_number():
    db = await setup(users=STAFF)
    await passed(db)
    nd = NumberDesk(db, now=lambda: NOW)
    await nd.ask(User(AGENT), "L1", "visit")
    await nd.decide(User(PRESALES, "presales"), "L1", "approve")
    t = TrackingService(db, now=lambda: NOW)
    await t.lead_detail(AGENT, "L1", person=AGENT)
    await t.lead_detail(AGENT, "L1", person=AGENT)   # once a day per person and lead, not every reload
    d = await nd.detail(User(PRESALES, "presales"), "L1")
    assert [(r["what"], r["who"]) for r in d["history"]].count(("shown", AGENT)) == 1
    assert {(r["what"], r["who"], r["for"]) for r in d["history"]} >= {("asked", AGENT, AGENT), ("approved", PRESALES, AGENT)}
    assert d["holder_name"] == "Rahul" and d["names"][PRESALES] == "Priya"


def test_a_number_in_someones_words_is_taken_out_and_other_figures_stay():
    assert numbers.redact("call 98765 43210 or +91-98765-43210") == "call [number hidden] or [number hidden]"
    assert numbers.redact("2 BHK under 85 lakh, 1200 sq ft") == "2 BHK under 85 lakh, 1200 sq ft"
