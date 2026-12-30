"""The conversation: pure logic (no database, no network except an optional LLM call and an optional home finder the caller passes in), so it
is easy to test and reuse for other channels.

State lives in a plain dict (`data`). One call to `turn()` reads the visitor's message, updates the state, answers any question from the vetted
knowledge base (or, failing that, from an LLM restricted to that knowledge and checked before use), shows matching homes once the area, BHK and
budget are known, and then asks for the next missing detail.

Rules the tests hold us to:
- a known slot is never asked again; intent (buy / rent) is inferred from what the buyer says (a budget in lakh or crore means buy; rent,
  per month, deposit mean rent); each question is asked at most twice;
- the number is asked at most twice per conversation, only after we gave something (an answer, homes, or a hand-off), the consent sentence is
  shown once, next to the first ask, and 'Not now' pauses the asking for at least five turns;
- a phone number is only accepted after the visitor has seen the consent line, and never guessed; the bot never repeats a full number;
- after the website lead is made the funnel stops: we answer questions and show homes, we never start the questions again;
- sample homes are always labelled; homes and prices come only from the finder (the agent's live listings), never invented.

Audience: `data["audience"]` is set by the website chat from the page. "agent" (the pages for agents) greets agents and offers the agents'
answers; "buyer" (every other page, agents' own sites too) never offers them, and someone saying they are an agent there gets one line
pointing to /agents. None (WhatsApp, where agents do write) answers agents as before.

Language: when `data["localise"]` is set (the website chat) the fixed sentences follow the buyer's language (phrases.py). WhatsApp leaves it off
and translates the English sentences itself.
"""
import re
from dataclasses import dataclass, field
from typing import Awaitable, Callable, List, Optional

from app.core import brand
from app.modules.engage.brain import INSULT, OBJECTION, TRUST_ASK
from app.modules.knowledge import site
from app.modules.knowledge.reply import answer as grounded_answer, detect_language, has_topic, topics_in
from app.platform.text import ABROAD_PHONE, made_up_mobile, normalize_phone
from app.modules.tracking import requirement as rq

from . import phrases, places
from .phrases import WHATSAPP, ack_word, asked_language, list_what, quick as qr, quick_for as qr_for, say

WHATSAPP_LABEL = WHATSAPP

CONSENT = say("consent")
ORDER = ["tx", "locality", "unit_kind", "bhk", "budget", "timeline", "name", "phone"]
SOFT = ("page", "history", "web")   # where a detail came from when the buyer did not say it: a stated one replaces it
MAX_ASKS = 2            # any one question
MAX_PHONE_ASKS = 2      # the number, per conversation
SNOOZE_TURNS = 5        # after 'Not now'
PHONE_GAP_TURNS = 3     # never ask for the number in back-to-back replies
MAX_NAME_USES = 2
GREETING = re.compile(r"^\W*(hi+|hello+|hey+|namaste|namaskar|hii+|good (morning|afternoon|evening)|नमस्ते|नमस्कार)\W*$", re.I)
YES = re.compile(r"^\W*(yes|y|yeah|yep|ok|okay|sure|haan|ha|ho|confirm|please do)\W*$", re.I)
NO = re.compile(r"^\W*(no|nope|not now|later|skip|nahi|nako|no thanks|na|maybe later|abhi nahi|baad mein|aata nako|nantar|अभी नहीं|आता नको)\W*$", re.I)
HUMAN = re.compile(r"\b(talk|speak|connect|call)\b.*\b(human|person|agent|someone|team|me)\b|\bcall me\b|\breal person\b", re.I)
# a mobile as buyers type it: with +91 or 91, or with the 0 dialled before a mobile ("09767971656", 2026-11-18: refused as
# "not a number" on Sai Hemant's page)
# or from abroad, with + or 00 and the country code
PHONE_RX = re.compile(ABROAD_PHONE.pattern + r"|(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")
QUESTION = re.compile(r"\?|^\s*(what|how|why|when|where|which|who|is|are|can|could|do|does|will|should|kya|kaise|kitna|kitni|kab|kaun|kahan)\b", re.I)
RENT_WORDS = re.compile(r"\b(rent|rental|renting|kiraya|kiraye|kirae|lease|per month|a month|monthly|deposit|bhade|bhadyane|bhada)\b|/\s*month|\bpm\b|किराए|किराया|भाड्याने", re.I)
BUY_WORDS = re.compile(r"\b(buy|buying|purchase|kharid\w*|ghar lena|invest\w*|vikat|own a)\b|खरीद|विकत", re.I)
ABOUT = re.compile(r"^\W*(tell me (more )?about (it|this|this home|the home)|details( please)?|about this home|iske baare mein( batao)?|"
                   r"yabaddal sanga|इसके बारे में बताइए|याबद्दल सांगा)\W*$", re.I)
HOMES = re.compile(r"\b(similar|show (me )?(some |the |more )?(homes|options|flats|houses|listings|properties|matches)|any (homes|flats|houses|listings)|"
                   r"(home|flat|house|more) options|what (homes|flats) do you have|(which|what|any) projects|projects (are )?(available|there|in)|ghar dikhao|aise aur ghar|asech ghar|ghare dakhva|flat dikhao)\b|"
                   r"घर दिखाइए|ऐसे और घर|असेच घर|घरे दाखवा", re.I)
# they want us to name projects: the area's hot ones go up at once (chat/projects.py)
HOT = re.compile(r"\b(hot|popular|trending|good|best|top|acche|achhe|changle)\s+(\w+\s+)?(projects?|homes?|flats?|options?)\b|\bsuggest|\brecommend|"
                 r"हॉट|अच्छे प्रोजेक्ट|चांगले प्रोजेक्ट", re.I)
SIMILAR = re.compile(r"\b(similar|aise aur|asech)\b|ऐसे और|असेच", re.I)
WHATSAPP_RX = re.compile(r"^\W*continue on whatsapp\W*$", re.I)
# 'not sure', 'you tell', 'how much will I get?' in answer to the budget question: we tell them what homes cost instead of asking again
UNSURE_BUDGET = re.compile(r"not sure|no idea|don'?t know|dont know|you (tell|suggest|say)|tell me|how much|what('?s| is) the (price|rate|cost)|"
                           r"\b(price|prices|rate|rates|depends|flexible|any budget|koi bhi|pata nahi|kitna|kitne|mahit nahi|kiti)\b|पता नहीं|माहित नाही|कितने|किती", re.I)
