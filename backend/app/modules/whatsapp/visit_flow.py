"""Booking a site visit in a 1:1 chat (2026-12-05 review): our messages say "reply VISIT to book a site visit", but "Visit" started
the buy-or-rent questions, and "Visit timing tomorrow morning" got a guide's link. Now VISIT, or any message about visiting, books one:

  1. no day or time in it: we ask for the day and time (once more if the answer has neither, then the team fixes it by phone);
  2. a day or time (in it, or in the answer): we keep their words, leave a visit task for the team (on WhatsApp the lead's follow-up
     and an alert, service._tasks) and confirm that the team will call to fix the slot.

The project is the one this chat is about, when there is one. The state is `conv["visit"]`: {stage: "when" | "booked", project,
when, start, end, asks, offered}. Nothing here promises a slot: a person confirms it.

14 Dec 2026 (docs/plan/buyer-asks.md): the day and time are read as a real window (platform.when: "tomorrow morning" is tomorrow
10:30 am-12 pm, inside the hours a visit is possible), the next two days come as buttons with "Another day", and the bot offers a
visit itself once a buyer has the project's prices and fit (sales.py, `offer`). A visit we offered unasked is never pressed: an
answer that is no day and no time is answered as anything else.

15 Dec 2026: "Yes please" to our "Would you like to see it in person?" was handed to a person as a question nobody could answer. A
bare yes to the offer is a yes to the visit: the day buttons come once more with the question, and a second bare yes gets no reply."""
import re
from datetime import datetime
from typing import List, Optional

from app.platform import when as W

from . import intents, lang as L

# "VISIT", "site visit", "book a visit", "visit timing tomorrow morning", "can I visit on Sunday?", "site dekhna hai", विज़िट, भेट द्यायची
VISIT_WORD = re.compile(r"\b(?:site\s*)?visit\b|\bsite\s+(?:dekh\w*|pahay\w*|baghay\w*)|\bdekhne\s+aana\b|विज़िट|विजिट|व्हिजिट|"
                        r"साइट\s+देख|साईट\s+पाह|भेट\s+द्या", re.I)
NOT_NOW = re.compile(r"^\W*(no|nope|not now|later|cancel|skip|nahi|nako|baad mein|nantar|abhi nahi|नहीं|नको|नंतर)\W*$", re.I)
MAX_ASKS = 2
ANOTHER = re.compile(r"\b(?:another|other|different|some\s+other)\s+(?:day|time)\b|\bdusr[ae]\s+din\b|\bdusra\s+divas\b", re.I)

