"""Lead follow-ups loop (app/modules/inbox/followups.py): auto template to fresh form leads, one alert per wait."""
from datetime import datetime, timedelta

import pytest

from app.modules.inbox import followups
from app.modules.inbox.service import InboxError, InboxService
from app.modules.tracking.due import call_by

from .fakes import FakeDb

NOW = datetime(2026, 10, 23, 10, 0)


class FakeWhatsApp:
    class cfg:
        phone_number_id = "P"
        dry_run = False

    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    async def send_template(self, conv, name, lang, params, text, now):
        if self.fail:
            return {"_id": f"m{len(self.sent)}", "status": "failed", "error": "boom"}
        self.sent.append(conv["wa_id"])
        return {"_id": f"m{len(self.sent)}", "status": "sent"}


def lead(_id, phone="+919730369091", ago=timedelta(minutes=10), **kw):
    return {"_id": _id, "agent_id": "A", "name": _id.title(), "phone": phone, "stage": "new", "channel": "form", "consent": {"given_at": NOW},
            "score_base": 25, "created_at": NOW - ago, "last_activity_at": NOW - ago, "notes": [], **kw}


async def setup(*leads):
    db = FakeDb()
    for i in range(5):
        await db.get_collection("whatsapp_messages").insert_one({"_id": f"m{i}"})
    for c in leads:
        await db.get_collection("contacts").insert_one(c)
    return db


async def test_auto_followup_goes_once_to_fresh_uncontacted_form_and_chat_leads_only():
    db = await setup(lead("rahul"), lead("tooold", phone="+919000000001", ago=timedelta(days=2)),
                     lead("justnow", phone="+919000000002", ago=timedelta(seconds=30)),
                     lead("chat", phone="+919000000003", channel="chat", ago=timedelta(minutes=9)),
                     lead("whatsapp", phone="+919000000005", channel="whatsapp"), lead("nophone", phone="+1555"),
                     lead("other", phone="+919000000004", agent_id="B"))
    wa = FakeWhatsApp()
    inbox = InboxService(db, wa, now=lambda: NOW)
    assert await followups.auto_followups(db, inbox, "A", NOW) == 2
    assert sorted(wa.sent) == ["919000000003", "919730369091"]
    wa.sent.clear()
    rahul = await db.get_collection("contacts").find_one({"_id": "rahul"})
    # an automatic message is not a person contacting them (owner, 27 Dec 2026)
    assert rahul["stage"] == "new" and "contacted_at" not in rahul and rahul["auto_followup_at"] == NOW
    # 5 minutes on: the 30-second-old lead is due now; Rahul is never messaged twice
    assert await followups.auto_followups(db, inbox, "A", NOW + timedelta(minutes=5)) == 1
    assert wa.sent == ["919000000002"]


async def test_a_failed_send_is_kept_on_the_lead_and_not_retried():
    db = await setup(lead("rahul"))
    wa = FakeWhatsApp(fail=True)
    inbox = InboxService(db, wa, now=lambda: NOW)
    assert await followups.auto_followups(db, inbox, "A", NOW) == 0
    c = await db.get_collection("contacts").find_one({"_id": "rahul"})
    assert "boom" in c["auto_followup_error"]
    assert await followups.auto_followups(db, inbox, "A", NOW) == 0


async def test_waiting_alert_once_per_wait_and_again_when_they_write_again():
    db = await setup(lead("veebha", ago=timedelta(hours=3)), lead("fresh", phone="+919000000002", ago=timedelta(hours=1)),
                     lead("won", phone="+919000000003", ago=timedelta(hours=5), stage="won"))
    told = []

    async def notify(db_, agent, kind, text, ref, now):
        told.append((agent, kind, ref["lead_id"], text))

    assert await followups.waiting_alerts(db, NOW, notify) == 1
    assert told[0][:3] == ("A", "lead_waiting", "veebha") and "nobody has contacted" in told[0][3]
    assert await followups.waiting_alerts(db, NOW + timedelta(minutes=5), notify) == 0
    # a person answered, then they wrote again and waited 2+ hours: a new wait, told again
    convs = db.get_collection("whatsapp_conversations")
    await convs.insert_one({"_id": "P:919730369091", "wa_id": "919730369091", "lead_id": "veebha", "messages": [
        {"role": "agent", "sent_by": "person", "text": "Hi", "ts": NOW},
        {"role": "user", "text": "When can I visit?", "ts": NOW + timedelta(minutes=10)}]})
    assert await followups.waiting_alerts(db, NOW + timedelta(hours=3), notify) == 2   # Veebha again, and 'fresh' is now 4 h old
    again = [t for t in told[1:] if t[2] == "veebha"]
    assert len(again) == 1 and "replied" in again[0][3]