# 'how much is a 3 BHK in Kharadi?' off a listing page: the prices of what we have, not a general answer
PRICE_Q = re.compile(r"\b(how much|price|prices|rate|rates|cost|kitne|kitna|kiti)\b|कितने|किती", re.I)
_RENT_AMT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|hazaar|hazar|hajar)?\b", re.I)
CALL_TIME_RX = re.compile(r"\b(?:(?:today|tomorrow|tonight|this morning|this afternoon|this evening|weekday|weekend|"
                          r"(?:on\s+)?(?:mon(?:day)?|tue(?:sday)?|wed(?:nesday)?|thu(?:rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?))\s+)?"
                          r"(?:morning|afternoon|evening|night|after work|lunch|anytime|any time|after\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|"
                          r"before\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|around\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|"
                          r"at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|between\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s+and\s+"
                          r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?)\b", re.I)
CALL_REQUEST_RX = re.compile(r"\b(?:call me|call back|call me back|please call|want a call|would like a call|call kar|phone me)\b", re.I)
CALL_DECLINE_RX = re.compile(r"\b(?:don't|dont|do not|never|no need to)\s+(?:call|phone)\b", re.I)

PROMPTS = {
    "tx": (say("ask_tx"), ["Buy", "Rent", "Just exploring"]),
    "locality": (say("ask_locality"), ["Kharadi", "Upper Kharadi", "Wagholi", "Somewhere else"]),
    "unit_kind": (say("ask_unit_kind"), ["Home", "Shop", "Office"]),
    "bhk": (say("ask_bhk"), ["1 BHK", "2 BHK", "3 BHK", "4 BHK"]),
    "budget": (say("ask_budget"), ["Under 30 lakh", "30-50 lakh", "50-80 lakh", "80 lakh to 1.2 crore", "1.2 to 2 crore", "Above 2 crore",
                                   "Not sure"]),
    "timeline": (say("ask_timeline"), ["Right now", "In 1-3 months", "In 3-6 months", "Just looking"]),
    "name": (say("ask_name"), []),
    "phone": (f"{say('ask_phone')} {CONSENT}", ["Not now"]),
}
RENT_BUDGET_QUICK = ["Under 20,000/month", "20,000-35,000/month", "Above 35,000/month"]

# words that end a name ('I am Rahul and ...') or show the phrase was not a name at all ('I am looking for ...')
NOT_NAME = set("""a an the and or but so i im am is are was me my mine you your we our looking interested searching planning trying going here
there from in at on of for to with new just only also very not no yes ok okay fine good great thanks thank sure hi hello hey namaste buying
renting selling buyer seller agent owner broker investor family working moving relocating shifting coming staying living hai hoon hu hun
aur ka ki ke se mein mai main bhi ji sir madam please pls want need would like ready free available currently still bhk lakh crore rent
buy budget flat home house property apartment kharadi wagholi pune baner hinjewadi viman nagar upper this that it urgent serious sorry
confused busy happy back done fine okay calling asking writing""".split())
NAME_TRIGGER = re.compile(r"(?:\bmy name is|\bmy name's|\bi am|\bi'm|\bim|\bthis is|\bmera naam|\bmaza nav|\bmaze nav|\bmajhe nav|\bmaza naav|\bnaam)\s+(.+)", re.I)


def new_data(localise: bool = False) -> dict:
    return {"tx": None, "locality": None, "unit_kind": None, "ask_unit": False, "bhk": None, "budget_min": None, "budget_max": None, "timeline": None, "financing": None,
            "name": None, "phone": None, "pending_phone": None, "consent_shown": False, "declined": [], "asked": None,
            "lead_done": False, "questions": [], "needs_human": False, "greeted": False, "missing": [],
            # v2
            "localise": localise, "lang": "en", "turn_no": 0, "asks": {}, "phone_asks": 0, "phone_snooze_until": 0, "after_lead": False,
            "name_uses": 0, "value_given": False, "shown_sig": None, "shown_ids": [], "needs_you_sent": False, "phone_asked_turn": 0, "locality_src": None, "bhk_src": None,
            "page": None, "visit_wanted": False, "audience": None,
            "call_time": None, "callback_requested": False, "callback_offer": False,
            "awaiting_callback_time": False, "callback_task_saved": False,
            # what they read earlier in this visit (chat/visit.py, checked pages only) and the price sheets they asked for from it
            "history": [], "sheets_for": []}


def _upgrade(d: dict) -> dict:
    """Sessions stored before v2 lack the new keys."""
    for k, v in new_data().items():
        d.setdefault(k, v if not isinstance(v, (list, dict)) else type(v)())
    return d


@dataclass
class Turn:
    reply: str
    quick: List[str] = field(default_factory=list)
    lead: Optional[dict] = None       # set once, when a phone number has been confirmed with consent
    needs_human: bool = False
    cards: List[dict] = field(default_factory=list)
    notify_needs_you: bool = False    # the first time this chat needs a person: the caller alerts the agent
    follow_up: str = ""               # with cards: the next question, shown after the cards (the reply is what comes before them)
    link: Optional[dict] = None       # {label, url}: a page to open, for the home plan (chat/plan.py)


Finder = Callable[[dict, Optional[str]], Awaitable[List[dict]]]


def filled(d: dict, f: str) -> bool:
    if f == "budget":
        return d["budget_min"] is not None or d["budget_max"] is not None
    return bool(d.get(f))


def _exhausted(d: dict, f: str) -> bool:
    return f in d["declined"] or d.get("asks", {}).get(f, 0) >= MAX_ASKS


def wanted(d: dict, f: str) -> bool:
    """Whether this question belongs to what they want: a shop or office buyer is never asked how many bedrooms, and "shop or
    office?" (or "home, shop or office?" on a project that sells both, or does not say) is asked only until they say."""
    kind = d.get("unit_kind")
    if f == "bhk":
        return kind not in rq.NOT_HOMES
    if f == "unit_kind":
        return kind == "commercial" or bool(d.get("ask_unit") and not kind)
    return True


def still_to_ask(d: dict, f: str) -> bool:
    return wanted(d, f) and (f == "unit_kind" or not filled(d, f))


def note_page(d: dict) -> None:
    """What the project on the page sells (areastats.pages `use`) stands for what they want until they say: shops and offices
    alone, or a question to ask when it sells both or does not say."""
    use = (d.get("page") or {}).get("use")
    d["ask_unit"] = use in ("mixed", "unknown")
    if use == "commercial":
        _prefill(d, "unit_kind", "commercial")
        if d.get("unit_kind") in rq.NOT_HOMES:
            d["bhk"] = None
    elif use and d.get("unit_kind_src") == "page":   # they moved on to a project that sells homes
        d["unit_kind"] = d["unit_kind_src"] = None


