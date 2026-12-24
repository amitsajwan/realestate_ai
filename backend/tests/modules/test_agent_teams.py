"""An agent's own sales people (docs/plan/agent-teams.md; owner, 22 Dec 2026): who is in a team, which leads they reach, whose number they
see, and who is told. The two rules everything here holds to: a sales person works a lead only while it is assigned to them, and sees its
number only once their agent showed it to them. They may look at all of their agent's leads (owner, 25 Dec 2026)."""
import asyncio
import base64
import json
import re
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from bson import ObjectId
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient

from app.core.auth_backend import current_active_user
from app.modules.buyermind import router as mind_routes
from app.modules.chat import router as chat_routes
from app.modules.inbox import appointments, followups, handover, nearby, reminders, waiting
from app.modules.inbox import router as inbox_routes
from app.modules.inbox.config import ClockConfig
from app.modules.inbox.desk import Desk
from app.modules.inbox.numberdesk import NumberDesk
from app.modules.inbox.service import InboxService, _enc, team_tid
from app.modules.notifications.service import NotificationService, notify
from app.modules.onboarding import roles, seats
from app.modules.onboarding import router as onboarding_routes
from app.modules.onboarding.invites import InviteService
from app.modules.onboarding.service import OnboardingService
from app.modules.tracking import assigning, due, numbers
from app.modules.tracking import router as tracking_routes
from app.modules.tracking import service as tracking_service
from app.modules.tracking.live import VIEW_TYPES
from app.modules.tracking.service import TrackingService
from app.modules.whatsapp import adapters as wa_adapters
from app.modules.whatsapp import dm_router
from app.modules.whatsapp import router as wa_router

from .fakes import FakeDb

NOW = datetime(2026, 12, 22, 5, 30)       # 11:00 IST, a Tuesday
HOUSE = "HOUSE"
A, B, S1, S2, SB, PRE = (str(ObjectId()) for _ in range(6))   # agents A and B, A's sales people, B's, and root presales
BUYER = "9876543210"                       # the number no sales person may see before their agent shows it
PHONES = {HOUSE: "+919800000000", A: "+919800000001", B: "+919800000002", S1: "+919811111111", S2: "+919822222222",
          SB: "+919833333333", PRE: "+919844444444"}
ROLE = {PRE: "presales"}
VIEW = VIEW_TYPES[0]


def run(coro):
    return asyncio.run(coro)


class WhatsApp:
    class cfg:
        phone_number_id = "P"
        dry_run = False

    def __init__(self, db):
        self.db, self.texts, self.cards = db, [], []

    def in_window(self, conv, now):
        return bool(conv.get("last_inbound_at")) and now - conv["last_inbound_at"] < timedelta(hours=24)

    async def _send(self, conv, text, now):
        self.texts.append((conv["wa_id"], text))
        return {"_id": f"x{len(self.texts)}", "status": "sent"}

    async def send_template(self, conv, name, lang, params, text, now):
        self.cards.append((conv["wa_id"], name, params, text))
        return {"_id": f"t{len(self.cards)}", "status": "sent"}


class Told:
    def __init__(self):
        self.rows = []

    async def __call__(self, db, to, kind, text, ref=None, now=None):
        self.rows.append((to, kind, text, ref))

    def to(self, who):
        return [r for r in self.rows if r[0] == who]


def lead(_id, account=A, assigned=None, phone="+91" + BUYER, **kw):
    """A lead with its number written everywhere a buyer or an agent writes one."""
    said = f"call me on {phone[3:8]} {phone[8:]}"
    return {"_id": _id, "agent_id": account, "name": f"Namrata {phone}", "phone": phone, "other_phones": ["+919876500077"], "stage": "new",
            "channel": "form", "message": f"Call back: Estrella, Wagholi. {said}", "last_message": f"WhatsApp: {said}",
            "callback_time": f"after 6, {phone}", "callback": True, "consent": True, "score_base": 25,
            "created_at": NOW - timedelta(hours=3), "last_activity_at": NOW - timedelta(hours=1), "follow_up_due_at": NOW - timedelta(hours=1),
            "notes": [{"text": f"Merged with Nam ({phone})", "ts": NOW - timedelta(hours=2), "by": account, "stage": "new"}],
            "handover": {"text": f"Phone: {phone}\nThey wrote: {said}", "at": NOW}, "requirement": {"bhk": 2, "localities": ["Wagholi"]},
            **({"assigned_to": assigned, "assigned_by": account, "assigned_at": NOW - timedelta(minutes=50)} if assigned else {}), **kw}


def chat(lead_id, account=A, phone="91" + BUYER):
    said = f"my number is {phone[2:]}"
    return {"_id": f"P:{phone}", "wa_id": phone, "phone_number_id": "P", "agent_id": account, "name": f"Nam {phone[2:]}", "lead_id": lead_id,
            "data": {"questions": [said], "phone": "+" + phone}, "needs_human": True, "updated_at": NOW, "last_inbound_at": NOW - timedelta(hours=1),
            "messages": [{"role": "user", "text": said, "ts": NOW - timedelta(hours=1)}]}


def member(team, person, active=True, name="Ravi", **kw):
    return {"_id": seats.member_id(team, person), "team_id": team, "user_id": person, "role": "sales", "active": active, "name": name,
            "phone": PHONES.get(person, ""), "added_by": team, "added_at": NOW, **kw}


class World:
    """Agent A with S1 and S2, agent B with SB, root presales who also has a sales chair at A, and the routes over one database."""

    def __init__(self, monkeypatch):
        self.db = db = FakeDb()
        for uid, phone in PHONES.items():
            run(self.c("users").insert_one({"_id": ObjectId(uid) if len(uid) == 24 else uid, "phone": phone, "is_active": True,
                                            "studio_role": ROLE.get(uid), "first_name": f"User{uid[-3:]}"}))
        for uid, slug, name in ((HOUSE, "avasetu", "Avasetu"), (A, "house-deal", "House Deal"), (B, "best-homes", "Best Homes")):
            run(self.c("agent_public_profiles").insert_one({"agent_id": uid, "slug": slug, "phone": PHONES[uid],
                                                            "branding_data": {"business_name": name}}))
        for m in (member(A, S1), member(A, S2, name="Sunil"), member(B, SB, name="Bala"), member(A, PRE, name="Priya")):
            run(self.c("team_members").insert_one(m))
        for l in (lead("L1", assigned=S1), lead("L2", phone="+919876500002"), lead("L3", assigned=S2, phone="+919876500003"),
                  lead("LB", B, SB, phone="+919876500004")):
            run(self.c("contacts").insert_one(l))
        for lid, acc, phone in (("L1", A, "91" + BUYER), ("L2", A, "919876500002"), ("L3", A, "919876500003"), ("LB", B, "919876500004")):
            run(self.c("whatsapp_conversations").insert_one(chat(lid, acc, phone)))
            run(self.c("whatsapp_messages").insert_one({"wa_id": phone, "phone_number_id": "P", "direction": "in", "ts": NOW - timedelta(hours=1),
                                                        "text": f"my number is {phone[2:]}", "buttons": [f"Call {phone[2:]}"]}))
            run(self.c("lead_waits").insert_one({"_id": f"wa:P:{phone}", "conversation_id": f"P:{phone}", "lead_id": lid, "agent_id": acc,
                                                 "name": f"Nam {phone[2:]}", "since": NOW - timedelta(hours=1), "what": f"call {phone[2:]}",
                                                 "resolved_at": None}))
            run(self.c("lead_clocks").insert_one({"_id": lid, "lead_id": lid, "kind": "lead", "heat": "hot", "started_at": NOW - timedelta(minutes=9),
                                                  "assigned_at": NOW - timedelta(minutes=9), "agent_id": acc, "responded_at": None, "closed_at": None,
                                                  "deadlines": {"remind": NOW, "owner": NOW, "reassign": NOW + timedelta(minutes=20)}, "taken": [],
                                                  "steps": [{"step": "alerted", "at": NOW, "would": f"Call {phone[2:]}"}]}))
            run(self.c("lead_briefs").insert_one({"_id": lid, "agent_id": acc, "at": NOW - timedelta(days=1), "outcome": "ok",
                                                  "brief": {"by": "mind", "draft": f"I will call {phone[2:]}", "flags": [f"gave {phone}"]}}))
            run(self.c("buyer_profiles").insert_one({"_id": lid, "agent_id": acc, "said": [f"Phone: {phone}"], "implied": [], "unknown": []}))
        self.wa, self.told = WhatsApp(db), Told()
        self.inbox = InboxService(db, self.wa, now=lambda: NOW)
        self.desk = Desk(db, self.inbox, HOUSE, {HOUSE}, now=lambda: NOW, cfg=ClockConfig(mode="on", whatsapp=True), notify=self.told)
        self.leads = TrackingService(db, now=lambda: NOW)
        for m in (seats, onboarding_routes, inbox_routes, tracking_routes, mind_routes, nearby):
            monkeypatch.setattr(m, "get_database", lambda: db)
        monkeypatch.setattr(tracking_service, "_tell", self.told)
        app = FastAPI()
        for r, prefix in ROUTERS:
            app.include_router(r, prefix=prefix)

        def who(request: Request):
            uid = request.headers["x-user"]
            doc = next((d for d in self.c("users").docs if str(d["_id"]) == uid), {})
            return SimpleNamespace(id=uid, studio_role=ROLE.get(uid), is_superuser=uid == HOUSE, phone=doc.get("phone"))
        app.dependency_overrides.update({
            current_active_user: who, inbox_routes.get_inbox: lambda: self.inbox, inbox_routes.get_inbox_ai: lambda: self.inbox,
            inbox_routes.get_desk: lambda: self.desk, tracking_routes.get_service: lambda: self.leads,
            inbox_routes.get_numbers: lambda: NumberDesk(db, notify=self.told, now=lambda: NOW)})
        self.http = TestClient(app)

    def c(self, name):
        return self.db.get_collection(name)

    def doc(self, name, _id):
        return next((d for d in self.c(name).docs if d["_id"] == _id), None)

    def call(self, who, method, path, body=None, team=None):
        headers = {"x-user": who, **({"X-Studio-Team": team} if team else {})}
        return self.http.request(method, path, json=body, headers=headers)

    def get(self, who, path, team=None):
        return self.call(who, "GET", path, team=team)

    def show(self, on=True, lead_id="L1"):
        return self.call(A, "PUT", f"/inbox/leads/{lead_id}/number/team", {"show": on})


