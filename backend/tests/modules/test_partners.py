"""Area partner invitations (inbox/partners.py): agents hear about the buyers in their area from our number, with Join / Thinking /
Not interested, before they join (owner, 14 Dec 2026)."""
from datetime import timedelta
from types import SimpleNamespace

import pytest

from app.modules.inbox import partners
from app.modules.whatsapp import adapters

from .whatsapp.helpers import NOW, epoch, make, value

AGENT = "919822012345"


def buyer(ref, area="Wagholi", days_ago=1, **kw):
    card = {"ref": ref, "areas": [area], "project": "Mansha Phase II", "came_from": "Google search", "bhk": "2 BHK",
            "budget": "up to ₹65 L", "paying": "Home loan", "when": None, "age": "Came in yesterday", "genuine": "number",
            "contact_only": False, "caution": None, "stage": "open", "created_at": NOW - timedelta(days=days_ago),
            "activity": {"page_count": 5, "read_min": 11}}
    card.update(kw)
    return card


class Board:
    owners = ["OWNER"]

    def __init__(self, cards):
        self.items = cards

    async def cards(self, viewer):
        return {"items": self.items}


@pytest.fixture(autouse=True)
def switch_on(monkeypatch):
    monkeypatch.setenv("PARTNER_OUTREACH", "on")
    monkeypatch.delenv("PARTNER_TAKEN_AREAS", raising=False)
    partners._last_run = partners._not_approved_until = None
    yield
    adapters.configure_partners(None)


async def setup(cards, rows=f"Sharad Patil, {AGENT[2:]}, Wagholi; Kharadi"):
    svc, db, rec, clock = make()
    board = Board(cards)
    p = lambda: partners.Partners(db, SimpleNamespace(whatsapp=svc), board, "OWNER", now=lambda: clock["now"])
    await p().add(rows, "OWNER")
    adapters.configure_partners(lambda db_, wa, text, name: p().answer(wa, text, name))
    return svc, db, clock, board, p


async def tap(svc, db, text, n=[0]):
    n[0] += 1
    m = {"from": AGENT, "id": f"wamid.p{n[0]}", "timestamp": epoch(svc.now()), "type": "button", "button": {"text": text, "payload": text},
         "context": {"id": "wamid.x"}}
    v = value([m], wa=AGENT, name="Sharad")
    assert await svc.claim(m, v)
    await svc.handle(m, v)
    return await db.get_collection("whatsapp_conversations").find_one({"wa_id": AGENT})


def test_pasted_rows_give_name_number_and_areas_and_flag_a_line_without_a_mobile():
    rows = partners.parse_rows("Sharad Patil, 98220 12345, Wagholi; Kharadi\n+91 9763418462 Hinjewadi\nRavi, 12345")
    assert rows[0] == {"line": "Sharad Patil, 98220 12345, Wagholi; Kharadi", "id": "919822012345", "name": "Sharad Patil",
                       "areas": ["Wagholi", "Kharadi"]}
    assert rows[1]["id"] == "919763418462" and rows[1]["areas"] == ["Hinjewadi"]
    assert rows[2]["error"] == "no Indian mobile number"


async def test_a_new_agent_gets_the_invitation_with_the_area_count_page_and_a_sample_buyer_without_their_name():
    svc, db, clock, board, p = await setup([buyer("r1"), buyer("r2", days_ago=3), buyer("k1", area="Kharadi")])
    r = await p().run()
    assert r["sent"] == 1
    sent = await db.get_collection("whatsapp_messages").find_one({"template": partners.INVITE_TEMPLATE})
    assert sent["wa_id"] == AGENT and sent["partner_prospect"] == AGENT and sent["status"] == "dry_run"
    assert "In the last 2 weeks, 2 buyers asked about Wagholi" in sent["text"]
    assert "Area page: https://avasetu.in/pune/wagholi" in sent["text"]
    assert ("One of the buyers: Google search → our Mansha Phase II page · read 5 pages in 11 min · 2 BHK · up to ₹65 L · "
            "Home loan · came in yesterday") in sent["text"]
    doc = await db.get_collection(partners.COLLECTION).find_one({"_id": AGENT})
    assert doc["status"] == "invited" and doc["invite_area"] == "Wagholi" and set(doc["told"]) == {"r1", "r2"}