def _take_kind(d: dict, kind: str, stating: bool) -> None:
    now = d.get("unit_kind")
    # "home" is recorded only where it answers something: a project that asks which, or a buyer who had said shop or office
    back_to_home = kind == "home" and ((not now and d.get("ask_unit")) or
                                       (now in rq.NOT_HOMES and (stating or d.get("unit_kind_src") in SOFT)))
    if kind in ("shop", "office") or (kind == "commercial" and now not in ("shop", "office")) or back_to_home:
        d["unit_kind"], d["unit_kind_src"] = kind, "buyer"
    if d.get("unit_kind") in rq.NOT_HOMES:
        d["bhk"] = None


def units_say(d: dict, key: str, lang: str, **kw) -> str:
    """`say`, in its shop-and-office words when that is what they want."""
    return say(f"{key}_com" if d.get("unit_kind") in rq.NOT_HOMES else key, lang, **kw)


def next_field(d: dict) -> Optional[str]:
    return next((f for f in ORDER if f != "phone" and still_to_ask(d, f) and not _exhausted(d, f)), None) or \
        ("phone" if not filled(d, "phone") and "phone" not in d["declined"] else None)


def _phone_in(text: str) -> Optional[str]:
    m = PHONE_RX.search(text)
    if not m:
        return None
    try:
        phone = normalize_phone(m.group(0))
    except Exception:
        return None
    return None if made_up_mobile(phone) else phone   # 9999999999 is no lead: asked again like any number we could not read


def _clean_name(words: List[str]) -> Optional[str]:
    out = []
    for w in words[:4]:
        w = w.strip(".,!'-")
        if not w or w.lower() in NOT_NAME or not re.fullmatch(r"[A-Za-z][A-Za-z'-]{1,20}", w):
            break
        out.append(w)
    if not out or len(out) > 3:
        return None
    return " ".join(x[:1].upper() + x[1:].lower() for x in out)


def _name_in(text: str, asked: Optional[str]) -> Optional[str]:
    """A name offered ('I am Rahul', 'mera naam Rahul hai', 'maza nav Rahul') or a short reply right after we asked for it."""
    t = text.strip()
    if PHONE_RX.search(t) or "?" in t:
        return None
    m = NAME_TRIGGER.search(t)
    if m:
        return _clean_name(re.split(r"[\s,]+", m.group(1).strip()))
    if asked == "name" and not NO.match(t) and not GREETING.match(t) and not YES.match(t):
        words = re.split(r"[\s,]+", t)
        if 1 <= len(words) <= 3 and all(re.fullmatch(r"[A-Za-z][A-Za-z.'-]{1,20}", w) for w in words):
            if words[-1].lower() in ("here", "this", "side"):
                words = words[:-1]
            name = _clean_name(words)
            return name if name and len(name.split()) == len(words) else None
    return None


def _rent_budget(text: str) -> Optional[tuple]:
    """'25k per month', '20,000-35,000/month', 'under 30000 rent' -> (min, max) in rupees per month."""
    low = text.lower().replace("₹", " ").replace("rs.", " ").replace("rs ", " ")
    vals = []
    for m in _RENT_AMT.finditer(low):
        n = float(m.group(1).replace(",", ""))
        n = n * 1000 if m.group(2) else n
        if 3_000 <= n <= 500_000:
            vals.append(int(n))
    if not vals:
        return None
    if len(vals) >= 2:
        return min(vals[:2]), max(vals[:2])
    if re.search(r"\b(above|over|more than|min|at least|from)\b", low):
        return vals[0], None
    return None, vals[0]


def _lakh_budget(text: str) -> bool:
    return bool(re.search(r"\d\s*(lakhs?|lak\s?hs?|laakhs?|lacs?|lacks?|laks?|lks|lkh|crores?|crs?|karod|l)\b|लाख|करोड", text, re.I))


BARE_AMOUNT = re.compile(r"^\W*(?:rs\.?|₹)?\s*(\d{1,3}(?:\.\d{1,2})?)\s*(?:only|tak|max)?\W*$", re.I)


def _bare_budget(text: str) -> Optional[int]:
    """'40' or '1.5' typed straight after the budget question: lakh from 10 up, crore below 10 (with a decimal or 1-5)."""
    m = BARE_AMOUNT.match(text or "")
    if not m:
        return None
    n = float(m.group(1))
    if 10 <= n <= 999:
        return int(n * rq.LAKH)
    if 0.5 <= n <= 5:
        return int(n * rq.CRORE)
    return None


