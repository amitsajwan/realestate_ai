"""The check-in a week after an enquiry (owner, 2026-11-30: "connect to our visitors after a week, asking if someone connected you with
details, a humble query, and see if they are still interested").

inbox.followups sends it (the approved template TEMPLATE, from our number) once per lead; this module holds its words, its three
buttons and what each answer does. A tap arrives as a "button" message whose context is the template we sent (`checkin_lead` on
that record names the lead):
  - REACHED: thanked, nothing else to do.
  - NOT_REACHED: the promise was broken. The owner, and the agent the lead was passed to, get an alert at once, and the lead is due
    today. The buyer is told so plainly, and the bot stays in the chat for anything they ask.
  - NOT_LOOKING: thanked, and never messaged about this enquiry again (the lead keeps the answer; a person decides its stage).
What they typed instead of tapping goes to the bot as any message does.
"""
import logging
from datetime import datetime
from typing import Optional

from . import adapters, lang as L

log = logging.getLogger(__name__)

TEMPLATE = "lead_checkin_v1"   # UTILITY, submitted 2026-11-30; BODY must match Meta's copy word for word
BODY = ("Namaste {} ji, this is Avasetu. On {} you asked us about {}.\n\n"
        "Did anyone reach you with the details you needed? If you are still looking, reply here and we will help.\n\n"
        "Avasetu team")
REACHED, NOT_REACHED, NOT_LOOKING = "Yes, got the details", "No, nobody called", "Not looking now"
BUTTONS = (REACHED, NOT_REACHED, NOT_LOOKING)
ANSWERS = {REACHED: "reached", NOT_REACHED: "not_reached", NOT_LOOKING: "not_looking"}
ALERT_KIND = "lead_checkin_not_reached"

REPLIES = {
    "reached": {
        "en": "Thank you for telling us. If you need anything more, another project's prices or a site visit, just write here.",
        "hi": "बताने के लिए धन्यवाद। कुछ और चाहिए, किसी और प्रोजेक्ट की कीमत या साइट विज़िट, तो यहीं लिखें।",
        "hinglish": "Batane ke liye dhanyavaad. Kuch aur chahiye, kisi aur project ki price ya site visit, to yahin likhein.",
        "mr": "कळवल्याबद्दल धन्यवाद. अजून काही हवे असल्यास, दुसऱ्या प्रोजेक्टची किंमत किंवा साइट व्हिजिट, इथेच लिहा.",
        "mr_latn": "Kalavlyabaddal dhanyavaad. Ajun kahi have aslyas, dusrya projectchi kimat kinva site visit, ithech liha.",
    },
    "not_reached": {
        "en": "Sorry, that should not have happened. I have told the team, and our consultant will reach you shortly. "
              "Meanwhile, tell me here what you are looking for and I will help.",
        "hi": "माफ़ कीजिए, ऐसा नहीं होना चाहिए था। मैंने टीम को बता दिया है, हमारे कंसल्टेंट जल्द ही आपसे संपर्क करेंगे। तब तक बताइए आप क्या ढूँढ रहे हैं, मैं मदद करूँगा।",
        "hinglish": "Maaf kijiye, aisa nahi hona chahiye tha. Maine team ko bata diya hai, hamare consultant jald hi aapse contact karenge. "
                    "Tab tak bataiye aap kya dhoondh rahe hain, main madad karunga.",
        "mr": "माफ करा, असे व्हायला नको होते. मी टीमला कळवले आहे, आमचे कन्सल्टंट लवकरच तुमच्याशी संपर्क करतील. तोपर्यंत तुम्ही काय शोधत आहात ते इथे सांगा, मी मदत करेन.",
        "mr_latn": "Maaf kara, ase vhayla nako hote. Mi team la kalavle aahe, aamche consultant lavkarach tumchyashi samparka kartil. "
                   "Toparyant tumhi kay shodhat aahat te ithe sanga, mi madat karen.",
    },
    "not_looking": {
        "en": "Thank you for letting us know. We will not message you about this again. If you start looking later, write here any time.",
        "hi": "बताने के लिए धन्यवाद। इस बारे में हम आपको फिर संदेश नहीं भेजेंगे। बाद में घर ढूँढें तो कभी भी यहाँ लिखें।",
        "hinglish": "Batane ke liye dhanyavaad. Is baare mein hum aapko phir message nahi karenge. Baad mein ghar dhoondhein to kabhi bhi yahan likhein.",
        "mr": "कळवल्याबद्दल धन्यवाद. याबद्दल आम्ही तुम्हाला पुन्हा मेसेज करणार नाही. नंतर घर शोधायचे असल्यास कधीही इथे लिहा.",
        "mr_latn": "Kalavlyabaddal dhanyavaad. Yabaddal aamhi tumhala punha message karnar nahi. Nantar ghar shodhayche aslyas kadhihi ithe liha.",
    },
}


def answer_of(text: str) -> Optional[str]:
    """'reached' | 'not_reached' | 'not_looking' for a tap on one of the buttons; None for anything else."""
    return ANSWERS.get((text or "").strip())


async def answer(db, conv: dict, asked: dict, text: str, lang: str, owner: str, now: datetime) -> Optional[str]:
    """The reply to a tap on the check-in's buttons (None when it is not one): records it on the template's record, the chat and
    the lead, and alerts the owner and the lead's agent when nobody reached them."""
    key = answer_of(text)
    lead_id = asked.get("checkin_lead")
    if not key or not lead_id:
        return None
    await db.get_collection("whatsapp_messages").update_one({"_id": asked["_id"]}, {"$set": {"checkin_answer": key, "checkin_answered_at": now}})
    conv["checkin"] = {"lead_id": lead_id, "answer": key, "at": now}
    lead = await adapters.record_checkin(db, lead_id, key, now)
    if key == "not_reached":
        who = (lead or {}).get("name") or conv.get("name") or "A buyer"
        what = f" about {asked['about']}" if asked.get("about") else ""
        msg = f"{who} says nobody has reached them since they asked{what}. Please call them today."
        ref = {"lead_id": lead_id, "screen": f"/studio/leads/{lead_id}"}
        for to in dict.fromkeys(x for x in (owner, (lead or {}).get("agent_id")) if x):
            try:
                await adapters.notify(db, to, ALERT_KIND, msg, ref, now)
            except Exception:
                log.exception("check-in alert to %s failed for lead %s", to, lead_id)
    return L.pick(REPLIES[key], lang)