ROUTERS = [(onboarding_routes.team_router, "/team"), (tracking_routes.inbox_router, "/inbox"), (inbox_routes.router, "/conversations"),
           (inbox_routes.board_router, "/lead-board"), (inbox_routes.desk_router, "/lead-desk"), (inbox_routes.coverage_router, "/coverage"),
           (mind_routes.router, "/buyer-mind"), (nearby.router, "/inbox")]


@pytest.fixture
def w(monkeypatch):
    roles.configure(owner_ids=lambda: (HOUSE,), house_id=lambda: HOUSE)
    yield World(monkeypatch)
    roles.configure(owner_ids=lambda: (), house_id=lambda: "")


def leaks(text, digits=BUYER):
    """Where a number is in the text: as digits (with spaces or not), masked, or inside a base64 id."""
    found = []
    if digits in re.sub(r"[ +\-]", "", text):
        found.append("digits")
    if f"******{digits[-2:]}" in text:
        found.append("masked")
    for token in re.findall(r"[A-Za-z0-9_=-]{8,}", text):
        for part in {token, token.partition("-")[2]}:
            for at in range(4):
                try:
                    raw = base64.urlsafe_b64decode(part[at:] + "=" * (-len(part[at:]) % 4))
                except Exception:
                    continue
                if digits.encode() in raw:
                    found.append(f"id {token}")
    return found


def test_the_leak_check_itself_finds_a_number_in_words_masked_and_in_a_thread_id():
    assert leaks("call 98765 43210") and leaks(json.dumps({"id": _enc("wa", "P:91" + BUYER)})) and leaks("+91 98******10")
    assert not leaks("call [number hidden] at 6 pm, 2 BHK up to Rs 80 L")


# ---- the team ------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def adding(w, monkeypatch):
    class Users:
        async def create(self, phone):
            await w.c("users").insert_one({"_id": ObjectId(), "phone": phone, "is_active": True})
    monkeypatch.setattr(onboarding_routes, "BeanieUserStore", Users)
    monkeypatch.setattr(onboarding_routes, "_invite_mode", lambda: True)
    return w


def test_an_agent_adds_a_sales_person_by_name_and_number_and_sees_them_in_the_team(adding):
    w = adding
    r = w.call(A, "POST", "/team/mine", {"phone": "98999 00011", "name": "Kiran More"})
    assert r.status_code == 200, r.text
    row = r.json()
    assert row["name"] == "Kiran More" and row["active"] and row["phone"] == "+919899900011" and row["open_leads"] == 0
    assert {"code", "whatsapp_message", "whatsapp_url"} <= set(row)
    items = w.get(A, "/team/mine").json()["items"]
    assert {i["name"]: i["open_leads"] for i in items} == {"Ravi": 1, "Sunil": 1, "Priya": 0, "Kiran More": 0}
    user = next(u for u in w.c("users").docs if u["phone"] == "+919899900011")
    assert user["first_name"] == "Kiran" and not user.get("studio_role")
    assert w.doc("invites", "+919899900011")["label"] == "agent team"


def test_adding_someone_who_has_an_account_changes_nothing_on_it_and_the_answer_does_not_tell(adding):
    w = adding
    uid = ObjectId()
    run(w.c("users").insert_one({"_id": uid, "phone": "+919899900022", "first_name": "Real", "last_name": "Name", "is_active": False,
                                 "studio_role": "presales"}))
    run(w.c("invites").insert_one({"_id": "+919899900022", "label": "team presales", "revoked": True}))
    before = dict(w.doc("users", uid))
    old = w.call(A, "POST", "/team/mine", {"phone": "9899900022", "name": ""}).json()
    new = w.call(A, "POST", "/team/mine", {"phone": "9899900033", "name": ""}).json()
    assert w.doc("users", uid) == before
    assert w.doc("invites", "+919899900022")["revoked"] is True        # the house revoked it: not the agent's to undo

    def shape(r):
        return {k: re.sub(r"\d{4,}|00\d\d", "N", str(v)) for k, v in r.items() if k not in ("user_id", "added_at")}
    assert shape(old) == shape(new) and "Real" not in json.dumps(old)
    assert old["code"] is None and new["code"] is None


def test_an_agent_cannot_add_their_own_number_a_bad_one_or_a_thirty_first_person(adding):
    w = adding
    assert w.call(A, "POST", "/team/mine", {"phone": PHONES[A], "name": "Me"}).status_code == 409
    assert w.call(A, "POST", "/team/mine", {"phone": "1234567890", "name": "X"}).status_code == 400
    for i in range(seats.MAX_TEAM - 3):
        run(w.c("team_members").insert_one(member(A, f"p{i}")))
    assert w.call(A, "POST", "/team/mine", {"phone": "9899900044", "name": "One more"}).status_code == 409
    assert not any(u["phone"] == "+919899900044" for u in w.c("users").docs)
    w.call(A, "PUT", f"/team/mine/{S2}/active", {"active": False})
    assert w.call(A, "POST", "/team/mine", {"phone": "9899900044", "name": "One more"}).status_code == 200
    assert w.call(A, "PUT", f"/team/mine/{S2}/active", {"active": True}).status_code == 409