def extract(d: dict, text: str) -> List[str]:
    """Update `d` from the visitor's message. Returns the fields that were newly filled."""
    before = {f: filled(d, f) for f in ORDER}
    t, low, asked = text.strip(), text.strip().lower(), d["asked"]

    if YES.match(t) and d["pending_phone"]:
        d["phone"], d["pending_phone"] = d["pending_phone"], None
    elif NO.match(t) and d["pending_phone"]:
        d["pending_phone"] = None
        _snooze_phone(d)
    elif NO.match(t) and asked in ("phone", None):
        _snooze_phone(d)
    elif NO.match(t) and asked and asked not in d["declined"] and not filled(d, asked):
        d["declined"].append(asked)

    found = rq.infer_from_message(t)
    if not d["tx"]:
        if RENT_WORDS.search(low):
            d["tx"] = "rent"
        elif BUY_WORDS.search(low) or (asked == "tx" and low == "buy"):
            d["tx"] = "buy"
        elif ("budget_min_inr" in found or "budget_max_inr" in found) and _lakh_budget(t):
            d["tx"] = "buy"  # a budget in lakh or crore is a purchase budget
        elif asked == "tx" and re.search(r"exploring|just looking|browsing", low):
            d["tx"] = "exploring"

    # a statement ('actually 3 BHK', 'make it Wagholi') replaces what we had; a question ('is the metro in Wagholi?') only fills a gap
    stating = not is_question(t) or bool(PRICE_Q.search(t))   # 'how much for a 2 BHK?' asks about 2 BHK now
    if found.get("localities"):
        if not d["locality"] or (stating and found["localities"][0] != d["locality"]):
            d["locality"], d["locality_src"] = found["localities"][0], "buyer"
    budget = None
    if d["tx"] == "rent" and (RENT_WORDS.search(low) or asked == "budget") and not _lakh_budget(t):
        budget = _rent_budget(t)
    elif "budget_min_inr" in found or "budget_max_inr" in found:
        budget = (found.get("budget_min_inr"), found.get("budget_max_inr"))
    if not budget and asked == "budget" and d["tx"] != "rent" and _bare_budget(t):
        budget = (None, _bare_budget(t))   # '40' after 'what budget?': up to 40 lakh
        d["tx"] = d["tx"] or "buy"
    if budget and (not filled(d, "budget") or stating):
        d["budget_min"], d["budget_max"] = budget
    kind = rq.parse_unit_kind(t)
    if kind:
        found["unit_kind"] = kind
        _take_kind(d, kind, stating)
    if found.get("bhk") and d["bhk"] and found["bhk"] != d["bhk"] and (stating or d.get("bhk_src") in SOFT):
        d["bhk"], d["bhk_src"] = None, "buyer"
    for src, dst in (("bhk", "bhk"), ("timeline", "timeline"), ("financing", "financing")):
        if found.get(src) and not d[dst] and wanted(d, dst):
            d[dst] = found[src]
    if asked == "bhk" and not d["bhk"]:
        m = re.fullmatch(r"\s*(\d(?:\.5)?)\s*(?:bhk)?\s*\+?\s*", low)
        if m and 0.5 <= float(m.group(1)) <= 10:
            d["bhk"] = float(m.group(1))
    if asked == "timeline" and not d["timeline"]:  # short typed answers to "when are you planning to move?"
        if re.search(r"just looking|exploring|browsing|not sure|no idea|dont know|don't know", low):
            d["timeline"] = "exploring"
        elif re.fullmatch(r"\W*(now|today|asap|immediately|this month|urgent|jaldi|abhi)\W*", low):
            d["timeline"] = "now"
        elif re.fullmatch(r"\W*(soon|few months|couple of months|next few months)\W*", low):
            d["timeline"] = "1_3_months"
    if asked == "locality" and not d["locality"] and not NO.match(t) and 2 <= len(t) <= 60:
        # read against Pune's places with their spellings ("Kamshey" is Kamshet); an answer naming none is never kept as their area
        # (2026-12-05: "Kamshey Na Plots" and "I Think This Is A Wrong Number Sorry" were saved as areas)
        area = places.area_in_reply(t)
        if area:
            d["locality"], d["locality_src"] = area, "buyer"
        elif not is_question(t):
            d["area_unread"] = True
    if asked == "tx" and low == "just exploring":
        d["timeline"] = d["timeline"] or "exploring"

    phone = _phone_in(t)
    if phone:
        if d["consent_shown"]:
            d["phone"], d["pending_phone"] = phone, None
        else:  # volunteered before we showed the consent line: ask to confirm first
            d["pending_phone"] = phone
    # a call asked for in so many words ("call me after 6 pm") counts whenever it comes, not only after we offered one
    if d.get("callback_offer") or d.get("awaiting_callback_time") or CALL_REQUEST_RX.search(t):
        declined_call = bool(CALL_DECLINE_RX.search(t))
        if declined_call:
            d.update(callback_requested=False, callback_offer=False, awaiting_callback_time=False, call_time=None)
        # A website visitor may send their number in a later turn after the handoff asked if they want a callback.
        if not declined_call and d.get("callback_offer") and (phone or CALL_TIME_RX.search(t)):
            d["callback_requested"] = True
        if not declined_call and CALL_REQUEST_RX.search(t):
            d["callback_requested"] = True
        call = None if declined_call else CALL_TIME_RX.search(t)
        if call:
            d["call_time"] = " ".join(call.group(0).split())[:100]
            d["callback_requested"] = True
    if not d["name"]:
        d["name"] = _name_in(t, asked)
    newly = [f for f in ORDER if filled(d, f) and not before[f]]
    if asked == "unit_kind" and found.get("unit_kind") and "unit_kind" not in newly:
        newly.append("unit_kind")   # "shop" answers "shop or office?": it was "commercial" before
    if asked == "budget" and not filled(d, "budget") and UNSURE_BUDGET.search(t):
        d.setdefault("asks", {})["budget"] = MAX_ASKS
        d["price_hint"] = "skip"
    elif asked and asked != "phone" and not filled(d, asked) and newly and not is_question(t):
        # they told us something else instead (their name, another detail): move on rather than ask the same thing twice in a row
        d.setdefault("asks", {})[asked] = MAX_ASKS
    elif asked == "locality" and d.get("area_unread") and d.get("asks", {}).get("locality", 0) < MAX_ASKS:
        pass   # a place we could not read: asked once more, never taken as a skip
    elif asked and asked != "phone" and not filled(d, asked) and not is_question(t) and not GREETING.match(t) and not YES.match(t):
        # an answer we cannot read ('no name', 'maybe later', 'big one'): take it as a skip, never ask the same question twice in a row
        d.setdefault("asks", {})[asked] = MAX_ASKS
        d["skipped"] = asked
        if asked == "budget":
            d["price_hint"] = "skip"
    return newly


def _snooze_phone(d: dict) -> None:
    d["phone_snooze_until"] = d.get("turn_no", 0) + SNOOZE_TURNS + 1


def _about_us(text: str, audience: Optional[str] = None) -> bool:
    """A statement our agent answers cover ('I'm an agent', 'free trial'): answered like a question (never on a buyer page)."""
    e = site.best(text, min_score=1, audience=audience)
    return e is not None and e.audience == "agent"


# pages with a subject of their own (a home, a project, a place, a builder): the chat starts from it rather than from 'buy or rent?'
SUBJECT_PAGES = ("listing", "project", "list", "area", "builder")


def for_agents_turn(d: dict) -> Turn:
    """'I'm an agent' on a page for buyers: one line to the agents' page, no pitch, no buyer question after it."""
    d["asked"] = None
    return Turn(say("for_agents", _lang(d)))


def is_question(text: str) -> bool:
    return bool(QUESTION.search(text)) and not YES.match(text) and not NO.match(text)


def summary(d: dict) -> str:
    bits = [f"Chat enquiry ({d['tx'] or 'not stated'})"]
    if d["locality"]:
        bits.append(f"area {d['locality']}")
    if rq.kind_text(d):
        bits.append(f"looking for {rq.kind_text(d).lower()}")
    if d["bhk"]:
        bits.append(rq.bhk_text(d["bhk"]) or f"{d['bhk']} BHK")
    b = _budget_text(d)
    if b:
        bits.append(f"budget {b}")
    if d["timeline"]:
        bits.append(f"timeline {d['timeline'].replace('_', '-')}")
    if d.get("call_time"):
        bits.append(f"preferred call time: {d['call_time'][:100]}")
    if d.get("callback_requested") and not d.get("call_time"):
        bits.append("asked for a call back")
    text = ", ".join(bits) + "."
    if d.get("visit_wanted"):
        text += " Wants a site visit."
    if d.get("interest_name"):
        text += f" Expressed interest in {d['interest_name']}."
    if d.get("ask_for") == "plan":
        text += " Wants today's prices for their home plan."
    if d.get("sheets_for"):
        text += f" Wants price sheets for {' and '.join(d['sheets_for'][:2])}" + (", to compare them." if d.get("ask_for") == "compare" else ".")
    if d["questions"]:
        text += " Asked: " + " | ".join(q[:120] for q in d["questions"][-2:])
    return text[:900]