ASK = {
    "en": "Happy to fix a site visit{about}. Which day and time suit you? For example: Saturday 11 am.",
    "hi": "साइट विज़िट{about} ज़रूर तय करेंगे। आपके लिए कौन सा दिन और समय ठीक है? जैसे: शनिवार सुबह 11 बजे।",
    "hinglish": "Site visit{about} zaroor fix karenge. Aapke liye kaunsa din aur time theek hai? Jaise: Saturday 11 baje.",
    "mr": "साइट व्हिजिट{about} नक्की ठरवू. तुमच्यासाठी कोणता दिवस आणि वेळ सोयीची आहे? उदा. शनिवार सकाळी 11 वाजता.",
    "mr_latn": "Site visit{about} nakki tharavu. Tumchyasathi konta divas ani vel soyichi aahe? Udaharanarth: Shanivar 11 vajta.",
}
ASK_AGAIN = {
    "en": "Please write the day and time for the visit, for example: tomorrow 5 pm.",
    "hi": "कृपया विज़िट का दिन और समय लिखें, जैसे: कल शाम 5 बजे।",
    "hinglish": "Visit ka din aur time likhiye, jaise: kal shaam 5 baje.",
    "mr": "कृपया भेटीचा दिवस आणि वेळ लिहा, उदा. उद्या संध्याकाळी 5 वाजता.",
    "mr_latn": "Krupaya visit cha divas ani vel liha, udaharanarth: udya sandhyakali 5 vajta.",
}
OFFER = {
    "en": "Would you like to see {p} in person? Pick a day below, or write the one that suits you.",
    "hi": "क्या आप {p} खुद देखना चाहेंगे? नीचे से दिन चुनें, या अपना दिन लिखें।",
    "hinglish": "Kya aap {p} khud dekhna chahenge? Neeche se din chunein, ya apna din likhein.",
    "mr": "तुम्हाला {p} प्रत्यक्ष बघायला आवडेल का? खालून दिवस निवडा, किंवा तुमचा दिवस लिहा.",
    "mr_latn": "Tumhala {p} pratyaksha baghayla aavdel ka? Khalun divas nivda, kiva tumcha divas liha.",
}
THE_SITE = {"en": "the site", "hi": "साइट", "hinglish": "site", "mr": "साइट", "mr_latn": "site"}
ANOTHER_DAY = {"en": "Another day", "hi": "दूसरा दिन", "hinglish": "Doosra din", "mr": "दुसरा दिवस", "mr_latn": "Dusra divas"}
BOOKED = {
    "en": "Noted: a site visit{about}, {when}. Our team will call you on this number to confirm the slot.",
    "hi": "नोट कर लिया: साइट विज़िट{about}, {when}। हमारी टीम स्लॉट पक्का करने के लिए इसी नंबर पर कॉल करेगी।",
    "hinglish": "Note kar liya: site visit{about}, {when}. Hamari team slot confirm karne ke liye isi number par call karegi.",
    "mr": "नोंद केली: साइट व्हिजिट{about}, {when}. आमची टीम वेळ निश्चित करण्यासाठी याच नंबरवर कॉल करेल.",
    "mr_latn": "Nond keli: site visit{about}, {when}. Aamchi team vel nishchit karnyasathi yach number var call karel.",
}
BOOKED_NO_TIME = {
    "en": "Noted: you would like a site visit{about}. Our team will call you on this number to fix a day and time.",
    "hi": "नोट कर लिया: आप साइट विज़िट{about} करना चाहते हैं। हमारी टीम दिन और समय तय करने के लिए इसी नंबर पर कॉल करेगी।",
    "hinglish": "Note kar liya: aap site visit{about} karna chahte hain. Hamari team din aur time fix karne ke liye isi number par call karegi.",
    "mr": "नोंद केली: तुम्हाला साइट व्हिजिट{about} करायची आहे. आमची टीम दिवस आणि वेळ ठरवण्यासाठी याच नंबरवर कॉल करेल.",
    "mr_latn": "Nond keli: tumhala site visit{about} karaychi aahe. Aamchi team divas ani vel tharavnyasathi yach number var call karel.",
}
BOOKED_DAY = {
    "en": "Noted: a site visit{about} on {when}. Our team will call you on this number to fix the time.",
    "hi": "नोट कर लिया: साइट विज़िट{about}, {when}। हमारी टीम समय तय करने के लिए इसी नंबर पर कॉल करेगी।",
    "hinglish": "Note kar liya: site visit{about}, {when}. Hamari team time fix karne ke liye isi number par call karegi.",
    "mr": "नोंद केली: साइट व्हिजिट{about}, {when}. आमची टीम वेळ ठरवण्यासाठी याच नंबरवर कॉल करेल.",
    "mr_latn": "Nond keli: site visit{about}, {when}. Aamchi team vel tharavnyasathi yach number var call karel.",
}
# "Saturday": the hour is asked once, so the visit has a time someone is reminded of (18 Dec 2026 review); any answer but a time
# keeps the day, and a person fixes the hour as before
ASK_HOUR = {
    "en": "What time on {when} suits you?",
    "hi": "{when} को कितने बजे ठीक रहेगा?",
    "hinglish": "{when} ko kitne baje theek rahega?",
    "mr": "{when} रोजी किती वाजता सोयीचे आहे?",
    "mr_latn": "{when} roji kiti vajta soyiche aahe?",
}
PARTS_OF_DAY = [
    {"en": "Morning", "hi": "सुबह", "hinglish": "Subah", "mr": "सकाळी", "mr_latn": "Sakali"},
    {"en": "Afternoon", "hi": "दोपहर", "hinglish": "Dopahar", "mr": "दुपारी", "mr_latn": "Dupari"},
    {"en": "Evening", "hi": "शाम", "hinglish": "Shaam", "mr": "संध्याकाळी", "mr_latn": "Sandhyakali"},
]
DROPPED = {
    "en": "No problem. Write VISIT any time to fix one.",
    "hi": "कोई बात नहीं। जब चाहें VISIT लिखें, हम विज़िट तय कर देंगे।",
    "hinglish": "Koi baat nahi. Jab chahein VISIT likhiye, hum visit fix kar denge.",
    "mr": "काही हरकत नाही. कधीही VISIT लिहा, आम्ही भेट ठरवू.",
    "mr_latn": "Kahi harkat nahi. Kadhihi VISIT liha, aamhi visit tharavu.",
}
# "In next month", "after 15 days": an answer, though no day we can book. The visit is noted with their words for a person to fix;
# platform.when reads "after 2 months" as after 2 o'clock, so this is looked at first
VAGUE_WHEN = re.compile(r"\b(?:next|coming)\s+(?:month|year)\b|\b(?:after|in)\s+(?:a|one|two|three|few|a\s+few|some|\d{1,2})\s+(?:days?|weeks?|months?)\b|"
                        r"\b(?:agl[ei]|pudh(?:chya|il))\s+(?:mahine|mahina|mahinyat)\b|अगले\s+महीने|पुढच्या\s+महिन्यात", re.I)
