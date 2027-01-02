"""A site visit in a 1:1 chat. The bot never books one (owner, 1 Jan 2027: "we should not book, human can after checking with
sales"; "Ai can ask for preferred days but no setup"). It asks which days suit them, keeps their words for the team and says our
consultant will reach them shortly. A person books the visit in Studio (inbox/desk.outcome).

From 5 Dec 2026 ("reply VISIT to book a site visit" started the buy-or-rent questions) VISIT, or any message about visiting, starts this:

  1. no day in it: we ask which days suit them (once more if the answer names none, then the team asks);
  2. days (in it, or in the answer): their words are kept (platform.when.preference) and a visit task is left for the team (on
     WhatsApp the lead's follow-up and an alert, service._tasks).

The project is the one this chat is about, when there is one. The state is `conv["visit"]`: {stage: "when" | "booked", project,
when, asks, offered}; "booked" means their days are noted, nothing more.

The next two days come as buttons with "Another day", and the bot offers a visit itself once a buyer has the project's prices and
fit (sales.py, `offer`). A visit we offered unasked is never pressed: an answer that names no day is answered as anything else.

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
    "en": "Happy to arrange a site visit{about}. Which days suit you? For example: Saturday or Sunday.",
    "hi": "साइट विज़िट{about} के लिए आपको कौन से दिन ठीक रहेंगे? जैसे: शनिवार या रविवार।",
    "hinglish": "Site visit{about} ke liye aapko kaunse din theek rahenge? Jaise: Saturday ya Sunday.",
    "mr": "साइट व्हिजिट{about} साठी तुम्हाला कोणते दिवस सोयीचे आहेत? उदा. शनिवार किंवा रविवार.",
    "mr_latn": "Site visit{about} sathi tumhala konte divas soyiche aahet? Udaharanarth: Shanivar kiva Ravivar.",
}
ASK_AGAIN = {
    "en": "Please write the days that suit you, for example: Saturday or Sunday.",
    "hi": "कृपया वे दिन लिखें जो आपको ठीक रहें, जैसे: शनिवार या रविवार।",
    "hinglish": "Apne theek din likhiye, jaise: Saturday ya Sunday.",
    "mr": "कृपया तुम्हाला सोयीचे दिवस लिहा, उदा. शनिवार किंवा रविवार.",
    "mr_latn": "Krupaya soyiche divas liha, udaharanarth: Shanivar kiva Ravivar.",
}
OFFER = {
    "en": "Would you like to see {p} in person? Tap a day below, or write the days that suit you.",
    "hi": "क्या आप {p} खुद देखना चाहेंगे? नीचे से दिन चुनें, या अपने दिन लिखें।",
    "hinglish": "Kya aap {p} khud dekhna chahenge? Neeche se din chunein, ya apne din likhein.",
    "mr": "तुम्हाला {p} प्रत्यक्ष बघायला आवडेल का? खालून दिवस निवडा, किंवा तुमचे दिवस लिहा.",
    "mr_latn": "Tumhala {p} pratyaksha baghayla aavdel ka? Khalun divas nivda, kiva tumche divas liha.",
}
THE_SITE = {"en": "the site", "hi": "साइट", "hinglish": "site", "mr": "साइट", "mr_latn": "site"}
ANOTHER_DAY = {"en": "Another day", "hi": "दूसरा दिन", "hinglish": "Doosra din", "mr": "दुसरा दिवस", "mr_latn": "Dusra divas"}
# no time and no deadline for what the team will do (owner, 30 Dec 2026)
NOTED = {
    "en": "Noted. Our consultant will reach you shortly.",
    "hi": "नोट कर लिया। हमारे कंसल्टेंट जल्द ही आपसे संपर्क करेंगे।",
    "hinglish": "Note kar liya. Hamare consultant jald hi aapse contact karenge.",
    "mr": "नोंद केली. आमचे कन्सल्टंट लवकरच तुमच्याशी संपर्क साधतील.",
    "mr_latn": "Nond keli. Aamche consultant lavkarach tumchyashi sampark sadhtil.",
}
DROPPED = {
    "en": "No problem. Write VISIT any time to fix one.",
    "hi": "कोई बात नहीं। जब चाहें VISIT लिखें, हम विज़िट तय कर देंगे।",
    "hinglish": "Koi baat nahi. Jab chahein VISIT likhiye, hum visit fix kar denge.",
    "mr": "काही हरकत नाही. कधीही VISIT लिहा, आम्ही भेट ठरवू.",
    "mr_latn": "Kahi harkat nahi. Kadhihi VISIT liha, aamhi visit tharavu.",
}
# "In next month", "after 15 days": an answer too. platform.when reads "after 2 months" as after 2 o'clock, so this is looked at
# first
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


def note(conv: dict, lang: str, now: datetime, channel: str, said: str = "") -> str:
    """Their days, kept for a person: on the chat, and on WhatsApp as a task on the lead. Nothing is booked. -> the reply."""
    st = conv["visit"]
    when = W.preference(said, now) if said.strip() else None
    st.update(stage="booked", when=when, booked_at=now)
    st.pop("day", None)
    data = conv["data"]
    data["visit_wanted"] = True
    data["needs_human"] = True    # a person books it
    about = f"Site visit{' of ' + st['project'] if st.get('project') else ''}"
    data.setdefault("questions", []).append(f"{about}: {'prefers ' + when if when else 'days not said'}"[:200])
    if channel == "whatsapp":
        conv.setdefault("tasks", []).append({"kind": "visit", "when": when, "project": st.get("project"), "text": when})
    return L.pick(NOTED, lang)


def names_days(text: str, now: datetime) -> bool:
    """Whether this answers "which days suit you?": a day, a date, "weekends", "next month"."""
    return vague_when(text) or bool(W.read(text, now, "visit")) or ("?" not in text and len(text.split()) <= 12 and bool(W.DAYS.search(text)))


def slots(now: datetime, n: int = 2) -> List[W.Window]:
    """The visit times the buttons offer (platform.when.visit_days: a weekend day first)."""
    return W.visit_days(now, n)


def _buttons(conv: dict, lang: str, now: datetime) -> None:
    days = [W.day_label(w, now) for w in slots(now)]
    conv["_buttons"] = [d[:1].upper() + d[1:] for d in days] + [L.pick(ANOTHER_DAY, lang)]


def offer(conv: dict, project: Optional[str], lang: str, now: datetime) -> str:
    """The bot's own 'would you like to see it?', with the next two days as buttons (sales.py). Unasked, so never pressed."""
    conv["visit"] = {"stage": "when", "project": project, "asks": 0, "offered": True, "offered_at": now}
    _buttons(conv, lang, now)
    return L.pick(OFFER, lang, p=project or L.pick(THE_SITE, lang))