def _budget_text(d: dict, lang: str = "en") -> Optional[str]:
    """'under 80L', '50L-80L', 'under 25,000/month' (and the same in the buyer's language for acknowledgements)."""
    lo, hi = d["budget_min"], d["budget_max"]
    if lo is None and hi is None:
        return None
    rent = d.get("tx") == "rent" and (lo or hi or 0) < rq.LAKH * 5
    f = (lambda n: f"{n:,}") if rent else rq.fmt_inr  # noqa: E731
    if hi is not None and not lo:
        txt = ack_word("under", lang, x=f(hi))
    elif lo is not None and hi is None:
        txt = ack_word("above", lang, x=f(lo))
    else:
        txt = f(lo) if lo == hi else f"{f(lo)}-{f(hi)}"
    return txt + ("/month" if rent else "")


def _ack(new: List[str], d: dict) -> str:
    bits = []
    lang = _lang(d)
    if "tx" in new and d["tx"] in ("buy", "rent"):
        bits.append(ack_word(d["tx"], lang))
    if "locality" in new:
        bits.append(d["locality"])
    if "unit_kind" in new and d.get("unit_kind") in rq.NOT_HOMES:
        bits.append(say("kind_" + d["unit_kind"], lang))
    if "bhk" in new:
        bits.append(rq.bhk_text(d["bhk"]) or "")
    if "budget" in new:
        bits.append(_budget_text(d, lang) or "")
    if "timeline" in new and d["timeline"] in phrases.ACK:
        bits.append(ack_word(d["timeline"], lang))
    bits = [b for b in bits if b]
    return (say("got_it", lang) + ", ".join(bits) + ".") if bits else ""


def _lang(d: dict) -> str:
    return (d.get("lang") or "en") if d.get("localise") else "en"


def _update_lang(d: dict, text: str) -> None:
    """Keep the conversation's language across short answers ('2 BHK', 'Kharadi'): switch only on a non-English message, or on a clearly
    English sentence of four words or more."""
    if not d.get("localise"):
        return
    found = detect_language(text)
    if found != "en":
        d["lang"] = found
    elif len((text or "").split()) >= 4 and not PHONE_RX.search(text or ""):
        d["lang"] = "en"


def _first_name(d: dict) -> str:
    return (d.get("name") or "").split()[0] if d.get("name") else ""


def _use_name(d: dict) -> str:
    """The buyer's first name at most MAX_NAME_USES times per conversation (warm, not every message)."""
    if not d.get("name") or d.get("name_uses", 0) >= MAX_NAME_USES:
        return ""
    d["name_uses"] = d.get("name_uses", 0) + 1
    return _first_name(d)


def _can_ask_phone(d: dict) -> bool:
    return (not d["phone"] and not d["pending_phone"] and not d["lead_done"] and "phone" not in d["declined"]
            and d.get("phone_asks", 0) < MAX_PHONE_ASKS and d.get("turn_no", 0) >= d.get("phone_snooze_until", 0)
            and (not d.get("phone_asks") or d.get("turn_no", 0) >= d.get("phone_asked_turn", 0) + PHONE_GAP_TURNS))


def _phone_ask(d: dict) -> tuple:
    lang = _lang(d)
    d["phone_asks"] = d.get("phone_asks", 0) + 1
    d["phone_asked_turn"] = d.get("turn_no", 0)
    d["asked"] = "phone"
    d["callback_offer"] = True
    if not d["consent_shown"]:
        d["consent_shown"] = True
        return f"{say('ask_phone', lang)} {say('consent', lang)}", [qr("not_now", lang)]
    return say("ask_phone_again", lang), [qr("not_now", lang)]


def ways_out(d: dict, quick: List[str], whatsapp: bool) -> List[str]:
    """When we ask for the number, 'Not now' is never the only way on (owner 2026-12-18: a buyer who would rather not give it was
    left with nothing to tap). WhatsApp comes first when the platform number is set, then a site visit on a project page they have
    not asked to visit yet, then the rest, and 'Not now' stays, last, so saying no is still one tap."""
    lang = _lang(d)
    no = qr("not_now", lang)
    if no not in quick or d.get("asked") != "phone":   # a 'Not now' beside the size question stays as it is
        return quick
    first = [WHATSAPP] if whatsapp or WHATSAPP in quick else []
    visit = qr("visit", lang)
    if (d.get("page") or {}).get("kind") == "project" and not d.get("visit_wanted") and not d.get("lead_done"):
        first.append(visit)
    return first + [q for q in quick if q not in first and q != no] + [no]


def _prompt(d: dict, f: str) -> tuple:
    lang = _lang(d)
    d.setdefault("asks", {})[f] = d.get("asks", {}).get(f, 0) + 1
    d["asked"] = f
    text = say("ask_" + f, lang)
    q = list(PROMPTS[f][1])
    if f == "unit_kind" and d.get("unit_kind") == "commercial":
        text, q = say("ask_shop_office", lang), ["Shop", "Office"]
    if f == "locality":   # the area they came from and its neighbours, not always our east Pune three
        q = places.area_options(d.get("area_hint") or (d.get("page") or {}).get("locality"))
        if d.pop("area_unread", None):
            text = f"{say('area_unread', lang)} {text}"
    if f == "budget" and d.get("tx") == "rent":
        q = list(RENT_BUDGET_QUICK)
    return text, q


def _req_complete(d: dict) -> bool:
    """Area, BHK and budget each known (or the buyer skipped it), and at least one known."""
    keys = tuple(f for f in ("locality", "bhk", "budget") if wanted(d, f))
    return all(filled(d, f) or _exhausted(d, f) for f in keys) and any(filled(d, f) for f in keys)


def _sig(d: dict) -> list:
    return [d["tx"], d["locality"], d["bhk"], d["budget_min"], d["budget_max"], d.get("unit_kind")]


def requirement(d: dict) -> dict:
    """The finder's input, in tracking.matching's shape."""
    kind = {"unit_kind": d["unit_kind"]} if d.get("unit_kind") else {}
    return {**kind, "bhk": d["bhk"], "budget_min_inr": d["budget_min"], "budget_max_inr": d["budget_max"],
            "localities": [d["locality"]] if d["locality"] and d["locality"] != "Other" else [],
            "transaction": "rent" if d["tx"] == "rent" else "sale"}


def _home_text(page: dict, lang: str) -> str:
    kind = page.get("property_type")
    bhk = say("kind_" + kind, lang) if kind in rq.NOT_HOMES else rq.bhk_text(page.get("bhk")) or "home"
    loc = page.get("locality") or ""
    area = f"{int(page['carpet_sqft']):,} sq ft" if page.get("carpet_sqft") else ""
    if lang == "en":
        return ", ".join(x for x in (f"{bhk} in {loc}" if loc else bhk, area) if x)
    return f"{loc + ' ' if loc else ''}{bhk}{' (' + area + ')' if area else ''}"