async def test_kharadi_has_its_partner_so_nobody_is_invited_for_it():
    svc, db, clock, board, p = await setup([buyer("k1", area="Kharadi")])
    assert (await p().run())["sent"] == 0
    assert (await db.get_collection(partners.COLLECTION).find_one({"_id": AGENT}))["status"] == "new"


async def test_a_buyer_with_no_number_or_who_read_our_agent_pages_is_never_the_proof():
    svc, db, clock, board, p = await setup([buyer("a", genuine="no_number"), buyer("b", caution="may be an agent"),
                                            buyer("c", contact_only=True)])
    assert (await p().run())["sent"] == 0


async def test_new_buyers_then_go_one_message_a_day_and_three_unanswered_end_it():
    svc, db, clock, board, p = await setup([buyer("r1")])
    await p().run()
    board.items.append(buyer("r2", days_ago=0, created_at=clock["now"] + timedelta(minutes=5)))
    clock["now"] += timedelta(hours=1)
    partners._last_run = None
    assert (await p().run())["sent"] == 0          # one message a day: the invitation went today
    for day in range(1, 5):
        clock["now"] = NOW + timedelta(days=day)
        partners._last_run = None
        board.items.append(buyer(f"n{day}", days_ago=0, created_at=clock["now"] - timedelta(minutes=1)))
        await p().run()
    msgs = await db.get_collection("whatsapp_messages").find({"template": partners.BUYER_TEMPLATE}).to_list(10)
    assert len(msgs) == 2                           # invitation + 2 buyer messages = 3 with no tap: then silence
    assert "A new buyer asked about Wagholi on avasetu.in" in msgs[0]["text"]


async def test_join_asks_for_the_maharera_number_and_the_number_tells_the_owner_and_no_lead_is_made():
    svc, db, clock, board, p = await setup([buyer("r1")])
    await p().run()
    conv = await tap(svc, db, partners.JOIN)
    assert conv["messages"][-1]["text"] == partners.REPLIES["join"] and conv["role"] == "agent"
    m = {"from": AGENT, "id": "wamid.rera", "timestamp": epoch(svc.now()), "type": "text", "text": {"body": "my no is A51800012345"}}
    v = value([m], wa=AGENT)
    assert await svc.claim(m, v)
    await svc.handle(m, v)
    doc = await db.get_collection(partners.COLLECTION).find_one({"_id": AGENT})
    assert doc["status"] == "applied" and doc["rera_no"] == "A51800012345" and doc["unanswered"] == 0
    alerts = await db.get_collection("notifications").find({"kind": "partner_answer"}).to_list(10)
    assert any("A51800012345" in a["summary"] and a["agent_id"] == "OWNER" for a in alerts)
    assert await db.get_collection("contacts").count_documents({}) == 0


async def test_thinking_offers_how_cost_and_call_buttons():
    svc, db, clock, board, p = await setup([buyer("r1")])
    await p().run()
    conv = await tap(svc, db, partners.THINKING)
    assert conv["messages"][-1]["buttons"] == [partners.HOW, partners.COST, partners.CALL]
    conv = await tap(svc, db, partners.COST)
    assert conv["messages"][-1]["text"].startswith("Nothing while we start")


async def test_not_interested_is_thanked_once_and_never_messaged_again():
    svc, db, clock, board, p = await setup([buyer("r1")])
    await p().run()
    await tap(svc, db, partners.NOT_INTERESTED)
    assert (await db.get_collection(partners.COLLECTION).find_one({"_id": AGENT}))["status"] == "declined"
    clock["now"] = NOW + timedelta(days=1)
    partners._last_run = None
    board.items.append(buyer("r9", days_ago=0, created_at=clock["now"]))
    assert (await p().run())["sent"] == 0


async def test_stop_on_our_number_ends_the_invitations():
    svc, db, clock, board, p = await setup([buyer("r1")])
    await db.get_collection("whatsapp_conversations").insert_one({"_id": f"x:{AGENT}", "wa_id": AGENT, "opted_out": True})
    assert (await p().run())["sent"] == 0
    assert (await db.get_collection(partners.COLLECTION).find_one({"_id": AGENT}))["status"] == "stopped"


async def test_a_number_we_never_wrote_to_is_not_answered_as_a_partner():
    svc, db, clock, board, p = await setup([])
    assert await p().answer(AGENT, partners.JOIN) is None
