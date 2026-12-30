"""The website chat as an LLM sales assistant: the model reads the conversation and writes the reply; our code keeps the facts and the rules.

One turn, when an LLM is configured:
  1. understand: the model reads the buyer's message with the conversation so far and returns what they told us (area, BHK, budget, timeline,
     name...) and what they want (a question, 'you suggest', a skip, homes, a visit, a person). Every value is checked against the message.
  2. homes: the agent's live listings that fit (engine._show_homes, the same finder and matching as before).
  3. reply: the model writes the answer from our vetted knowledge (knowledge/site.py, the area's facts, the page's facts, and the passages a
     search of everything we publish finds: knowledge/vectors.py) and the homes found,
     then the one next question our code chose. The reply is checked before it goes out: no number, price or name that our data does not
     contain, no phone, link, hype or prediction, no price said of the wrong size; then a second call reads it against the same facts
     and the question (knowledge/review.py). A reply that fails is written once more with the reason; failing again, the team answers.

The page (2026-10-29): both prompts are told the page the visitor is on (its kind and subject) and who they are. On avasetu.in's own pages
the voice is "our team"; on an agent's own site it stays "the agent". On a page for buyers the agents' answers are left out of KNOWLEDGE,
and an agent (said in words, or read by the model) gets the one /agents line from the rules, never the pitch. A project page's two quick
replies (price sheet and floor plans, site visit) hand off at once with the line for that ask, without the model.

What they read earlier in this visit (2026-10-30, chat/visit.py): both prompts get one EARLIER line naming those checked pages, and the
quick replies offered from them ("<project> price sheet", "Compare them") hand off at once, like the project page's.

Kept in code, never left to the model: the number (asked only when engine._can_ask_phone allows, with the consent line added here), confirming a
number, the lead, abuse, the first greeting. Any failure (no LLM, a provider down, a reply that fails the checks) falls back to the rules engine
(engine.turn) for that turn, on the state as it was, so the chat never breaks.

Short by design (owner, 2026-10-20: "bot don't need to be in conversation for long; if not sure, the final message is 'forwarded to the
Avasetu team'"): it asks only the area and the size and budget, once each, then (on the website) the number; when it cannot answer, the
buyer wants a person or a visit, the model fails, or the chat runs past MAX_TURNS, it hands off: one closing line that the team has it
(with the number ask on the website), the agent alerted. After that it answers only clear questions it can answer from our data; anything
else gets a short acknowledgement (on WhatsApp and DMs once, then the message just waits for the team in the Inbox).
"""
import copy
import logging
import re
from typing import List, Optional

from app.core import areas as area_registry
from app.core import brand
from app.modules.engage.brain import INSULT, PRICE_DOUBT, TRUST_ASK
from app.modules.knowledge import areas as area_kb
from app.modules.knowledge import review, site, vectors
from app.modules.knowledge.reply import LANG_NAME, _facts_block, _nums, valid_text
from app.platform.text import made_up_mobile, model_text
from app.modules.tracking import requirement as rq

from . import engine, phrases, places, plan as home_plan, interest
from .phrases import say

log = logging.getLogger(__name__)

MAX_REPLY = 600
# the model never asks when to call (owner, 29 Dec 2026): a reply that does is written again, else the rules answer
ASKS_CALL_TIME = re.compile(r"\b(?:(?:good|best|convenient|preferred|suitable)\s+time\b[^.?!]*\bcall|what\s+time\b[^.?!]*\bcall|"
                            r"when\b[^.?!]*\b(?:should|can|may|shall)\s+(?:we|i|our\s+team|they)\s+call|"
                            r"time\s+(?:to|for)\s+(?:a\s+|the\s+|us\s+to\s+|our\s+team\s+to\s+)?(?:call|phone)\b)", re.I)
# nor says when we will call, reply or send (owner, 30 Dec 2026: no deadline for a buyer). English; the prompt says it for the rest
PROMISES_TIME = re.compile(r"(?:\bwill|['’]ll)\s+(?:be\s+)?(?:call|phone|ring|reply|reach|contact|send|share|message|whatsapp|confirm|"
                           r"get\s+(?:back|in\s+touch))\w*\b[^.?!;]*?(?:\bwithin\s+(?:a\b|an\b|one\b|\d)|"
                           r"\bin\s+(?:a\s+few|a\s+couple\s+of|an?|\d+)\s+(?:minutes?|mins?|hours?|days?)\b|"
                           r"\bby\s+(?:\d{1,2}(?::\d\d)?\s*[ap]\.?m\b|noon\b|today\b|tonight\b|tomorrow\b|(?:the\s+)?end\s+of\b)|"
                           r"\btoday\b(?!['’]s)|\btonight\b|\btomorrow\b)", re.I)
# the same in Hindi and Marathi, as the model wrote it on 29 Dec 2026: a sentence with a call and a day or an hour
CALL_AT_A_TIME = re.compile(r"(?=[^.?!।]*(?:कॉल|फोन|\bcall\b))(?=[^.?!।]*(?:(?<![\u0900-\u097F])(?:आज|उद्या|कल)(?![\u0900-\u097F])|"
                            r"वाजे|वाजता|बजे|\baaj\b|\budya\b|\bbaje\b|\bvajta\b|\d{1,2}\s*-?\s*(?:ते|से|\bte\b|\bse\b)\s*-?\s*\d))", re.I)
HISTORY_TURNS = 12
INTENTS = ("answer", "question", "suggest", "skip", "homes", "visit", "human", "agent", "chat")
TIMELINES = ("now", "1_3_months", "3_6_months", "exploring")
FINANCING = ("home_loan", "own_funds", "undecided")
FIELD_WORDS = {"tx": "whether they want to buy or rent", "locality": "which area of Pune", "bhk": "how many bedrooms (BHK)",
               "unit_kind": "whether they want a home, a shop or an office", "shop_office": "whether they are looking for a shop or an office",
               "unit_budget": "whether they are looking for a shop or an office and their budget, in one short question",
               "budget": "their budget", "timeline": "when they plan to move", "name": "their name",
               "size_budget": "how many bedrooms (BHK) and their budget, in one short question"}
ASKS = ("locality", "unit_kind", "bhk", "budget")   # the only details we ask for, once each (anything else they tell us is still kept)
MAX_TURNS = 8                          # visitor messages before the bot hands the chat to the team
# what a hand-off is for, read from the message (a visit comes from the model's intent): its closing line names it
ASK_FOR = (("plans", re.compile(r"floor\s*plans?|layout|brochure|\bplans?\b|नक्शा|प्लान|प्लॅन", re.I)),
           ("prices", re.compile(r"price|\brates?\b|\bcost|kitne ka|kimat|kiti|कीमत|किंमत", re.I)))
WEB = "web"                            # channel: the website chat; "message" = WhatsApp and DMs (we already have their number there)


