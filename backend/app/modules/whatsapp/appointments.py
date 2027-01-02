"""What the buyer hears from us around a booked call or visit, when nobody on our side writes it (docs/plan/buyer-asks.md, step 4).

14 Dec 2026 review: three buyers told our check-in "nobody called". A booked time now has an end: inbox/appointments.py watches the
clock and calls these at the right moment; this module says it to the buyer, in their language, and sets the chat's state so their
answer is understood:

  missed_call     the call window passed with no call logged: an apology (or "we tried, it didn't connect"), and the next two call
                  windows as buttons. Their tap books the new time (callback_flow, stage "when").
  visit_reminder  the morning of the visit: the time, the map pin, and "Confirmed" / "Change time" buttons.
  deliver_owed    a brochure, plan or price sheet we promised and did not have: when the project's reading has found it since (the
                  wanted list, areastats.materials.want), it goes to the buyer by itself, before any person has to.
  visit_feedback  two hours after the visit: "how was it?" with "Liked it" / "Not for me" / "Couldn't go". `turn` reads the answer:
                  liked it owes them a call that talks price and booking, couldn't go offers new days, not for me asks what missed.

Inside WhatsApp's 24 hours these go as free text in the buyer's language; outside them as the approved English templates
callback_missed_v1 / visit_reminder_v1 / visit_feedback_v1 (submitted 14 Dec 2026; until Meta approves one, its send fails and the
person's alert says to call). The map pin goes only inside the 24 hours.
"""
import logging
import re
from datetime import datetime
from typing import Optional

from app.modules.tracking import requirement as rq
from app.platform import when as W

from . import adapters, callback_flow, materials, visit_flow
from . import lang as L

log = logging.getLogger(__name__)