def start(conv: dict, text: str, lang: str, now: datetime, channel: str = "whatsapp") -> str:
    """A visit the turn planner read in words our VISIT_WORD does not know ("can I come and see it on Sunday?"): their days noted,
    or asked for."""
    conv["visit"] = st = {"stage": "when", "project": project_of(conv), "asks": 0}
    if names_days(text, now) or W.DAYS.search(text):
        return note(conv, lang, now, channel, said=text)
    _buttons(conv, lang, now)
    return L.pick(ASK, lang, about=_about(st.get("project"), lang))


def turn(conv: dict, text: str, lang: str, now: datetime, channel: str = "whatsapp") -> Optional[str]:
    """The reply when this message asks for a visit or answers our "which days?"; None when it is about something else."""
    st = conv.get("visit") or {}
    t = (text or "").strip()
    if st.get("stage") == "when" and not asks_visit(t):
        if NOT_NOW.match(t):
            st["stage"] = "dropped"
            return L.pick(DROPPED, lang)
        if names_days(t, now):
            return note(conv, lang, now, channel, said=t)
        if ANOTHER.search(t) or t.lower() == L.pick(ANOTHER_DAY, lang).lower():
            # they want a visit: from here it is asked for like one they asked for, and the days are asked once. An answer that
            # names none notes the visit for a person, not the same line again (29 Dec 2026: STOP)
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
            return note(conv, lang, now, channel)
        return L.pick(ASK_AGAIN, lang)
    if not asks_visit(t):
        return None
    if st.get("stage") == "booked" and not (W.read(t, now, "visit") or W.DAYS.search(t)):
        return None   # "visit" again after their days were noted, with no new day: what they ask is answered
    return start(conv, t, lang, now, channel)