# a bare "ok" or thanks once the team has their number: one short close, then nothing (18 Dec 2026: "ok", "ok" each got
# "The team has your message" again)
BARE_ACK = re.compile(r"^\W*(?:ok(?:ay|k)?|k|kk|thanks?|thank\s*you|thx|ty|fine|sure|done|noted|hmm+|accha|achha|theek\s*hai|"
                      r"thik\s*aahe|bara|ठीक\s*है|धन्यवाद|ओके|बरं|ठीक\s*आहे)(?:\s+(?:thanks?|thank\s*you|ji|sir|madam))?\W*$", re.I)
PRICE_FIGURE = re.compile(r"₹|\b(?:rs\.?|inr)\s*\d|\b\d[\d.,]*\s*(?:lakh|lac|l|cr|crore)\b|\bper\s+sq", re.I)
UNIT_WORDS = re.compile(r"shop|office|show\s?room|commercial|flat|home|house|apartment|villa|dukaa?n|दुकान|गाळा|ऑफिस|घर|फ्लैट|फ्लॅट", re.I)
ASKS_SIZE = re.compile(r"\b(?:bhk|size|configuration|bedrooms?)\b", re.I)
ASKS_BUDGET = re.compile(r"\b(?:budget|price\s+range|how\s+much\s+(?:can|do)\s+you)\b", re.I)
_WORD = re.compile(r"[\w₹']+")


def _words(sentence: str) -> set:
    return {w.lower() for w in _WORD.findall(sentence) if len(w) > 2}


def _sentences(text: str) -> List[str]:
    return [x for x in re.split(r"(?<=[.!?।])\s+", text or "") if x.strip()]


def _unsaid(reply: str, history: List[dict]) -> str:
    """The reply without the sentences the bot already said in this chat (18 Dec 2026: "the prices on this page were checked on
    14 Dec" twice, two messages apart). A sentence is a repeat when most of its words were in one of ours, in any wording."""
    ours = [_words(x) for m in history[-HISTORY_TURNS:] if m.get("role") != "user" for x in _sentences(m.get("text") or "")]
    ours = [w for w in ours if len(w) >= 4]

    def said(sentence: str) -> bool:
        w = _words(sentence)
        return len(w) >= 4 and any(len(w & o) / min(len(w), len(o)) >= 0.6 for o in ours)
    return " ".join(x for x in _sentences(reply) if not said(x)).strip()
AREA_NAMES = sorted({a.name for a in area_registry.AREAS})

UNDERSTAND = f"""You read one message from a visitor in the {brand.NAME} website chat ({{site}}) and say what it means.
Use the conversation so far to understand short replies: "you tell", "not sure", "10 years", "no name" answer the assistant's last question.
MESSAGE may be several short messages sent one after the other, a line each: read them together, as one thought or as several asks.

Return ONE JSON object:
{{"intent": one of {list(INTENTS)},
  "tx": "buy" | "rent" | "exploring" | null,
  "locality": the Pune area they name, as written | null,
  "unit": "home" | "shop" | "office" | "commercial" (a shop or office, not said which) | null,
  "bhk": number of bedrooms as a number (2, 2.5, 3) | null,
  "budget_min_inr": rupees as an integer | null, "budget_max_inr": rupees as an integer | null,
  "timeline": {" | ".join(f'"{t}"' for t in TIMELINES)} | null,
  "financing": {" | ".join(f'"{t}"' for t in FINANCING)} | null,
  "name": their own name exactly as they typed it | null,
  "call_time": their preferred time to be called, using only words they gave | null,
  "declined": the detail they will not give ("budget", "timeline", "name", "locality", "bhk", "phone") | null}}

intent:
- answer: they answered the question (fully or partly)
- question: they ask something (about a home, an area, prices, buying, the process)
- suggest: they do not know or want us to propose ("not sure", "you tell", "how much will I get?", "what is the price there?")
- skip: they will not answer this one ("no name", "don't want to say", "skip")
- homes: they want to see homes or options
- visit: they want to see a home or fix a site visit
- human: they want a person, a call, the agent
- agent: they are a real estate agent or ask about {brand.NAME}'s service for agents
- chat: greetings, thanks, anything else

Fill a field ONLY with what the visitor says in THIS message (null for everything else; never copy from the conversation).
Money: 80 lakh = 8000000, 1.2 crore = 12000000, 25k = 25000. "under 80 lakh" -> max only; "80 lakh to 1 crore" -> both; "around 1 crore" -> min 9000000, max 11000000.
timeline: "now/asap/this month", "ready possession", "ready to move", "ready flat" -> now (and intent answer); within 3 months -> 1_3_months; 4-6 months -> 3_6_months; later than 6 months, a year or more, "just looking" -> exploring.
Never guess a name: "no name", "why", "sir" are not names."""

REPLY = f"""You are the {brand.NAME} assistant in the chat {{site}}. You talk like a good local property advisor:
warm, short, honest, helpful before anything else, never pushy. You work for {{team}}: your aim is to understand what the buyer needs, show
them fitting homes, and when the moment is right get their number so {{team}} can help. PAGE says where the visitor is: what they ask is
about that page's subject unless they name another. EARLIER IN THIS VISIT THEY READ names the other pages they read in this visit: you may
refer to them ("the two projects you looked at"), but say nothing about them that KNOWLEDGE or HOMES does not contain. In a WhatsApp chat they are
what the buyer read on our website: never ask again for anything in BUYER.

How to reply:
1. First respond to what they just said, every line of it when they sent several. Answer a question from KNOWLEDGE or HOMES. If they do not know their budget or ask what homes cost,
   tell them what the HOMES cost. If they skip a question, accept it lightly ("No problem") and move on. If they gave a detail, do not repeat
   it back word by word.
2. Use ONLY what KNOWLEDGE, HOMES and BUYER contain. Never invent or estimate prices, price trends, rates per sq ft, distances, travel times,
   schools, hospitals, malls, amenities, possession dates, approvals or availability. Prices come only from HOMES, from the prices
   KNOWLEDGE says are shown on this page, or from what KNOWLEDGE says was checked for this buyer (as indicative, with where and when
   it was published). When they ask what it costs and the page's prices answer it, give them (with when they were checked, and that
   today's price can differ) and say which sizes fit the size or budget they gave: that is an answer, so "needs_team" stays false
   unless they also asked for something only the team can send. If you cannot answer from
   them, say in one short sentence that you do not have that (our code adds that the team will get back) and set "needs_team": true.
   We find and show homes; we do not give home loans, legal work, discounts, offers or anything KNOWLEDGE does not describe: never offer,
   promise or say we can arrange one (for a loan: the buyer's bank decides; {{team}} can tell them which banks the project works with).
   Floor plans, brochures, today's price sheet and site visits: never describe a layout or give a price that is not in HOMES or the
   page's prices; say in one
   short sentence that you will get it for them (name the project when the visitor is on a project's page), never who sends it or how
   (our code adds that line), and set "needs_team": true. On a project's page these are about that project: never ask which area.
3. HOMES are shown as cards right under your message: point to them ("the home below", "these two"), do not list every detail again.
   A home marked SAMPLE is an illustration, never for sale. A card marked PROJECT is one of our project pages in their area: never say it
   fits or matches their BHK or budget; say these are projects there and {{team}} can tell the sizes and current prices. Do not repeat a price or detail you already said in CONVERSATION unless asked.
   A card marked HOT is among the projects buyers look at most in that area right now: you may say that, and give the fact on its line. It says nothing
   about quality, so never call it good or a safe buy. When they ask for good projects, these are what you offer, and {{team}} helps them choose.
   When BUYER or PAGE says shops or offices: they are not looking for a home. Say shop, office or unit, never home, flat, BHK,
   bedrooms or moving in, and never offer a home to a shop or office buyer.
4. Put the next step in "question": exactly the one thing NEXT asks for, in your own natural words, or "" when NEXT is none. "reply"
   itself contains no question. Never ask anything else, never ask again for something in BUYER or something they skipped.
5. Never arrange a call or ask what day or time to call: say our consultant team will call them back. You may ask if they
   have any preferences. Never say when we will call, reply or send something (no time, day or number of hours): say shortly.
6. Write in {{lang}}. 1 to 3 short sentences in "reply" (under 300 characters), "question" one short sentence. No links, phone numbers,
   emojis, or words like best, perfect, dream, guaranteed, luxurious; no predictions.

Return ONE JSON object: {{"reply": "...", "question": "...", "needs_team": true | false}}"""