def test_only_an_agent_at_their_own_desk_has_a_team(adding):
    w = adding
    for who, team in ((S1, None), (PRE, None), (PRE, A), (HOUSE, None)):
        assert w.get(who, "/team/mine", team).status_code == 403
        assert w.call(who, "POST", "/team/mine", {"phone": "9899900055", "name": "X"}, team).status_code == 403
        assert w.call(who, "PUT", f"/team/mine/{S2}/active", {"active": False}, team).status_code == 403
        assert w.call(who, "PUT", "/inbox/leads/L1/assign", {"user_id": S2}, team).status_code == 403
        assert w.call(who, "PUT", "/inbox/leads/L1/number/team", {"show": True}, team).status_code == 403
    assert w.call(B, "PUT", f"/team/mine/{S1}/active", {"active": False}).status_code == 404   # another agent's person


def test_a_removed_person_loses_that_chair_at_once_and_their_leads_go_back_to_the_agent(adding):
    w = adding
    run(w.c("invites").insert_one({"_id": PHONES[S1], "label": "agent team", "revoked": False}))
    w.show()
    assert w.get(S1, "/inbox/leads/L1").status_code == 200
    r = w.call(A, "PUT", f"/team/mine/{S1}/active", {"active": False})
    assert r.status_code == 200 and r.json()["active"] is False and r.json()["whatsapp_url"] is None
    for path in ("/inbox/leads", "/inbox/leads/L1", "/lead-desk/queue", "/conversations", "/team/me"):
        assert w.get(S1, path).status_code == 403 and w.get(S1, path, A).status_code == 403
    doc = w.doc("contacts", "L1")
    assert doc["agent_id"] == A and not any(f in doc for f in due.TEAM_FIELDS)
    assert w.doc("contacts", "L3")["assigned_to"] == S2
    assert w.doc("invites", PHONES[S1])["revoked"] is True and w.doc("users", ObjectId(S1))["is_active"] is True
    w.call(A, "PUT", f"/team/mine/{S1}/active", {"active": True})
    assert w.doc("invites", PHONES[S1])["revoked"] is False
    assert all(l["read_only"] for l in w.get(S1, "/inbox/leads").json()["leads"])   # back in the team, with nothing given to them yet


def test_switching_a_chair_off_leaves_sign_in_for_a_house_role_or_another_team(adding):
    w = adding
    run(w.c("team_members").insert_one(member(B, S1)))
    for uid in (S1, PRE):
        run(w.c("invites").insert_one({"_id": PHONES[uid], "label": "agent team", "revoked": False}))
        w.call(A, "PUT", f"/team/mine/{uid}/active", {"active": False})
        assert w.doc("invites", PHONES[uid])["revoked"] is False
    assert w.get(S1, "/inbox/leads", B).status_code == 200


def test_the_chairs_name_the_team_and_whose_leads_they_are(w):
    me = w.get(PRE, "/team/me").json()
    assert me["team"] == "own" and me["role"] == "presales" and me["sales_chair"] is False and me["runs_team"] is False
    assert me["chairs"] == [{"team": "own", "name": "Avasetu", "role": "presales"}, {"team": A, "name": "House Deal", "role": "sales"}]
    at_a = w.get(PRE, "/team/me", A).json()
    assert at_a["team"] == A and at_a["role"] == "sales" and at_a["sales_chair"] and at_a["can"]["assign_leads"] is False
    assert at_a["chairs"] == me["chairs"]
    only = w.get(S1, "/team/me").json()
    assert only["team"] == A and [c["team"] for c in only["chairs"]] == [A] and only["owner"] is False
    agent = w.get(A, "/team/me").json()
    assert agent["runs_team"] and agent["role"] == "agent" and agent["chairs"] == [{"team": "own", "name": "House Deal", "role": "agent"}]


def test_a_sales_person_goes_straight_into_studio_when_they_sign_in(w):
    class Otp:
        async def verify(self, phone, code):
            return phone

    class Users:
        async def get_by_phone(self, phone):
            d = next((u for u in w.c("users").docs if u["phone"] == phone), None)
            return d and SimpleNamespace(id=str(d["_id"]), studio_role=d.get("studio_role"), is_superuser=False, is_active=True, phone=phone,
                                         first_name=None, last_name=None, email="")

    async def token(user):
        return "t"
    svc = OnboardingService(w.db, Otp(), Users(), token, "https://x", lambda *a, **k: {})
    assert run(svc.verify_and_login(PHONES[S1], "1"))["staff"] is True
    assert run(svc.verify_and_login(PHONES[A], "1"))["staff"] is False   # an agent with a site
    run(w.c("team_members").update_one({"_id": seats.member_id(A, S1)}, {"$set": {"active": False}}))
    assert run(svc.verify_and_login(PHONES[S1], "1"))["staff"] is False


# ---- every route has an answer for a sales chair --------------------------------------------------------------------------------

# the routes a sales chair may use: each narrows what it reads and changes to the leads assigned to them. Anything else under these
# routers must refuse the chair. A new route fails this test until it is one or the other.
NARROWED = {
    "GET /team/me", "GET /inbox/leads/{lead_id}/nearby",
    "GET /inbox/reach", "GET /inbox/pipeline/columns",   # the columns are names only: no lead is in them
    "GET /inbox/leads", "POST /inbox/leads", "GET /inbox/pipeline", "PATCH /inbox/leads/{lead_id}/details", "GET /inbox/leads/{lead_id}", "PATCH /inbox/leads/{lead_id}",
    "GET /inbox/today", "GET /inbox/live", "POST /inbox/leads/{lead_id}/followup-draft",
    "GET /conversations", "GET /conversations/waiting", "GET /conversations/{tid}", "GET /conversations/{tid}/photo/{key}", "POST /conversations/{tid}/reply",
    "POST /conversations/{tid}/suggest", "GET /conversations/lead/{lead_id}", "POST /conversations/lead/{lead_id}/whatsapp",
    "GET /conversations/lead/{lead_id}/whatsapp", "POST /conversations/lead/{lead_id}/suggest",
    "POST /conversations/lead/{lead_id}/number/ask",
    "GET /lead-desk/queue", "GET /lead-desk/availability", "PUT /lead-desk/availability", "POST /lead-desk/{lead_id}/claim",
    "POST /lead-desk/{lead_id}/outcome", "POST /lead-desk/{lead_id}/send-materials", "POST /lead-desk/{lead_id}/done",
    "GET /buyer-mind/leads/{lead_id}", "POST /buyer-mind/leads/{lead_id}/think"}
HOUSE_TEAM = {"GET /team", "PUT /team/role", "POST /team/member", "PUT /team/member/{user_id}/active"}   # by the person's own admin role


def _asks(dep):
    return [d.call for d in dep.dependencies] + [c for d in dep.dependencies for c in _asks(d)]


def _routes():
    for r, prefix in ROUTERS + [(wa_router.router, "/whatsapp"), (dm_router.router, "/messenger"), (chat_routes.router, "/chat")]:
        for route in r.routes:
            for m in sorted(route.methods - {"HEAD", "OPTIONS"}):
                yield f"{m} {prefix}{route.path}", route


def test_every_route_about_leads_either_narrows_to_the_sales_persons_leads_or_refuses_them():
    loose, seen = [], set()
    for name, route in _routes():
        calls = _asks(route.dependant)
        if current_active_user not in calls or name in HOUSE_TEAM:
            continue   # public (webhooks, the site's chat) or the admin's own team screen
        seen.add(name)
        if name in NARROWED:
            assert seats.current_seat in calls and seats.whole_desk not in calls, name
        elif not ({seats.whole_desk, seats.runs_team} & set(calls)):
            loose.append(name)
    assert loose == []
    assert NARROWED <= seen, NARROWED - seen
    assert {"GET /whatsapp/conversations", "GET /messenger/conversations", "GET /chat/conversations"} <= seen