MISSED = {   # never a question about the next time (owner, 29 Dec 2026)
    "en": "Sorry, we couldn't call you {when}. Our consultant team will call you back.",
    "hi": "माफ़ कीजिए, हम आपको {when} कॉल नहीं कर पाए। हमारी कंसल्टेंट टीम आपको कॉल बैक करेगी।",
    "hinglish": "Maaf kijiye, hum aapko {when} call nahi kar paaye. Hamari consultant team aapko call back karegi.",
    "mr": "माफ करा, आम्ही तुम्हाला {when} कॉल करू शकलो नाही. आमची कन्सल्टंट टीम तुम्हाला कॉल बॅक करेल.",
    "mr_latn": "Maaf kara, aamhi tumhala {when} call karu shaklo nahi. Aamchi consultant team tumhala call back karel.",
}
TRIED = {
    "en": "We tried calling you {when} but couldn't get through. Our consultant team will call you back.",
    "hi": "हमने आपको {when} कॉल किया, पर बात नहीं हो पाई। हमारी कंसल्टेंट टीम आपको कॉल बैक करेगी।",
    "hinglish": "Humne aapko {when} call kiya, par baat nahi ho payi. Hamari consultant team aapko call back karegi.",
    "mr": "आम्ही तुम्हाला {when} कॉल केला, पण संपर्क झाला नाही. आमची कन्सल्टंट टीम तुम्हाला कॉल बॅक करेल.",
    "mr_latn": "Aamhi tumhala {when} call kela, pan sampark zala nahi. Aamchi consultant team tumhala call back karel.",
}
REMIND = {
    "en": "Reminder: your visit{about} is {when}.{pin} Need to change the time? Just tell us here.",
    "hi": "याद दिला दें: आपकी साइट विज़िट{about} {when} है।{pin} समय बदलना हो तो यहीं बताइए।",
    "hinglish": "Yaad dila dein: aapki site visit{about} {when} hai.{pin} Time badalna ho to yahin bataiye.",
    "mr": "आठवण: तुमची साइट भेट{about} {when} आहे.{pin} वेळ बदलायची असल्यास इथेच सांगा.",
    "mr_latn": "Aathvan: tumchi site bhet{about} {when} aahe.{pin} Vel badlaychi aslyas ithech sanga.",
}
FEEDBACK = {
    "en": "How was your visit{about}? Tell us what you thought, and we'll help with the next step.",
    "hi": "आपकी साइट विज़िट{about} कैसी रही? अपनी राय बताइए, अगला कदम हम आसान कर देंगे।",
    "hinglish": "Aapki site visit{about} kaisi rahi? Apni raay bataiye, agla step hum aasaan kar denge.",
    "mr": "तुमची साइट भेट{about} कशी झाली? तुमचे मत सांगा, पुढची पायरी आम्ही सोपी करू.",
    "mr_latn": "Tumchi site bhet{about} kashi zali? Tumche mat sanga, pudhchi payri aamhi sopi karu.",
}
CONFIRMED_REPLY = {
    "en": "Great, see you then.",
    "hi": "बढ़िया, तब मिलते हैं।",
    "hinglish": "Badhiya, tab milte hain.",
    "mr": "छान, तेव्हा भेटू.",
    "mr_latn": "Chhan, tevha bhetu.",
}
LIKED_REPLY = {
    "en": "Glad you liked it. ",
    "hi": "खुशी हुई कि आपको पसंद आया। ",
    "hinglish": "Khushi hui ki aapko pasand aaya. ",
    "mr": "तुम्हाला आवडले याचा आनंद आहे. ",
    "mr_latn": "Tumhala aavadle yacha aanand aahe. ",
}
LIKED_CALL = {   # no time is named (owner, 30 Dec 2026)
    "en": "Our consultant will reach you shortly about the price of the home you liked and how booking works.",
    "hi": "आपको पसंद आए घर की कीमत और बुकिंग के बारे में हमारे कंसल्टेंट जल्द ही आपसे संपर्क करेंगे।",
    "hinglish": "Aapko pasand aaye ghar ki price aur booking ke baare mein hamare consultant jald hi aapse contact karenge.",
    "mr": "तुम्हाला आवडलेल्या घराची किंमत आणि बुकिंगबद्दल आमचे कन्सल्टंट लवकरच तुमच्याशी संपर्क करतील.",
    "mr_latn": "Tumhala aavadlelya gharachi kimmat ani booking baddal aamche consultant lavkarach tumchyashi samparka kartil.",
}
LIKED_CALL_UNIT = {   # a shop or office buyer: never "the home you liked"
    "en": "Our consultant will reach you shortly about the price of the unit you liked and how booking works.",
    "hi": "आपको पसंद आई दुकान या ऑफिस की कीमत और बुकिंग के बारे में हमारे कंसल्टेंट जल्द ही आपसे संपर्क करेंगे।",
    "hinglish": "Aapko pasand aayi shop ya office ki price aur booking ke baare mein hamare consultant jald hi aapse contact karenge.",
    "mr": "तुम्हाला आवडलेल्या दुकान किंवा ऑफिसची किंमत आणि बुकिंगबद्दल आमचे कन्सल्टंट लवकरच तुमच्याशी संपर्क करतील.",
    "mr_latn": "Tumhala aavadlelya dukan kiwa office chi kimmat ani booking baddal aamche consultant lavkarach tumchyashi samparka kartil.",
}
NOT_FOR_ME_UNIT = {
    "en": "Thanks for telling us. What didn't work: the price, the size, the location, or something else? We'll find units that fit.",
    "hi": "बताने के लिए धन्यवाद। क्या ठीक नहीं लगा: कीमत, साइज़, लोकेशन, या कुछ और? हम आपके लिए सही दुकान या ऑफिस ढूंढेंगे।",
    "hinglish": "Batane ke liye dhanyavaad. Kya theek nahi laga: price, size, location, ya kuch aur? Hum aapke liye sahi shop ya office dhoondhenge.",
    "mr": "सांगितल्याबद्दल धन्यवाद. काय पटले नाही: किंमत, आकार, ठिकाण, की आणखी काही? आम्ही योग्य दुकान किंवा ऑफिस शोधू.",
    "mr_latn": "Sangitlyabaddal dhanyavaad. Kay patle nahi: kimmat, aakar, thikan, ki aankhi kahi? Aamhi yogya dukan kiwa office shodhu.",
}
NOT_FOR_ME_REPLY = {
    "en": "Thanks for telling us. What didn't work: the price, the size, the location, or something else? We'll find homes that fit.",
    "hi": "बताने के लिए धन्यवाद। क्या ठीक नहीं लगा: कीमत, साइज़, लोकेशन, या कुछ और? हम आपके लिए सही घर ढूंढेंगे।",
    "hinglish": "Batane ke liye dhanyavaad. Kya theek nahi laga: price, size, location, ya kuch aur? Hum aapke liye sahi ghar dhoondhenge.",
    "mr": "सांगितल्याबद्दल धन्यवाद. काय पटले नाही: किंमत, आकार, ठिकाण, की आणखी काही? आम्ही योग्य घरे शोधू.",
    "mr_latn": "Sangitlyabaddal dhanyavaad. Kay patle nahi: kimmat, aakar, thikan, ki aankhi kahi? Aamhi yogya ghare shodhu.",
}
MISSED_VISIT_REPLY = {
    "en": "No problem. Which day suits you instead?",
    "hi": "कोई बात नहीं। आपके लिए कौन सा दिन ठीक रहेगा?",
    "hinglish": "Koi baat nahi. Aapke liye kaunsa din theek rahega?",
    "mr": "काही हरकत नाही. तुमच्यासाठी कोणता दिवस सोयीचा आहे?",
    "mr_latn": "Kahi harkat nahi. Tumchyasathi konta divas soyicha aahe?",
}
PIN_BELOW = {"en": " The location is above.", "hi": " लोकेशन ऊपर है।", "hinglish": " Location upar hai.", "mr": " ठिकाण वर आहे.",
             "mr_latn": " Thikan var aahe."}