def _plain(v) -> str:
    """Model typography to plain text: narrow and no-break spaces, non-breaking hyphens, curly quotes."""
    t = model_text(v).translate(str.maketrans({" ": " ", " ": " ", "‑": "-", "‐": "-", "’": "'", "‘": "'"}))
    return " ".join(t.split())


# where the chat is, in the prompts' words: avasetu.in's own pages ("house"), an agent's own site ("agent"); unknown (WhatsApp, DMs)
# reads as an agent's, as before
SITE_WORDS = {"house": f"on {brand.NAME}'s own website, where home buyers in Pune look for new projects",
              "agent": "on a Pune real estate agent's website"}
AGENT_PAGE_WORDS = f"on {brand.NAME}'s page for real estate agents (the visitor is most likely an agent; the agents' answers in KNOWLEDGE are for them)"
PAGE_WORDS = {"home": "the home page", "project": "the page of the project {name}", "list": "a list of {what} in {area}",
              "area": "the guide to {area}", "builder": "the page of the builder {name} (their projects)", "guide": "a guide",
              "news": "our news about MahaRERA projects", "listing": "the page of one home", "agents": "the page for agents",
              "other": "a page of the site"}


def _voice(d: dict) -> dict:
    """{site, team} for the prompts: on our own pages the buyer is helped by our team, on an agent's site by the agent."""
    page = d.get("page") or {}
    if d.get("audience") == "agent":
        return {"site": AGENT_PAGE_WORDS, "team": "our team"}
    if page.get("site") == "house":
        return {"site": SITE_WORDS["house"], "team": "our team"}
    return {"site": SITE_WORDS["agent"], "team": "the agent"}


def _page_text(d: dict) -> str:
    """PAGE, from the checked page only (service.page_for): its kind and subject, and who the visitor is."""
    page = d.get("page") or {}
    if not page:
        return "unknown"
    kind = page.get("kind") if page.get("kind") in PAGE_WORDS else "other"
    what = f"{rq.bhk_text(page['bhk'])} homes" if page.get("bhk") else {"top": "the top projects", "new-launches": "new launch projects",
                                                                        "ready-to-move": "ready to move projects"}.get(page.get("list") or "", "new projects")
    where = PAGE_WORDS[kind].format(name=page.get("name") or "", area=page.get("locality") or "Pune", what=what)
    who = {"agent": "probably a real estate agent", "buyer": "a home buyer"}.get(d.get("audience") or "", "unknown")
    sells = {"commercial": "; this project is shops and offices only, no homes", "mixed": "; this project has homes and also shops or offices"}
    if page.get("use") == "commercial" or d.get("unit_kind") in rq.NOT_HOMES:
        who = who.replace("a home buyer", "a shop or office buyer")
    return f"{where}{sells.get(page.get('use') or '', '')}; visitor: {who}"


def _rules_only(d: dict, text: str) -> bool:
    """Turns the rules handle better than a model: the first hello, abuse, anything about the phone number, 'Continue on WhatsApp',
    and 'I'm an agent' on a page for buyers (one line to /agents)."""
    return bool((not d.get("greeted") and engine.GREETING.match(text)) or INSULT.search(text) or TRUST_ASK.search(text) or engine.PHONE_RX.search(text)
                or (d.get("localise") and phrases.asked_language(text))
                or d.get("pending_phone") or engine.WHATSAPP_RX.match(text)
                or (d.get("asked") == "phone" and (engine.YES.match(text) or engine.NO.match(text)))
                or (d.get("audience") == "buyer" and site.says_agent(text)))


def _page_ask(d: dict, text: str) -> Optional[str]:
    """A project page's quick reply tapped: "sheet" (price sheet and floor plans) or "visit". Both are the team's to send or fix, so
    the chat hands off at once with the line for that ask (the same promise as the page's enquiry form)."""
    page = d.get("page") or {}
    if page.get("kind") != "project":
        return None
    if page.get("takes_interest") and page.get("slug") and interest.asks(text):
        return "interest"
    return "sheet" if phrases.is_quick(text, "sheet") else "visit" if phrases.is_quick(text, "visit") else None


def _history_ask(d: dict, text: str) -> Optional[str]:
    """A quick reply from the projects they read earlier in this visit: "<project> price sheet" (one of them) or "Compare them" (the
    two offered). Records which projects, for the team (engine.summary), and returns the ask: "sheet" or "compare"."""
    if d.get("audience") != "buyer" or not d.get("history"):
        return None
    if d.get("plan") and phrases.is_quick(text, "plan_prices"):
        return "plan"
    names = engine.read_projects(d, limit=10)
    page = d.get("page") or {}
    if page.get("kind") == "project" and page.get("name"):   # the note beside the chat button compares the page they are on too
        names = [page["name"]] + [n for n in names if n != page["name"]]
    if len(names) >= 2 and phrases.is_quick(text, "compare"):
        d["sheets_for"] = names[:2]
        return "compare"
    hit = next((n for n in names if phrases.is_quick_for(text, "sheet_for", n)), None)
    if hit:
        d["sheets_for"] = [hit] + [n for n in d.get("sheets_for") or [] if n != hit][:1]
        return "sheet"
    return None


