"""A call back booked at a real time in a 1:1 chat (docs/plan/buyer-asks.md, 14 Dec 2026 review).

"Contact after 4 p.m" was read as a question nobody could answer, and "call me tomorrow" was kept as those words, so nothing happened
at that time. We arrange no call time (owner, 29 Dec 2026). Now, on a message asking us to call:

  1. with a day or time in it ("after 4 p.m", "tomorrow morning", "now"): booked at once as a window in India time inside the
     hours we call (platform.when), and the buyer is told the window in words, moved if they named a time we do not work;
  2. without one: "our consultant team will call you back", preferences if they have any, and the call-back task is due now.

Either way the team gets a call-back task (on WhatsApp the lead's follow-up and an alert, service._tasks).
State: `conv["callback"]` {stage: "promised" | "when" | "booked" | "waiting", start, end, said}; "when" is only where an approved
template asked for a time (appointments.missed_call). Our own number ("contact number?") is not a call back: intents.asks_our_number
answers it before this runs.

15 Dec 2026: "I want to talk with broker" was handed on as a question ("I'll get a person from our team to answer this here") and the
buyer's "Yes please" and "Alright" after it were handed on twice more. Asking to talk to a broker, an agent or a person is asking for a
call, so it gets the call back promise; a bare yes to that gets no reply."""
import re
from datetime import datetime
from typing import Optional

from app.platform import when as W

from . import intents, lang as L

_WHEN_WORD = r"(?:me|us|after|before|at|around|between|tomorrow|today|now|in\s+the|on|kal|aaj|udya|abhi|kar\w*|kijiye|back)"
CALL_ASK = re.compile(
    rf"\b(?:call|ring)\b(?!\s*(?:no\b|number|num\b|centre|center))|\bcallback\b|\b(?:contact|phone)\s+{_WHEN_WORD}\b|"
    r"\bbaat\s+kar\w*|\bbolna\s+hai|कॉल|फोन\s+कर|फोन\s+करा|"
    r"\b(?:talk|speak|connect|chat)\s+(?:me\s+)?(?:with|to)\s+(?:a\s+|an\s+|the\s+|your\s+|some\s+)?(?:real\s+|human\s+)?"
    r"(?:broker|agent|person|someone|somebody|executive|sales\s*(?:person|team|executive)?|team|human|representative|manager|advisor|consultant)s?\b|"
    r"\b(?:broker|agent)\s+se\s+(?:baat|milna|milwa)", re.I)
NOT_A_CALL = re.compile(r"\b(?:don'?t|do\s+not|no\s+need\s+to|never|mat|nako)\s+(?:call|phone|contact)\b|video\s+call|\bwho\s+call", re.I)
ANOTHER = re.compile(r"\b(?:another|other|different|some\s+other)\s+(?:time|day)\b|\bdusr[ae]\s+(?:time|din)\b|\bdusri\s+vel\b", re.I)
OFFERED = 2

PROMISE = {
    "en": "Our consultant team will call you back on this number. If you have any preferences, just write them here.",
    "hi": "हमारी कंसल्टेंट टीम आपको इसी नंबर पर कॉल बैक करेगी। आपकी कोई पसंद या ज़रूरत हो तो यहीं बताइए।",
    "hinglish": "Hamari consultant team aapko isi number par call back karegi. Aapki koi preference ho to yahan bataiye.",
    "mr": "आमची कन्सल्टंट टीम तुम्हाला याच नंबरवर कॉल बॅक करेल. तुमची काही पसंती किंवा गरज असेल तर इथेच सांगा.",
    "mr_latn": "Aamchi consultant team tumhala yach number var call back karel. Tumchi kahi pasanti aslyas ithech sanga.",
}
WRITE = {
    "en": "Please write the day and time that suits you, for example: tomorrow 11 am.",
    "hi": "कृपया अपना दिन और समय लिखें, जैसे: कल सुबह 11 बजे।",
    "hinglish": "Apna din aur time likhiye, jaise: kal subah 11 baje.",
    "mr": "कृपया तुमचा दिवस आणि वेळ लिहा, उदा. उद्या सकाळी 11 वाजता.",
    "mr_latn": "Krupaya tumcha divas ani vel liha, udaharanarth: udya sakali 11 vajta.",
}
BOOKED = {
    "en": "Noted: {when}. Our consultant team will call you back on this number.",
    "hi": "नोट कर लिया: {when}। हमारी कंसल्टेंट टीम आपको इसी नंबर पर कॉल बैक करेगी।",
    "hinglish": "Note kar liya: {when}. Hamari consultant team aapko isi number par call back karegi.",
    "mr": "नोंद केली: {when}. आमची कन्सल्टंट टीम तुम्हाला याच नंबरवर कॉल बॅक करेल.",
    "mr_latn": "Nond keli: {when}. Aamchi consultant team tumhala yach number var call back karel.",
}
MOVED = {
    "en": "We call between 10 am and 7:30 pm, so our consultant team will call you back {when} on this number.",
    "hi": "हम सुबह 10 से शाम 7:30 के बीच कॉल करते हैं, इसलिए हमारी कंसल्टेंट टीम आपको {when} इसी नंबर पर कॉल बैक करेगी।",
    "hinglish": "Hum subah 10 se shaam 7:30 ke beech call karte hain, isliye hamari consultant team aapko {when} isi number par call back karegi.",
    "mr": "आम्ही सकाळी 10 ते संध्याकाळी 7:30 दरम्यान कॉल करतो, म्हणून आमची कन्सल्टंट टीम तुम्हाला {when} याच नंबरवर कॉल बॅक करेल.",
    "mr_latn": "Aamhi sakali 10 te sandhyakali 7:30 madhe call karto, mhanun aamchi consultant team tumhala {when} yach number var call back karel.",
}
ANOTHER_TIME = {"en": "Another time", "hi": "दूसरा समय", "hinglish": "Doosra time", "mr": "दुसरी वेळ", "mr_latn": "Dusri vel"}


