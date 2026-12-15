"""A call back booked at a real time in a 1:1 chat (docs/plan/buyer-asks.md, 14 Dec 2026 review).

"Contact after 4 p.m" was read as a question nobody could answer, and "call me tomorrow" was kept as those words, so nothing happened
at that time. Now a message asking us to call:

  1. with a day or time in it ("after 4 p.m", "tomorrow morning", "now"): booked at once as a window in India time inside the
     hours we call (platform.when), and the buyer is told the window in words, moved if they named a time we do not work;
  2. without one: we offer the next two windows as buttons, with "Another time"; a tap or a typed time books it.

A booking leaves the team a call-back task due at the window's start (on WhatsApp the lead's follow-up and an alert, service._tasks).
State: `conv["callback"]` {stage: "when" | "booked" | "waiting", start, end, said}. Our own number ("contact number?") is not a call
back: intents.asks_our_number answers it before this runs.

15 Dec 2026: "I want to talk with broker" was handed on as a question ("I'll get a person from our team to answer this here") and the
buyer's "Yes please" and "Alright" after it were handed on twice more. Asking to talk to a broker, an agent or a person is asking for a
call, so it gets the call times; a bare yes to them shows the times once more, and a second one gets no reply (the buttons stand)."""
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

ASK = {
    "en": "Happy to call you. When suits you? Pick a time, or write one (for example: today after 5 pm).",
    "hi": "हम आपको कॉल करेंगे। आपके लिए कौन सा समय ठीक है? नीचे से चुनें, या लिखें (जैसे: आज शाम 5 बजे के बाद)।",
    "hinglish": "Hum aapko call karenge. Aapke liye kaunsa time theek hai? Neeche se chunein, ya likhein (jaise: aaj shaam 5 baje ke baad).",
    "mr": "आम्ही तुम्हाला कॉल करू. तुमच्यासाठी कोणती वेळ सोयीची आहे? खालून निवडा, किंवा लिहा (उदा. आज संध्याकाळी 5 नंतर).",
    "mr_latn": "Aamhi tumhala call karu. Tumchyasathi konti vel soyichi aahe? Khalun nivda, kiva liha (udaharanarth: aaj sandhyakali 5 nantar).",
}
WRITE = {
    "en": "Please write the day and time that suits you, for example: tomorrow 11 am.",
    "hi": "कृपया अपना दिन और समय लिखें, जैसे: कल सुबह 11 बजे।",
    "hinglish": "Apna din aur time likhiye, jaise: kal subah 11 baje.",
    "mr": "कृपया तुमचा दिवस आणि वेळ लिहा, उदा. उद्या सकाळी 11 वाजता.",
    "mr_latn": "Krupaya tumcha divas ani vel liha, udaharanarth: udya sakali 11 vajta.",
}
BOOKED = {
    "en": "Done. We'll call you {when} on this number.",
    "hi": "ठीक है। हम आपको {when} इसी नंबर पर कॉल करेंगे।",
    "hinglish": "Theek hai. Hum aapko {when} isi number par call karenge.",
    "mr": "ठीक आहे. आम्ही तुम्हाला {when} याच नंबरवर कॉल करू.",
    "mr_latn": "Theek aahe. Aamhi tumhala {when} yach number var call karu.",
}
MOVED = {
    "en": "We call between 10 am and 7:30 pm, so we'll call you {when} on this number.",
    "hi": "हम सुबह 10 से शाम 7:30 के बीच कॉल करते हैं, इसलिए हम आपको {when} इसी नंबर पर कॉल करेंगे।",
    "hinglish": "Hum subah 10 se shaam 7:30 ke beech call karte hain, isliye aapko {when} isi number par call karenge.",
    "mr": "आम्ही सकाळी 10 ते संध्याकाळी 7:30 दरम्यान कॉल करतो, म्हणून तुम्हाला {when} याच नंबरवर कॉल करू.",
    "mr_latn": "Aamhi sakali 10 te sandhyakali 7:30 madhe call karto, mhanun tumhala {when} yach number var call karu.",
}
PICK = {
    "en": "Please pick a time below, or write one that suits you (for example: today after 5 pm).",
    "hi": "कृपया नीचे से समय चुनें, या अपना समय लिखें (जैसे: आज शाम 5 बजे के बाद)।",
    "hinglish": "Neeche se time chunein, ya apna time likhein (jaise: aaj shaam 5 baje ke baad).",
    "mr": "कृपया खालून वेळ निवडा, किंवा तुमची वेळ लिहा (उदा. आज संध्याकाळी 5 नंतर).",
    "mr_latn": "Krupaya khalun vel nivda, kiva tumchi vel liha (udaharanarth: aaj sandhyakali 5 nantar).",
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


def _offer(conv: dict, lang: str, now: datetime) -> str:
    slots = W.offers("call", now, OFFERED)
    conv["callback"] = {"stage": "when", "offered": True, "asked_at": now}
    conv["_buttons"] = [W.button(w, now) for w in slots] + [L.pick(ANOTHER_TIME, lang)]
    return L.pick(ASK, lang)


def start(conv: dict, text: str, lang: str, now: datetime) -> str:
    """A call the turn planner read in words CALL_ASK does not know: booked when it names a time, else the times are offered."""
    w = W.read(text, now, "call")
    return _book(conv, w, lang, now) if w else _offer(conv, lang, now)


def turn(conv: dict, text: str, lang: str, now: datetime) -> Optional[str]:
    """The reply when this message asks for a call or answers our 'when suits you?'; None when it is about something else."""
    st = conv.get("callback") or {}
    t = (text or "").strip()
    if st.get("stage") == "when":
        w = W.read(t, now, "call")
        if w:
            return _book(conv, w, lang, now)
        if intents.acknowledges(t):   # "Yes please" to the times: they are shown once more, then the buttons stand without a reply
            if st.get("nudged"):
                return ""
            st["nudged"] = True
            conv["_buttons"] = [W.button(x, now) for x in W.offers("call", now, OFFERED)] + [L.pick(ANOTHER_TIME, lang)]
            return L.pick(PICK, lang)
        if ANOTHER.search(t) or t.lower() == L.pick(ANOTHER_TIME, lang).lower():
            st["offered"] = False
            return L.pick(WRITE, lang)
        if not asks_call(t):
            st["stage"] = "waiting"   # they moved on: answered as anything else, and the next call ask starts again
            return None
    if not asks_call(t):
        return None
    w = W.read(t, now, "call")
    return _book(conv, w, lang, now) if w else _offer(conv, lang, now)