class Templates(FakeWhatsApp):
    """Records which template went with which parameters; `refuse` names templates Meta has not approved yet."""

    def __init__(self, refuse=()):
        super().__init__()
        self.refuse, self.names = refuse, []

    async def send_template(self, conv, name, lang, params, text, now):
        self.names.append((name, params, text))
        if name in self.refuse:
            return {"_id": f"m{len(self.names)}", "status": "failed", "error": "template not approved"}
        return {"_id": f"m{len(self.names)}", "status": "sent"}


ARRCADE = {"slug": "96-arrcade-kharadi", "name": "96 Arrcade", "area": "Kharadi", "regno": "P52100078739"}


def subhash():
    return lead("subhash", name="Subhash Girase", message="About Site visit: 96 Arrcade (MahaRERA P52100078739)",
                requirement={"bhk": 2, "localities": []}, first_touch={"landing": "/projects/area/kharadi/2-bhk?utm_source=chatgpt.com",
                                                                       "enquiry_page": "/projects/96-arrcade-kharadi"})


async def project_inbox(db, wa):
    inbox = InboxService(db, wa, now=lambda: NOW)

    async def project_of(c):
        return ARRCADE if (c.get("first_touch") or {}).get("enquiry_page") == "/projects/96-arrcade-kharadi" else None

    inbox.project_of = project_of
    return inbox


async def test_a_project_page_enquiry_gets_the_project_and_what_they_asked_for_not_which_part_of_pune():
    db = await setup(subhash())
    wa = Templates()
    assert await followups.auto_followups(db, await project_inbox(db, wa), "A", NOW) == 1
    [(name, params, text)] = wa.names
    assert name == "project_enquiry_v2" and params == ["Subhash", "96 Arrcade, Kharadi", "a site visit"]
    assert "Hindi ya Marathi mein baat karna ho to bataiye." in text
    assert "part of Pune" not in text
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": "P:919730369091"})
    assert conv["messages"][-1]["text"] == text


async def test_after_the_project_message_the_chat_is_about_that_project_not_a_post_tapped_weeks_before():
    db = await setup(subhash())
    await db.get_collection("whatsapp_conversations").insert_one({
        "_id": "P:919730369091", "wa_id": "919730369091", "phone_number_id": "P", "agent_id": "A", "opted_out": False, "messages": [],
        "last_inbound_at": NOW - timedelta(days=20), "context": {"kind": "calendar", "ref": "c1", "slug": "upper-kharadi-godrej-en-20261024",
                                                                  "title": "Godrej Upper Kharadi project", "came_from": "a post"}})
    assert await followups.auto_followups(db, await project_inbox(db, Templates()), "A", NOW) == 1
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": "P:919730369091"})
    assert conv["context"]["kind"] == "register" and conv["context"]["slug"] == "96-arrcade-kharadi"
    assert conv["context"]["title"] == "96 Arrcade" and conv["context"]["locality"] == "Kharadi"


async def test_a_refused_project_template_never_falls_back_to_the_questions():
    # both project templates are approved now; a refusal (a rate limit, say) must not send the three questions instead
    db = await setup(subhash())
    wa = Templates(refuse=("project_enquiry_v2", "project_enquiry_v1"))
    assert await followups.auto_followups(db, await project_inbox(db, wa), "A", NOW) == 0
    assert [n for n, _, _ in wa.names] == ["project_enquiry_v2", "project_enquiry_v1"]