def _calls(lead_id, tid):
    """Every narrowed route about one lead or chat, with a body it accepts, but the look at a lead (GET /inbox/leads/{id})."""
    return [("GET", f"/inbox/leads/{lead_id}/nearby", None), ("PATCH", f"/inbox/leads/{lead_id}", {"stage": "contacted", "note": "Spoke to her"}),
            ("PATCH", f"/inbox/leads/{lead_id}", {"note": "mine now"}), EDIT(lead_id, {"name": "Taken"}), ("POST", f"/inbox/leads/{lead_id}/followup-draft", {}),
            ("GET", f"/conversations/lead/{lead_id}", None), ("GET", f"/conversations/lead/{lead_id}/whatsapp", None),
            ("POST", f"/conversations/lead/{lead_id}/suggest", {}), ("POST", f"/conversations/lead/{lead_id}/whatsapp", None),
            ("POST", f"/conversations/lead/{lead_id}/number/ask", {"note": "please"}), ("GET", f"/conversations/{tid}", None), ("GET", f"/conversations/{tid}/photo/abc", None),
            ("POST", f"/conversations/{tid}/reply", {"text": "hi"}), ("POST", f"/conversations/{tid}/suggest", {}),
            ("POST", f"/lead-desk/{lead_id}/claim", None), ("POST", f"/lead-desk/{lead_id}/outcome", {"outcome": "no_answer"}),
            ("POST", f"/lead-desk/{lead_id}/send-materials", None), ("POST", f"/lead-desk/{lead_id}/done", {"note": "sent"}),
            ("GET", f"/buyer-mind/leads/{lead_id}", None), ("POST", f"/buyer-mind/leads/{lead_id}/think", None)]


def EDIT(lead_id, body):
    return "PATCH", f"/inbox/leads/{lead_id}/details", body


@pytest.mark.parametrize("who,lead_id,digits", [(S1, "L2", "9876500002"), (S1, "L3", "9876500003"), (S1, "LB", "9876500004"), (SB, "L1", BUYER)])
def test_a_lead_that_is_not_theirs_can_not_be_worked_or_written_to(w, who, lead_id, digits):
    """Another colleague's lead, one nobody was given, another agent's lead: the answer is the one for a lead that is not there."""
    before = json.dumps([w.c(n).docs for n in ("contacts", "whatsapp_conversations", "lead_clocks")], default=str)
    raw, opaque = _enc("wa", f"P:91{digits}"), team_tid(lead_id, f"P:91{digits}")
    for tid in (raw, opaque):
        for (m, path, body), (_, none, _) in zip(_calls(lead_id, tid), _calls("NOPE", _enc("wa", "P:910000000000"))):
            r, gone = w.call(who, m, path, body), w.call(who, m, none, body)
            assert r.status_code == 404, (m, path, r.status_code, r.text)
            assert (r.status_code, r.text) == (gone.status_code, gone.text), path
    assert json.dumps([w.c(n).docs for n in ("contacts", "whatsapp_conversations", "lead_clocks")], default=str) == before
    assert not w.wa.texts and not w.wa.cards and not w.told.rows


def test_a_sales_person_sees_all_their_agents_leads_and_the_ones_not_theirs_without_a_number(w):
    """Owner, 25 Dec 2026: "House deal agent added sale, so sale should be shown house deal leads"."""
    for path in ("/inbox/leads", "/inbox/leads?passed=true"):
        rows = {l["id"]: l for l in w.get(S1, path).json()["leads"]}
        assert {k: l["read_only"] for k, l in rows.items()} == {"L1": False, "L2": True, "L3": True}   # never another agent's (LB)
        assert rows["L3"]["assigned"]["name"] == "Sunil" and rows["L2"]["assigned"] is None
    assert w.get(S1, "/inbox/pipeline").json() == w.get(A, "/inbox/pipeline").json()
    assert w.get(S1, "/inbox/reach").json() == w.get(A, "/inbox/reach").json()
    w.show()                                        # showing one number shows no other
    run(w.c("contacts").update_one({"_id": "L3"}, {"$set": {"number_shown_to": {"for": S2, "by": A, "at": NOW}}}))
    text = w.get(S1, "/inbox/leads").text
    for lead_id, digits in (("L2", "9876500002"), ("L3", "9876500003")):
        r = w.get(S1, f"/inbox/leads/{lead_id}")
        d = r.json()
        assert r.status_code == 200 and d["read_only"] and d["phone"] is None and d["phone_locked"] and d["other_phones"] == []
        assert d["number"] == {"hidden": True, "hidden_from": None, "buyer_asked": None, "request": None}
        for answer in (text, r.text):
            assert not leaks(answer, digits) and "9876500077" not in d["notes"].__repr__(), lead_id
    assert w.get(S1, "/inbox/leads/LB").status_code == 404 and w.get(SB, "/inbox/leads/L1").status_code == 404
    assert [l["read_only"] for l in w.get(A, "/inbox/leads").json()["leads"]] == [False] * 3
    assert not [d for d in w.c("number_log").docs if d.get("who") == S1 and d["lead_id"] != "L1"]


def test_what_waits_for_a_sales_person_is_only_from_the_leads_given_to_them(w):
    assert [t["lead_id"] for t in w.get(S1, "/conversations").json()["items"]] == ["L1"]
    assert [t["lead_id"] for t in w.get(S1, "/conversations/waiting").json()["items"]] == ["L1"]
    q = w.get(S1, "/lead-desk/queue").json()
    assert {r["lead_id"] for k in ("items", "waiting", "follow_ups") for r in q[k]} == {"L1"} and q["owner"] is False and "owes" not in q
    today = w.get(S1, "/inbox/today").text
    for other in ("L2", "L3", "LB", "9876500002", "9876500003", "9876500004"):
        assert other not in today + json.dumps(q) + w.get(S1, "/inbox/live").text
    assert {l["id"] for l in w.get(A, "/inbox/leads").json()["leads"]} == {"L1", "L2", "L3"}   # the agent still sees them all


def test_live_visits_are_of_their_own_leads_only(w):
    for anon, lid in (("anon-aaaa1", "L1"), ("anon-bbbb2", "L3"), ("anon-cccc3", None)):
        run(w.c("events").insert_one({"agent_id": A, "anon_id": anon, "contact_id": lid, "type": VIEW, "path": f"/p-{anon}",
                                               "ts": NOW - timedelta(minutes=2)}))
    text = w.get(S1, "/inbox/live").text
    assert "L1" in text and "L3" in w.get(A, "/inbox/live").text and "L3" not in text
    assert "/p-anon-cccc3" in w.get(A, "/inbox/live").text
    assert "anon-bbbb2" not in text and "anon-cccc3" not in text


def test_what_belongs_to_the_whole_account_is_refused_to_a_sales_chair(w):
    for m, path, body in [("POST", "/inbox/leads/import", {"rows": []}), ("GET", "/inbox/origins", None), ("GET", "/lead-board", None),
                          ("GET", "/lead-board/partners", None), ("GET", "/coverage", None), ("GET", "/lead-desk/overview", None),
                          ("GET", "/lead-desk/summary", None), ("POST", "/lead-desk/L1/pass", {}), ("POST", "/lead-desk/L1/take-over", None),
                          ("POST", "/lead-desk/reassign", {"lead_ids": ["L1"], "to": B}), ("GET", "/conversations/agents", None),
                          ("GET", "/conversations/passed", None), ("GET", "/conversations/routes", None), ("GET", "/conversations/numbers", None),
                          ("GET", "/conversations/lead/L1/number", None), ("POST", "/conversations/lead/L1/number/approve", {}),
                          ("POST", "/conversations/lead/L1/pass", {"agent_id": B}), ("GET", "/conversations/lead/L1/handover", None),
                          ("POST", "/lead-board/x/ask", {}), ("PUT", "/coverage/rules/area/x", {"mode": "presales"})]:
        for who, team in ((S1, None), (PRE, A)):   # presales at the house has these; in an agent's chair they do not
            r = w.call(who, m, path, body, team)
            assert r.status_code == 403, (who, m, path, r.status_code)


