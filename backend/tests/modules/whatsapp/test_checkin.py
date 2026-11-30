"""A tap on the week's check-in (whatsapp/checkin.py): 'nobody called' alerts the owner and the agent at once and makes the lead due today."""
from app.modules.whatsapp import checkin

from .helpers import NOW, epoch, make, value

WA = "919967464952"


def tap(text, about_id="wamid.checkin1"):
    return {"from": WA, "id": f"wamid.tap{text}", "timestamp": epoch(NOW), "type": "button",
            "button": {"text": text, "payload": text}, "context": {"id": about_id}}


async def setup():
    svc, db, rec, clock = make()
    await db.get_collection("contacts").insert_one({"_id": "L1", "agent_id": "AG9", "passed_by": "OWNER", "name": "Asha Patil",
                                                    "phone": "+" + WA, "stage": "contacted"})
    await db.get_collection("whatsapp_messages").insert_one({"_id": "wamid.checkin1", "direction": "out", "template": checkin.TEMPLATE,
                                                             "checkin_lead": "L1", "about": "Kohinoor Riverdale, Kharadi"})
    return svc, db


async def answer(svc, db, text):
    m = tap(text)
    v = value([m], wa=WA)
    assert await svc.claim(m, v)
    await svc.handle(m, v)
    return await db.get_collection("whatsapp_conversations").find_one({"wa_id": WA})


async def test_nobody_called_alerts_the_owner_and_the_agent_and_makes_the_lead_due_today():
    svc, db = await setup()
    conv = await answer(svc, db, checkin.NOT_REACHED)
    assert conv["messages"][-1]["text"] == checkin.REPLIES["not_reached"]["en"]
    told = {(n["agent_id"], n["kind"]) for n in db.get_collection("notifications").docs}
    assert told == {("OWNER", checkin.ALERT_KIND), ("AG9", checkin.ALERT_KIND)}
    assert all("Asha Patil says nobody has reached them since they asked about Kohinoor Riverdale, Kharadi" in n["summary"]
               for n in db.get_collection("notifications").docs)
    lead = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert lead["checkin_answer"] == "not_reached" and lead["follow_up_due_at"] == NOW
    asked = await db.get_collection("whatsapp_messages").find_one({"_id": "wamid.checkin1"})
    assert asked["checkin_answer"] == "not_reached"


async def test_not_looking_is_thanked_and_kept_on_the_lead_with_no_alert():
    svc, db = await setup()
    conv = await answer(svc, db, checkin.NOT_LOOKING)
    assert conv["messages"][-1]["text"] == checkin.REPLIES["not_looking"]["en"]
    assert db.get_collection("notifications").docs == []
    lead = await db.get_collection("contacts").find_one({"_id": "L1"})
    assert lead["checkin_answer"] == "not_looking" and lead["stage"] == "contacted"   # a person decides the stage


async def test_got_the_details_is_thanked():
    svc, db = await setup()
    conv = await answer(svc, db, checkin.REACHED)
    assert conv["messages"][-1]["text"] == checkin.REPLIES["reached"]["en"]
    assert (await db.get_collection("contacts").find_one({"_id": "L1"}))["checkin_answer"] == "reached"


def test_the_replies_are_written_in_every_language_the_bot_speaks():
    for key, table in checkin.REPLIES.items():
        assert set(table) == {"en", "hi", "hinglish", "mr", "mr_latn"}, key
