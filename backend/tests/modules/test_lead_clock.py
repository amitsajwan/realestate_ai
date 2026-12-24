"""The lead response clock (inbox/clock.py, inbox/desk.py; spec of 6 Dec 2026: 18 of 19 leads had never been answered by a person and
the longest had waited 6 days 21 hours, while Studio showed nothing overdue)."""
from datetime import datetime, timedelta

import pytest

from app.modules.inbox import clock as ck
from app.modules.inbox import desk as deskmod
from app.modules.inbox.config import ClockConfig
from app.modules.inbox.desk import Desk
from app.modules.inbox.service import InboxService

from .fakes import FakeDb

pytestmark = pytest.mark.asyncio

NOW = datetime(2026, 12, 6, 5, 30)        # 11:00 IST
OWNER, AGENT = "OWNER", "AG2"


class Told:
    def __init__(self):
        self.rows = []

    async def __call__(self, db, agent_id, kind, summary, ref=None, now=None):
        self.rows.append((agent_id, kind, summary, ref))

    def kinds(self):
        return [(a, k) for a, k, _, _ in self.rows]


class Clock:
    def __init__(self, at):
        self.at = at

    def __call__(self):
        return self.at


def lead(**kw):
    doc = {"_id": "L1", "agent_id": OWNER, "name": "Ganga Pavitra buyer", "phone": "+918459149041", "stage": "new",
           "message": "Call back: Ganga Pavitra, Wagholi", "created_at": NOW, "last_activity_at": NOW, "notes": [], "score_base": 25}
    doc.update(kw)
    return doc


async def make(*leads, mode="on", at=NOW):
    db = FakeDb()
    for l in leads:
        await db.get_collection("contacts").insert_one(l)
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": OWNER, "slug": "avasetu", "phone": "+919767971656"})
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": AGENT, "slug": "house-deal", "phone": "+919800000002",
                                                                 "agent_name": "House Deal"})
    clock = Clock(at)
    inbox = InboxService(db, None, now=clock)

    async def none(lead):
        return None
    inbox.project_of = none
    told = Told()
    desk = Desk(db, inbox, OWNER, {OWNER}, now=clock, cfg=ClockConfig(mode=mode, whatsapp=False), notify=told)
    return db, desk, told, clock


# ---- the rules -----------------------------------------------------------------------------------------------------------------------
def test_the_clock_stands_still_outside_working_hours():
    late = datetime(2026, 12, 5, 15, 28)            # 20:58 IST
    dl = ck.deadlines(late, "hot")
    assert ck.ist_text(dl["remind"]) == "6 Dec, 9:03 am"   # 2 minutes that evening, 3 the next morning
    assert ck.working_minutes(late, datetime(2026, 12, 6, 3, 40)) == pytest.approx(12)   # 9:10 IST next day: 2 + 10
    assert ck.ist_text(ck.deadlines(NOW, "cold")["reassign"]) == "7 Dec, 9:00 am"   # the next working morning


def test_heat_comes_from_what_the_buyer_asked_for():
    assert ck.heat_of(lead(), NOW) == "hot"                                                        # a call back
    assert ck.heat_of(lead(message="Floor plans of Maitri Meadows", score_base=0), NOW) == "cold"
    assert ck.heat_of(lead(message="About Kharadi: 2 BHK under 80 L", score_base=0), NOW) == "warm"
    assert ck.heat_of(lead(message="Floor plans of Maitri Meadows", score_base=60), NOW) == "hot"  # several enquiries


def test_no_answer_tries_again_in_two_hours_then_next_day_then_day_five_then_goes_cold():
    assert ck.retry_after(1, NOW, NOW) == NOW + timedelta(hours=2)
    assert ck.ist_text(ck.retry_after(2, NOW, NOW)) == "7 Dec, 10:00 am"
    assert ck.ist_text(ck.retry_after(3, NOW, NOW)) == "11 Dec, 10:00 am"
    assert ck.retry_after(4, NOW, NOW) is None


def test_agent_numbers_are_the_median_minutes_and_the_share_within_the_limit():
    clocks = [{"started_at": NOW, "heat": "hot", "first_agent": AGENT, "responded_at": NOW + timedelta(minutes=8)},
              {"started_at": NOW, "heat": "hot", "first_agent": AGENT, "responded_at": NOW + timedelta(minutes=40)},
              {"started_at": NOW, "heat": "hot", "first_agent": AGENT},                       # nobody yet, past its 15 minutes
              {"started_at": NOW, "heat": "hot", "first_agent": AGENT, "backlog": True}]       # the backlog is not judged
    [row] = ck.agent_stats(clocks, NOW - timedelta(days=7), NOW + timedelta(hours=1), {AGENT: "House Deal"})
    assert row["name"] == "House Deal" and row["leads"] == 3 and row["median_minutes"] == 24
    assert row["within_pct"] == 33   # 1 of the 2 contacted plus 1 still waiting