def _prefill(d: dict, field: str, value) -> None:
    """A detail the page states stands for the buyer's until they name another, so it is never asked. The page they are on wins over
    one they read earlier."""
    if value and (not d.get(field) or d.get(field + "_src") == "history"):
        d[field], d[field + "_src"] = value, "page"


def prefill_history(d: dict) -> None:
    """The area and size of the area pages and lists they read earlier in this visit stand for theirs (source "history") until they
    name others, so the chat skips those questions. Never over what they said or skipped, nor over the area of the page they are on."""
    read = [i for i in d.get("history") or [] if i.get("kind") in ("list", "area") and i.get("area")]
    if not read:
        return
    own_place = (d.get("page") or {}).get("kind") in ("listing", "project", "list", "area")
    declined = d.get("declined") or []
    if not d.get("locality") and "locality" not in declined and not own_place:
        d["locality"], d["locality_src"] = read[-1]["area"], "history"
    bhk = next((i["bhk"] for i in reversed(read) if i.get("bhk")), None)
    if bhk and not d.get("bhk") and "bhk" not in declined and wanted(d, "bhk"):
        d["bhk"], d["bhk_src"] = bhk, "history"


def read_projects(d: dict, limit: int = 2) -> List[str]:
    """The projects they read earlier in this visit, newest first, other than the one whose page they are on."""
    here = (d.get("page") or {}).get("name")
    out: List[str] = []
    for i in reversed(d.get("history") or []):
        if i.get("kind") == "project" and i.get("name") and i["name"] != here and i["name"] not in out:
            out.append(i["name"])
    return out[:limit]


def _seen_greeting(d: dict, lang: str) -> Optional[tuple]:
    """A general page (home, news, /enquire...) after reading projects or areas earlier in this visit: offer what they were looking at,
    or carry on from the area they read. None when they read nothing we know."""
    done = d.get("plan")
    if done and done.get("east"):
        d["asked"] = None
        return say("seen_plan", lang, want=done["want"]), [qr("plan_prices", lang)]
    names = read_projects(d)
    d["asked"] = None   # the next question, when there is one, is set by _prompt below
    if len(names) >= 2:
        return say("seen_two", lang, a=names[0], b=names[1]), [qr_for("sheet_for", lang, n) for n in names] + [qr("compare", lang)]
    if names:
        return say("seen_one", lang, a=names[0]), [qr_for("sheet_for", lang, names[0])]
    if d.get("locality_src") != "history":
        return None
    last = next((i for i in reversed(d.get("history") or []) if i.get("kind") == "list"), None)
    what = list_what("bhk", lang, bhk=rq.bhk_text(d["bhk"])) if d.get("bhk") else list_what((last or {}).get("list") or "all", lang)
    head = say("seen_area", lang, what=what, area=d["locality"])
    nf = next((f for f in ("unit_kind", "bhk", "budget", "timeline") if still_to_ask(d, f) and not _exhausted(d, f)), None)
    if nf is None:
        return head, [qr("show_homes", lang)]
    p, q = _prompt(d, nf)
    return f"{head} {p}", q


def _greeting(d: dict, whatsapp: bool) -> tuple:
    """The first answer to 'hi', from the page: what the page is about, and the one question that fits it. A page never makes us ask
    what it already says (the area on an area page, the project on a project page)."""
    lang, page = _lang(d), d.get("page") or {}
    kind = page.get("kind")
    if d.get("audience") == "agent":
        d["asked"] = None
        return say("greet_agent", lang), [qr("agent_trial", lang), qr("agent_price", lang), qr("agent_start", lang)]
    if kind == "listing":
        if page.get("transaction") in ("sale", "rent") and not d["tx"]:
            d["tx"] = "rent" if page["transaction"] == "rent" else "buy"
        # the home's area and size are a soft starting point (the buyer naming others replaces them), so we never ask 'which area?' here
        _prefill(d, "locality", page.get("locality"))
        _prefill(d, "bhk", page.get("bhk"))
        if page.get("property_type") in rq.NOT_HOMES:
            _prefill(d, "unit_kind", page["property_type"])
        key = "greet_sample" if page.get("sample") else "greet_listing"
        q = [qr("about_it", lang), qr("similar", lang)] + ([WHATSAPP] if whatsapp else [])
        d["asked"] = None
        return say(key, lang, home=_home_text(page, lang)), q
    if kind == "project" and page.get("name"):
        # what the page offers (its price sheet and floor plans, a visit), then the size: the area is the project's
        _prefill(d, "locality", page.get("locality"))
        q = [qr("sheet", lang), qr("visit", lang)] + ([qr("interest", lang)] if page.get("takes_interest") else []) \
            + ([WHATSAPP] if whatsapp else [])
        others = read_projects(d)
        if others:   # the price sheets of the others they read, one quick reply each, instead of the size question
            d["asked"] = None
            also = say("also_two", lang, a=others[0], b=others[1]) if len(others) > 1 else say("also_one", lang, a=others[0])
            q = q[:2] + [qr_for("sheet_for", lang, n) for n in others] + q[2:]
            return f"{say('greet_project', lang, project=page['name'])} {also}", q
        if still_to_ask(d, "unit_kind"):   # shops and offices, or both: that first, never "how many bedrooms"
            ask, kinds = _prompt(d, "unit_kind")
            return f"{say('greet_project', lang, project=page['name'])} {ask}", kinds + q
        if not still_to_ask(d, "bhk"):
            d["asked"] = None
            return say("greet_project", lang, project=page["name"]), q
        _prompt(d, "bhk")
        return f"{say('greet_project', lang, project=page['name'])} {say('ask_size', lang)}", q
    if kind in ("list", "area") and page.get("locality"):
        _prefill(d, "locality", page["locality"])
        _prefill(d, "bhk", page.get("bhk"))
        if kind == "list":
            what = list_what("bhk", lang, bhk=rq.bhk_text(page["bhk"])) if page.get("bhk") else list_what(page.get("list") or "all", lang)
            head = say("greet_list", lang, what=what, area=page["locality"])
        else:
            head = say("greet_area", lang, area=page["locality"])
        nf = next((f for f in ("unit_kind", "bhk", "budget") if still_to_ask(d, f)), None)
        if nf is None:
            d["asked"] = None
            return head, [qr("show_homes", lang)]
        p, q = _prompt(d, nf)
        return f"{head} {p}", q
    if kind == "builder" and page.get("name"):
        d["asked"] = None   # a project's name or an area, both read from what they type (never 'which area?' word for word)
        return say("greet_builder", lang, builder=page["name"]), list(page.get("areas") or [])[:3]
    if kind in (None, "home", "news", "guide", "other") and d.get("audience") == "buyer":
        seen = _seen_greeting(d, lang)
        if seen:
            return seen
    d["asked"] = None
    return say("greet", lang), [qr("find_home", lang)]   # buyers first; on a buyer page an agent gets one line to /agents