# a day or a clock time beside it, or a word that says it is about something else: not this
NOT_VAGUE = re.compile(r"\d\s*(?:a\.?m|p\.?m)\b|\d:\d\d|\b(?:baje|vajta|today|tomorrow|(?:mon|tues|wednes|thurs|fri|satur|sun)day|sat|sun)\b|"
                       r"\b(?:not|no|cannot|can't|won't|buy|buying|shift|move|moving|possession|loan|pay)\b|\?", re.I)
VAGUE_WORDS = 8
ABOUT = {"en": " to {p}", "hi": " ({p})", "hinglish": " ({p})", "mr": " ({p})", "mr_latn": " ({p})"}
PROJECT_KINDS = ("register", "project", "listing")


def vague_when(text: str) -> bool:
    return bool(VAGUE_WHEN.search(text) and not NOT_VAGUE.search(text) and len(text.split()) <= VAGUE_WORDS)


def asks_visit(text: str) -> bool:
    return bool(VISIT_WORD.search(text or ""))


def project_of(conv: dict) -> Optional[str]:
    """The project or home this chat is about, from where they came (a project page, a listing's code), else None."""
    ctx = conv.get("context") or {}
    if ctx.get("kind") in PROJECT_KINDS or ctx.get("listing_id"):
        return (ctx.get("title") or "").strip()[:80] or None
    return None


def _about(project: Optional[str], lang: str) -> str:
    return L.pick(ABOUT, lang, p=project) if project else ""


def _book(conv: dict, w: Optional[W.Window], lang: str, now: datetime, channel: str, said: str = "") -> str:
    st = conv["visit"]
    when = (W.label(w, now) if w.exact else W.day_label(w, now)) if w else None
    st.update(stage="booked", when=when, booked_at=now, start=w.start if w else None, end=w.end if w else None)
    data = conv["data"]
    data["visit_wanted"] = True
    data["needs_human"] = True    # a person fixes the slot
    said = f'day and time to fix, they said "{said[:80]}"' if said else ""
    data.setdefault("questions", []).append(f"Site visit{' of ' + st['project'] if st.get('project') else ''}: {when or said or 'day and time to fix'}"[:200])
    if channel == "whatsapp":
        conv.setdefault("tasks", []).append({"kind": "visit", "when": when or said or None, "project": st.get("project"), "text": when or said,
                                             **({"start": w.start, "end": w.end} if w else {})})
        conv["_send_pin"] = True   # brain.py sends the project's map pin with the confirmation, when we have one
    about = _about(st.get("project"), lang)
    if w and not w.exact:   # a day without a time: the day is kept, a person fixes the hour
        return L.pick(BOOKED_DAY, lang, about=about, when=when)
    return L.pick(BOOKED, lang, about=about, when=when) if when else L.pick(BOOKED_NO_TIME, lang, about=about)


def _ask_hour(conv: dict, w: W.Window, lang: str, now: datetime, channel: str) -> str:
    st = conv["visit"]
    _book(conv, w, lang, now, channel)   # the day goes on the lead now, so a buyer who never answers the hour keeps it
    st.update(stage="when", hour_asked=True, day={f: getattr(w, f) for f in W.Window.__dataclass_fields__})
    conv["_buttons"] = [L.pick(part, lang) for part in PARTS_OF_DAY]
    return L.pick(ASK_HOUR, lang, when=W.day_label(w, now))