def test_root_presales_switches_chairs_and_carries_no_house_power_into_the_agents(w):
    run(w.c("contacts").insert_one(lead("H1", HOUSE, phone="+919876500005")))
    run(w.c("contacts").update_one({"_id": "L3"}, {"$set": {"assigned_to": PRE}}))
    assert [l["id"] for l in w.get(PRE, "/inbox/leads").json()["leads"]] == ["H1"]
    assert [(l["id"], l["read_only"]) for l in w.get(PRE, "/inbox/leads", A).json()["leads"]] == [("L1", True), ("L2", True), ("L3", False)]
    assert w.get(PRE, "/inbox/leads/H1", A).status_code == 404 and w.get(PRE, "/inbox/leads/H1").status_code == 200
    assert w.get(PRE, "/inbox/leads/L3").status_code == 404                 # an agent's own buyer is not the house's to open
    seen = w.get(PRE, "/inbox/leads/L3", A).json()
    assert seen["phone"] is None and seen["phone_locked"]
    q = w.get(PRE, "/lead-desk/queue", A).json()
    assert q["owner"] is False and {r["lead_id"] for k in ("items", "waiting", "follow_ups") for r in q[k]} == {"L3"}
    assert w.get(PRE, "/inbox/leads", B).status_code == 403                 # a team they are not in


def test_an_agents_own_buyers_are_not_shown_to_root_presales_and_the_ones_the_house_gave_out_are(w):
    run(w.c("contacts").update_one({"_id": "L2"}, {"$set": {"passed_by": HOUSE, "passed_to": A, "passed_at": NOW}}))
    run(w.c("contacts").update_one({"_id": "LB"}, {"$set": {"watched_by": HOUSE, "agent_wa_at": NOW}}))   # an enquiry on B's own site

    def on_lists(who):
        q = w.get(who, "/lead-desk/queue").json()
        return ({r["lead_id"] for k in ("items", "waiting", "follow_ups") for r in q[k]}, {r["lead_id"] for r in w.get(who, "/conversations/waiting").json()["items"]},
                {r["lead_id"] for r in w.get(who, "/conversations/passed").json()["items"]}, w.get(who, "/inbox/leads/LB").status_code, w.get(who, "/inbox/leads/LB/nearby").status_code,
                {r["lead_id"] for r in w.get(who, "/lead-desk/overview").json()["overdue"]} <= {"L2"})
    assert on_lists(PRE) == ({"L2"}, {"L2"}, {"L2"}, 404, 404, True)
    for path, body in (("claim", None), ("done", {"note": "x"}), ("send-materials", None)):
        assert w.call(PRE, "POST", f"/lead-desk/L1/{path}", body).status_code == 404
    everyone = {"L1", "L2", "L3", "LB"}
    assert on_lists(HOUSE)[:5] == (everyone, everyone, {"L2", "LB"}, 200, 200)      # the owner oversees them all, as before


# ---- assigning ----------------------------------------------------------------------------------------------------------------

def test_the_agent_gives_a_lead_to_their_sales_person_who_hears_of_it_in_the_right_chair(w):
    r = w.call(A, "PUT", "/inbox/leads/L2/assign", {"user_id": S1})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["assigned"]["id"] == S1 and d["assigned"]["name"] == "Ravi" and d["number_shown_to_assigned"] is False
    assert d["notes"][-1]["text"] == "Assigned to Ravi" and d["phone"] == "+919876500002"   # the lead stays the agent's
    [(to, kind, text, ref)] = w.told.rows
    assert (to, kind) == (S1, "lead_assigned") and ref["screen"] == f"/studio/leads/L2?team={A}" and not leaks(text + json.dumps(ref), "9876500002")
    assert w.get(S1, "/inbox/leads/L2").status_code == 200
    w.call(A, "PUT", "/inbox/leads/L2/assign", {"user_id": S1})             # again: nothing to do, nobody told twice
    assert len(w.told.rows) == 1 and len(w.doc("contacts", "L2")["notes"]) == 2


def test_a_lead_goes_only_to_someone_switched_on_in_the_agents_own_team(w):
    run(w.c("team_members").update_one({"_id": seats.member_id(A, S2)}, {"$set": {"active": False}}))
    for to in (SB, B, A, S2, "nobody"):
        assert w.call(A, "PUT", "/inbox/leads/L2/assign", {"user_id": to}).status_code == 422
    assert w.call(A, "PUT", "/inbox/leads/LB/assign", {"user_id": S1}).status_code == 404
    assert "assigned_to" not in w.doc("contacts", "L2") and not w.told.rows


def test_giving_a_lead_to_someone_else_hides_its_number_again_and_the_first_person_loses_it(w):
    w.show()
    assert w.call(A, "PUT", "/inbox/leads/L1/assign", {"user_id": S2}).json()["number_shown_to_assigned"] is False
    lost = w.get(S1, "/inbox/leads/L1")
    assert lost.json()["read_only"] and lost.json()["phone"] is None and not leaks(lost.text)
    assert w.call(S1, "PATCH", "/inbox/leads/L1", {"note": "still mine"}).status_code == 404
    assert w.get(S2, "/inbox/leads/L1").json()["phone"] is None
    d = w.call(A, "PUT", "/inbox/leads/L1/assign", {"user_id": None}).json()
    assert d["assigned"] is None and d["notes"][-1]["text"] == "Taken back from Sunil"
    assert [f for f in due.TEAM_FIELDS if f in w.doc("contacts", "L1")] == ["kept_by_agent"]   # so their areas do not hand it out again
    w.call(A, "PUT", "/inbox/leads/L1/assign", {"user_id": S1})             # back with the first: shown before does not count
    seen = w.get(S1, "/inbox/leads/L1").json()
    assert seen["phone"] is None and seen["number"]["request"] is None


@pytest.mark.parametrize("move", ["take_back", "hand_back", "take_over", "clock", "pass"])
def test_a_lead_that_changes_account_leaves_the_sales_person(w, move):
    run(w.c("contacts").update_one({"_id": "L1"}, {"$set": {"passed_by": HOUSE, "passed_to": A, "passed_at": NOW - timedelta(hours=2)}}))
    w.show()
    if move == "take_back":
        run(w.inbox.take_back(HOUSE, "L1", HOUSE, "x"))
    elif move == "hand_back":
        run(w.desk.hand_back(A, "L1", "busy"))
    elif move == "take_over":
        run(w.desk.take_over(HOUSE, "L1"))
    elif move == "clock":
        run(w.desk._reassign(w.doc("contacts", "L1"), w.doc("lead_clocks", "L1"), NOW, "time ran out", "31 minutes"))
    else:
        run(w.inbox._move_lead("L1", A, B, "", NOW))
    doc = w.doc("contacts", "L1")
    assert doc["agent_id"] == (B if move == "pass" else HOUSE) and not any(f in doc for f in due.TEAM_FIELDS)
    assert w.get(S1, "/inbox/leads/L1").status_code == 404 and w.get(S1, "/conversations").json()["items"] == []


def test_merging_two_leads_keeps_who_works_it_and_hides_the_number_again(w):
    w.show()
    r = w.call(A, "POST", "/inbox/leads/L1/merge", {"other_id": "L2"})
    assert r.status_code == 200, r.text
    doc = w.doc("contacts", "L1") or w.doc("contacts", "L2")
    assert "number_shown_to" not in doc
    if doc.get("assigned_to"):
        assert w.get(S1, f"/inbox/leads/{doc['_id']}").json()["phone"] is None


def test_a_buyer_a_sales_person_adds_by_hand_is_theirs_and_a_colleagues_number_says_nothing(w):
    r = w.call(S1, "POST", "/inbox/leads", {"name": "Walk in", "phone": "9876511111", "consent": True})
    assert r.status_code == 200, r.text
    doc = w.doc("contacts", r.json()["id"])
    assert doc["agent_id"] == A and doc["assigned_to"] == S1 and doc["assigned_by"] == S1
    before = json.dumps(w.c("contacts").docs, default=str)
    r = w.call(S1, "POST", "/inbox/leads", {"name": "Fishing", "phone": "9876500003", "consent": True})
    assert r.status_code == 409 and "L3" not in r.text and "Namrata" not in r.text
    assert json.dumps(w.c("contacts").docs, default=str) == before
    assert w.call(A, "POST", "/inbox/leads", {"name": "Mine", "phone": "9876522222", "consent": True}).status_code == 200
    assert not w.c("contacts").docs[-1].get("assigned_to")


