"""A site visit or call back booked at a real time in the website chat (docs/plan/buyer-asks.md; the WhatsApp side is
whatsapp/visit_flow.py and callback_flow.py, which this module cannot import).

The 7-14 Dec 2026 chats: a visitor who asked for a visit or a call left their number and was told "our team will contact you", with
no day or time, so nothing reminded anyone and nobody knew when to call. Now, once the chat has their number:

  1. a visit asked for: the next two visit days are offered as quick replies (a weekend day first), with "Another day";
  2. a call asked for: no time is arranged (owner, 29 Dec 2026). "Our consultant team will call you back", and any preferences
     they have; a time they give themselves ("after 4 pm", read by platform.when) is noted as their preference at once;
  3. a visit's tap or typed day and time, and a call time they gave, book it on the lead (tracking.due.book_time), where inbox/appointments.py reminds the person
     at that time and checks the call was made.

State: `d["booking"]` {kind: "visit" | "call", stage: "when" | "promised" | "booked" | "dropped", start, end, said}. Offered once a chat.
"""
import re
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
    "call": {   # their preference noted, not a slot arranged
        "en": "Noted: {when}. Our consultant team will call you back.",
        "hinglish": "Note kar liya: {when}. Hamari consultant team aapko call back karegi.",
        "hi": "नोट कर लिया: {when}। हमारी कंसल्टेंट टीम आपको कॉल बैक करेगी।",
        "mr": "नोंद केली: {when}. आमची कन्सल्टंट टीम तुम्हाला कॉल बॅक करेल.",
        "mr_latn": "Nond keli: {when}. Aamchi consultant team tumhala call back karel.",
    },
    "call_moved": {
        "en": "We call between 10 am and 7:30 pm, so our consultant team will call you back {when}.",
        "hinglish": "Hum subah 10 se shaam 7:30 ke beech call karte hain, isliye hamari consultant team aapko {when} call back karegi.",
        "hi": "हम सुबह 10 से शाम 7:30 के बीच कॉल करते हैं, इसलिए हमारी कंसल्टेंट टीम आपको {when} कॉल बैक करेगी।",
        "mr": "आम्ही सकाळी 10 ते संध्याकाळी 7:30 दरम्यान कॉल करतो, म्हणून आमची कन्सल्टंट टीम तुम्हाला {when} कॉल बॅक करेल.",
        "mr_latn": "Aamhi sakali 10 te sandhyakali 7:30 madhe call karto, mhanun aamchi consultant team tumhala {when} call back karel.",
    },
}
WRITE = {
    "en": "Please write the day and time that suits you, for example: tomorrow 11 am.",
    "hinglish": "Apna din aur time likhiye, jaise: kal subah 11 baje.",
    "hi": "कृपया अपना दिन और समय लिखें, जैसे: कल सुबह 11 बजे।",
    "mr": "कृपया तुमचा दिवस आणि वेळ लिहा, उदा. उद्या सकाळी 11 वाजता.",
    "mr_latn": "Krupaya tumcha divas ani vel liha, udaharanarth: udya sakali 11 vajta.",
}
ANOTHER = {"en": "Another day", "hinglish": "Doosra din", "hi": "दूसरा दिन", "mr": "दुसरा दिवस", "mr_latn": "Dusra divas"}
SAYS_NAME = re.compile(r"^\W*(?:i\s+am|i'm|im|my\s+name\s+is|this\s+is|name\s*[:-]|mera\s+naam|maza\s+nav)\b", re.I)
ASK_HOUR = {
    "en": "What time on {when} suits you?",
    "hinglish": "{when} ko kitne baje theek rahega?",
    "hi": "{when} को कितने बजे ठीक रहेगा?",
    "mr": "{when} रोजी किती वाजता सोयीचे आहे?",
    "mr_latn": "{when} roji kiti vajta soyiche aahe?",
}
PARTS_OF_DAY = [
    {"en": "Morning", "hinglish": "Subah", "hi": "सुबह", "mr": "सकाळी", "mr_latn": "Sakali"},
    {"en": "Afternoon", "hinglish": "Dopahar", "hi": "दोपहर", "mr": "दुपारी", "mr_latn": "Dupari"},
    {"en": "Evening", "hinglish": "Shaam", "hi": "शाम", "mr": "संध्याकाळी", "mr_latn": "Sandhyakali"},
]
PROMISE = {
    "en": "Our consultant team will call you back. If you have any preferences, tell me here.",
    "hinglish": "Hamari consultant team aapko call back karegi. Aapki koi preference ho to yahan bataiye.",
    "hi": "हमारी कंसल्टेंट टीम आपको कॉल बैक करेगी। आपकी कोई पसंद या ज़रूरत हो तो यहीं बताइए।",
    "mr": "आमची कन्सल्टंट टीम तुम्हाला कॉल बॅक करेल. तुमची काही पसंती किंवा गरज असेल तर इथेच सांगा.",
    "mr_latn": "Aamchi consultant team tumhala call back karel. Tumchi kahi pasanti aslyas ithech sanga.",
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
    """A visit: the question and its quick replies, the next two days then 'Another day'. A call: no time asked or offered, only that our
    consultant team will call back, and their preferences if they have any."""
    d["booking_kinds"] = sorted(set(d.get("booking_kinds") or []) | {kind})
    if kind == "call":
        d["booking"] = {"kind": kind, "stage": "promised", "offered_at": now}
        return _pick(PROMISE, lang), []
    d["booking"] = {"kind": kind, "stage": "when", "offered_at": now}
    quick = [W.button(w, now) for w in W.visit_days(now, 2)] + [_pick(ANOTHER, lang)]
    return _pick(OFFER[kind], lang), quick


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


def day_waiting(d: dict, now: datetime) -> Optional[Tuple[datetime, datetime, str]]:
    """(start, end, said) of a visit day whose hour we asked and they have not given yet: kept on the lead meanwhile, so a buyer
    who never answers the hour still has the day they chose."""
    st = d.get("booking") or {}
    if st.get("stage") != "when" or not st.get("day") or st.get("day_saved"):
        return None
    w = W.Window(**st["day"])
    return w.start, w.end, W.day_label(w, now)


def turn(d: dict, text: str, lang: str, now: datetime) -> Optional[Tuple[str, List[str]]]:
    """The answer to our 'which day / when?': (reply, quick replies) when it booked or asks again; None when the message is about
    something else (the offer is dropped, and the message is answered as usual)."""
    st = d.get("booking") or {}
    if st.get("stage") != "when":
        return None
    kind, t = st["kind"], (text or "").strip()
    if kind == "call":   # a chat still holding the call times we once offered: a time books it, anything else lets it go
        w = None if is_question(t) else W.read(t, now, "call")
        if w:
            return book(d, kind, w, lang, now), []
        st["stage"] = "dropped"
        return None
    day = st.get("day")
    if day:   # we asked the hour of a day they gave: read it on that day, else the day alone is booked
        if is_question(t):   # a question instead: the day is booked, said after the answer, and the question answered as usual
            d["booking_said"] = book(d, kind, W.Window(**day), lang, now)
            return None
        w = W.read_on(W.Window(**day), t, now, kind)
        return book(d, kind, w if w and w.exact else W.Window(**day), lang, now), []
    w = W.read(t, now, kind)
    if w and kind == "visit" and not w.exact and not st.get("hour_asked"):
        # 'Saturday': the hour, asked once, so the visit has a time someone is reminded of (18 Dec 2026 review)
        st.update(hour_asked=True, day=_window_dict(w))
        return _pick(ASK_HOUR, lang, when=W.day_label(w, now)), [_pick(PART, lang) for PART in PARTS_OF_DAY]
    if w:
        return book(d, kind, w, lang, now), []
    if t.lower() == _pick(ANOTHER, lang).lower() or t.lower() in ("another day", "another time", "other day", "other time"):
        st["asked_again"] = True
        return _pick(WRITE, lang), []
    if not st.get("asked_again") and not is_question(t) and len(t.split()) <= 3 and not SAYS_NAME.match(t):
        st["asked_again"] = True
        return _pick(WRITE, lang), []
    st["stage"] = "dropped"
    return None


def _window_dict(w: W.Window) -> dict:
    return {f: getattr(w, f) for f in W.Window.__dataclass_fields__}


def from_words(d: dict, kind: str, now: datetime) -> Optional[W.Window]:
    """A call time they already gave in words ('after 4 pm', kept as call_time by the rules or the model), read as a window."""
    words = d.get("call_time") if kind == "call" else None
    return W.read(words, now, "call") if words else None
