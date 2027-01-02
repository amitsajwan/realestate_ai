"""A site visit or call back asked for in the website chat (docs/plan/buyer-asks.md; the WhatsApp side is whatsapp/visit_flow.py
and callback_flow.py, which this module cannot import).

The 7-14 Dec 2026 chats: a visitor who asked for a visit or a call left their number and was told "our team will contact you", with
nothing said about which day. Once the chat has their number:

  1. a visit asked for: we ask which days suit them, with the next two visit days as quick replies and "Another day". Their words
     are kept on the lead (tracking.due.visit_asked) and nothing is booked: a person books after checking with sales (owner, 1 Jan
     2027);
  2. a call asked for: no time is arranged (owner, 29 Dec 2026). "Our consultant team will call you back", and any preferences
     they have; a time they give themselves ("after 4 pm", read by platform.when) is noted as their preference at once and booked
     on the lead (tracking.due.book_time), where inbox/appointments.py reminds the person at that time.

State: `d["booking"]` {kind: "visit" | "call", stage: "when" | "promised" | "noted" | "booked" | "dropped", start, end, said}.
Offered once a chat.
"""
import re
from datetime import datetime
from typing import List, Optional, Tuple

from app.platform import when as W

from .engine import is_question

OFFER = {
    "visit": {
        "en": "Which days suit you for a visit? Pick one, or write the days that suit you.",
        "hinglish": "Visit ke liye aapko kaunse din theek rahenge? Neeche se chunein, ya apne din likhein.",
        "hi": "विज़िट के लिए आपको कौन से दिन ठीक रहेंगे? नीचे से चुनें, या अपने दिन लिखें।",
        "mr": "भेटीसाठी तुम्हाला कोणते दिवस सोयीचे आहेत? खालून निवडा, किंवा तुमचे दिवस लिहा.",
        "mr_latn": "Bhetisathi tumhala konte divas soyiche aahet? Khalun nivda, kiva tumche divas liha.",
    },
}
NOTED = {   # no time and no deadline for what the team will do (owner, 30 Dec 2026)
    "en": "Noted. Our consultant will reach you shortly.",
    "hinglish": "Note kar liya. Hamare consultant jald hi aapse contact karenge.",
    "hi": "नोट कर लिया। हमारे कंसल्टेंट जल्द ही आपसे संपर्क करेंगे।",
    "mr": "नोंद केली. आमचे कन्सल्टंट लवकरच तुमच्याशी संपर्क साधतील.",
    "mr_latn": "Nond keli. Aamche consultant lavkarach tumchyashi sampark sadhtil.",
}
BOOKED = {
    "call": {   # their preference noted, not a slot arranged
        "en": "Noted: {when}. Our consultant team will call you back.",
        "hinglish": "Note kar liya: {when}. Hamari consultant team aapko call back karegi.",
        "hi": "नोट कर लिया: {when}। हमारी कंसल्टेंट टीम आपको कॉल बैक करेगी।",
        "mr": "नोंद केली: {when}. आमची कन्सल्टंट टीम तुम्हाला कॉल बॅक करेल.",
        "mr_latn": "Nond keli: {when}. Aamchi consultant team tumhala call back karel.",
    },
    "call_moved": {
        "en": "We call between 10 am and 7:30 pm. Our consultant team will call you back.",
        "hinglish": "Hum subah 10 se shaam 7:30 ke beech call karte hain. Hamari consultant team aapko call back karegi.",
        "hi": "हम सुबह 10 से शाम 7:30 के बीच कॉल करते हैं। हमारी कंसल्टेंट टीम आपको कॉल बैक करेगी।",
        "mr": "आम्ही सकाळी 10 ते संध्याकाळी 7:30 दरम्यान कॉल करतो. आमची कन्सल्टंट टीम तुम्हाला कॉल बॅक करेल.",
        "mr_latn": "Aamhi sakali 10 te sandhyakali 7:30 madhe call karto. Aamchi consultant team tumhala call back karel.",
    },
}
WRITE = {
    "en": "Please write the days that suit you, for example: Saturday or Sunday.",
    "hinglish": "Apne theek din likhiye, jaise: Saturday ya Sunday.",
    "hi": "कृपया वे दिन लिखें जो आपको ठीक रहें, जैसे: शनिवार या रविवार।",
    "mr": "कृपया तुम्हाला सोयीचे दिवस लिहा, उदा. शनिवार किंवा रविवार.",
    "mr_latn": "Krupaya soyiche divas liha, udaharanarth: Shanivar kiva Ravivar.",
}
ANOTHER = {"en": "Another day", "hinglish": "Doosra din", "hi": "दूसरा दिन", "mr": "दुसरा दिवस", "mr_latn": "Dusra divas"}
SAYS_NAME = re.compile(r"^\W*(?:i\s+am|i'm|im|my\s+name\s+is|this\s+is|name\s*[:-]|mera\s+naam|maza\s+nav)\b", re.I)
PROMISE = {
    "en": "Our consultant team will call you back. If you have any preferences, tell me here.",
    "hinglish": "Hamari consultant team aapko call back karegi. Aapki koi preference ho to yahan bataiye.",
    "hi": "हमारी कंसल्टेंट टीम आपको कॉल बैक करेगी। आपकी कोई पसंद या ज़रूरत हो तो यहीं बताइए।",
    "mr": "आमची कन्सल्टंट टीम तुम्हाला कॉल बॅक करेल. तुमची काही पसंती किंवा गरज असेल तर इथेच सांगा.",
    "mr_latn": "Aamchi consultant team tumhala call back karel. Tumchi kahi pasanti aslyas ithech sanga.",
}