# ---- the number ----------------------------------------------------------------------------------------------------------------

def _all_a_sales_person_reads(w, who=S1, lead_id="L1"):
    """Every answer a sales person can get about their lead, by route."""
    run(w.c("events").insert_one({"agent_id": A, "anon_id": "anon-aaaa1", "contact_id": lead_id, "type": VIEW, "path": "/p",
                                  "ts": NOW - timedelta(minutes=2)}))
    run(w.c("chat_sessions").insert_one({"_id": "sess-one-0001", "agent_slug": "house-deal", "updated_at": NOW, "said": 1,
                                         "data": {"phone": "+91" + BUYER, "name": BUYER},
                                         "messages": [{"role": "user", "text": f"I am on {BUYER}", "ts": NOW}]}))
    out = {}
    for path in ("/inbox/leads", "/inbox/pipeline", f"/inbox/leads/{lead_id}", "/inbox/today", "/inbox/live", "/conversations",
                 "/conversations/waiting", f"/conversations/lead/{lead_id}", "/lead-desk/queue", f"/buyer-mind/leads/{lead_id}", "/team/me",
                 f"/inbox/leads/{lead_id}/nearby"):
        r = w.get(who, path)
        assert r.status_code == 200, (path, r.text)
        out[path] = r.text
    tid = json.loads(out["/conversations"])["items"][0]["id"]
    for m, path, body in [("GET", f"/conversations/{tid}", None),
                          ("POST", f"/conversations/{tid}/reply", {"text": "Hello"}),
                          ("POST", f"/conversations/{tid}/suggest", {}), ("GET", f"/conversations/lead/{lead_id}/whatsapp", None),
                          ("POST", f"/conversations/lead/{lead_id}/suggest", {}), ("POST", f"/conversations/lead/{lead_id}/suggest", {"draft": "Hi", "steer": "visit"}),
                          ("POST", f"/conversations/lead/{lead_id}/whatsapp", None),
                          ("POST", f"/inbox/leads/{lead_id}/followup-draft", {}), ("POST", f"/lead-desk/{lead_id}/claim", None),
                          ("POST", f"/lead-desk/{lead_id}/outcome", {"outcome": "no_answer"}), ("POST", f"/lead-desk/{lead_id}/done", {"note": "sent plans"}),
                          ("PATCH", f"/inbox/leads/{lead_id}", {"note": "asked for plans"}), EDIT(lead_id, {"phone": "9876512345"}),
                          ("POST", f"/conversations/lead/{lead_id}/number/ask", {"note": "wants a call"})]:
        r = w.call(who, m, path, body)
        assert r.status_code < 500, (path, r.text)
        out[f"{m} {path} {json.dumps(body)}"] = r.text
    return out


def test_no_answer_a_sales_person_gets_holds_the_number_until_the_agent_shows_it(w):
    for path, text in _all_a_sales_person_reads(w).items():
        assert not leaks(text), (path, leaks(text), text[:600])
        assert "9876500077" not in text, path      # nor the buyer's other number
        assert "tel:" not in text, path


def _hide_from_the_agent(w, lead_id="L1", assigned=None):
    doc = w.doc("contacts", lead_id)
    doc["phone_locked"], doc["passed_by"] = {"for": A, "at": NOW}, HOUSE
    if not assigned:
        doc.pop("assigned_to", None)
    return doc


def test_no_answer_an_agent_gets_holds_a_number_that_is_hidden_from_them(w):
    _hide_from_the_agent(w)
    for lid in ("L2", "L3"):   # the agent's own buyers show their numbers: the one chat to read is the hidden one's
        w.c("whatsapp_conversations").docs[:] = [d for d in w.c("whatsapp_conversations").docs if d["lead_id"] != lid]
    for path, text in _all_a_sales_person_reads(w, who=A).items():
        assert not leaks(text), (path, leaks(text), text[:600])


def test_an_agent_opens_a_hidden_buyers_chat_by_an_id_without_the_number_and_not_by_the_number(w):
    doc = _hide_from_the_agent(w)
    raw = _enc("wa", f"P:91{BUYER}")
    row = next(r for r in w.get(A, "/conversations").json()["items"] if r["lead_id"] == "L1" and r["channel"] == "whatsapp")
    assert w.get(A, f"/conversations/{raw}").status_code == 404          # else trying numbers would tell which one is right
    assert w.get(A, f"/conversations/{row['id']}").json()["id"] == row["id"]
    assert w.call(A, "POST", f"/conversations/{row['id']}/reply", {"text": "Hello"}).status_code == 200
    assert w.get(HOUSE, f"/conversations/{row['id']}").status_code == 404
    doc.pop("phone_locked")                                               # approved: the page they have open keeps working
    assert w.get(A, f"/conversations/{row['id']}").status_code == 200 and w.get(A, f"/conversations/{raw}").status_code == 200


def test_a_chat_not_tied_to_its_lead_yet_is_hidden_from_the_agent_too(w):
    _hide_from_the_agent(w)
    w.doc("whatsapp_conversations", f"P:91{BUYER}").pop("lead_id")
    w.doc("lead_waits", f"wa:P:91{BUYER}").pop("lead_id")
    for path in ("/conversations", "/conversations/waiting"):
        assert not leaks(w.get(A, path).text), path


def test_alerts_to_an_agent_leave_out_a_hidden_number_and_the_chat_id_that_holds_it(w):
    _hide_from_the_agent(w)
    ref = {"lead_id": "L1", "conversation_id": f"P:91{BUYER}"}
    to, text, sent = run(numbers.worker_alert(w.db, A, f"{BUYER} asked for a visit", ref))
    assert to == A and sent["lead_id"] == "L1" and not leaks(json.dumps([text, sent]))
    run(waiting.run(w.db, w.inbox, HOUSE, NOW, w.told))
    mine = [c for c in w.told.to(A) if "L1" in json.dumps(c, default=str)]
    assert mine and not leaks(json.dumps(mine, default=str))


def test_an_alert_saved_before_the_number_was_hidden_no_longer_says_it(w):
    old = {"lead_id": "L1", "conversation_id": f"P:91{BUYER}", "screen": f"/studio/inbox/{_enc('wa', 'P:91' + BUYER)}"}
    run(notify(w.db, A, "buyer_waiting", f"Nam {BUYER} is waiting", old, NOW))
    svc = NotificationService(w.db, now=lambda: NOW)
    assert leaks(json.dumps(run(svc.list(A)), default=str))
    _hide_from_the_agent(w)
    listed = run(svc.list(A))
    assert not leaks(json.dumps(listed, default=str)) and listed["items"][0]["ref"]["screen"] == "/studio/leads/L1"
    assert not leaks(json.dumps(run(svc.mark_read(A, listed["items"][0]["id"])), default=str))


def test_once_the_agent_shows_it_the_number_is_on_the_lead_and_only_for_that_person(w):
    d = w.show().json()
    assert d["number_shown_to_assigned"] is True and w.doc("contacts", "L1")["number_shown_to"] == {"for": S1, "by": A, "at": NOW}
    seen = w.get(S1, "/inbox/leads/L1").json()
    assert seen["phone"] == "+91" + BUYER and seen["phone_locked"] is False
    row = w.get(S1, "/lead-desk/queue").json()["items"][0]
    assert row["tel"] == f"tel:+91{BUYER}" and BUYER in row["whatsapp_url"]
    assert w.call(S1, "POST", "/inbox/leads/L1/followup-draft", {}).status_code == 200
    assert w.told.to(S1)[-1][1] == "number_decided" and w.told.to(S1)[-1][3]["screen"].endswith(f"?team={A}")
    assert w.show(False).json()["number_shown_to_assigned"] is False
    assert not leaks(w.get(S1, "/inbox/leads/L1").text)