# ---- the desk --------------------------------------------------------------------------------------------------------------------------
async def test_in_shadow_mode_every_step_is_written_down_and_nobody_is_told():
    db, desk, told, clock = await make(lead(), mode="shadow")
    await desk.sync()
    clock.at = NOW + timedelta(minutes=31)
    out = await desk.sync()
    assert out["steps"] == 1 and told.rows == []   # three due at once: the most serious is taken, the others passed over
    c = await db.get_collection("lead_clocks").find_one({"_id": "L1"})
    shadow = [s for s in c["steps"] if s.get("shadow")]
    assert [s["step"] for s in shadow] == ["alerted", "reassign"]
    assert [s["step"] for s in c["steps"] if s.get("skipped")] == ["remind", "owner"]
    assert "stays with you" in shadow[-1]["would"]
    assert (await db.get_collection("contacts").find_one({"_id": "L1"}))["agent_id"] == OWNER   # nothing moved


async def test_a_hot_lead_rings_at_once_then_reminds_then_tells_the_owner():
    db, desk, told, clock = await make(lead(agent_id=AGENT, passed_by=OWNER, passed_at=NOW))
    await desk.sync()
    assert told.kinds() == [(AGENT, "hot_lead")]
    clock.at = NOW + timedelta(minutes=6)
    await desk.sync()
    clock.at = NOW + timedelta(minutes=16)
    await desk.sync()
    assert told.kinds() == [(AGENT, "hot_lead"), (AGENT, "lead_remind"), (OWNER, "lead_overdue")]
    assert "House Deal has not called" in told.rows[-1][2]


async def test_a_logged_call_stops_the_clock_and_an_automatic_message_does_not():
    db, desk, told, clock = await make(lead())
    await db.get_collection("whatsapp_conversations").insert_one({
        "_id": "P:918459149041", "wa_id": "918459149041", "lead_id": "L1",
        "messages": [{"role": "agent", "sent_by": "auto", "text": "Thank you for asking", "ts": NOW + timedelta(minutes=1)}]})
    await desk.sync()
    clock.at = NOW + timedelta(minutes=6)
    await desk.sync()
    assert (OWNER, "lead_remind") in told.kinds()          # the welcome template is not a person
    await db.get_collection("contacts").update_one({"_id": "L1"}, {"$push": {"calls": {"outcome": "no_answer", "ts": NOW + timedelta(minutes=7), "by": OWNER}}})
    clock.at = NOW + timedelta(minutes=20)
    out = await desk.sync()
    c = await db.get_collection("lead_clocks").find_one({"_id": "L1"})
    assert out["contacted"] == 1 and c["responded_how"] == "call" and c["responded_at"] == NOW + timedelta(minutes=7)
    assert (OWNER, "lead_overdue") not in told.kinds()


async def test_an_untouched_lead_comes_back_from_the_agent_to_the_owner_after_thirty_minutes():
    db, desk, told, clock = await make(lead(agent_id=AGENT, passed_by=OWNER, passed_to=AGENT, passed_at=NOW))
    for m in (0, 6, 16, 31):
        clock.at = NOW + timedelta(minutes=m)
        await desk.sync()
    l = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert l["agent_id"] == OWNER and l["passed_back"][0]["from"] == AGENT and "passed_by" not in l
    assert (OWNER, "lead_reassigned") in told.kinds()
    c = await db.get_collection("lead_clocks").find_one({"_id": "L1"})
    assert c["agent_id"] == OWNER and c["taken"] == [] and c["first_agent"] == AGENT   # a fresh ladder for the owner


async def test_the_backlog_seen_on_the_first_run_is_overdue_without_a_burst_of_alerts():
    db, desk, told, clock = await make(lead(created_at=NOW - timedelta(days=3)))
    await desk.sync()
    assert told.rows == []
    [row] = await desk.overdue()
    assert row["backlog"] and row["heat"] == "hot"
    view = await desk.overview(OWNER)
    assert view["strip"].startswith("1 lead overdue: 1 hot")


