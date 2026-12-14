"""A site visit or call back booked at a real time in the website chat (docs/plan/buyer-asks.md; the WhatsApp side is
whatsapp/visit_flow.py and callback_flow.py, which this module cannot import).

The 7-14 Dec 2026 chats: a visitor who asked for a visit or a call left their number and was told "our team will contact you", with
no day or time, so nothing reminded anyone and nobody knew when to call. Now, once the chat has their number:

  1. a visit asked for: the next two visit days are offered as quick replies (a weekend day first), with "Another day";
  2. a call asked for: the time they gave ("after 4 pm", read by platform.when) is booked at once, else the next two call windows
     are offered, with "Another time";
  3. a tap or a typed day and time books it on the lead (tracking.due.book_time), where inbox/appointments.py reminds the person
     at that time and checks the call was made.

State: `d["booking"]` {kind: "visit" | "call", stage: "when" | "booked" | "dropped", start, end, said}. Offered once a chat.
"""
from datetime import datetime
from typing import List, Optional, Tuple

from app.platform import when as W

from .engine import is_question

OFFER = {
    "visit": {
        "en": "Which day suits you for the visit? Pick one, or write a day and time.",
        "hinglish": "Visit ke liye kaunsa din theek hai? Neeche se chunein, ya din aur time likhein.",
        "hi": "विज़िट के लिए कौन सा दिन ठीक है? नीचे से चुनें, या दिन और समय लिखें।",
        "mr": "भेटीसाठी कोणता दिवस सोयीचा आहे? खालून निवडा, किंवा दिवस आणि वेळ लिहा.",
        "mr_latn": "Bhetisathi konta divas soyicha aahe? Khalun nivda, kiva divas ani vel liha.",
    },
    "call": {
        "en": "When should we call you? Pick a time, or write one.",
        "hinglish": "Aapko kab call karein? Neeche se time chunein, ya likhein.",
        "hi": "आपको कब कॉल करें? नीचे से समय चुनें, या लिखें।",
        "mr": "तुम्हाला कधी कॉल करू? खालून वेळ निवडा, किंवा लिहा.",
        "mr_latn": "Tumhala kadhi call karu? Khalun vel nivda, kiva liha.",
    },
}
BOOKED = {
    "visit": {
        "en": "Noted: a site visit{about}, {when}. Our team will call you to confirm.",
        "hinglish": "Note kar liya: site visit{about}, {when}. Hamari team confirm karne ke liye call karegi.",
        "hi": "नोट कर लिया: साइट विज़िट{about}, {when}। हमारी टीम पुष्टि के लिए कॉल करेगी।",
        "mr": "नोंद केली: साइट भेट{about}, {when}. आमची टीम खात्रीसाठी कॉल करेल.",
        "mr_latn": "Nond keli: site bhet{about}, {when}. Aamchi team khatri sathi call karel.",
    },
    "visit_day": {
        "en": "Noted: a site visit{about} on {when}. Our team will call you to fix the time.",
        "hinglish": "Note kar liya: site visit{about} {when} ko. Time fix karne ke liye hamari team call karegi.",
        "hi": "नोट कर लिया: साइट विज़िट{about} {when} को। समय तय करने के लिए हमारी टीम कॉल करेगी।",
        "mr": "नोंद केली: साइट भेट{about} {when} रोजी. वेळ ठरवण्यासाठी आमची टीम कॉल करेल.",
        "mr_latn": "Nond keli: site bhet{about} {when} roji. Vel tharvanyasathi aamchi team call karel.",
    },
    "call": {
        "en": "Done. We'll call you {when}.",
        "hinglish": "Theek hai. Hum aapko {when} call karenge.",
        "hi": "ठीक है। हम आपको {when} कॉल करेंगे।",
        "mr": "ठीक आहे. आम्ही तुम्हाला {when} कॉल करू.",
        "mr_latn": "Theek aahe. Aamhi tumhala {when} call karu.",
    },
    "call_moved": {
        "en": "We call between 10 am and 7:30 pm, so we'll call you {when}.",
        "hinglish": "Hum subah 10 se shaam 7:30 ke beech call karte hain, isliye aapko {when} call karenge.",
        "hi": "हम सुबह 10 से शाम 7:30 के बीच कॉल करते हैं, इसलिए आपको {when} कॉल करेंगे।",
        "mr": "आम्ही सकाळी 10 ते संध्याकाळी 7:30 दरम्यान कॉल करतो, म्हणून तुम्हाला {when} कॉल करू.",
        "mr_latn": "Aamhi sakali 10 te sandhyakali 7:30 madhe call karto, mhanun tumhala {when} call karu.",
    },
}
WRITE = {
    "en": "Please write the day and time that suits you, for example: tomorrow 11 am.",
    "hinglish": "Apna din aur time likhiye, jaise: kal subah 11 baje.",
    "hi": "कृपया अपना दिन और समय लिखें, जैसे: कल सुबह 11 बजे।",
    "mr": "कृपया तुमचा दिवस आणि वेळ लिहा, उदा. उद्या सकाळी 11 वाजता.",
    "mr_latn": "Krupaya tumcha divas ani vel liha, udaharanarth: udya sakali 11 vajta.",
}
ANOTHER = {
    "visit": {"en": "Another day", "hinglish": "Doosra din", "hi": "दूसरा दिन", "mr": "दुसरा दिवस", "mr_latn": "Dusra divas"},
    "call": {"en": "Another time", "hinglish": "Doosra time", "hi": "दूसरा समय", "mr": "दुसरी वेळ", "mr_latn": "Dusri vel"},
}
ABOUT = {"en": " to {p}", "hinglish": " {p} ki", "hi": " {p} की", "mr": " {p} ची", "mr_latn": " {p} chi"}