def _day_or_hour(conv: dict, w: W.Window, lang: str, now: datetime, channel: str) -> str:
    """A time books it; a day alone asks its hour, once."""
    if not w.exact and not conv["visit"].get("hour_asked"):
        return _ask_hour(conv, w, lang, now, channel)
    return _book(conv, w, lang, now, channel)


def slots(now: datetime, n: int = 2) -> List[W.Window]:
    """The visit times the buttons offer (platform.when.visit_days: a weekend day first)."""
    return W.visit_days(now, n)


def _buttons(conv: dict, lang: str, now: datetime) -> None:
    conv["_buttons"] = [W.button(w, now) for w in slots(now)] + [L.pick(ANOTHER_DAY, lang)]


def offer(conv: dict, project: Optional[str], lang: str, now: datetime) -> str:
    """The bot's own 'would you like to see it?', with the next two days as buttons (sales.py). Unasked, so never pressed."""
    conv["visit"] = {"stage": "when", "project": project, "asks": 0, "offered": True, "offered_at": now}
    _buttons(conv, lang, now)
    return L.pick(OFFER, lang, p=project or L.pick(THE_SITE, lang))


def start(conv: dict, text: str, lang: str, now: datetime, channel: str = "whatsapp") -> str:
    """A visit the turn planner read in words our VISIT_WORD does not know ("can I come and see it on Sunday?"): booked, or asked for its
    day and time."""
    conv["visit"] = st = {"stage": "when", "project": project_of(conv), "asks": 0}
    if vague_when(text):
        return _book(conv, None, lang, now, channel, said=text)
    w = W.read(text, now, "visit")
    if w:
        return _day_or_hour(conv, w, lang, now, channel)
    _buttons(conv, lang, now)
    return L.pick(ASK, lang, about=_about(st.get("project"), lang))


def turn(conv: dict, text: str, lang: str, now: datetime, channel: str = "whatsapp") -> Optional[str]:
    """The reply when this message asks for a visit or answers our 'which day and time?'; None when it is about something else."""
    st = conv.get("visit") or {}
    t = (text or "").strip()
    if st.get("stage") == "when" and st.get("day"):   # we asked the hour of the day they gave
        day = W.Window(**st["day"])
        w = W.read_on(day, t, now, "visit")
        if "?" in t:   # a question instead: the day is kept and the question answered as usual
            _book(conv, day, lang, now, channel)
            return None
        return _book(conv, w if w and w.exact else day, lang, now, channel)
    if st.get("stage") == "when" and not asks_visit(t):
        if NOT_NOW.match(t):
            st["stage"] = "dropped"
            return L.pick(DROPPED, lang)
        if vague_when(t):
            return _book(conv, None, lang, now, channel, said=t)
        w = W.read(t, now, "visit")
        if w:
            return _day_or_hour(conv, w, lang, now, channel)
        if ANOTHER.search(t) or t.lower() == L.pick(ANOTHER_DAY, lang).lower():
            # they want a visit: from here it is asked for like one they asked for, and the day and time are written out once. An
            # answer with neither ("In next month") books it for a person to fix, not the same line again (29 Dec 2026: STOP)
            st["offered"], st["asks"] = False, MAX_ASKS - 1
            return L.pick(ASK_AGAIN, lang)
        if (st.get("offered") and intents.says_yes(t)) or (st.get("nudged") and intents.acknowledges(t)):
            if st.get("nudged"):
                return ""   # the day buttons are on the message before: nothing new to say
            st["offered"], st["nudged"] = False, True   # a yes to our offer: they want a visit
            _buttons(conv, lang, now)
            return L.pick(ASK, lang, about=_about(st.get("project"), lang))
        if st.get("offered") or "?" in t or len(t.split()) > 6:   # a question or something else: the visit waits, the message is answered
            st["stage"] = "waiting"
            return None
        st["asks"] = st.get("asks", 0) + 1
        if st["asks"] >= MAX_ASKS:
            return _book(conv, None, lang, now, channel)
        return L.pick(ASK_AGAIN, lang)
    if not asks_visit(t):
        return None
    if st.get("stage") == "booked" and not W.read(t, now, "visit"):
        return None   # "visit" again after booking, with no new time: what they ask is answered, the booking stands
    return start(conv, t, lang, now, channel)
