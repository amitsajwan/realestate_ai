"""Leads that go to an agent's sales person by area, and moving a lead from one agent to another (owner, 25 Dec 2026: "when agent create a
sales, it should select areas that sale will handle, then by default it will go to that sales ... similarly pre-sales can move a lead
from one agent to another"). The world is test_agent_teams': agent A (House Deal) with S1 (Ravi) and S2 (Sunil), agent B, presales."""
from datetime import timedelta

import pytest

from app.modules.inbox.service import InboxError
from app.modules.onboarding import roles, seats

from .test_agent_teams import A, B, HOUSE, NOW, PRE, S1, S2, SB, leaks, lead, run, w  # noqa: F401  (w is the fixture)

LATER = NOW + timedelta(minutes=5)


@pytest.fixture(autouse=True)
def given(monkeypatch):
    """The areas Coverage gives each agent here."""
    areas = {A: ["kharadi", "wagholi", "baner"], B: ["wagholi"]}

    async def sent(db, account):
        return areas.get(account, [])
    monkeypatch.setitem(seats._hooks, "sent_places", sent)
    return areas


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
    assert [l["id"] for l in w.get(S1, "/inbox/leads").json()["leads"]] == ["L1", "N1"] and w.get(S1, "/inbox/leads/N1").json()["phone"] is None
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


def test_an_area_is_one_sales_persons(w):
    put = lambda who, areas: w.call(A, "PUT", f"/team/mine/{who}/areas", {"areas": areas})   # noqa: E731
    assert put(S1, ["wagholi", "kharadi"]).status_code == 200
    r = put(S2, ["wagholi", "baner"])
    assert r.status_code == 409 and r.json()["detail"] == "Ravi already handles Wagholi. Take it off them first."
    assert put(S1, ["kharadi"]).status_code == 200 and put(S2, ["wagholi", "baner"]).status_code == 200    # taken off, then given
    assert put(S1, ["kharadi"]).status_code == 200                                                        # keeping one's own is no clash
    phone = w.doc("team_members", seats.member_id(A, S1))["phone"]
    with pytest.raises(roles.RoleError):
        run(seats.add(w.db, A, phone, "Ravi", A, NOW, None, ["baner"]))


def test_someone_switched_on_again_has_the_areas_nobody_took_over(w):
    handles(w, S1, ["wagholi", "kharadi"])
    run(seats.set_active(w.db, A, S1, False, A, NOW))
    handles(w, S2, ["wagholi"])                                                 # free while Ravi is off
    assert run(seats.set_active(w.db, A, S1, True, A, LATER))["areas"] == ["kharadi"]


def test_the_agents_own_hand_wins_over_the_areas(w):
    handles(w, S1, ["wagholi"])
    comes_in(w, "N1")
    give(w)
    assert w.call(A, "PUT", "/inbox/leads/N1/assign", {"user_id": S2}).status_code == 200    # from one sales person to another
    assert give(w) == 0 and has(w, "N1") == S2
    assert w.get(S1, "/inbox/leads/N1").status_code == 404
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
    assert r.json()["area_names"] == ["Wagholi", "Kharadi"]
    assert next(p for p in w.get(A, "/team/mine").json()["items"] if p["user_id"] == S1)["areas"] == ["wagholi", "kharadi"]
    assert w.call(A, "PUT", f"/team/mine/{S1}/areas", {"areas": ["atlantis"]}).status_code == 422
    assert w.call(A, "PUT", f"/team/mine/{SB}/areas", {"areas": ["wagholi"]}).status_code == 404     # not in this team
    assert w.call(S1, "PUT", f"/team/mine/{S1}/areas", {"areas": ["wagholi"]}).status_code == 403

    async def create(phone):
        raise AssertionError("this number has an account")
    phone = w.doc("team_members", seats.member_id(A, S2))["phone"]
    assert run(seats.add(w.db, A, phone, "Sunil", A, NOW, create, ["baner"]))["areas"] == ["baner"]
    assert run(seats.add(w.db, A, phone, "Sunil", A, NOW, create))["areas"] == ["baner"]             # not said: as it was


def test_an_agent_picks_only_from_the_areas_they_were_given(w, given):
    keys = lambda who: [p["key"] for p in w.get(who, "/team/places").json()["items"]]   # noqa: E731
    run(w.c("agent_public_profiles").update_one({"agent_id": A}, {"$set": {"branding_data.areas": ["Hadapsar, Pune", "Atlantis"]}}))
    assert keys(A) == ["kharadi", "wagholi", "baner"] and keys(B) == ["wagholi"]
    r = w.call(A, "PUT", f"/team/mine/{S1}/areas", {"areas": ["hadapsar"]})
    assert r.status_code == 422 and r.json()["detail"] == "Pick from your own areas"
    handles(w, S1, ["wagholi", "baner"])
    given[A] = ["kharadi", "wagholi"]                                                  # Baner was taken from the agent since
    assert w.call(A, "PUT", f"/team/mine/{S1}/areas", {"areas": ["baner", "kharadi"]}).status_code == 200   # what they had can stay
    assert w.call(A, "PUT", f"/team/mine/{S2}/areas", {"areas": ["baner"]}).status_code == 422
    given[A] = []
    assert keys(A) == ["hadapsar"]                                                     # given none: what their site says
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


def test_an_agent_gives_several_leads_to_a_sales_person_at_once_with_one_alert(w):
    for i in ("N1", "N2"):
        comes_in(w, i)
    comes_in(w, "BX", account=B)
    give_all = lambda who, ids, to: w.call(who, "POST", "/inbox/leads/assign", {"lead_ids": ids, "user_id": to})   # noqa: E731
    r = give_all(A, ["N1", "N2", "N1", "BX"], S2)
    assert r.json() == {"assigned": 2, "skipped": 1}                            # another agent's lead is never touched
    assert (has(w, "N1"), has(w, "N2"), has(w, "BX")) == (S2, S2, None)
    [(to, kind, text, ref)] = w.told.rows
    assert (to, kind, text) == (S2, "lead_assigned", "2 buyers are yours to work now.") and ref["screen"].startswith("/studio/leads?")
    assert give_all(A, ["N1", "N2"], S1).json()["assigned"] == 2                # and moves them on to someone else
    assert give_all(A, ["N1"], SB).status_code == 422 and has(w, "N1") == S1    # not in their team
    assert give_all(S1, ["N1"], S2).status_code == 403


def test_the_agents_areas_are_grouped_by_the_zone_the_admin_put_them_in(w, monkeypatch):
    zone = lambda: {p["key"]: p["zone"] for p in w.get(A, "/team/places").json()["items"]}   # noqa: E731
    assert zone() == {"kharadi": "East Pune", "wagholi": "East Pune", "baner": "West Pune"}

    async def moved(db):
        return {"kharadi": "Central Pune", "wagholi": "East Pune", "baner": "West Pune"}
    monkeypatch.setitem(seats._hooks, "regions", moved)
    assert zone()["kharadi"] == "Central Pune"