@pytest.mark.parametrize("kw,params", [
    # 29 Dec 2026, Ravet: a call back asked for on an area's page, and the follow-up asked which part of Pune
    ({"message": "Call back: homes in Ravet", "requirement": {"localities": ["Ravet"]}}, ["Rahul", "homes in Ravet", "a call back"]),
    # an area and a size, nothing asked for
    ({"requirement": {"bhk": 2, "localities": ["Kondhwa"]}}, ["Rahul", "2 BHK homes in Kondhwa", "a shortlist of homes"]),
    # a call asked for and no area: the team asks on the call
    ({"message": "Call back: homes"}, ["Rahul", "a home in Pune", "a call back"]),
    # the website chat marks the call on the lead, not in the form's line
    ({"channel": "chat", "callback": True, "message": "Chat enquiry (buy)."}, ["Rahul", "a home in Pune", "a call back"])])
async def test_a_buyer_who_named_an_area_or_asked_for_a_call_is_not_sent_the_questions(kw, params):
    db = await setup(lead("rahul", **kw))
    wa = Templates()
    assert await followups.auto_followups(db, InboxService(db, wa, now=lambda: NOW), "A", NOW) == 1
    [(name, sent, text)] = wa.names
    assert name == "project_enquiry_v2" and sent == params
    assert "part of Pune" not in text


async def test_an_enquiry_off_a_project_page_keeps_the_general_follow_up():
    db = await setup(lead("rahul", message="Call me", first_touch={"enquiry_page": "/agent/avasetu"}))
    wa = Templates()
    assert await followups.auto_followups(db, await project_inbox(db, wa), "A", NOW) == 1
    assert [(n, p) for n, p, _ in wa.names] == [("enquiry_followup_v2", ["Rahul", "home", "your enquiry on our website"])]


async def told_the_bot(db, **kw):
    """Enquired, was asked the questions, answered them, then heard nothing for more than a day."""
    await db.get_collection("whatsapp_conversations").insert_one({
        "_id": "P:919730369091", "wa_id": "919730369091", "phone_number_id": "P", "agent_id": "A", "opted_out": False, "messages": [],
        "last_inbound_at": NOW - timedelta(hours=35), "template_sent_at": NOW - timedelta(hours=36), **kw})


async def test_a_buyer_who_already_answered_is_told_the_team_will_call_not_asked_again():
    db = await setup(lead("pramod", stage="contacted", requirement={"bhk": 2, "localities": ["Kothrud"]}))
    await told_the_bot(db)
    wa = Templates()
    assert (await InboxService(db, wa, now=lambda: NOW).start("A", "pramod", "person"))["sent"]
    [(name, params, text)] = wa.names
    assert name == "project_enquiry_v2" and params == ["Pramod", "2 BHK homes in Kothrud", "a shortlist of homes"]
    assert "will call you shortly" in text and "part of Pune" not in text


async def test_the_message_shown_before_sending_is_the_one_that_goes_and_reading_it_sends_nothing():
    # owner, 22 Dec 2026: the WhatsApp button sent a message the person had never seen
    db = await setup(subhash())
    wa = Templates()
    inbox = await project_inbox(db, wa)
    shown = await inbox.opening("A", "subhash")
    assert shown["can_write"] is False and wa.names == []
    assert await db.get_collection("whatsapp_conversations").find_one({"_id": "P:919730369091"}) is None
    assert (await db.get_collection("contacts").find_one({"_id": "subhash"})).get("stage", "new") == "new"
    assert (await inbox.start("A", "subhash", "person"))["sent"]
    assert wa.names[0][2] == shown["text"]


async def test_the_desk_sends_our_whatsapp_to_a_buyer_it_gave_out_and_the_chat_stays_with_the_agent():
    # owner, 25 Dec 2026: every action on a passed lead, WhatsApp included
    db = await setup(subhash() | {"agent_id": "B", "passed_by": "A"})
    wa = Templates()
    inbox = await project_inbox(db, wa)
    for account, kw in (("A", {}), ("C", {"passed": True}), ("A", {"passed": True, "only": "S1"})):
        with pytest.raises(InboxError) as e:
            await inbox.opening(account, "subhash", **kw)
        assert e.value.status_code == 404
    assert (await inbox.opening("A", "subhash", passed=True))["can_write"] is False
    assert (await inbox.start("A", "subhash", "person", by_id="PRIYA", passed=True))["sent"]
    conv = await db.get_collection("whatsapp_conversations").find_one({"_id": "P:919730369091"})
    assert conv["agent_id"] == "B" and conv["passed_by"] == "A" and conv["passed_to"] == "B"
    lead_now = await db.get_collection("contacts").find_one({"_id": "subhash"})
    assert lead_now["stage"] == "contacted" and lead_now["agent_id"] == "B"