def _visit_text(d: dict) -> str:
    """EARLIER: the pages they read before this one in this visit (checked pages only), for the model to refer to; never facts."""
    here, page_name = d.get("page_path"), (d.get("page") or {}).get("name")
    items = [i for i in d.get("history") or [] if i.get("path") != here and not (i.get("kind") == "project" and i.get("name") == page_name)]
    if d.get("carried_read") and not items:   # a WhatsApp chat: what they read on the website (chat/carry.py)
        return ", ".join(d["carried_read"])
    if d.get("audience") != "buyer" or not items:
        return "nothing else"
    return ", ".join(f"{i['label']} ({i['area']})" if i.get("kind") == "project" and i.get("area") else i["label"] for i in items[-6:])


async def turn(d: dict, text: str, llm, grounding=None, finder: Optional[engine.Finder] = None, whatsapp: bool = False,
               history: Optional[List[dict]] = None, channel: str = WEB) -> engine.Turn:
    engine._upgrade(d)
    engine.note_page(d)
    text = (text or "").strip()
    if _has_number(d) and BARE_ACK.match(text) and not d.get("then_handoff"):
        d["turn_no"] = d.get("turn_no", 0) + 1
        if d.get("closed"):
            return engine.Turn("", [], None, bool(d.get("needs_human")), [], False)
        d["closed"] = True
        return engine.Turn(say("close", engine._lang(d)), [], None, bool(d.get("needs_human")), [], False)
    typed = engine.PHONE_RX.search(text)
    if typed and made_up_mobile(typed.group(0)) and not _has_number(d) and not d.get("made_up_asked"):
        # 9999999999 to get past the ask: no lead, and asked once for a real one (18 Dec 2026 review)
        d["greeted"], d["turn_no"], d["made_up_asked"] = True, d.get("turn_no", 0) + 1, True
        return engine.Turn(say("made_up_number", engine._lang(d)), [], None, bool(d.get("needs_human")), [], False)
    if PRICE_DOUBT.search(text) and not d.get("price_doubt"):
        # our price is wrong, they say: not said again, and a person checks it (chat_needs_you names it a price complaint)
        d["greeted"], d["turn_no"], d["price_doubt"] = True, d.get("turn_no", 0) + 1, True
        d.setdefault("questions", []).append(f"Price complaint: {text[:180]}")
        d.setdefault("missing", []).append(text[:100])
        d["ask_for"] = "sheet"
        t = _handoff(d, channel, say("price_doubt", engine._lang(d)))
        t.notify_needs_you = True
        d["needs_you_sent"] = True
        return t
    page_ask = _page_ask(d, text) if channel == WEB else None
    ask = (page_ask or _history_ask(d, text)) if channel == WEB else None
    if ask:
        d["greeted"], d["turn_no"] = True, d.get("turn_no", 0) + 1
        d["ask_for"] = ask
        # something of value before the number (2026-12-05: every website chat that reached the number ask stopped there): the
        # page's prices, else, the first time, what the page says of the project
        said = _price_line(d) if ask == "sheet" else ""
        if not said and not d.get("value_given") and engine._lang(d) == "en":
            said = (d.get("page") or {}).get("summary") or ""
        if said:
            d["value_given"] = True
        if ask == "interest":   # kept once we have their number (chat/service._interest)
            page = d["page"]
            d["interest_in"], d["interest_name"], d["value_given"] = page["slug"], page.get("name"), True
            d["interest_now"] = True
            return _handoff(d, channel)
        if ask == "visit":   # after the number too: the visit is then offered at a day and time (chat/booking.py)
            d["visit_wanted"] = d["value_given"] = True
        # the page's own 'Price sheet' button only: 'Compare them' and '<project> price sheet' come after reading two pages, and name it
        need = _missing_need(d) if page_ask == "sheet" and not d.get("handed_off") and not _has_number(d) else None
        if need:
            return _need_first(d, ask, need, said)
        return _handoff(d, channel, said)
    if llm is None or not hasattr(llm, "json") or _rules_only(d, text):
        return _after_need(d, text, channel) or await engine.turn(d, text, llm, grounding, finder, whatsapp)
    work = copy.deepcopy(d)
    try:
        t = await _turn(work, text, llm, grounding, finder, whatsapp, history or [], channel)
    except Exception:
        log.exception("chat agent turn failed, handed to the team")
        t = None
    if t is None:   # the rules answer only when they know it (a checked site answer, a plain detail); anything else goes to the team
        t = _after_need(d, text, channel)
        if t:
            return t
        work = copy.deepcopy(d)
        t = await engine.turn(work, text, llm, grounding, finder, whatsapp)
        if t.needs_human or work.get("handed_off"):   # 'I do not want to guess...' read as useless in real chats (2026-10-20)
            d.clear()
            d.update(work)
            d["ask_for"] = _ask_for(text)
            return _handoff(d, channel)
    d.clear()
    d.update(work)
    return t


def _missing_need(d: dict) -> Optional[str]:
    """What we do not yet know of what they want, each asked once before the chat goes to the team: "size_budget", "bhk",
    "budget" or None. A lead the team calls back knowing the size and budget is one it can answer (owner 2026-11-30). Asked once
    a chat, even when the greeting asked the size: a buyer who tapped "Price sheet" past it has not answered it."""
    if d.get("need_asked"):
        return None
    declined = d.get("declined") or []
    left = [f for f in ("unit_kind", "bhk", "budget") if engine.still_to_ask(d, f) and f not in declined]
    if "unit_kind" in left:
        return "unit_budget" if "budget" in left else "unit_kind"
    return "size_budget" if len(left) == 2 else left[0] if left else None


def _need_first(d: dict, ask: Optional[str], need: str, said: str = "", cards: Optional[List[dict]] = None) -> engine.Turn:
    """One question for the size and budget before the hand-off: what we could say, then the question. Their next message
    hands off with the same ask (then_handoff), whatever they answer, so it is asked once and the chat stays short."""
    lang = engine._lang(d)
    d["then_handoff"], d["need_asked"] = {"ask": ask}, True
    d["ask_for"] = ask
    first = {"budget": "budget", "unit_budget": "unit_kind", "unit_kind": "unit_kind"}.get(need, "bhk")
    _, quick = engine._prompt(d, first)   # counts the ask; its quick replies
    if need in ("size_budget", "unit_budget"):
        d["asks"]["budget"] = d["asks"].get("budget", 0) + 1
    quick = quick + [engine.qr("not_now", lang)] if engine.qr("not_now", lang) not in quick else quick
    question = say(f"need_{need}", lang)
    if cards:
        return engine.Turn(said, quick, None, False, cards, False, question)
    return engine.Turn(" ".join(x for x in (said, question) if x), quick, None, False, [], False)