async def test_nobody_called_starts_a_new_hot_clock_and_tells_the_owner_directly():
    db, desk, told, clock = await make(lead(message="Floor plans of Maitri Meadows", score_base=0, agent_id=AGENT, passed_by=OWNER,
                                            created_at=NOW - timedelta(days=7)))
    await desk.sync()
    await db.get_collection("contacts").update_one({"_id": "L1"}, {"$set": {"checkin_answer": "not_reached", "checkin_answered_at": NOW}})
    clock.at = NOW + timedelta(minutes=1)
    await desk.sync()
    c = await db.get_collection("lead_clocks").find_one({"_id": "L1"})
    assert c["kind"] == "checkin" and c["heat"] == "hot" and len(c["history"]) == 1
    assert (AGENT, "hot_lead") in told.kinds() and (OWNER, "lead_overdue") in told.kinds()


async def test_claim_and_no_answer_outcome_set_the_next_try():
    db, desk, told, clock = await make(lead())
    await desk.sync()
    await desk.claim(OWNER, "L1")
    r = await desk.outcome(OWNER, "L1", "no_answer")
    assert r["next"] == "6 Dec, 1:00 pm" and not r["cold"]
    l = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert l["calls"][-1]["outcome"] == "no_answer" and l["follow_up_due_at"] == NOW + timedelta(hours=2)
    c = await db.get_collection("lead_clocks").find_one({"_id": "L1"})
    assert [s["step"] for s in c["steps"]][-2:] == ["claimed", "outcome"]


async def test_an_agent_passes_a_lead_back_to_the_owner_at_once():
    db, desk, told, clock = await make(lead(agent_id=AGENT, passed_by=OWNER, passed_to=AGENT, passed_at=NOW))
    await desk.sync()
    r = await desk.hand_back(AGENT, "L1", "Not my area")
    assert r["to"] == "the owner"
    assert (await db.get_collection("contacts").find_one({"_id": "L1"}))["agent_id"] == OWNER
    assert told.rows[-1][1] == "lead_handed_back" and "Not my area" in told.rows[-1][2]


async def test_the_agents_queue_puts_the_least_time_left_first_with_a_ready_whatsapp():
    warm = lead(_id="L2", message="About Kharadi: 2 BHK", score_base=0, created_at=NOW - timedelta(minutes=10))
    db, desk, told, clock = await make(lead(), warm)
    await desk.sync()
    q = await desk.queue(OWNER)
    assert [r["lead_id"] for r in q["items"]] == ["L1", "L2"]   # hot: 15 min left; warm: 35
    assert q["items"][0]["minutes_left"] == 15 and "this is the Avasetu team about your home search. Is now a good time" in q["items"][0]["whatsapp_url"].replace("%20", " ")


async def test_the_morning_brief_counts_yesterday():
    y = NOW - timedelta(days=1)
    db, desk, told, clock = await make(lead(created_at=y), lead(_id="L2", created_at=y + timedelta(hours=1), message="About Baner",
                                                                score_base=0), at=y + timedelta(hours=2))
    await desk.sync()
    await db.get_collection("lead_clocks").update_one({"_id": "L1"}, {"$set": {"responded_at": y + timedelta(minutes=9)}})
    b = await desk.brief(NOW)
    assert b["text"].startswith("Yesterday: 2 new leads (1 hot). First contact: median 9 min, 1/2 within the time limit.")


def test_the_health_row_is_red_for_a_hot_lead_an_hour_late():
    assert deskmod.health_row([], 0, "on")["status"] == "ok"
    assert deskmod.health_row([{"heat": "hot", "minutes": 20}], 1, "on")["status"] == "warn"
    assert deskmod.health_row([{"heat": "hot", "minutes": 61}], 1, "on")["status"] == "bad"
    assert deskmod.health_row([], 10, "shadow")["status"] == "bad"


async def test_a_lead_someone_already_called_is_not_alerted_when_its_clock_opens():
    db, desk, told, clock = await make(lead(calls=[{"outcome": "answered", "ts": NOW + timedelta(minutes=2), "by": OWNER}]),
                                       at=NOW + timedelta(minutes=3))
    out = await desk.sync()
    assert out == {**out, "opened": 1, "contacted": 1} and told.rows == []


def wa_chat(*texts, promise=None):
    msgs = [{"role": "user", "text": t, "ts": NOW - timedelta(minutes=30 - i)} for i, t in enumerate(texts)]
    return [{"channel": "whatsapp", "doc": {"messages": msgs, **({"promise": promise} if promise else {})}}]