def _about(g) -> Optional[str]:
    """A short description of the home from its vetted facts (the first few sentences: what, where, price, size)."""
    if g is None or not getattr(g, "facts", None):
        return None
    skip = re.compile(r"^(It is located in |Because it is a sample)")
    picked = [f for f in g.facts if not skip.match(f)][:4]
    return " ".join(picked) or None


def _price_line(d: dict, cards: List[dict], lang: str) -> str:
    """'3 BHK homes in Kharadi on our list start at ₹2.24Cr.' from the cards' own prices (never a market figure we do not have)."""
    prices = sorted(c["price_inr"] for c in cards if isinstance(c.get("price_inr"), int) and not c.get("sample"))
    if not prices:
        return ""
    what = " ".join(x for x in (rq.bhk_text(d["bhk"]), units_say(d, "homes_word", lang)) if x)
    if d["locality"] and d["locality"] != "Other":
        what = say("in_area", lang, what=what, area=d["locality"])
    if d.get("tx") == "rent":
        f = lambda n: f"₹{n:,}/month"  # noqa: E731
    else:
        f = lambda n: "₹" + rq.fmt_inr(n)  # noqa: E731
    kw = {"what": what, "What": what[:1].upper() + what[1:], "low": f(prices[0]), "high": f(prices[-1])}
    return say("price_from" if prices[0] == prices[-1] else "price_range", lang, **kw)


async def _show_homes(d: dict, finder: Optional[Finder], force: bool) -> tuple:
    """-> (text, cards, shown). Calls the finder at most once per requirement (or when the buyer asks)."""
    if finder is None:
        return "", [], False
    sig = _sig(d)
    if force and not any(filled(d, f) for f in ("locality", "bhk", "budget", "unit_kind")):
        return "", [], False
    if not force and (d.get("shown_sig") == sig or not _req_complete(d)):
        return "", [], False
    exclude = (d.get("page") or {}).get("listing_id")
    cards = (await finder(requirement(d), exclude))[:3]
    d["shown_sig"], d["value_given"] = sig, True
    lang = _lang(d)
    if not cards:
        d["want_phone_now"] = True
        return units_say(d, "no_other_match" if exclude else "no_match", lang), [], True
    d["shown_ids"] = list(dict.fromkeys((d.get("shown_ids") or []) + [c.get("id") for c in cards if c.get("id")]))[-12:]
    if all(c.get("kind") == "project" and not c.get("priced") for c in cards):
        d.pop("price_hint", None)
        d["want_phone_now"] = True   # the price comes from the agent: the number is the next useful step
        key = "cards_hot" if any(c.get("hot") for c in cards) else "cards_projects"
        return units_say(d, key, lang, area=d.get("locality") or "this area"), cards, True
    samples = [c for c in cards if c.get("sample")]
    hint = d.pop("price_hint", None)
    price_line = _price_line(d, cards, lang) if hint else ""
    if price_line and hint == "skip":  # they could not name a budget: no pressure, here is what homes cost
        price_line = f"{say('not_now_ok', lang)} {price_line}"
    if price_line:
        head = units_say(d, "cards", lang, n=len(cards)) if len(cards) > 1 else units_say(d, "cards_one", lang)
        return f"{price_line} {head}" + (" " + say("sample_note", lang) if samples else ""), cards, True
    if len(samples) == len(cards):
        return say("cards_samples", lang), cards, True
    head = units_say(d, "cards", lang, n=len(cards)) if len(cards) > 1 else units_say(d, "cards_one", lang)
    return (head + (" " + say("sample_note", lang) if samples else "")), cards, True