CONFIRM = {"en": "Confirmed", "hi": "पक्का", "hinglish": "Pakka", "mr": "नक्की", "mr_latn": "Nakki"}
CHANGE = {"en": "Change time", "hi": "समय बदलें", "hinglish": "Time badlein", "mr": "वेळ बदला", "mr_latn": "Vel badla"}
LIKED = {"en": "Liked it", "hi": "पसंद आया", "hinglish": "Pasand aaya", "mr": "आवडले", "mr_latn": "Aavadle"}
NOT_FOR_ME = {"en": "Not for me", "hi": "मेरे लिए नहीं", "hinglish": "Mere liye nahi", "mr": "माझ्यासाठी नाही", "mr_latn": "Mazyasathi nahi"}
COULDNT_GO = {"en": "Couldn't go", "hi": "नहीं जा पाया", "hinglish": "Nahi ja paya", "mr": "जाता आले नाही", "mr_latn": "Jata aale nahi"}

_CONFIRM_RE = re.compile(r"^\s*(?:confirm(?:ed)?|ok(?:ay)?|yes|sure|done|pakka|nakki|haan|ho|हो|हां|हाँ|पक्का|नक्की|see you|will come|coming)\b", re.I)
_CHANGE_RE = re.compile(r"\b(?:change|reschedule|postpone|another\s+(?:day|time)|can'?t\s+(?:come|make)|cannot\s+come|badl|बदल|nahi\s+aa\s+pa)", re.I)
_LIKED_RE = re.compile(r"\b(?:liked?|loved?|good|great|nice|awesome|pasand|aavadl|achha|accha|badhiya)\b|पसंद|आवडल|अच्छा", re.I)
_NOT_RE = re.compile(r"\bnot\s+for\s+me\b|\bnot\s+(?:good|great|liked?|happy)\b|\bdidn'?t\s+like\b|\bmere\s+liye\s+nahi\b|\bmazyasathi\s+nahi\b|"
                     r"\bpasand\s+nahi\b|मेरे लिए नहीं|माझ्यासाठी नाही|पसंद नहीं", re.I)