ASKS = ("Hi, please send today's price sheet and floor plans for Rohan Yuva (page rohan-yuva-bldg-b-c, src chatgpt, v 3f9a0c11b2d4)",
        "Hi, please send today's price sheet and floor plans for The Element (page the-element-wagholi)",
        "Hi, please send today's price sheet and floor plans for Tranquil (page tranquil-wagholi)")


def test_price_sheets_asked_for_several_projects_on_whatsapp_make_a_lead_hot():
    """6 Dec 2026: Sagar asked for three Wagholi projects in 11 minutes on WhatsApp and the lead read "Cold 10"."""
    sagar = lead(message="WhatsApp enquiry", score_base=10)
    assert ck.whatsapp_asks(wa_chat(*ASKS)) == ["rohan-yuva-bldg-b-c", "the-element-wagholi", "tranquil-wagholi"]
    assert ck.heat_of(sagar, NOW, wa_chat(*ASKS)) == "hot"
    one = lead(message="Floor plans of Tranquil", score_base=10)
    assert ck.heat_of(one, NOW, wa_chat(ASKS[2])) == "cold"
    # the bot promised "our team will send ..." and no person has written since: never cold
    promised = wa_chat(ASKS[2], promise={"what": "Send the floor plans", "at": NOW - timedelta(minutes=20)})
    assert ck.heat_of(one, NOW, promised) == "warm"


async def test_the_clock_counts_whatsapp_asks_in_the_leads_score_each_once():
    db, desk, told, clock = await make(lead(message="WhatsApp enquiry", score_base=10))
    await db.get_collection("whatsapp_conversations").insert_one({
        "_id": "P:918459149041", "wa_id": "918459149041", "lead_id": "L1",
        "messages": [{"role": "user", "text": t, "ts": NOW + timedelta(minutes=i)} for i, t in enumerate(ASKS)]})
    await desk.sync()
    await desk.sync()   # each project once
    l = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert l["asked_projects"] == ["rohan-yuva-bldg-b-c", "the-element-wagholi", "tranquil-wagholi"] and l["score_base"] == 10 + 15 + 25 + 25
    from app.modules.inbox import board
    assert "Asked about 3 projects on WhatsApp" in board.signals(l, [], {"days": 0, "enquiries": 0, "projects_seen": 0, "page_count": 0, "taps": []})



async def test_steps_due_together_send_one_alert_naming_the_projects_asked():
    """6 Dec 2026: Sagar turned hot 58 minutes in, and the owner got three alerts and two WhatsApps in one minute, each saying
    "WhatsApp enquiry (not stated)" though he had named three projects."""
    sagar = lead(message="WhatsApp enquiry (not stated)", last_message="Floor plans of Tranquil", score_base=0,
                 created_at=NOW - timedelta(minutes=58))
    db, desk, told, clock = await make(sagar, at=NOW - timedelta(minutes=57))
    await desk.sync()                                   # cold at first: no alert yet
    assert told.rows == []
    await db.get_collection("contacts").update_one({"_id": "L1"}, {"$set": {
        "asked_projects": ["rohan-yuva-bldg-b-c", "the-element-wagholi", "tranquil-wagholi"]}})
    clock.at = NOW
    await desk.sync()                                   # hot now, every hot step long due: one alert
    assert [k for _, k, _, _ in told.rows] == ["lead_reassigned"]
    assert "price sheets for Rohan Yuva Bldg B C, The Element Wagholi, Tranquil Wagholi" in told.rows[0][2]


# ---- what a card says (owner 2026-12-06: "it says act, but not what, who was the lead, what was going on") ------------------------
async def test_a_card_says_why_the_lead_waits_what_they_wrote_and_links_the_project_page():
    db, desk, told, clock = await make(lead(last_message="WhatsApp: Over budget", source="google"))

    async def ganga(lead):
        return {"name": "Ganga Pavitra", "area": "Wagholi", "url": "https://avasetu.in/pune/wagholi/ganga-pavitra-wagholi"}
    desk.inbox.project_of = ganga
    await desk.sync()
    row = (await desk.queue(OWNER))["items"][0]
    assert row["why"] == "Enquired from Google search, 6 Dec, 11:00 am; nobody has called yet"
    assert row["said"] == "Over budget"
    assert row["project_url"] == "https://avasetu.in/pune/wagholi/ganga-pavitra-wagholi"