def test_the_agent_can_show_only_a_number_they_see_and_hiding_it_from_them_hides_it_from_their_person(w):
    run(w.c("contacts").update_one({"_id": "L1"}, {"$set": {"passed_by": HOUSE, "passed_to": A, "phone_locked": {"for": A, "at": NOW}}}))
    assert w.show().status_code == 409 and "number_shown_to" not in w.doc("contacts", "L1")
    assert w.call(PRE, "POST", "/conversations/lead/L1/number/approve", {}).status_code == 200    # the house shows it to the agent
    assert w.get(S1, "/inbox/leads/L1").json()["phone"] is None                                   # which does not show it to the person
    assert w.show().status_code == 200 and w.get(S1, "/inbox/leads/L1").json()["phone"]
    assert w.call(PRE, "POST", "/conversations/lead/L1/number/hide", {}).status_code == 200
    assert w.get(S1, "/inbox/leads/L1").json()["phone"] is None and w.get(A, "/inbox/leads/L1").json()["phone"] is None
    w.call(PRE, "POST", "/conversations/lead/L1/number/approve", {})
    assert w.get(S1, "/inbox/leads/L1").json()["phone"] is None                                   # shown to the agent again, not to them
    assert w.show(lead_id="L2").status_code == 409                                                # nobody works it


def test_a_sales_person_asks_their_agent_and_the_house_does_not_hear_of_it(w):
    r = w.call(S1, "POST", "/conversations/lead/L1/number/ask", {"note": f"she wants a call on {BUYER}"})
    assert r.status_code == 200, r.text
    [(to, kind, text, ref)] = w.told.rows
    assert (to, kind) == (A, "number_asked") and text.startswith("Ravi asked for Namrata's number") and not leaks(text)
    assert w.get(PRE, "/conversations/numbers").json()["items"] == []
    assert w.get(S1, "/inbox/leads/L1").json()["number"]["request"]["status"] == "waiting"
    agents = w.get(A, "/inbox/leads/L1").json()["number"]
    assert agents["hidden"] is False and agents["request"]["status"] == "waiting" and agents["request"]["asked_by"] == S1
    assert agents["request"]["asked_at"] and agents["request"]["note"]
    w.show()
    assert w.get(S1, "/inbox/leads/L1").json()["number"]["request"]["status"] == "approved"
    assert (w.get(A, "/inbox/leads/L1").json()["number"]["request"] or {}).get("status") != "waiting"
    assert w.call(S1, "POST", "/conversations/lead/L1/number/ask", {}).status_code == 409         # they see it already


def test_the_record_of_who_saw_a_number_names_the_person_not_the_account(w):
    w.get(S1, "/inbox/leads/L1")
    assert not [r for r in w.c(numbers.LOG).docs if S1 in json.dumps(r, default=str) and "shown" in json.dumps(r, default=str)]
    w.show()
    w.get(S1, "/inbox/leads/L1")
    assert any(r.get("who") == S1 for r in w.c(numbers.LOG).docs)


def test_a_sales_person_cannot_read_the_number_back_by_changing_it_or_log_a_call_before_they_see_it(w):
    assert w.call(S1, *EDIT("L1", {"phone": "9876512345"})).status_code == 403
    assert w.call(S1, "POST", "/lead-desk/L1/outcome", {"outcome": "no_answer"}).status_code == 409
    assert w.doc("contacts", "L1")["phone"] == "+91" + BUYER


def test_a_guess_of_the_number_is_not_confirmed_by_a_thread_id(w):
    """The Inbox's own ids are the number in base64; a sales person's are not, and the first kind is refused to them."""
    assert w.get(S1, f"/conversations/{_enc('wa', 'P:91' + BUYER)}").status_code == 404
    tid = w.get(S1, "/conversations").json()["items"][0]["id"]
    assert w.get(S1, f"/conversations/{tid}").json()["lead_id"] == "L1"
    assert w.get(S2, f"/conversations/{tid}").status_code == 404 and w.get(SB, f"/conversations/{tid}").status_code == 404
    assert w.get(A, f"/conversations/{_enc('wa', 'P:91' + BUYER)}").status_code == 200


def test_a_website_chat_opens_through_its_lead_only(w):
    for sid, phone in (("sess-one-0001", "+91" + BUYER), ("sess-two-0002", "+919876500003"), ("sess-three-03", None)):
        run(w.c("chat_sessions").insert_one({"_id": sid, "agent_slug": "house-deal", "updated_at": NOW, "said": 1, "data": {"phone": phone} if phone else {},
                                             "messages": [{"role": "user", "text": f"I am on {phone or 'the site'}", "ts": NOW}]}))
    rows = [r for r in w.get(S1, "/conversations").json()["items"] if r["channel"] == "website"]
    assert [r["lead_id"] for r in rows] == ["L1"] and not leaks(json.dumps(rows))
    assert w.get(S1, f"/conversations/{rows[0]['id']}").status_code == 200
    for sid in ("sess-two-0002", "sess-three-03"):
        assert w.get(S1, f"/conversations/{_enc('web', sid)}").status_code == 404


def test_rows_say_who_has_the_lead_the_next_follow_up_and_the_last_note(w):
    rows = {l["id"]: l for l in w.get(A, "/inbox/leads").json()["leads"]}
    assert rows["L1"]["assigned"]["name"] == "Ravi" and rows["L2"]["assigned"] is None
    assert rows["L1"]["follow_up"]["overdue"] is True and BUYER in rows["L1"]["last_note"]["text"]
    mine = w.get(S1, "/inbox/leads").json()["leads"][0]
    assert "[number hidden]" in mine["last_note"]["text"] and mine["last_note"]["by_name"] == "House Deal"
    assert mine["assigned"]["id"] == S1 and mine["number_shown_to_assigned"] is False


def test_a_no_ends_the_request_and_a_number_hidden_from_the_agent_stays_hidden_for_them(w):
    w.call(S1, "POST", "/conversations/lead/L1/number/ask", {})
    assert (w.show(False).json()["number"]["request"] or {}).get("status") != "waiting"
    assert w.get(S1, "/inbox/leads/L1").json()["number"]["request"]["status"] == "declined"
    run(w.c("contacts").update_one({"_id": "L1"}, {"$set": {"passed_by": HOUSE, "passed_to": A, "phone_locked": {"for": A, "at": NOW}}}))
    w.call(S1, "POST", "/conversations/lead/L1/number/ask", {})
    n = w.get(A, "/inbox/leads/L1").json()["number"]
    assert n["hidden"] is True and n["request"]["asked_by"] == S1
    w.call(A, "POST", "/conversations/lead/L1/number/ask", {"note": "for my team"})     # the agent's own question to the house
    n = w.get(A, "/inbox/leads/L1").json()["number"]
    assert n["request"]["asked_by"] == A and n["team_request"]["asked_by"] == S1


# ---- who is told ---------------------------------------------------------------------------------------------------------------

def test_the_person_working_a_lead_is_its_sales_person_else_the_account():
    assert due.worker_of({"agent_id": A}) == A and due.worker_of({"agent_id": A, "assigned_to": S1}) == S1
    assert due.lead_screen({"_id": "L1", "agent_id": A}) == "/studio/leads/L1"
    assert due.lead_screen({"_id": "L1", "agent_id": A, "assigned_to": S1}, "/studio/act") == f"/studio/act?team={A}"


def _their_alerts_are_safe(w, kinds, agent_hears=()):
    rows = w.told.to(S1)
    assert {k for _, k, _, _ in rows} >= set(kinds), w.told.rows
    for _, kind, text, ref in rows:
        assert not leaks(text + json.dumps(ref, default=str)), (kind, text, ref)
        assert f"team={A}" in ref["screen"] and ref["team"] == A, (kind, ref)
    assert {r[1] for r in w.told.to(A) if r[1] in kinds and r[3]["lead_id"] == "L1"} == set(agent_hears)
    for to, *words in w.wa.cards + w.wa.texts:
        if to == PHONES[S1][1:]:
            assert not leaks(json.dumps(words, default=str)), words


