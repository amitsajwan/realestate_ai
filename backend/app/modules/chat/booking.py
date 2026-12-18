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
SAYS_NAME = re.compile(r"^\W*(?:i\s+am|i'm|im|my\s+name\s+is|this\s+is|name\s*[:-]|mera\s+naam|maza\s+nav)\b", re.I)
ANY_TIME = {"en": "Any time", "hinglish": "Kabhi bhi", "hi": "कभी भी", "mr": "कधीही", "mr_latn": "Kadhihi"}
ANY_TIME_RX = re.compile(r"^\W*(?:any\s*time|whenever|kabhi\s*bhi|koi\s*bhi\s*time|kadhihi|कभी\s*भी|कधीही)(?:\s+(?:is\s+)?(?:fine|ok|okay|good))?\W*$", re.I)
ANY_TIME_OK = {
    "en": "Fine, the team will call you during the day, between 10 am and 7:30 pm.",
    "hinglish": "Theek hai, team aapko din mein subah 10 se shaam 7:30 ke beech call karegi.",
    "hi": "ठीक है, टीम आपको दिन में सुबह 10 से शाम 7:30 के बीच कॉल करेगी।",
    "mr": "ठीक आहे, टीम तुम्हाला दिवसा सकाळी 10 ते संध्याकाळी 7:30 दरम्यान कॉल करेल.",
    "mr_latn": "Theek aahe, team tumhala divsa sakali 10 te sandhyakali 7:30 madhe call karel.",
}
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
ABOUT = {"en": " to {p}", "hinglish": " {p} ki", "hi": " {p} की", "mr": " {p} ची", "mr_latn": " {p} chi"}


def _pick(table: dict, lang: str, **kw) -> str:
    return table.get(lang, table["en"]).format(**kw)


def _has_number(d: dict) -> bool:
    return bool(d.get("phone") or d.get("lead_done"))


def project_of(d: dict) -> Optional[str]:
    page = d.get("page") or {}
    return page.get("name") if page.get("kind") == "project" else None


def wanted(d: dict) -> Optional[str]:
    """'visit' or 'call' once the chat has their number: what they asked for that is not offered yet, each once a chat; and, when
    they asked for neither, a call time once (18 Dec 2026: a lead left with "our team will contact you soon" had no time to call)."""
    if not _has_number(d) or (d.get("booking") or {}).get("stage") == "when":
        return None
    done = set(d.get("booking_kinds") or ([d["booking"]["kind"]] if d.get("booking") else []))
    if d.get("visit_wanted") and "visit" not in done:
        return "visit"
    st = d.get("booking") or {}
    let_go = st.get("kind") == "call" and st.get("unasked") and st.get("stage") == "dropped"   # our unasked offer, passed over
    if d.get("callback_requested") and ("call" not in done or let_go) and "visit" not in done:   # a visit's own call confirms it
        return "call"
    if d.get("lead_done") and not done:
        return "call"
    return None


def _slots(kind: str, now: datetime) -> List[W.Window]:
    return W.visit_days(now, 2) if kind == "visit" else W.offers("call", now, 2)


def offer(d: dict, kind: str, lang: str, now: datetime) -> Tuple[str, List[str]]:
    """The question and its quick replies: the next two times, then 'Another day/time'; a call they did not ask for also gets
    'Any time', and is let go at anything but a time."""
    unasked = kind == "call" and not d.get("callback_requested")
    d["booking"] = {"kind": kind, "stage": "when", "offered_at": now, **({"unasked": True} if unasked else {})}
    d["booking_kinds"] = sorted(set(d.get("booking_kinds") or []) | {kind})
    quick = [W.button(w, now) for w in _slots(kind, now)] + [_pick(ANOTHER[kind], lang)]
    return _pick(OFFER[kind], lang), quick + ([_pick(ANY_TIME, lang)] if unasked else [])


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
    if kind == "call" and (t.lower() == _pick(ANY_TIME, lang).lower() or ANY_TIME_RX.match(t)):
        st["stage"] = "dropped"
        return _pick(ANY_TIME_OK, lang), []
    day = st.get("day")
    if day:   # we asked the hour of a day they gave: read it on that day, else the day alone is booked
        if is_question(t):   # a question instead: the day is booked, said after the answer, and the question answered as usual
            d["booking_said"] = book(d, kind, W.Window(**day), lang, now)
            return None
        w = W.read_on(W.Window(**day), t, now, kind)
        return book(d, kind, w if w and w.exact else W.Window(**day), lang, now), []
    if st.get("unasked") and is_question(t):   # "what is the price now?" after our offer is a question, not a call time
        st["stage"] = "dropped"
        return None
    w = W.read(t, now, kind)
    if w and kind == "visit" and not w.exact and not st.get("hour_asked"):
        # 'Saturday': the hour, asked once, so the visit has a time someone is reminded of (18 Dec 2026 review)
        st.update(hour_asked=True, day=_window_dict(w))
        return _pick(ASK_HOUR, lang, when=W.day_label(w, now)), [_pick(PART, lang) for PART in PARTS_OF_DAY]
    if w:
        return book(d, kind, w, lang, now), []
    if st.get("unasked"):   # our offer, not their ask: anything but a time lets it go, and the message is answered as usual
        st["stage"] = "dropped"
        return None
    if t.lower() == _pick(ANOTHER[kind], lang).lower() or t.lower() in ("another day", "another time", "other day", "other time"):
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