async def test_there_is_no_fixed_message_to_show_when_they_wrote_today_and_none_after_one_went_today():
    db = await setup(lead("pramod", stage="contacted"))
    await told_the_bot(db, last_inbound_at=NOW - timedelta(hours=2))
    inbox = InboxService(db, Templates(), now=lambda: NOW)
    assert await inbox.opening("A", "pramod") == {"can_write": True, "text": None}
    await db.get_collection("whatsapp_conversations").update_one({"_id": "P:919730369091"}, {"$set": {
        "last_inbound_at": NOW - timedelta(days=3), "template_sent_at": NOW - timedelta(hours=2)}})
    with pytest.raises(InboxError):
        await inbox.opening("A", "pramod")


async def test_what_they_told_the_bot_fills_in_what_the_lead_does_not_have():
    db = await setup(lead("pramod", stage="contacted"))
    await told_the_bot(db, data={"bhk": 3, "locality": "Baner"})
    wa = Templates()
    await InboxService(db, wa, now=lambda: NOW).start("A", "pramod", "person")
    assert wa.names[0][1][1] == "3 BHK homes in Baner"


async def test_a_buyer_who_never_replied_is_not_sent_the_questions_a_second_time():
    db = await setup(lead("pramod", stage="contacted"))
    await told_the_bot(db, last_inbound_at=None)
    wa = Templates()
    await InboxService(db, wa, now=lambda: NOW).start("A", "pramod", "person")
    assert [(n, p[1]) for n, p, _ in wa.names] == [("project_enquiry_v2", "a home in Pune")]


async def test_when_the_call_template_fails_the_person_is_told_and_the_questions_do_not_go_instead():
    db = await setup(lead("pramod", stage="contacted"))
    await told_the_bot(db)
    wa = Templates(refuse=("project_enquiry_v2", "project_enquiry_v1"))
    with pytest.raises(InboxError):
        await InboxService(db, wa, now=lambda: NOW).start("A", "pramod", "person")
    assert [n for n, _, _ in wa.names] == ["project_enquiry_v2", "project_enquiry_v1"]


async def test_a_chat_lead_with_no_name_gets_the_project_template_without_a_placeholder_for_a_name():
    """2026-11-18: a buyer asked Sai Hemant's prices in the website chat and left only a number; the lead is "Website visitor"."""
    db = await setup(lead("visitor", name="Website visitor", channel="chat", first_touch={"enquiry_page": "/projects/96-arrcade-kharadi"}))
    wa = Templates()
    assert await followups.auto_followups(db, await project_inbox(db, wa), "A", NOW) == 1
    [(name, params, text)] = wa.names
    assert name == "project_enquiry_v2" and params[:2] == ["Sir", "96 Arrcade, Kharadi"] and "Website" not in text


# ---- the week's check-in (owner 2026-11-30: "a humble query, see if they are still interested") ------------------------------
class NotApprovedWhatsApp(FakeWhatsApp):
    """Meta's answer while the template is still under review."""
    def __init__(self):
        super().__init__()
        self.tries = 0

    async def send_template(self, conv, name, lang, params, text, now):
        self.tries += 1
        return {"_id": "m0", "status": "failed", "error": "WhatsApp API error 132001: (#132001) Template name does not exist in the translation"}


@pytest.fixture(autouse=True)
def _approved(monkeypatch):
    monkeypatch.setattr(followups, "_not_approved_until", None)


