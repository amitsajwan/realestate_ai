"""Leads that go to an agent's sales person by area, and moving a lead from one agent to another (owner, 25 Dec 2026: "when agent create a
sales, it should select areas that sale will handle, then by default it will go to that sales ... similarly pre-sales can move a lead
from one agent to another"). The world is test_agent_teams': agent A (House Deal) with S1 (Ravi) and S2 (Sunil), agent B, presales."""
from datetime import timedelta

import pytest

from app.modules.inbox.service import InboxError
from app.modules.onboarding import seats

from .test_agent_teams import A, B, HOUSE, NOW, PRE, S1, S2, SB, leaks, lead, run, w  # noqa: F401  (w is the fixture)

LATER = NOW + timedelta(minutes=5)


def handles(w, person, areas, open_too=False, team=A):
    run(seats.set_areas(w.db, team, person, areas, open_too, team, NOW))


def comes_in(w, lead_id, places=("Wagholi",), account=A, **kw):
    over = {"created_at": LATER, "requirement": {"bhk": 2, "localities": list(places)}, "phone": f"+9198765100{len(w.c('contacts').docs):02d}", **kw}
    run(w.c("contacts").insert_one({**lead(lead_id, account), **over}))


def give(w):
    return run(w.leads.assign_by_area())


def has(w, lead_id):
    return w.doc("contacts", lead_id).get("assigned_to")


def test_a_new_lead_goes_to_the_sales_person_who_handles_its_area_and_they_hear_of_it(w):
    handles(w, S1, ["wagholi"])
    comes_in(w, "N1")
    comes_in(w, "N2", ["Baner"])
    comes_in(w, "N3", [])
    assert give(w) == 1
    assert (has(w, "N1"), has(w, "N2"), has(w, "N3")) == (S1, None, None)     # an area nobody handles, or not known: the agent's
    assert w.doc("contacts", "N1")["notes"][-1]["text"] == "Assigned to Ravi, who handles Wagholi"
    [(to, kind, text, ref)] = w.told.rows
    assert (to, kind) == (S1, "lead_assigned") and ref["screen"] == f"/studio/leads/N1?team={A}" and not leaks(text, "98765100")
    assert w.get(S1, "/inbox/leads/N1").json()["read_only"] is False and w.get(S1, "/inbox/leads/N1").json()["phone"] is None
    assert give(w) == 0 and len(w.told.rows) == 1


def test_leads_from_before_stay_unless_the_agent_asks_for_them_too(w):
    handles(w, S1, ["wagholi"])
    assert give(w) == 0 and has(w, "L2") is None
    handles(w, S1, ["wagholi"], open_too=True)
    comes_in(w, "N1")
    assert give(w) == 2 and has(w, "L2") == S1 and has(w, "L3") == S2          # a colleague's lead is never taken
    assert [(r[0], r[2]) for r in w.told.rows] == [(S1, "2 buyers in your areas are yours to work now.")]
    assert w.told.rows[0][3]["screen"] == f"/studio/leads?team={A}"


def test_a_lead_passed_to_the_agent_counts_from_when_they_got_it(w):
    handles(w, S1, ["wagholi"])
    comes_in(w, "N1", created_at=NOW - timedelta(days=9), passed_to=A, passed_by=HOUSE, passed_at=LATER)
    comes_in(w, "N2", created_at=NOW - timedelta(days=9))
    assert give(w) == 1 and has(w, "N1") == S1


def test_two_people_on_one_area_share_its_leads(w):
    run(w.c("contacts").update_one({"_id": "L1"}, {"$set": {"stage": "lost"}}))
    handles(w, S1, ["wagholi"])
    handles(w, S2, ["wagholi", "baner"])                                        # Sunil has L3 already
    for i in range(3):
        comes_in(w, f"N{i}", created_at=LATER + timedelta(minutes=i))
    assert give(w) == 3 and [has(w, f"N{i}") for i in range(3)].count(S1) == 2


def test_the_agents_own_hand_wins_over_the_areas(w):
    handles(w, S1, ["wagholi"])
    comes_in(w, "N1")
    give(w)
    assert w.call(A, "PUT", "/inbox/leads/N1/assign", {"user_id": S2}).status_code == 200    # from one sales person to another
    assert give(w) == 0 and has(w, "N1") == S2
    assert w.get(S1, "/inbox/leads/N1").json()["read_only"] is True
    w.call(A, "PUT", "/inbox/leads/N1/assign", {"user_id": None})                            # the agent keeps it
    assert give(w) == 0 and has(w, "N1") is None
    w.call(A, "PUT", "/inbox/leads/N1/assign", {"user_id": S1})                              # and can still give it by hand
    assert has(w, "N1") == S1


