"""A tap on the agent's report (whatsapp/agentreport.py): what the agent we passed a buyer to tells us goes on the lead, in their name
(owner, 5 Dec 2026: 53 leads passed to House Deal, and not one word back)."""
from app.modules.whatsapp import agentreport

from .helpers import NOW, epoch, make, value

WA = "917447212121"   # the agent's office WhatsApp, where the pass card went


def tap(text):
    return {"from": WA, "id": f"wamid.tap{text}", "timestamp": epoch(NOW), "type": "button",
            "button": {"text": text, "payload": text}, "context": {"id": "wamid.report1"}}


async def setup(stage="new"):
    svc, db, rec, clock = make()
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": "HD", "passed_by": "OWNER", "name": "Nikhil Yenpure",
                                                    "phone": "+919763418462", "stage": stage})
    await db.get_collection("whatsapp_messages").insert_one({"_id": "wamid.report1", "direction": "out", "template": agentreport.TEMPLATE,
                                                             "report_lead": "L1", "report_agent": "HD", "report_agent_name": "House Deal"})
    return svc, db


async def answer(svc, db, text):
    m = tap(text)
    v = value([m], wa=WA)
    assert await svc.claim(m, v)
    await svc.handle(m, v)
    return await db.get_collection("whatsapp_conversations").find_one({"wa_id": WA})


async def test_spoke_to_them_logs_a_call_picked_up_by_the_agent_and_makes_a_new_lead_contacted():
    svc, db = await setup()
    conv = await answer(svc, db, agentreport.SPOKE)
    assert conv["messages"][-1]["text"] == agentreport.REPLIES["spoke"]
    lead = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert lead["agent_report"]["answer"] == "spoke" and lead["agent_report"]["by"] == "HD"
    assert (lead["calls"][-1]["outcome"], lead["calls"][-1]["by"]) == ("answered", "HD")
    assert lead["notes"][-1]["text"] == "House Deal on WhatsApp: spoke to the buyer"
    assert lead["stage"] == "contacted" and lead["stage_changes"][-1]["why"] == "agent reported on WhatsApp"
    assert (await db.get_collection("whatsapp_messages").find_one({"_id": "wamid.report1"}))["report_answer"] == "spoke"


async def test_no_answer_is_a_try_that_leaves_the_status_and_no_lead_is_made_for_the_agent():
    svc, db = await setup()
    await answer(svc, db, agentreport.NO_ANSWER)
    lead = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert lead["calls"][-1]["outcome"] == "no_answer" and lead["stage"] == "new" and "stage_changes" not in lead
    assert lead["notes"][-1]["text"] == "House Deal on WhatsApp: called, no answer"
    assert await db.get_collection("contacts").count_documents({}) == 1   # the agent's tap never becomes a buyer lead


async def test_not_interested_is_kept_and_a_person_closes_the_lead():
    svc, db = await setup(stage="contacted")
    await answer(svc, db, agentreport.NOT_INTERESTED)
    lead = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert lead["agent_report"]["answer"] == "not_interested" and lead["stage"] == "contacted"