async def test_the_week_check_in_goes_once_to_the_owner_s_week_old_leads_and_those_he_passed():
    db = await setup(lead("asha", ago=timedelta(days=8)),
                     lead("passed", phone="+919000000001", ago=timedelta(days=9), agent_id="B", passed_by="A", stage="contacted"),
                     lead("fresh", phone="+919000000002", ago=timedelta(days=2)),
                     lead("old", phone="+919000000003", ago=timedelta(days=40)),
                     lead("won", phone="+919000000004", ago=timedelta(days=8), stage="won"),
                     lead("others", phone="+919000000005", ago=timedelta(days=8), agent_id="C"),
                     lead("withdrew", phone="+919000000006", ago=timedelta(days=8), consent={"given_at": NOW, "withdrawn_at": NOW}),
                     # a sales pitch the bot blocked (14 Dec 2026: Vera's got "Namaste WhatsApp ji ... Did anyone reach you?")
                     lead("pitch", phone="+919000000007", ago=timedelta(days=8), not_a_lead={"reason": "promotion", "at": NOW}))
    wa = FakeWhatsApp()
    inbox = InboxService(db, wa, now=lambda: NOW)
    assert await followups.checkins(db, inbox, "A", NOW) == 2
    assert sorted(wa.sent) == ["919000000001", "919730369091"]
    asha = await db.get_collection("contacts").find_one({"_id": "asha"})
    assert asha["checkin_at"] == NOW and asha["checkin_status"] == "sent" and asha["stage"] == "new"   # asking is not a stage
    record = await db.get_collection("whatsapp_messages").find_one({"checkin_lead": "asha"})
    assert record["about"] == "a home in Pune" and record["sent_by"] == "auto"
    conv = await db.get_collection("whatsapp_conversations").find_one({"wa_id": "919730369091"})
    assert conv["messages"][-1]["text"].startswith(f"Namaste Asha ji, this is Avasetu. On {(NOW - timedelta(days=8)).day} October you asked us about a home in Pune.")
    wa.sent.clear()
    assert await followups.checkins(db, inbox, "A", NOW + timedelta(days=1)) == 0 and wa.sent == []


async def test_a_buyer_who_wrote_to_us_lately_or_was_asked_already_is_not_asked():
    db = await setup(lead("asha", ago=timedelta(days=8)), lead("again", ago=timedelta(days=10)))   # one buyer, two enquiries
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "P:919000000009", "wa_id": "919000000009", "last_inbound_at": NOW - timedelta(days=1)})
    await db.get_collection("contacts").insert_one(lead("talking", phone="+919000000009", ago=timedelta(days=8)))
    wa = FakeWhatsApp()
    inbox = InboxService(db, wa, now=lambda: NOW)
    assert await followups.checkins(db, inbox, "A", NOW) == 1
    assert wa.sent == ["919730369091"]
    talking = await db.get_collection("contacts").find_one({"_id": "talking"})
    assert talking["checkin_status"] == "skipped" and talking["checkin_error"] == "wrote to us lately"


async def test_until_meta_approves_the_template_the_leads_wait_and_no_send_is_tried_for_an_hour():
    db = await setup(lead("asha", ago=timedelta(days=8)), lead("ravi", phone="+919000000001", ago=timedelta(days=8)))
    wa = NotApprovedWhatsApp()
    inbox = InboxService(db, wa, now=lambda: NOW)
    assert await followups.checkins(db, inbox, "A", NOW) == 0
    assert wa.tries == 1
    assert "checkin_at" not in await db.get_collection("contacts").find_one({"_id": "asha"})
    assert await db.get_collection("whatsapp_messages").find_one({"checkin_lead": "asha"}) is None
    await followups.checkins(db, inbox, "A", NOW + timedelta(minutes=10))
    assert wa.tries == 1
    await followups.checkins(db, inbox, "A", NOW + timedelta(minutes=61))
    assert wa.tries == 2