_DIDNT_GO_RE = re.compile(r"\b(?:couldn'?t|could\s+not|didn'?t|did\s+not|wasn'?t\s+able\s+to)\s+(?:go|come|visit|make\s+it)\b|"
                          r"\bnahi\s+ja\s+pay|\bnahi\s+gaya\b|\bjata\s+aale\s+nahi\b|नहीं जा पाया|जाता आले नाही", re.I)
EXACT_MAX_HOURS = 2


def _window(start: datetime, end: Optional[datetime]) -> W.Window:
    end = end or start
    return W.Window(start, end, (end - start).total_seconds() <= EXACT_MAX_HOURS * 3600, False)


def said(start: datetime, end: Optional[datetime], now: datetime) -> str:
    """A booked window as words, from now: 'today at 11 am', 'today between 4 and 6 pm', 'Sat 19 Dec' for a day without a time."""
    w = _window(start, end)
    return W.label(w, now) if w.exact else W.day_label(w, now)


def _about(project: Optional[str], lang: str) -> str:
    return L.pick(visit_flow.ABOUT, lang, p=project) if project else ""


# Outside WhatsApp's 24 hours only an approved template may go (UTILITY, submitted 14 Dec 2026; the bodies must match Meta's copy word
# for word). Their buttons come back as plain text, which `turn`, callback_flow and visit_flow already read.
TPL_MISSED = "callback_missed_v1"
TPL_REMIND = "visit_reminder_v1"
TPL_FEEDBACK = "visit_feedback_v1"
TPL_BODY = {
    TPL_MISSED: ("Hi {}, this is Avasetu. We could not reach you at the time you asked us to call ({}) about {}.\n\n"
                 "When should we call you? Tap a button, or reply with a day and time.\n\nAvasetu team"),
    TPL_REMIND: ("Hi {}, a reminder from Avasetu: your site visit to {} is {}.\n\n"
                 "Reply here if you need the location or want to change the time.\n\nAvasetu team"),
    TPL_FEEDBACK: ("Hi {}, this is Avasetu. How was your site visit to {}?\n\n"
                   "Tell us what you thought, and we will help with the next step.\n\nAvasetu team"),
}


def first_name(conv: dict) -> str:
    words = (conv.get("name") or "").split()
    return words[0][:30] if words and any(ch.isalpha() for ch in words[0]) else "there"


def _wants_unit(conv: dict) -> bool:
    return (conv.get("data") or {}).get("unit_kind") in rq.NOT_HOMES


def subject(conv: dict, project: Optional[str] = None) -> str:
    """What the template says the chat was about: the project, else 'your home search'."""
    s = conv.get("sales") or {}
    ctx = conv.get("context") or {}
    name = project or s.get("name") or (ctx.get("title") if ctx.get("kind") in ("register", "project") else None)
    area = s.get("area") or ctx.get("locality")
    if not name:
        return "your search" if _wants_unit(conv) else "your home search"
    return f"{name}, {area}" if area and area.lower() not in name.lower() else name


async def _say(svc, conv: dict, text: str, buttons: list, now: datetime, what: str, template: Optional[tuple] = None) -> str:
    """The message out and kept in the thread like a bot reply: free text inside the buyer's 24 hours, else `template` (name,
    params) when there is one. -> its status."""
    if conv.get("opted_out"):
        return "opted_out"
    if template and not svc.in_window(conv, now):
        name, params = template
        body = TPL_BODY[name].format(*params)
        rec = await svc.send_template(conv, name, "en", list(params), body, now)
        msg = {"role": "bot", "text": body, "ts": now, "status": rec["status"], "sent_by": "auto", "about": what, "template": name}
    else:
        rec = await svc._send(conv, text, now, buttons or None)
        msg = {"role": "bot", "text": rec["text"], "ts": now, "status": rec["status"], "sent_by": "auto", "about": what}
        if rec.get("buttons"):
            msg["buttons"] = rec["buttons"]
    conv["messages"] = (conv.get("messages") or []) + [msg]
    conv["updated_at"] = now
    keep = ("messages", "updated_at", "replies", "callback", "visit", "data", "sent_links", "promise", "promise_kept", "materials_sent", "page_sent")
    await svc.convs.update_one({"_id": conv["_id"]}, {"$set": {k: conv[k] for k in keep if k in conv}})
    return rec["status"]