def _pick(table: dict, lang: str, **kw) -> str:
    return table.get(lang, table["en"]).format(**kw)


def _has_number(d: dict) -> bool:
    return bool(d.get("phone") or d.get("lead_done"))


def project_of(d: dict) -> Optional[str]:
    page = d.get("page") or {}
    return page.get("name") if page.get("kind") == "project" else None


def wanted(d: dict) -> Optional[str]:
    """'visit' or 'call' once the chat has their number: what they asked for that is not answered yet, each once a chat. A call
    time they give after we promised a call back is booked too."""
    if not _has_number(d) or (d.get("booking") or {}).get("stage") == "when":
        return None
    done = set(d.get("booking_kinds") or ([d["booking"]["kind"]] if d.get("booking") else []))
    if d.get("visit_wanted") and "visit" not in done:
        return "visit"
    st = d.get("booking") or {}
    said_since = st.get("kind") == "call" and st.get("stage") == "promised" and d.get("call_time")
    if d.get("callback_requested") and ("call" not in done or said_since) and "visit" not in done:   # a visit's own call confirms it
        return "call"
    return None


def offer(d: dict, kind: str, lang: str, now: datetime) -> Tuple[str, List[str]]:
    """A visit: which days suit them, with the next two visit days then 'Another day'. A call: no time asked or offered, only that our
    consultant team will call back, and their preferences if they have any."""
    d["booking_kinds"] = sorted(set(d.get("booking_kinds") or []) | {kind})
    if kind == "call":
        d["booking"] = {"kind": kind, "stage": "promised", "offered_at": now}
        return _pick(PROMISE, lang), []
    d["booking"] = {"kind": kind, "stage": "when", "offered_at": now}
    days = [W.day_label(w, now) for w in W.visit_days(now, 2)]
    quick = [x[:1].upper() + x[1:] for x in days] + [_pick(ANOTHER, lang)]
    return _pick(OFFER[kind], lang), quick


def book(d: dict, w: W.Window, lang: str, now: datetime) -> str:
    """A call time they gave, kept on the chat; the caller keeps it on the lead. -> the reply."""
    said = W.label(w, now)
    d["booking"] = {"kind": "call", "stage": "booked", "start": w.start, "end": w.end, "said": said, "booked_at": now}
    d["call_time"] = said
    return _pick(BOOKED["call_moved" if w.moved else "call"], lang, when=said)


def note(d: dict, words: str, lang: str, now: datetime) -> str:
    """The days they prefer for a visit, kept on the chat; the caller keeps them on the lead. Nothing is booked. -> the reply."""
    d["booking"] = {"kind": "visit", "stage": "noted", "said": W.preference(words, now), "noted_at": now}
    return _pick(NOTED, lang)


def turn(d: dict, text: str, lang: str, now: datetime) -> Optional[Tuple[str, List[str]]]:
    """The answer to our "which days?": (reply, quick replies) when it names days or asks again; None when the message is about
    something else (the offer is dropped, and the message is answered as usual)."""
    st = d.get("booking") or {}
    if st.get("stage") != "when":
        return None
    kind, t = st["kind"], (text or "").strip()
    if kind == "call":   # a chat still holding the call times we once offered: a time books it, anything else lets it go
        w = None if is_question(t) else W.read(t, now, "call")
        if w:
            return book(d, w, lang, now), []
        st["stage"] = "dropped"
        return None
    if not is_question(t) and (W.read(t, now, "visit") or W.DAYS.search(t)):
        return note(d, t, lang, now), []
    if t.lower() == _pick(ANOTHER, lang).lower() or t.lower() in ("another day", "another time", "other day", "other time"):
        st["asked_again"] = True
        return _pick(WRITE, lang), []
    if not st.get("asked_again") and not is_question(t) and len(t.split()) <= 3 and not SAYS_NAME.match(t):
        st["asked_again"] = True
        return _pick(WRITE, lang), []
    st["stage"] = "dropped"
    return None


def from_words(d: dict, kind: str, now: datetime) -> Optional[W.Window]:
    """A call time they already gave in words ('after 4 pm', kept as call_time by the rules or the model), read as a window."""
    words = d.get("call_time") if kind == "call" else None
    return W.read(words, now, "call") if words else None