def asks_call(text: str) -> bool:
    t = text or ""
    return bool(CALL_ASK.search(t)) and not NOT_A_CALL.search(t)


def _book(conv: dict, w: W.Window, lang: str, now: datetime) -> str:
    said = W.label(w, now)
    conv["callback"] = {"stage": "booked", "start": w.start, "end": w.end, "said": said, "booked_at": now}
    data = conv["data"]
    data.update(callback_requested=True, call_time=said, callback_task_saved=True)   # chat/agent.py must not save it a second time
    data.pop("awaiting_callback_time", None)
    conv.setdefault("tasks", []).append({"kind": "callback", "when": said, "start": w.start, "end": w.end, "due_at": w.start,
                                         "text": f"Call back {said}"})
    return L.pick(MOVED if w.moved else BOOKED, lang, when=said)


def _promise(conv: dict, lang: str, now: datetime) -> str:
    """No question about the time: the team is told a call is owed now."""
    conv["callback"] = {"stage": "promised", "asked_at": now}
    data = conv["data"]
    data.update(callback_requested=True, callback_task_saved=True)   # chat/agent.py must not save it a second time
    data.pop("awaiting_callback_time", None)
    conv.setdefault("tasks", []).append({"kind": "callback", "when": None, "due_at": now, "text": "Call back"})
    return L.pick(PROMISE, lang)


def start(conv: dict, text: str, lang: str, now: datetime) -> str:
    """A call the turn planner read in words CALL_ASK does not know: booked when it names a time, else promised."""
    w = W.read(text, now, "call")
    return _book(conv, w, lang, now) if w else _promise(conv, lang, now)


def turn(conv: dict, text: str, lang: str, now: datetime) -> Optional[str]:
    """The reply when this message asks for a call or answers a template's 'when should we call?'; None when it is about
    something else."""
    st = conv.get("callback") or {}
    t = (text or "").strip()
    if st.get("stage") == "when":
        w = W.read(t, now, "call")
        if w:
            return _book(conv, w, lang, now)
        if ANOTHER.search(t) or t.lower() == L.pick(ANOTHER_TIME, lang).lower():
            st["stage"] = "waiting"
            return L.pick(WRITE, lang)
        if intents.acknowledges(t):
            return _promise(conv, lang, now)
        if not asks_call(t):
            st["stage"] = "waiting"   # they moved on: answered as anything else, and the next call ask starts again
            return None
    if st.get("stage") == "promised" and not asks_call(t):
        w = W.read(t, now, "call") if len(t.split()) <= 6 and "?" not in t else None   # "after 6 pm": their own time
        st["stage"] = "waiting"
        if w:
            return _book(conv, w, lang, now)
        return "" if intents.acknowledges(t) else None   # "ok", "yes please": heard, nothing to add
    if not asks_call(t):
        return None
    w = W.read(t, now, "call")
    return _book(conv, w, lang, now) if w else _promise(conv, lang, now)