def test_the_clock_reminds_the_sales_person_on_studio_and_on_the_number_they_sign_in_with(w):
    l, clock = w.doc("contacts", "L1"), w.doc("lead_clocks", "L1")
    run(w.desk._alert(l, clock, NOW))
    run(w.desk._take(l, clock, "remind", NOW))
    _their_alerts_are_safe(w, {"hot_lead", "lead_remind"})
    assert PHONES[S1][1:] in [c[0] for c in w.wa.cards]
    assert clock["agent_id"] == A          # the clock stays on the account
    w.wa.cards.clear()
    run(w.c("whatsapp_conversations").insert_one({"_id": f"P:{PHONES[S1][1:]}", "wa_id": PHONES[S1][1:], "last_inbound_at": NOW}))
    run(w.desk._whatsapp(S1, l, f"Call {BUYER} now", NOW))
    assert f"/studio/act?team={A}" in w.wa.texts[-1][1] and not leaks(w.wa.texts[-1][1])


def test_a_follow_up_time_rings_for_the_sales_person_in_the_right_chair(w):
    r = w.call(S1, "PATCH", "/inbox/leads/L1", {"reminder_at": (NOW + timedelta(hours=1)).isoformat() + "Z"})
    assert r.status_code == 200 and r.json()["reminder_at"] and not leaks(r.text)
    assert w.call(S1, "PATCH", "/inbox/leads/L3", {"reminder_at": (NOW + timedelta(hours=1)).isoformat() + "Z"}).status_code == 404
    assert run(reminders.ring_due(w.db, NOW + timedelta(hours=1), w.told))["rung"] == 1
    _their_alerts_are_safe(w, {reminders.KIND})


def test_the_visit_reminder_goes_to_the_sales_person(w):
    run(w.c("lead_clocks").update_one({"_id": "L1"}, {"$set": {"visit": {"at": NOW + timedelta(hours=24), "project": "Estrella", "reminded_at": None}}}))
    assert run(w.desk._visit_reminders(NOW)) == 1
    _their_alerts_are_safe(w, {"visit_tomorrow"})


def test_a_waiting_buyer_is_the_sales_persons_to_answer(w):
    w.c("lead_waits").docs.clear()
    run(waiting.run(w.db, w.inbox, HOUSE, NOW, notify=w.told))
    _their_alerts_are_safe(w, {waiting.ALERT_KIND, waiting.ESCALATED_KIND}, agent_hears={waiting.ESCALATED_KIND})
    assert w.told.to(HOUSE) and w.told.to(SB)      # B's lead went to B's person, who has it
    # the agent hears nothing at first, and hears it once their person has left the buyer waiting (docs/plan/agent-teams.md)
    assert [r[1] for r in w.told.to(B)] == [waiting.ESCALATED_KIND]


def test_the_agents_alert_about_a_buyer_left_waiting_keeps_a_number_hidden_from_them(w):
    w.c("lead_waits").docs.clear()
    run(w.c("contacts").update_one({"_id": "L1"}, {"$set": {"phone_locked": {"for": A}}}))
    run(waiting.run(w.db, w.inbox, HOUSE, NOW, notify=w.told))
    mine = [r for r in w.told.to(A) if r[1] == waiting.ESCALATED_KIND and r[3]["lead_id"] == "L1"]
    assert len(mine) == 1 and not leaks(mine[0][2] + json.dumps(mine[0][3])) and mine[0][3]["screen"] == "/studio/leads/L1"


def test_booked_calls_and_visits_remind_the_sales_person(w):
    run(w.c("contacts").update_one({"_id": "L1"}, {"$set": {
        "callback_at": NOW + timedelta(minutes=5), "callback_end": NOW + timedelta(minutes=35),
        "visit_request": {"start": NOW + timedelta(hours=1), "end": NOW + timedelta(hours=2), "project": "Estrella"}}}))
    w.inbox.whatsapp = w.wa
    out = {"reminded": 0, "missed": 0, "visits": 0, "feedback": 0, "promised": 0, "late": 0, "delivered": 0}
    run(appointments._calls(w.db, w.inbox, HOUSE, NOW, w.told, out))
    _their_alerts_are_safe(w, {appointments.CALL_DUE})
    assert out["reminded"] == 1 and PHONES[S1][1:] in [c[0] for c in w.wa.cards]


def test_a_lead_nobody_reached_is_told_to_its_sales_person(w):
    w.c("whatsapp_conversations").docs.clear()
    run(followups.waiting_alerts(w.db, NOW + timedelta(days=1), notify=w.told))
    _their_alerts_are_safe(w, {followups.ALERT_KIND})
    assert [r[3]["lead_id"] for r in w.told.to(A)] == ["L2"]


def test_what_the_buyer_writes_on_whatsapp_is_told_to_the_sales_person_without_the_number(w, monkeypatch):
    from app.modules.notifications import service as notifications
    monkeypatch.setattr(notifications, "notify", w.told)
    run(wa_adapters.notify(w.db, A, "whatsapp_reply", f"Nam replied: \"call {BUYER}\"",
                           {"conversation_id": f"P:91{BUYER}", "screen": "/studio/inbox", "lead_id": "L1"}, NOW))
    _their_alerts_are_safe(w, {"whatsapp_reply"})
    run(wa_adapters.notify(w.db, A, "whatsapp_reply", "x", {"conversation_id": "c", "lead_id": "L2"}, NOW))
    assert w.told.rows[-1][0] == A and w.told.rows[-1][3] == {"conversation_id": "c", "lead_id": "L2"}   # nobody was given this one
    run(wa_adapters.notify(w.db, HOUSE, "x", "x", {"lead_id": "L1"}, NOW))
    assert w.told.rows[-1][0] == HOUSE     # an alert for the house stays the house's


def test_the_pass_card_with_a_hidden_number_has_it_in_no_line():
    card = handover.card(lead("L1"), None, [{"thread": [{"from": "them", "text": f"please call {BUYER}"}]}], hide_phone=True)
    assert not leaks(json.dumps(card)) and not leaks(json.dumps(handover.template_params(card)))
    assert leaks(json.dumps(handover.card(lead("L1"), None)))


def test_a_call_their_sales_person_logged_counts_as_the_agents_report(w):
    from app.modules.inbox import promises
    base = {"agent_id": A, "passed_at": NOW - timedelta(days=1), "calls": [{"ts": NOW, "by": S1, "outcome": "answered"}]}
    assert promises.agent_reported({**base, "assigned_to": S1}) and not promises.agent_reported(base)


def test_no_person_is_left_working_leads_after_the_team_empties(w):
    assert run(assigning.open_counts(w.db, A)) == {S1: 1, S2: 1}
    assert run(assigning.unassign_person(w.db, A, S1, A, NOW)) == 1
    assert run(assigning.open_counts(w.db, A)) == {S2: 1} and w.doc("contacts", "LB")["assigned_to"] == SB


def test_an_invite_the_house_gave_is_not_ended_by_an_agent(w):
    inv = InviteService(w.db, "k")
    run(w.c("invites").insert_one({"_id": "+919899911111", "label": "team presales", "revoked": False}))
    run(inv.end_for_team("+919899911111"))
    assert w.doc("invites", "+919899911111")["revoked"] is False


def test_a_person_with_no_chair_is_refused_not_given_an_empty_agents_desk(w):
    run(w.c("team_members").update_one({"_id": seats.member_id(B, SB)}, {"$set": {"active": False}}))
    with pytest.raises(HTTPException) as e:
        run(seats.resolve(w.db, SimpleNamespace(id=SB, studio_role=None, is_superuser=False)))
    assert e.value.status_code == 403