def _after_need(d: dict, text: str, channel: str) -> Optional[engine.Turn]:
    """The answer to _need_first's question when no model reads it (none, it failed, or a rules-only message): what the rules
    catch of it ('2 BHK', '1 crore') is kept and the chat hands off with the ask. None when nothing waits, or the message is their
    number (the rules take it, and the team has what it needs)."""
    if d.get("then_handoff") is None:
        return None
    if engine.PHONE_RX.search(text):
        d.pop("then_handoff", None)
        return None
    pending = d.pop("then_handoff")
    engine.extract(d, text)
    d["ask_for"] = pending.get("ask")
    return _handoff(d, channel)


def _price_line(d: dict) -> str:
    """The project page's own prices, said when they tap for the price sheet ("" when the page shows none)."""
    page = d.get("page") or {}
    pr = page.get("prices")
    if page.get("kind") != "project" or not pr or not pr.get("lines"):
        return ""
    return say("page_prices", engine._lang(d), name=page.get("name") or "This project", prices="; ".join(pr["lines"]), said=pr.get("said") or "")


def _ask_for(text: str) -> Optional[str]:
    found = [k for k, rx in ASK_FOR if rx.search(text)]
    return "sheet" if len(found) == 2 else found[0] if found else None   # plans and prices together: the price sheet and floor plans


def _has_number(d: dict) -> bool:
    return bool(d.get("phone") or d.get("lead_done"))


def _handoff(d: dict, channel: str, answer: str = "", cards: Optional[List[dict]] = None) -> engine.Turn:
    """The closing turn: what we could say, then that the team has it. The first time also alerts the agent (notify) and, on the website
    without a number, asks for it (the only way the team can answer). Later: a short acknowledgement; on WhatsApp/DMs only once."""
    lang = engine._lang(d)
    first = not d.get("handed_off")
    d["handed_off"], d["needs_human"] = True, True
    notify = not d.get("needs_you_sent")
    if notify:
        d["needs_you_sent"] = True
    quick: List[str] = []
    d["asked"] = None
    no_number = channel == WEB and not _has_number(d)
    ask_for = d.get("ask_for")
    registering = d.pop("interest_now", False)
    # a new ask (a price sheet, a visit, 'Compare them') can only be answered through their number, even in a chat handed off before
    # (2026-11-06: a returning visitor tapped the note's button and was told the team would get back, with no number to reach them)
    if (first or ask_for) and no_number and "phone" not in d["declined"] and not d.get("pending_phone"):
        # the model's reply already names the project, so the line does not say it again
        line = say("handoff_web_interest", lang, name=d.get("interest_name")) if ask_for == "interest" else \
            say("handoff_web_callback", lang) if d.get("callback_requested") else \
            say(f"handoff_web_{ask_for}", lang, team=brand.NAME) if ask_for else say("handoff_web", lang, team=brand.NAME)
        if not d.get("consent_shown"):
            d["consent_shown"] = True
            line = f"{line} {say('consent', lang)}"
        d["asked"], d["phone_asks"], d["phone_asked_turn"] = "phone", d.get("phone_asks", 0) + 1, d.get("turn_no", 0)
        if d.get("callback_requested"):
            d["callback_offer"] = True
        quick = [engine.qr("not_now", lang)]
    elif registering and _has_number(d):
        line = say("interest_noted", lang, name=d.get("interest_name"))
    elif first:
        line = say("handoff", lang, team=brand.NAME)
    elif no_number:   # never 'the team will get back': with no number it cannot
        line = say("handed_no_number", lang, team=brand.NAME)
    elif not d.get("handoff_acked"):
        line, d["handoff_acked"] = say("handed_ack", lang, team=brand.NAME), True
    elif channel == WEB and not answer:   # said once already; a new message still needs a sign it landed, in other words
        line = say("passed_on", lang)
    else:
        line = ""   # told already: the message waits for the team in the Inbox
    return engine.Turn(" ".join(x for x in (answer, line) if x), quick, None, True, cards or [], notify)


# ---- 1. understand ---------------------------------------------------------------------------------------------------------------------

def _history_text(history: List[dict]) -> str:
    lines = []
    for m in history[-HISTORY_TURNS:]:
        who = "Visitor" if m.get("role") == "user" else "Assistant"
        lines.append(f"{who}: {(m.get('text') or '')[:400]}")
    return "\n".join(lines) or "(this is the first message)"


def _buyer_text(d: dict) -> str:
    bits = []
    if d.get("unit_kind") in rq.NOT_HOMES:
        bits.append(f"looking for: {rq.kind_text(d).lower()} (not a home: never ask bedrooms or BHK)")
    if d.get("tx"):
        bits.append(f"wants to: {d['tx']}")
    if d.get("locality"):
        bits.append(f"area: {d['locality']}")
    if d.get("bhk"):
        bits.append(f"size: {rq.bhk_text(d['bhk'])}")
    b = engine._budget_text(d)
    if b:
        bits.append(f"budget: {b}")
    if d.get("timeline"):
        bits.append(f"moving: {rq.TIMELINE_LABEL.get(d['timeline'], d['timeline'])}")
    if d.get("financing"):
        bits.append(f"financing: {d['financing'].replace('_', ' ')}")
    if d.get("name"):
        bits.append(f"name: {d['name']}")
    if d.get("call_time"):
        bits.append(f"preferred call time: {d['call_time']}")
    if d.get("phone"):
        bits.append("has shared their number (the agent will contact them)")
    if d.get("visit_wanted"):
        bits.append("wants a site visit")
    if d.get("carried_questions"):
        bits.append("asked on our website: " + " | ".join(d["carried_questions"]))
    skipped = [f for f in engine.ORDER if engine.wanted(d, f) and
               (f in d.get("declined", []) or (engine._exhausted(d, f) and engine.still_to_ask(d, f)))]
    if skipped:
        bits.append("did not give (do not ask again): " + ", ".join(skipped))
    return "; ".join(bits) or "nothing yet"