async def missed_call(svc, conv: dict, start: datetime, end: Optional[datetime], tried: bool, now: datetime) -> str:
    """The booked call did not happen: say so, and that our team calls back. Outside 24 hours only the approved template may go,
    and Meta holds it to its old words, which ask for a time (a reply books it). -> status ('refused' outside 24 hours)."""
    lang = conv.get("language") or "en"
    when = said(start, end, now)
    stage = "promised" if svc.in_window(conv, now) else "when"
    conv["callback"] = {"stage": stage, "asked_at": now, "missed": {"start": start, "tried": tried}}
    return await _say(svc, conv, L.pick(TRIED if tried else MISSED, lang, when=when), [], now, "missed_call",
                      (TPL_MISSED, (first_name(conv), when, subject(conv))))


async def visit_reminder(svc, conv: dict, start: datetime, end: Optional[datetime], project: Optional[str], pin: Optional[dict],
                         now: datetime) -> str:
    """The day's visit, its time and the map pin, with Confirmed / Change time."""
    lang = conv.get("language") or "en"
    pin_line = ""
    if pin and svc.in_window(conv, now) and await materials.send_pin(svc, conv, pin, now) in materials.SENT:
        pin_line = L.pick(PIN_BELOW, lang)
    st = conv.get("visit") or {}
    st.update(stage="booked", reminded_at=now)
    conv["visit"] = st
    text = L.pick(REMIND, lang, about=_about(project, lang), when=said(start, end, now), pin=pin_line)
    return await _say(svc, conv, text, [L.pick(CONFIRM, lang), L.pick(CHANGE, lang)], now, "visit_reminder",
                      (TPL_REMIND, (first_name(conv), subject(conv, project), said(start, end, now))))


async def visit_feedback(svc, conv: dict, project: Optional[str], now: datetime) -> str:
    """After the visit: how was it, with three taps."""
    lang = conv.get("language") or "en"
    st = conv.get("visit") or {}
    st.update(stage="feedback", feedback_asked_at=now)
    conv["visit"] = st
    buttons = [L.pick(LIKED, lang), L.pick(NOT_FOR_ME, lang), L.pick(COULDNT_GO, lang)]
    return await _say(svc, conv, L.pick(FEEDBACK, lang, about=_about(project, lang)), buttons, now, "visit_feedback",
                      (TPL_FEEDBACK, (first_name(conv), subject(conv, project))))