async def test_the_check_in_names_the_project_of_the_chat_s_own_lead_not_another_enquiry_by_the_same_number(monkeypatch):
    # 5 Dec 2026 review: a buyer who asked about Goyal My Home on WhatsApp had earlier filled the V Crossway form, and the check-in
    # asked about V Crossway. The chat's own lead (its WhatsApp ask from the Goyal page) names the project.
    form = lead("form", ago=timedelta(days=8), message="Floor plans of V Crossway (MahaRERA PC1260002602642)",
                first_touch={"enquiry_page": "/projects/v-crossway-kharadi", "landing": "/projects/area/kharadi/new-launches"})
    chat = lead("chat", agent_id="OWNER", ago=timedelta(days=3), channel=None, source="whatsapp", project_slug="goyal-my-home-upper-kharadi")
    db = await setup(form, chat)
    await db.get_collection("whatsapp_conversations").insert_one({"_id": "P:919730369091", "wa_id": "919730369091", "lead_id": "chat",
                                                                  "last_inbound_at": NOW - timedelta(days=4)})
    wa = FakeWhatsApp()
    inbox = InboxService(db, wa, now=lambda: NOW)
    briefs = {"goyal-my-home-upper-kharadi": {"slug": "goyal-my-home-upper-kharadi", "name": "Goyal My Home", "area": "Upper Kharadi"},
              "v-crossway-kharadi": {"slug": "v-crossway-kharadi", "name": "V Crossway", "area": "Kharadi"}}

    async def brief(db_, slug):
        return briefs.get(slug)
    import app.modules.inbox.service as svc
    real, svc.project_pages.chat_brief = svc.project_pages.chat_brief, brief
    try:
        assert await followups.checkins(db, inbox, "A", NOW) == 1
    finally:
        svc.project_pages.chat_brief = real
    record = await db.get_collection("whatsapp_messages").find_one({"template": None, "checkin_lead": "chat"}) or \
        await db.get_collection("whatsapp_messages").find_one({"checkin_lead": "chat"})
    assert record["about"] == "Goyal My Home, Upper Kharadi"


async def test_a_whatsapp_ask_from_a_project_page_puts_the_page_on_the_lead():
    from app.modules.whatsapp import adapters
    db = FakeDb()
    ctx = {"kind": "register", "ref": None, "slug": "goyal-my-home-upper-kharadi", "title": "Goyal My Home"}
    cid, created = await adapters.upsert_lead(db, agent_id="OWNER", phone="+919730369091", wa_id="919730369091", name="Ravi",
                                              data=adapters.new_chat_state("+919730369091", "Ravi"), message="WhatsApp: hi", now=NOW, phone_number_id="P", interest=ctx)
    assert created and (await db.get_collection("contacts").find_one({"_id": cid}))["project_slug"] == "goyal-my-home-upper-kharadi"
    await adapters.upsert_lead(db, agent_id="OWNER", phone="+919730369091", wa_id="919730369091", name="Ravi",
                               data=adapters.new_chat_state("+919730369091", "Ravi"), message="WhatsApp: hi", now=NOW, phone_number_id="P", interest={**ctx, "slug": "vj-indilife-kharadi"})
    assert (await db.get_collection("contacts").find_one({"_id": cid}))["project_slug"] == "vj-indilife-kharadi"


# ---- call back requests go to a verified agent for the area (5 Dec 2026 review: Baner, Ravet and Wagholi sat unassigned) ----
def verified_agent(agent_id, areas, number="A52100000001", phone="+919921900001"):
    return {"agent_id": agent_id, "slug": agent_id.lower(), "phone": phone,
            "branding_data": {"business_name": agent_id.title(), "rera_agent_no": number, "areas": areas},
            "rera_check": {"status": "verified", "number": number, "by": "A", "at": NOW}}


def callback(_id, area, phone):
    return lead(_id, phone=phone, message=f"Call back: Some Project (MahaRERA P52100011321)", requirement={"localities": [area]},
                first_touch={"enquiry_page": f"/projects/area/{area.lower()}/1-bhk"})


async def test_a_call_back_goes_to_a_verified_agent_who_covers_its_area_and_the_owner_is_told():
    db = await setup(callback("wagholi", "Wagholi", "+919000000011"), lead("plain", phone="+919000000012"))
    await db.get_collection("agent_public_profiles").insert_one(verified_agent("HD", ["Wagholi", "Kharadi"]))
    await db.get_collection("agent_public_profiles").insert_one({**verified_agent("UNVER", ["Wagholi"], "A52100000002", "+919921900002"),
                                                                 "rera_check": None})
    wa = FakeWhatsApp()
    inbox = InboxService(db, wa, now=lambda: NOW)
    told = []

    async def notify(db_, to, kind, text, ref, now):
        told.append((to, kind, text))
    assert await followups.auto_callbacks(db, inbox, "A", NOW, notify=notify) == 1
    moved = await db.get_collection("contacts").find_one({"_id": "wagholi"})
    assert moved["agent_id"] == "HD" and moved["handover"]["by"] == "auto_callback"
    assert wa.sent == ["919921900001"]   # the agent's card on WhatsApp
    assert told[0][:2] == ("A", "lead_auto_passed") and "verified agent for Wagholi" in told[0][2]
    assert (await db.get_collection("contacts").find_one({"_id": "plain"}))["agent_id"] == "A"   # not a call back: left alone


