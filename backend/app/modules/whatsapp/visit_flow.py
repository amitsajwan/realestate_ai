"""Booking a site visit in a 1:1 chat (2026-12-05 review): our messages say "reply VISIT to book a site visit", but "Visit" started
the buy-or-rent questions, and "Visit timing tomorrow morning" got a guide's link. Now VISIT, or any message about visiting, books one:

  1. no day or time in it: we ask for the day and time (once more if the answer has neither, then the team fixes it by phone);
  2. a day or time (in it, or in the answer): we keep their words, leave a visit task for the team (on WhatsApp the lead's follow-up
     and an alert, service._tasks) and confirm that the team will call to fix the slot.

The project is the one this chat is about, when there is one. The state is `conv["visit"]`: {stage: "when" | "booked", project,
when, asks}. Nothing here promises a slot: a person confirms it."""
import re
from datetime import datetime
from typing import Optional

from . import lang as L

# "VISIT", "site visit", "book a visit", "visit timing tomorrow morning", "can I visit on Sunday?", "site dekhna hai", विज़िट, भेट द्यायची
VISIT_WORD = re.compile(r"\b(?:site\s*)?visit\b|\bsite\s+(?:dekh\w*|pahay\w*|baghay\w*)|\bdekhne\s+aana\b|विज़िट|विजिट|व्हिजिट|"
                        r"साइट\s+देख|साईट\s+पाह|भेट\s+द्या", re.I)
NOT_NOW = re.compile(r"^\W*(no|nope|not now|later|cancel|skip|nahi|nako|baad mein|nantar|abhi nahi|नहीं|नको|नंतर)\W*$", re.I)
_DAYS = (r"today|tonight|tomorrow|tomorow|tommorow|tmrw|tmr|day after tomorrow|this weekend|weekend|next week|"
         r"mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?|"
         r"aaj|kal|parso|parson|udya|udyaa|ravivar|shanivar|somvar")
_MONTHS = r"jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec"
_TIMES = r"morning|afternoon|evening|noon|subah|shaam|sham|dopahar|sakali|sandhyakali"
WHEN = re.compile(rf"\b(?:{_DAYS})\b|\b\d{{1,2}}(?:st|nd|rd|th)?\s*(?:{_MONTHS})[a-z]*\b|\b(?:{_MONTHS})[a-z]*\s+\d{{1,2}}(?:st|nd|rd|th)?\b|"
                  rf"\b\d{{1,2}}\s*/\s*\d{{1,2}}\b|\b\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm|a\.m\.|p\.m\.|baje|vajta)\b|\b(?:{_TIMES})\b|"
                  r"आज|कल|परसों|उद्या|परवा|सुबह|शाम|दोपहर|सकाळी|संध्याकाळी|दुपारी|रविवार|शनिवार|सोमवार|बजे|वाजता", re.I)
MAX_ASKS = 2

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
DROPPED = {
    "en": "No problem. Write VISIT any time to fix one.",
    "hi": "कोई बात नहीं। जब चाहें VISIT लिखें, हम विज़िट तय कर देंगे।",
    "hinglish": "Koi baat nahi. Jab chahein VISIT likhiye, hum visit fix kar denge.",
    "mr": "काही हरकत नाही. कधीही VISIT लिहा, आम्ही भेट ठरवू.",
    "mr_latn": "Kahi harkat nahi. Kadhihi VISIT liha, aamhi visit tharavu.",
}
ABOUT = {"en": " to {p}", "hi": " ({p})", "hinglish": " ({p})", "mr": " ({p})", "mr_latn": " ({p})"}
PROJECT_KINDS = ("register", "project", "listing")


def asks_visit(text: str) -> bool:
    return bool(VISIT_WORD.search(text or ""))


def when_of(text: str) -> Optional[str]:
    """The day and time in their own words ('tomorrow morning', 'Saturday 11 am'), or None when the message names neither."""
    found = [m.group(0).strip() for m in WHEN.finditer(text or "")]
    return " ".join(dict.fromkeys(found))[:80] or None


def project_of(conv: dict) -> Optional[str]:
    """The project or home this chat is about, from where they came (a project page, a listing's code), else None."""
    ctx = conv.get("context") or {}
    if ctx.get("kind") in PROJECT_KINDS or ctx.get("listing_id"):
        return (ctx.get("title") or "").strip()[:80] or None
    return None


def _about(project: Optional[str], lang: str) -> str:
    return L.pick(ABOUT, lang, p=project) if project else ""


def _book(conv: dict, when: Optional[str], lang: str, now: datetime, channel: str) -> str:
    st = conv["visit"]
    st.update(stage="booked", when=when, booked_at=now)
    data = conv["data"]
    data["visit_wanted"] = True
    data["needs_human"] = True    # a person fixes the slot
    data.setdefault("questions", []).append(f"Site visit{' of ' + st['project'] if st.get('project') else ''}: {when or 'day and time to fix'}"[:200])
    if channel == "whatsapp":
        conv.setdefault("tasks", []).append({"kind": "visit", "when": when, "project": st.get("project"), "text": when or ""})
    about = _about(st.get("project"), lang)
    return L.pick(BOOKED, lang, about=about, when=when) if when else L.pick(BOOKED_NO_TIME, lang, about=about)


def start(conv: dict, text: str, lang: str, now: datetime, channel: str = "whatsapp") -> str:
    """A visit the turn planner read in words our VISIT_WORD does not know ("can I come and see it on Sunday?"): booked, or asked for its
    day and time."""
    conv["visit"] = st = {"stage": "when", "project": project_of(conv), "asks": 0}
    when = when_of(text)
    if when:
        return _book(conv, when, lang, now, channel)
    return L.pick(ASK, lang, about=_about(st.get("project"), lang))


def turn(conv: dict, text: str, lang: str, now: datetime, channel: str = "whatsapp") -> Optional[str]:
    """The reply when this message asks for a visit or answers our 'which day and time?'; None when it is about something else."""
    st = conv.get("visit") or {}
    t = (text or "").strip()
    if st.get("stage") == "when" and not asks_visit(t):
        when = when_of(t)
        if when:
            return _book(conv, when, lang, now, channel)
        if NOT_NOW.match(t):
            st["stage"] = "dropped"
            return L.pick(DROPPED, lang)
        if "?" in t or len(t.split()) > 6:   # a question or something else: the visit waits, the message is answered
            st["stage"] = "waiting"
            return None
        st["asks"] = st.get("asks", 0) + 1
        if st["asks"] >= MAX_ASKS:
            return _book(conv, None, lang, now, channel)
        return L.pick(ASK_AGAIN, lang)
    if not asks_visit(t):
        return None
    conv["visit"] = st = {"stage": "when", "project": project_of(conv), "asks": 0}
    when = when_of(t)
    if when:
        return _book(conv, when, lang, now, channel)
    return L.pick(ASK, lang, about=_about(st.get("project"), lang))