def _pick(table: dict, lang: str, **kw) -> str:
    return table.get(lang, table["en"]).format(**kw)


def _has_number(d: dict) -> bool:
    return bool(d.get("phone") or d.get("lead_done"))


def project_of(d: dict) -> Optional[str]:
    page = d.get("page") or {}
    return page.get("name") if page.get("kind") == "project" else None


def wanted(d: dict) -> Optional[str]:
    """'visit' or 'call' when the chat has their number, asked for one, and nothing is booked or offered yet; else None."""
    if d.get("booking") or not _has_number(d):
        return None
    if d.get("visit_wanted"):
        return "visit"
    if d.get("callback_requested"):
        return "call"
    return None


def _slots(kind: str, now: datetime) -> List[W.Window]:
    return W.visit_days(now, 2) if kind == "visit" else W.offers("call", now, 2)


def offer(d: dict, kind: str, lang: str, now: datetime) -> Tuple[str, List[str]]:
    """The question and its quick replies: the next two times, then 'Another day/time'."""
    d["booking"] = {"kind": kind, "stage": "when", "offered_at": now}
    return _pick(OFFER[kind], lang), [W.button(w, now) for w in _slots(kind, now)] + [_pick(ANOTHER[kind], lang)]


def book(d: dict, kind: str, w: W.Window, lang: str, now: datetime) -> str:
    """Kept on the chat; the caller keeps it on the lead. -> the reply."""
    exact = w.exact or kind == "call"
    said = W.label(w, now) if exact else W.day_label(w, now)
    d["booking"] = {"kind": kind, "stage": "booked", "start": w.start, "end": w.end, "said": said, "booked_at": now}
    if kind == "call":
        d["call_time"] = said
        return _pick(BOOKED["call_moved" if w.moved else "call"], lang, when=said)
    p = project_of(d)
    about = _pick(ABOUT, lang, p=p) if p else ""
    return _pick(BOOKED["visit" if exact else "visit_day"], lang, about=about, when=said)


def turn(d: dict, text: str, lang: str, now: datetime) -> Optional[Tuple[str, List[str]]]:
    """The answer to our 'which day / when?': (reply, quick replies) when it booked or asks again; None when the message is about
    something else (the offer is dropped, and the message is answered as usual)."""
    st = d.get("booking") or {}
    if st.get("stage") != "when":
        return None
    kind, t = st["kind"], (text or "").strip()
    w = W.read(t, now, kind)
    if w:
        return book(d, kind, w, lang, now), []
    if t.lower() == _pick(ANOTHER[kind], lang).lower() or t.lower() in ("another day", "another time", "other day", "other time"):
        st["asked_again"] = True
        return _pick(WRITE, lang), []
    if not st.get("asked_again") and not is_question(t) and len(t.split()) <= 3:
        st["asked_again"] = True
        return _pick(WRITE, lang), []
    st["stage"] = "dropped"
    return None


def from_words(d: dict, kind: str, now: datetime) -> Optional[W.Window]:
    """A call time they already gave in words ('after 4 pm', kept as call_time by the rules or the model), read as a window."""
    words = d.get("call_time") if kind == "call" else None
    return W.read(words, now, "call") if words else None