def test_why_a_lead_waits_reads_as_a_check_in_a_claim_or_a_call_due_again():
    at = NOW - timedelta(days=1)
    assert deskmod.why_here(lead(), {"kind": "checkin", "started_at": at}, "WhatsApp") == \
        "Told us on WhatsApp that nobody had called them (5 Dec, 11:00 am)"
    assert deskmod.why_here(lead(), {"kind": "lead", "started_at": at}, "Not known", "House Deal") == \
        "Enquired 6 Dec, 11:00 am; House Deal claimed it but has not called"
    done = {"kind": "lead", "responded_at": at, "steps": [{"step": "outcome", "at": at, "outcome": "no_answer"}]}
    assert deskmod.why_here(lead(follow_up_due_at=NOW), done, "Google") == 'Call again (6 Dec, 11:00 am): last call was "no answer"'


def test_the_buyers_words_are_their_chat_message_not_our_form_label_or_an_unreadable_one():
    assert deskmod.buyer_words(lead(last_message="WhatsApp: I am keen to know the layout")) == "I am keen to know the layout"
    assert deskmod.buyer_words(lead(last_message="About 7 Avenue (MahaRERA PR1260002500123)")) is None
    assert deskmod.buyer_words(lead(last_message="WhatsApp: [unsupported]")) is None
    # our tracking tag and a bare "ok" are not their words (owner review, 18 Dec 2026)
    assert deskmod.buyer_words(lead(last_message="WhatsApp: Hi, I am looking at Lodha Sylvan (page lodha-sylvan, src chatgpt, v 3)")) is None
    assert deskmod.buyer_words(lead(last_message="WhatsApp: ok")) is None


def test_a_lead_who_opened_the_link_directly_reads_as_an_act_not_a_place():
    at = NOW - timedelta(days=1)
    assert deskmod.why_here(lead(), {"kind": "lead", "started_at": at}, "Opened the link directly") == \
        "Enquired after opening the link directly, 6 Dec, 11:00 am; nobody has called yet"


async def test_an_agents_own_lead_stays_with_them_and_the_owner_is_told_once():
    # 14 Dec 2026: a hot lead from the agent's own page was "reassigned" to the owner every 31 minutes, given back "by hand" a
    # minute later, and the owner got two paid WhatsApp cards a round (take_back refuses a lead the owner never passed)
    db, desk, told, clock = await make(lead(agent_id=AGENT))
    for m in range(0, 121):
        clock.at = NOW + timedelta(minutes=m)
        await desk.sync()
    assert (await db.get_collection("contacts").find_one({"_id": "L1"}))["agent_id"] == AGENT
    c = await db.get_collection("lead_clocks").find_one({"_id": "L1"})
    assert [s for s in c["steps"] if s["step"] == "assigned"] == c["steps"][:1] and c["agent_id"] == AGENT
    reassigned = [r for r in told.rows if r[1] == "lead_reassigned"]
    assert len(reassigned) == 1 and reassigned[0][0] == OWNER and "House Deal's own" in reassigned[0][2]


class FakeWa:
    class cfg:
        phone_number_id = "PID"

    def __init__(self):
        self.cards = []

    def in_window(self, conv, now):
        return False

    async def send_template(self, conv, name, lang, params, text, now):
        self.cards.append((conv["wa_id"], name, params[3]))
        return {"status": "sent"}


async def test_the_owner_gets_one_paid_card_a_day_per_lead_however_many_steps_fall_due():
    db, desk, told, clock = await make(lead())
    desk.inbox.whatsapp = wa = FakeWa()
    desk.cfg = ClockConfig(mode="on", whatsapp=True)
    for m in range(0, 61):
        clock.at = NOW + timedelta(minutes=m)
        await desk.sync()
    assert [k for a, k in told.kinds() if a == OWNER].count("lead_reassigned") == 1   # the Studio pushes all went
    assert [(to, name) for to, name, _ in wa.cards] == [("919767971656", "lead_passed_v2")]
    c = await db.get_collection("lead_clocks").find_one({"_id": "L1"})
    assert c["wa_cards"] == {OWNER: NOW}


def test_a_lead_with_no_number_says_where_they_came_from_not_that_they_reached_us_there():
    from app.modules.inbox import board
    quiet = {"days": 0, "enquiries": 0, "projects_seen": 0, "page_count": 0, "taps": []}
    assert board.signals(lead(phone=None, source="whatsapp"), [], quiet)[-1] == "No number yet (came from WhatsApp)"


async def test_spoke_not_interested_closes_the_lead_with_that_reason():
    db, desk, _, _ = await make(lead(agent_id=AGENT))
    await desk.outcome(AGENT, "L1", "spoke_not_interested")
    doc = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert doc["stage"] == "not_interested" and doc["outcome"]["result"] == "not_interested"   # lost, with that reason, before 24 Dec 2026