def turn(conv: dict, text: str, lang: str, now: datetime) -> Optional[str]:
    """The answer to our reminder or our 'how was it?'; None when the message is about something else (it is answered as usual)."""
    st = conv.get("visit") or {}
    t = (text or "").strip()
    stage = st.get("stage")
    if stage == "booked" and st.get("reminded_at") and not st.get("confirmed"):
        if _CHANGE_RE.search(t) or t.lower() == L.pick(CHANGE, lang).lower():
            # a chat keeps no start time since the bot books none: the reminder's own time marks the move, so the answer is still ours
            st.update(stage="when", offered=False, asks=0, rescheduled_from=st.get("start") or st.get("reminded_at"))
            conv["data"]["needs_human"] = True
            conv["data"].setdefault("questions", []).append(f"Wants to move the site visit{' of ' + st['project'] if st.get('project') else ''}"[:200])
            visit_flow._buttons(conv, lang, now)
            return L.pick(MISSED_VISIT_REPLY, lang)
        if (_CONFIRM_RE.match(t) and len(t.split()) <= 4) or t.lower() == L.pick(CONFIRM, lang).lower():
            st["confirmed"] = now
            return L.pick(CONFIRMED_REPLY, lang)
        return None
    if stage != "feedback":
        return None
    data = conv["data"]
    if _DIDNT_GO_RE.search(t) or t.lower() == L.pick(COULDNT_GO, lang).lower():
        st.update(stage="when", offered=False, asks=0, feedback="missed")
        data["visit_feedback"] = "missed"
        visit_flow._buttons(conv, lang, now)
        return L.pick(MISSED_VISIT_REPLY, lang)
    if _NOT_RE.search(t) or t.lower() == L.pick(NOT_FOR_ME, lang).lower():
        st.update(stage="done", feedback="not_for_me")
        data["visit_feedback"] = "not_for_me"
        data.pop("project", None)   # what they ask next is matched afresh, not to the project they turned down
        return L.pick(NOT_FOR_ME_UNIT if _wants_unit(conv) else NOT_FOR_ME_REPLY, lang)
    if _LIKED_RE.search(t) or t.lower() == L.pick(LIKED, lang).lower():
        st.update(stage="done", feedback="liked")
        data["visit_feedback"] = "liked"
        data["needs_human"] = True
        data.setdefault("questions", []).append(f"Liked the site visit{' of ' + st['project'] if st.get('project') else ''}: talk price and booking"[:200])
        callback_flow._promise(conv, lang, now)   # a call owed, no slot: we tell the buyer no time, so none can be missed
        return L.pick(LIKED_REPLY, lang) + L.pick(LIKED_CALL_UNIT if _wants_unit(conv) else LIKED_CALL, lang)
    st.update(stage="done", feedback="said")   # their own words: kept for the team, and the message is answered as usual
    data["visit_feedback"] = t[:200]
    data["needs_human"] = True
    data.setdefault("questions", []).append(f"After the site visit: {t[:160]}")
    return None


OWED_KINDS = ("floor plans", "brochure", "price sheet")
DELIVERED = {
    "en": "Here is what we promised you:",
    "hi": "आपसे वादा किया था, यह रहा:",
    "hinglish": "Jo humne promise kiya tha, yeh raha:",
    "mr": "आम्ही सांगितल्याप्रमाणे, हे घ्या:",
    "mr_latn": "Aamhi sangitlyapramane, he ghya:",
}


async def deliver_owed(svc, conv: dict, now: datetime) -> Optional[str]:
    """What we owe this buyer, sent now if the project's page has it since (inside 24 hours only). -> the reply's status when it went,
    None when it is still missing, nothing is owed, or the buyer's 24 hours are over."""
    p = conv.get("promise") or {}
    if not p or p.get("kept_at") or not svc.in_window(conv, now) or conv.get("awaiting_project_need"):
        return None
    owed = p.get("owed") or [k for k in OWED_KINDS if k in (p.get("what") or "")]
    slug = (conv.get("sales") or {}).get("slug") or (conv.get("context") or {}).get("slug")
    # one size's price, a shop's price or a location is a person's to send: we cannot tell whether the page has it, so nothing
    # "promised" goes by itself and the reminder stays (29 Dec 2026: "Here is what we promised you" went with only the page link)
    if not owed or not slug or set(owed) - set(OWED_KINDS):
        return None
    try:
        m = await adapters.page_materials(svc.db, slug, now)
    except Exception:
        log.exception("whatsapp: owed materials not read for %s", slug)
        return None
    if materials.missing_now(m, owed):
        return None
    lang = conv.get("language") or "en"
    conv["promise"] = None   # page_ask_reply owes again only what still did not go
    body = await materials.page_ask_reply(svc, conv, lang, "", False, requested=owed)
    if conv.get("promise"):   # a send failed: the new promise stands, nothing is said twice
        return None
    p["kept_at"] = now
    conv["promise_kept"] = p
    return await _say(svc, conv, f"{L.pick(DELIVERED, lang)}\n{body}", [], now, "owed_delivered")