def _int(v) -> Optional[int]:
    try:
        n = int(float(v))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def _apply(d: dict, u: dict, text: str, rules_new: List[str]) -> None:
    """Take what the model read from the message, each value checked against the message itself (the rules' own finds win)."""
    low = text.lower()
    if u.get("tx") in ("buy", "rent", "exploring") and "tx" not in rules_new:
        if not d.get("tx") or u["tx"] != "exploring":
            d["tx"] = u["tx"]
    loc = u.get("locality")
    if isinstance(loc, str) and loc.strip() and "locality" not in rules_new:
        # only a place of Pune, as we name it, and one the message itself names (however spelt): never their words as an area
        loc = " ".join(loc.split())
        known = area_kb.area_facts(loc)
        place = known.name if known else places.area_in_reply(loc)
        said = places.area_in_reply(text)
        if place and place != places.OTHER and (said == place or loc.lower() in low):
            d["locality"], d["locality_src"] = place, "buyer"
            d.pop("area_unread", None)
    unit = u.get("unit")
    # the model's reading counts only for a message that has a word for it, or that answers our question
    if unit in ("home", "shop", "office", "commercial") and "unit_kind" not in rules_new and \
            (d.get("asked") == "unit_kind" or UNIT_WORDS.search(low)):
        engine._take_kind(d, unit, True)
    bhk = u.get("bhk")
    if isinstance(bhk, (int, float)) and engine.wanted(d, "bhk") and 0.5 <= bhk <= 10 and "bhk" not in rules_new and re.search(r"\d|one|two|three|four|five|ek|do|teen|char", low):
        d["bhk"], d["bhk_src"] = float(bhk), "buyer"
    lo, hi = _int(u.get("budget_min_inr")), _int(u.get("budget_max_inr"))
    if (lo or hi) and "budget" not in rules_new and re.search(r"\d", text):
        if all(3_000 <= n <= 1_000_000_000 for n in (lo, hi) if n) and (not lo or not hi or lo <= hi):
            d["budget_min"], d["budget_max"] = lo, hi
    if u.get("timeline") in TIMELINES and "timeline" not in rules_new:
        d["timeline"] = u["timeline"]
    call_time = u.get("call_time")
    if isinstance(call_time, str) and call_time.strip() and len(call_time.strip()) <= 100:
        candidate = " ".join(call_time.split()).strip(" .,!?:;")
        # Preserve only a time phrase actually present in the buyer's message.
        if candidate and candidate.casefold() in " ".join(text.split()).casefold():
            d["call_time"] = candidate
            d["callback_requested"] = True
    if u.get("financing") in FINANCING and not d.get("financing"):
        d["financing"] = u["financing"]
    name = u.get("name")
    if isinstance(name, str) and not d.get("name") and name.strip() and name.strip().lower() in low:
        clean = engine._clean_name(name.split())
        if clean and len(clean.split()) == len(name.split()):
            d["name"] = clean
    dec = u.get("declined")
    if dec in engine.ORDER and not engine.filled(d, dec):
        if dec == "phone":
            engine._snooze_phone(d)
        elif dec not in d["declined"]:
            d["declined"].append(dec)


# ---- 2 + 3. homes and the reply --------------------------------------------------------------------------------------------------------

CHECKED_INTENTS = ("question", "suggest", "homes")   # their replies are always read by the reviewer (knowledge/review.py)
SEARCH_INTENTS = ("question", "suggest", "agent", "chat")
PASSAGES = 6


async def _found(d: dict, text: str, intent: str) -> List[vectors.Passage]:
    """Passages from everything we publish (knowledge/index.py) that may answer this message; [] when the search is off or fails.
    site.ENTRIES are already given whole, so their passages are left out."""
    if intent not in SEARCH_INTENTS or len(text.split()) < 2:
        return []
    q = text if not d.get("locality") or d["locality"].lower() in text.lower() else f"{text} ({d['locality']})"
    return [p for p in await vectors.search(q, PASSAGES + 2) if p.kind != "site"][:PASSAGES]


def _knowledge(d: dict, grounding, found: Optional[List[vectors.Passage]] = None) -> str:
    out = ["About us and buying in Pune:"]
    out += [f"- {e.answer}" for e in site.for_audience(d.get("audience"))]
    af = area_kb.area_facts(d.get("locality"))
    if af:
        out.append(f"About {af.name}:")
        out += [f"- {f}" for f in af.facts]
        out += [f"- Q: {q} A: {a}" for q, a in af.faq]
    if grounding is not None:
        out.append("The page the visitor is looking at:")
        out.append(_facts_block(grounding))
    if d.get("checked_for_them"):
        out.append("Checked for this buyer by our team from published sources (say a price as indicative and when it was published,"
                   " naming the source as \"the builder's website\" or \"property sites\", never a web address; tell them a problem"
                   " kindly and plainly):")
        out += [f"- {x}" for x in d["checked_for_them"]]
    if found:
        out.append("Found in our published pages (answer from these when they answer the question; a project here is not a home for"
                   " sale unless it is in HOMES):")
        out += [f"- [{p.title}] {p.text}" for p in found]
    out.append("Areas we cover: " + ", ".join(AREA_NAMES))
    return "\n".join(out)


def _homes_text(cards: List[dict], searched: bool, d: dict) -> str:
    if not cards:
        if searched:
            return f"No listed home matches right now ({engine._budget_text(d) or 'any budget'}). {_voice(d)['team'].capitalize()} can look for more."
        return "(none shown this turn)"
    lines = []
    for i, c in enumerate(cards, 1):
        facts = [c.get("title") or "Home"]
        if c.get("carpet_sqft"):
            facts.append(f"{int(c['carpet_sqft']):,} sq ft carpet")
        if c.get("kind") == "project":   # chat/projects.py: one of our project pages, not one of the agent's listings
            facts.append(f"a project page on our site ({c.get('locality')})")
            price = c.get("price_text") or ""
            facts.append(f"{price if price.startswith('from') else 'from ' + price} ({c.get('price_note') or 'for this size, the agent price sheet'})" if price else
                         f"PROJECT, sizes and prices NOT known to us, not checked against their BHK or budget: {_voice(d)['team']} tells them")
            if c.get("hot"):
                facts.append("HOT")
            if c.get("fact"):
                facts.append(f"{c['fact']} ({c.get('source') or 'MahaRERA'})")
            lines.append(f"{i}. " + ", ".join(facts))
            continue
        facts.append("SAMPLE, an illustration, not for sale" if c.get("sample") else (f"price {c['price_text']}" if c.get("price_text") else "price on request"))
        lines.append(f"{i}. " + ", ".join(facts))
    return "\n".join(lines)


def _next(d: dict, intent: str, channel: str) -> str:
    """The one next step, chosen by code: the area, then size and budget (each asked once), then on the website the number."""
    if d.get("handed_off") or d.get("after_lead") or intent == "agent" or d.get("no_ask"):
        return "none"   # no_ask: the WhatsApp turn planner read this turn as one to answer, not to ask (whatsapp/brain.py)
    asks = d.get("asks", {})
    left = [f for f in ASKS if engine.still_to_ask(d, f) and not asks.get(f) and f not in d["declined"]]
    if "locality" in left:
        return "locality"
    if "unit_kind" in left:
        return "unit_kind"
    if "bhk" in left and "budget" in left:
        return "size_budget"
    if left:
        return left[0]
    if channel == WEB and engine._can_ask_phone(d) and d.get("value_given"):
        return "phone"
    return "none"


def _ready(d: dict) -> bool:
    """Enough to show homes: the area, and size and budget each given or asked once."""
    return engine.filled(d, "locality") and all(not engine.still_to_ask(d, f) or d.get("asks", {}).get(f) or f in d["declined"]
                                                for f in ("bhk", "budget"))