async def turn(d: dict, text: str, llm, grounding=None, finder: Optional[Finder] = None, whatsapp: bool = False) -> Turn:
    """`grounding` (knowledge.Grounding) is what we know about the home, post or area the visitor is looking at; questions about it are answered
    from it, and what it does not cover is said plainly and handed to a person. `finder(requirement, exclude_listing_id)` returns up to three
    home cards from the agent's live listings (None: no homes are shown, e.g. on WhatsApp). `whatsapp` offers 'Continue on WhatsApp'."""
    _upgrade(d)
    note_page(d)
    text = (text or "").strip()
    first = not d["greeted"]
    d["greeted"] = True
    d["turn_no"] = d.get("turn_no", 0) + 1
    _update_lang(d, text)
    lang = _lang(d)
    if INSULT.search(text):
        return Turn(say("abuse", lang), needs_human=True)
    if TRUST_ASK.search(text):   # "is this project fake?": what we check, and a person looks at it (it got the line for rude messages)
        return Turn(say("trust", lang), needs_human=True)
    chosen = asked_language(text) if d.get("localise") else None
    if chosen:
        d["lang"] = chosen
        if d["turn_no"] > 2 or d.get("questions"):
            return Turn(say("lang_ok", chosen))
        asks = dict(d.get("asks") or {})     # the greeting again, in their language: not a second time of asking
        reply, q = _greeting(d, whatsapp)
        d["asks"] = asks
        return Turn(reply, q)
    if first and GREETING.match(text):
        reply, q = _greeting(d, whatsapp)
        return Turn(reply, q)
    audience = d.get("audience")
    if audience == "buyer" and site.says_agent(text):
        return for_agents_turn(d)

    had_name = bool(d["name"])
    was_needed = bool(d["needs_human"])
    asked_before = d["asked"]
    budget_before = (d["budget_min"], d["budget_max"])
    new = extract(d, text)
    lang = _lang(d)
    parts: List[str] = []
    quick: List[str] = []
    cards: List[dict] = []
    lead = None
    needs_human = False
    about_us = False   # the answer was about Avasetu or agents: its own next step stands, no buyer question after it
    price_hint = bool(d.get("price_hint"))
    if not price_hint and grounding is None and not filled(d, "budget") and PRICE_Q.search(text) and (d["locality"] or d["bhk"]):
        d["price_hint"] = price_hint = True   # 'how much for a 3 BHK in Kharadi?': show what we have and what it costs
    skipped = d.pop("skipped", None)
    force_homes = bool(HOMES.search(text)) or bool(HOT.search(text)) or price_hint
    # 'too costly': a salesperson asks for the budget that works instead of losing the buyer (unless they just gave a new one)
    objection = bool(OBJECTION.search(text)) and (d["budget_min"], d["budget_max"]) == budget_before
    visit = "visit" in topics_in(text)

    if WHATSAPP_RX.match(text):
        parts.append(say("anything_else", lang))
        return Turn(" ".join(parts), [WHATSAPP] if whatsapp else [])
    if HUMAN.search(text):
        d["needs_human"] = needs_human = True
        parts.append(say("team_takes", lang))
    if force_homes and SIMILAR.search(text):
        page = d.get("page") or {}
        if page.get("kind") == "listing":  # 'similar homes' on a listing: its area and BHK, unless the buyer said otherwise
            if not d["locality"] and page.get("locality"):
                d["locality"], d["locality_src"] = page["locality"], "page"
            if not d["bhk"] and page.get("bhk"):
                d["bhk"] = page["bhk"]
    # 'ready' or 'Kharadi' typed straight after we asked about timeline or area is the answer to that, not a question about the home
    short_reply = bool(d["asked"]) and len(text.split()) <= 3 and "?" not in text and set(topics_in(text)) <= {"possession", "price", "location", "size"}
    if objection:
        d["budget_min"] = d["budget_max"] = None
        d.setdefault("asks", {})["budget"] = 0
        d["declined"] = [f for f in d["declined"] if f != "budget"]
        parts.append(units_say(d, "objection", lang))
    elif grounding is not None and ABOUT.match(text) and _about(grounding):
        parts.append(_about(grounding))
        d["value_given"] = True
    elif force_homes:
        pass
    elif grounding is not None and has_topic(text) and not short_reply and (is_question(text) or len(text.split()) <= 6):
        d["questions"].append(text[:200])
        r = await grounded_answer(text, grounding, "chat", llm)
        parts.append(r.text)
        d["value_given"] = True
        if not r.confident:
            d["needs_human"] = needs_human = True
            d.setdefault("missing", []).append((r.missing or "")[:100])
            d["gaps"] = (d.get("gaps") or [])[-19:] + [{"q": text[:200], "topics": list(r.gaps)}]   # read by knowledge.gaps
    elif (is_question(text) and not (d["asked"] and not site.search(text, 1, audience) and len(text.split()) <= 3)) or _about_us(text, audience):
        d["questions"].append(text[:200])
        # A question about this home in words no keyword knows ('good for a family?', or most Hindi and Marathi): the home's own facts
        # are tried first (reasoned by the LLM, checked), unless our general answers already have a direct hit
        r = await grounded_answer(text, grounding, "chat", llm) if grounding is not None and llm is not None and not site.best(text, 1, audience) else None
        e = None if r is not None and r.confident else await site.answer(text, llm, audience)
        ans = r.text if e is None and r is not None and r.confident else (site.text(e) if e else None)
        if ans:
            parts.append(ans)
            d["value_given"] = True
            about_us = e is not None and e.audience != "buyer"
        else:
            d["needs_human"] = needs_human = True
            parts.append(say("dont_guess", lang))
            if r is not None:
                d.setdefault("missing", []).append((r.missing or text)[:100])
                d["gaps"] = (d.get("gaps") or [])[-19:] + [{"q": text[:200], "topics": list(r.gaps or ["other"])}]
    if visit and not d["lead_done"]:
        # the warmest thing a buyer can say: confirm it and go for the number now (the agent fixes the time)
        d["visit_wanted"] = d["value_given"] = True
        if "day and time" not in " ".join(parts):
            parts.append(say("visit_ok", lang))
        d["want_phone_now"] = True
    elif visit:   # after the number: chat/booking.py offers its day and time
        d["visit_wanted"] = d["value_given"] = True
    ack = _ack(new, d)
    if ack and not parts:
        parts.append(ack)
    if d["name"] and not had_name:
        parts.insert(0, say("thanks_name", lang, name=_use_name(d) or _first_name(d)))
    if (skipped and skipped != "budget" and not parts) or (NO.match(text) and asked_before in ("phone", None) and not parts):
        parts.append(say("not_now_ok", lang))
    notify = bool(d["needs_human"]) and not was_needed and not d.get("needs_you_sent")
    if notify:
        d["needs_you_sent"] = True

    if "phone" in new and not d["lead_done"]:
        d["lead_done"] = d["after_lead"] = True
        d["asked"] = None
        lead = {"name": d["name"] or "Website visitor", "phone": d["phone"],
                "message": ("Call back: " if d.get("callback_requested") else "") + summary(d),
                "callback": bool(d.get("callback_requested")), "unit_kind": d.get("unit_kind"), "bhk": d["bhk"],
                "budget_min_inr": d["budget_min"] if d["tx"] != "rent" else None, "budget_max_inr": d["budget_max"] if d["tx"] != "rent" else None,
                "timeline": d["timeline"], "financing": d["financing"], "callback_time": d.get("call_time")}
        name = _use_name(d)
        parts.append(say("thanks_lead", lang, name=(", " + name) if name else ""))
        return Turn(" ".join(parts), [WHATSAPP] if whatsapp else [], lead, needs_human, [], notify)

    if d["pending_phone"]:
        p = d["pending_phone"]
        d["consent_shown"] = True
        d["asked"] = "phone"
        parts.append(f"{say('confirm_phone', lang, last4=p[-4:])} {say('consent', lang)}")
        return Turn(" ".join(parts), ["Yes", "No"], None, needs_human, [], notify)

    homes_text, cards, shown = await _show_homes(d, finder, force_homes)
    if homes_text:
        parts.append(homes_text)

    if d["after_lead"]:
        d["asked"] = None
        if not shown:
            parts.append(say("anything_else", lang))
        quick = [WHATSAPP] if whatsapp and (shown or needs_human) else []
        return Turn(" ".join(p for p in parts if p), quick, None, needs_human, cards, notify)

    if about_us and not new:
        d["asked"] = None
        return Turn(" ".join(p for p in parts if p), [], None, needs_human, cards, notify)

    want_phone = (needs_human or d.pop("want_phone_now", False)) and _can_ask_phone(d)
    nf = None if want_phone else ("budget" if objection else next_field(d))
    if nf == "phone" and not _can_ask_phone(d):
        nf = None
    ask = ""
    if want_phone or nf == "phone":
        ask, quick = _phone_ask(d)
    elif nf == "tx" and parts and (d.get("page") or {}).get("kind") not in SUBJECT_PAGES and not any(filled(d, f) for f in ("locality", "bhk", "budget")):
        d["asked"] = None
        quick = [qr("find_home", lang)]
    elif nf:
        ask, quick = _prompt(d, nf)
    else:
        d["asked"] = None
        if not shown:
            parts.append(say("anything_else", lang))
    if whatsapp and (shown or needs_human) and WHATSAPP not in quick:
        quick = quick + [WHATSAPP]
    if cards and ask:  # the cards sit between what we found and what we ask next
        return Turn(" ".join(p for p in parts if p), quick, None, needs_human, cards, notify, ask)
    return Turn(" ".join(p for p in parts + [ask] if p), quick, None, needs_human, cards, notify)