async def test_a_call_back_no_verified_agent_covers_stays_with_the_owner_due_now_and_he_is_told_once():
    db = await setup(callback("ravet", "Ravet", "+919000000013"))
    await db.get_collection("agent_public_profiles").insert_one(verified_agent("HD", ["Wagholi"]))
    inbox = InboxService(db, FakeWhatsApp(), now=lambda: NOW)
    told = []

    async def notify(db_, to, kind, text, ref, now):
        told.append((to, kind, text))
    assert await followups.auto_callbacks(db, inbox, "A", NOW, notify=notify) == 0
    c = await db.get_collection("contacts").find_one({"_id": "ravet"})
    assert c["agent_id"] == "A" and c["follow_up_due_at"] == call_by(NOW) and told == [("A", "callback_unassigned", told[0][2])]
    assert "Ravet" in told[0][2]
    await followups.auto_callbacks(db, inbox, "A", NOW + timedelta(minutes=5), notify=notify)
    assert len(told) == 1


# ---- the agent's report on a lead we passed (owner 5 Dec 2026: 53 passed to House Deal, not one word back) ---------------------
async def _agent(db):
    await db.get_collection("agent_public_profiles").insert_one({"agent_id": "HD", "slug": "house-deal", "phone": "+919921993099",
                                                                 "branding_data": {"business_name": "House Deal", "office_phone": "+91 74472 12121"}})


async def test_the_agent_is_asked_once_per_pass_in_the_day_whether_they_reached_the_buyer(monkeypatch):
    monkeypatch.setattr(followups, "_report_not_approved_until", None)
    day = datetime(2026, 12, 5, 6, 0)   # 11:30 am IST
    passed = dict(agent_id="HD", passed_by="A", stage="new")
    db = await setup(lead("nikhil", passed_at=day - timedelta(hours=5), **passed),
                     lead("fresh", phone="+919000000001", passed_at=day - timedelta(hours=1), **passed),
                     lead("told", phone="+919000000002", passed_at=day - timedelta(hours=5), agent_report={"answer": "spoke"}, **passed),
                     lead("old", phone="+919000000003", passed_at=day - timedelta(days=5), **passed),
                     lead("ours", phone="+919000000004", passed_at=day - timedelta(hours=5), agent_id="A", passed_by="A"))
    await _agent(db)
    wa = FakeWhatsApp()
    inbox = InboxService(db, wa, now=lambda: day)
    assert await followups.agent_reports(db, inbox, "A", day - timedelta(hours=4)) == 0   # 7:30 am IST: not in the day
    assert await followups.agent_reports(db, inbox, "A", day) == 1
    assert wa.sent == ["917447212121"]   # the office WhatsApp the pass card went to
    record = await db.get_collection("whatsapp_messages").find_one({"report_lead": "nikhil"})
    assert record["report_agent"] == "HD" and record["report_agent_name"] == "House Deal"
    assert (await db.get_collection("contacts").find_one({"_id": "nikhil"}))["report_ask_status"] == "sent"
    assert await followups.agent_reports(db, inbox, "A", day + timedelta(hours=1)) == 0   # once per pass


async def test_the_agent_report_waits_while_meta_reviews_the_template(monkeypatch):
    monkeypatch.setattr(followups, "_report_not_approved_until", None)
    day = datetime(2026, 12, 5, 6, 0)
    db = await setup(lead("nikhil", agent_id="HD", passed_by="A", passed_at=day - timedelta(hours=5)))
    await _agent(db)
    wa = NotApprovedWhatsApp()
    inbox = InboxService(db, wa, now=lambda: day)
    assert await followups.agent_reports(db, inbox, "A", day) == 0
    assert "report_ask_at" not in await db.get_collection("contacts").find_one({"_id": "nikhil"})
    await followups.agent_reports(db, inbox, "A", day + timedelta(minutes=10))
    assert wa.tries == 1   # waits an hour before trying again