def _next_text(nxt: str, d: dict) -> str:
    if nxt == "none":
        return "none (offer help, ask nothing)"
    if nxt == "phone":
        return "ask if they would like a call back from our consultant team; if yes, invite them to share their mobile number and any preferences (never ask what time; consent sentence is added)"
    if nxt == "locality" and d.get("area_unread"):
        return "say you could not find the place they wrote in Pune, then ask which area of Pune (never repeat their words as a place)"
    if nxt == "unit_kind" and d.get("unit_kind") == "commercial":
        return f"ask {FIELD_WORDS['shop_office']}"
    return f"ask {FIELD_WORDS[nxt]}"


async def _turn(d: dict, text: str, llm, grounding, finder, whatsapp: bool, history: List[dict], channel: str = WEB) -> Optional[engine.Turn]:
    d["greeted"] = True
    d["turn_no"] = d.get("turn_no", 0) + 1
    engine._update_lang(d, text)
    lang = engine._lang(d)
    was_needed = bool(d.get("needs_human"))
    asked_before = d.get("asked")

    rules_new = engine.extract(d, text)   # exact for what it catches ('3 BHK', '80 lakh', a name after 'my name is')
    d.pop("price_hint", None)
    d.pop("skipped", None)
    voice = _voice(d)
    u = await llm.json(UNDERSTAND.replace("{site}", voice["site"]),
                       f"PAGE: {_page_text(d)}\nEARLIER IN THIS VISIT THEY READ: {_visit_text(d)}\nASSISTANT'S LAST QUESTION: {FIELD_WORDS.get(asked_before or '', asked_before or 'none')}\n"
                       f"WHAT WE KNOW: {_buyer_text(d)}\nCONVERSATION:\n{_history_text(history)}\n\nMESSAGE:\n{text[:1000]}")
    if not isinstance(u, dict) or u.get("intent") not in INTENTS:
        return None
    intent = u["intent"]
    if intent == "agent" and d.get("audience") == "buyer":   # a page for buyers: the one line to /agents, from the rules
        return engine.for_agents_turn(d)
    _apply(d, u, text, rules_new)
    if d.get("call_time"):
        d["callback_requested"] = True
    if intent == "human":
        d["callback_requested"] = True
        if channel != WEB:
            d["consent_shown"] = True
            if d.get("pending_phone"):
                d["phone"], d["pending_phone"] = d["pending_phone"], None
    if channel != WEB and intent == "human":
        # never a question about the time (owner, 29 Dec 2026). WhatsApp has the buyer's number; a DM collects it here
        # (`awaiting_callback_time`: the call was asked for and the number is still to come).
        d["callback_offer"] = True
        d["needs_human"] = True
        if not d.get("phone"):
            d["awaiting_callback_time"] = True
            d["questions"].append("Call back: mobile number requested")
            d["consent_shown"] = True   # the buyer explicitly asked us to call
            d["asked"] = "phone"
            line = say("ask_callback_details", lang, consent=say("consent", lang)) if not d.get("call_time") else \
                f"{say('ask_callback_phone', lang)} {say('consent', lang)}"
        else:
            d["awaiting_callback_time"] = False
            d["questions"].append(f"Call back: preferred time {d['call_time']}"[:200] if d.get("call_time") else "Call back requested")
            line = say("callback_noted" if d.get("call_time") else "callback_promise", lang)
        return engine.Turn(line, [], None, True, [], not was_needed)
    if channel != WEB and d.get("awaiting_callback_time") and d.get("phone") and intent not in ("skip", "chat"):
        d["awaiting_callback_time"] = False
        d["needs_human"] = True
        return engine.Turn(say("callback_noted" if d.get("call_time") else "callback_promise", lang), [], None, True, [], False)
    if asked_before and asked_before != "phone" and not engine.filled(d, asked_before) and intent in ("suggest", "skip", "chat", "question"):
        d.setdefault("asks", {})[asked_before] = engine.MAX_ASKS   # never the same question twice in a row
    elif asked_before == "locality" and d.get("area_unread") and not d.get("area_reasked") and not engine.filled(d, "locality"):
        d["asks"]["locality"], d["area_reasked"] = 0, True   # a place we could not read is asked once more (chat/places.py)
    if intent == "question":
        d["questions"].append(text[:200])
    needs_human = intent == "human"
    if intent == "visit":   # 18 Dec 2026: a visit asked after the number was only "the team has your message"
        d["visit_wanted"] = d["value_given"] = True
        if not d.get("lead_done"):
            d["want_phone_now"] = True

    same = d.get("shown_sig") == engine._sig(d) and d.get("shown_brief")
    page_kind = (d.get("page") or {}).get("kind")
    hot_ask = bool(engine.HOT.search(text))
    # the first time we know their area we name its projects, without waiting for the size and budget (a project's own page keeps to that project)
    hot_now = engine.filled(d, "locality") and d.get("hot_for") != d["locality"] and page_kind not in ("project", "listing") \
        and intent not in ("visit", "human") and not d.get("handed_off")
    force = (intent == "homes" or bool(engine.HOMES.search(text))) or (intent == "suggest" and not same) or \
        (_ready(d) and d.get("shown_sig") != engine._sig(d))
    _, cards, shown = await engine._show_homes(d, finder, force or hot_ask or hot_now)
    if hot_ask or hot_now:
        d["hot_for"] = d.get("locality")
    if page_kind == "project":   # 'hot projects here' on a project's page: the others
        cards = [c for c in cards if c.get("title") != (d.get("page") or {}).get("name")]
    if not cards and hot_now and not force:   # we offered, they did not ask: no 'nothing matches' for an area we hold no cards for
        shown = False
        d.pop("want_phone_now", None)
    if cards:
        d["shown_brief"] = _homes_text(cards, True, d)
    if intent in ("question", "suggest"):
        d["value_given"] = True

    handed = bool(d.get("handed_off"))
    turns = sum(1 for m in history if m.get("role") == "user") + 1
    nxt = _next(d, intent, channel)
    knowledge = _knowledge(d, grounding, await _found(d, text, intent))
    homes = _homes_text(cards, shown, d) if cards or shown or not d.get("shown_brief") else \
        "No cards this turn (say 'the home I showed you', never 'below'). Shown earlier in the chat:\n" + d["shown_brief"]
    buyer = _buyer_text(d)
    earlier = _visit_text(d)
    user = (f"PAGE: {_page_text(d)}\nEARLIER IN THIS VISIT THEY READ: {earlier}\n\nKNOWLEDGE:\n{knowledge}\n\nHOMES (shown under your message):\n{homes}\n\nBUYER: {buyer}\n\n"
            f"NEXT: {_next_text(nxt, d)}\n\nCONVERSATION:\n{_history_text(history)}\n\nVISITOR NOW: {text[:1000]}")
    system = REPLY.replace("{lang}", LANG_NAME.get(lang, "English")).replace("{site}", voice["site"]).replace("{team}", voice["team"])
    # the visitor's own words count as a source here (a 1:1 chat may say back '10 years' or '80 lakh'); phones and links are still refused
    source = " ".join([knowledge, homes, buyer, brand.NAME, " ".join(AREA_NAMES), earlier, text])
    draft: dict = {}

    async def write(note: str) -> Optional[str]:
        r = await llm.json(system, user + note)
        draft.clear()
        draft.update(r if isinstance(r, dict) else {})
        return _plain(draft.get("reply"))

    def problem(reply: str) -> str:
        if ASKS_CALL_TIME.search(f"{reply} {_plain(draft.get('question'))}"):
            return "it asks what time to call: never ask that, our consultant team calls back"
        if PROMISES_TIME.search(reply) or CALL_AT_A_TIME.search(reply):
            return "it says when we will call, reply or send: give no time or day, say shortly"
        for part, limit in ((reply, MAX_REPLY), (_plain(draft.get("question")), 300)):
            if part and not valid_text(part, source, "chat", limit):
                made_up = sorted(_nums(part) - _nums(source))
                log.info("chat agent reply failed the checks (numbers not in our data: %s): %r", made_up, part[:300])
                return f"it says {', '.join(made_up)}, which our data does not have" if made_up else \
                    "it is too long, or has a name, a link, a phone number, a promise or a word the rules forbid"
        return review.wrong_size_price(reply, f"{knowledge}\n{homes}", f"{text}\n{buyer}")

    checked = await review.write_checked(
        write, problem, question=text, conversation=_history_text(history), facts=f"{knowledge}\n\nHOMES:\n{homes}\n\nBUYER: {buyer}", llm=llm,
        must_answer=lambda: draft.get("needs_team") is not True,   # 'we do not have that' is an honest answer; the team is told
        claims=lambda t: intent in CHECKED_INTENTS or bool(_nums(t)))   # 'No problem.' states nothing: not worth a second call
    d["reply_check"] = checked.note()
    if checked.status == review.HELD and not checked.refused:   # our own checks alone: the rules may still know the answer
        return None
    if checked.status == review.HELD:   # read as wrong or as no answer: nothing of it is said, the team answers this one
        d.pop("then_handoff", None)
        d["ask_for"] = _ask_for(text)
        d.setdefault("missing", []).append(text[:100])
        d["gaps"] = (d.get("gaps") or [])[-19:] + [{"q": text[:200], "topics": ["other"]}]
        return _handoff(d, channel, "", cards)
    r, reply, question = draft, checked.text or "", _plain(draft.get("question"))
    if question:  # the model sometimes asks in the reply too: the question is said once, at the end
        reply = " ".join(x for x in re.split(r"(?<=[.!?।])\s+", reply) if not x.rstrip().endswith("?")).strip() or reply
    if not cards:   # 'the home below' with no card under the message (seen 2026-10-20): that sentence goes
        reply = " ".join(x for x in re.split(r"(?<=[.!?।])\s+", reply) if not re.search(r"\bbelow\b", x, re.I)).strip()
    if not reply:
        return None
    if d.get("price_doubt"):   # they told us our price is wrong: a person confirms it, the chat does not say it again
        reply = " ".join(x for x in _sentences(reply) if not PRICE_FIGURE.search(x)).strip()
        if not reply:
            return None
    fresh = _unsaid(reply, history)
    if fresh != reply:
        log.info("chat agent reply repeated itself, said again only: %r", fresh[:200])
    if question and ((engine.filled(d, "bhk") and ASKS_SIZE.search(question)) or (engine.filled(d, "budget") and ASKS_BUDGET.search(question))):
        question = ""   # never ask again what they already told us ('1 bhk', then "which size?")
    if question and _unsaid(question, history) == "":
        question = ""
    if nxt == "none":
        question = ""
    pending = d.pop("then_handoff", None)   # we asked what they want before handing off: this message hands off
    hand = r.get("needs_team") is True or needs_human or intent == "visit" or (not handed and turns >= MAX_TURNS)
    if hand and pending is None and r.get("needs_team") is True and not needs_human and intent != "visit" and not handed \
            and channel == WEB and not _has_number(d) and turns < MAX_TURNS:
        need = _missing_need(d)
        if need:   # 'ongoing projects in Chinchwad' went to the team with nothing known of what they wanted (2026-11-26)
            d.setdefault("missing", []).append(text[:100])
            d["gaps"] = (d.get("gaps") or [])[-19:] + [{"q": text[:200], "topics": ["other"]}]
            said = " ".join(x for x in re.split(r"(?<=[.!?।])\s+", reply) if not x.rstrip().endswith("?")).strip()   # our question is the one
            return _need_first(d, _ask_for(text), need, said, cards)
    if hand or pending is not None:
        d["ask_for"] = (pending or {}).get("ask") or ("visit" if intent == "visit" else _ask_for(text))
        if r.get("needs_team") is True:
            d.setdefault("missing", []).append(text[:100])
            d["gaps"] = (d.get("gaps") or [])[-19:] + [{"q": text[:200], "topics": ["other"]}]
        return _handoff(d, channel, fresh, cards)
    if r.get("needs_team") is True:
        needs_human = True
        d.setdefault("missing", []).append(text[:100])
        d["gaps"] = (d.get("gaps") or [])[-19:] + [{"q": text[:200], "topics": ["other"]}]
    if needs_human:
        d["needs_human"] = True
    notify = bool(d.get("needs_human")) and not was_needed and not d.get("needs_you_sent")
    if notify:
        d["needs_you_sent"] = True

    reply = fresh or reply   # a turn that is all repeats keeps its words rather than say nothing
    quick: List[str] = []
    if nxt == "phone" and question:
        first = not d.get("consent_shown")
        _, quick = engine._phone_ask(d)          # counts the ask, shows consent once
        d.pop("want_phone_now", None)
        if first:
            question = f"{question} {say('consent', lang)}"
    elif nxt == "size_budget" and question:
        _, quick = engine._prompt(d, "bhk")      # one question for both: each counts as asked
        d["asks"]["budget"] = d["asks"].get("budget", 0) + 1
    elif nxt not in ("none", "phone") and question:
        _, quick = engine._prompt(d, nxt)        # counts the ask; its quick replies
    else:
        d["asked"] = None
    if whatsapp and (shown or needs_human) and engine.WHATSAPP not in quick:
        quick = quick + [engine.WHATSAPP]
    link = None
    if home_plan.can_offer(d, channel) and (cards or intent == "suggest" or hot_ask):   # once: a buyer unsure which one, or shown several
        d["plan_offered"] = True
        reply = f"{reply} {say('try_plan', lang)}"
        link = home_plan.link(d, lang)
    if cards and question:
        return engine.Turn(reply, quick, None, needs_human, cards, notify, question, link)
    return engine.Turn(" ".join(x for x in (reply, question) if x), quick, None, needs_human, cards, notify, link=link)