def test_closed_leads_other_teams_and_people_switched_off_are_left_out(w):
    handles(w, S1, ["wagholi"])
    comes_in(w, "N1", stage="lost")
    comes_in(w, "N2", account=B)
    assert give(w) == 0
    run(seats.set_active(w.db, A, S1, False, A, NOW))
    comes_in(w, "N3")
    assert give(w) == 0


def test_the_agent_picks_areas_when_adding_someone_and_changes_them_later(w):
    r = w.call(A, "PUT", f"/team/mine/{S1}/areas", {"areas": ["wagholi", "kharadi"]})
    assert r.status_code == 200 and r.json()["areas"] == ["wagholi", "kharadi"]
    assert next(p for p in w.get(A, "/team/mine").json()["items"] if p["user_id"] == S1)["areas"] == ["wagholi", "kharadi"]
    assert w.call(A, "PUT", f"/team/mine/{S1}/areas", {"areas": ["atlantis"]}).status_code == 422
    assert w.call(A, "PUT", f"/team/mine/{SB}/areas", {"areas": ["wagholi"]}).status_code == 404     # not in this team
    assert w.call(S1, "PUT", f"/team/mine/{S1}/areas", {"areas": ["wagholi"]}).status_code == 403

    async def create(phone):
        raise AssertionError("this number has an account")
    phone = w.doc("team_members", seats.member_id(A, S2))["phone"]
    assert run(seats.add(w.db, A, phone, "Sunil", A, NOW, create, ["baner"]))["areas"] == ["baner"]
    assert run(seats.add(w.db, A, phone, "Sunil", A, NOW, create))["areas"] == ["baner"]             # not said: as it was


def test_an_agent_sees_their_own_areas_marked(w, monkeypatch):
    async def sent(db, account):
        return ["wagholi"] if account == A else []
    monkeypatch.setitem(seats._hooks, "sent_places", sent)
    run(w.c("agent_public_profiles").update_one({"agent_id": A}, {"$set": {"branding_data.areas": ["Kharadi, Pune", "Atlantis"]}}))
    items = w.get(A, "/team/places").json()["items"]
    assert {p["key"] for p in items if p["own"]} == {"wagholi", "kharadi"} and len(items) > 20
    assert not any(p["own"] for p in w.get(B, "/team/places").json()["items"])
    assert w.get(S1, "/team/places").status_code == 403


# ---- from one agent to another --------------------------------------------------------------------------------------------------

def _given_out(w):
    run(w.c("contacts").update_one({"_id": "L1"}, {"$set": {"passed_by": HOUSE, "passed_to": A, "passed_at": NOW}}))


def test_presales_move_a_lead_from_one_agent_to_another_with_its_chat(w):
    _given_out(w)
    r = w.call(PRE, "POST", "/lead-desk/reassign", {"lead_ids": ["L1"], "to": B})
    assert r.json() == {"moved": ["L1"], "failed": []}
    now = w.doc("contacts", "L1")
    assert (now["agent_id"], now["passed_by"], now.get("assigned_to")) == (B, HOUSE, None)
    assert now["notes"][-1]["text"] == "Moved from House Deal to Best Homes" and now["notes"][-1]["by"] == PRE
    assert next(c for c in w.c("whatsapp_conversations").docs if c["lead_id"] == "L1")["agent_id"] == B
    assert w.get(A, "/inbox/leads/L1").status_code == 404 and w.get(S1, "/inbox/leads/L1").status_code == 404
    moved = w.get(B, "/inbox/leads/L1").json()
    assert moved["phone"] is None and moved["phone_locked"]                      # hidden from the new agent until approved


def test_a_lead_another_owner_login_gave_out_moves_too(w):
    w.desk.owners = {HOUSE, "OWNER2"}
    run(w.c("contacts").update_one({"_id": "L1"}, {"$set": {"passed_by": "OWNER2", "passed_to": A, "passed_at": NOW}}))
    assert run(w.desk.reassign(HOUSE, ["L1"], B))["moved"] == ["L1"]
    assert w.doc("contacts", "L1")["agent_id"] == B


def test_an_agents_own_buyer_and_a_wrong_pick_move_nothing(w):
    r = w.call(PRE, "POST", "/lead-desk/reassign", {"lead_ids": ["L2"], "to": B}).json()
    assert r["moved"] == [] and w.doc("contacts", "L2")["agent_id"] == A          # A brought this buyer in
    _given_out(w)
    with pytest.raises(InboxError):
        run(w.desk.reassign(HOUSE, ["L1"], "NOBODY"))
    assert w.doc("contacts", "L1")["agent_id"] == A                              # still with an agent, not left with nobody
    assert run(w.desk.reassign(HOUSE, ["L1"], A))["moved"] == []
