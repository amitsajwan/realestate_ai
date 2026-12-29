"""Asks we hold the answer to that the chat still misread or handed to a person (review of 23 Dec 2026, fifteen days of real chats).

- "passion kdhi bhetnar ahe" (when will possession be given) was read as a site visit, and two short answers later a visit nobody had
  asked for was noted. The possession date is on the page: `possession` says it, and no word of it can start a visit.
- "Please send all details" got "a person will answer", from a chat about a project whose prices, plans, date and pin we keep: `details`
  sends the project card (sales.open_card).
- "Bhosale galaxy", a project's name and nothing else, or its name spelt a little wrong, got the same: `named` finds the one project
  page it can only mean.
- "When?" after "a person from our team will answer this here" got that same line again: `when_answered` says by when.

All of it is read by rules and said from the page's own figures, so it works with no model and cannot say a figure we do not hold."""
import re
from datetime import datetime
from typing import Optional

from . import adapters, lang as L, materials, sales, visit_flow

POSSESSION = re.compile(r"\bpos+es+s*i?on\b|\bpas+ion\b|\bpozess?ion\b|\bhand\s?over\b|\b(?:taba|tabaa|kabja|kabza)\b|"
                        r"ताबा|प[ज़झ़]+ेशन|पजेशन|पझेशन|पोझेशन|कब्[ज़]+ा|हस्तांतरण", re.I)
# about possession, but not its date: the certificate, a delay, the rent till then, what the law gives
NOT_THE_DATE = re.compile(r"certificate|\boc\b|delay|late\b|moved|postpone|extend|extension|\bwhy\b|rent|loan|emi|penalty|interest|refund|"
                          r"letter|charges|उशीर|देरी|विलंब|भाडे|किराय", re.I)
DETAILS = re.compile(r"\b(?:all|full|complete|entire|more|total|poori|puri|sampurna?|sagli|sagle|saglya)\s+(?:the\s+|project\s+|flat\s+)*"
                     r"(?:details?|detials?|information|info|jaa?nkaa?ri|ma+hiti)\b|"
                     r"\b(?:send|share|give|need|want|bhejo|pathva)\s+(?:me\s+|the\s+|your\s+|project\s+)*(?:details?|detials?|information|info)\b|"
                     r"^\W*(?:project\s+)?(?:details?|detials?|information|info|jaa?nkaa?ri|ma+hiti)\W*(?:please|pls|plz|send|bhejo|pathva)?\W*$|"
                     r"पूरी जानकारी|सारी जानकारी|संपूर्ण माहिती|सगळी माहिती|सर्व माहिती", re.I)
WHEN = re.compile(r"^\W*(?:when|by\s+when|till\s+when|how\s+(?:much|many|long)(?:\s+time)?|what\s+time|kab(?:\s+tak)?|ka?dhi(?:\s+paryant)?|"
                  r"kitna\s+(?:time|samay)|kiti\s+vel|कब(?:\s+तक)?|कधी(?:पर्यंत)?|किती\s+वेळ|कितना\s+(?:टाइम|समय))\W*$", re.I)
WHEN_TEXT = {   # "when?": no time is named (owner, 30 Dec 2026)
    "en": "Our consultant will reach you here shortly.",
    "hi": "हमारे कंसल्टेंट जल्द ही आपसे यहीं संपर्क करेंगे।",
    "hinglish": "Hamare consultant jald hi aapse yahin contact karenge.",
    "mr": "आमचे कन्सल्टंट लवकरच तुमच्याशी इथेच संपर्क करतील.",
    "mr_latn": "Aamche consultant lavkarach tumchyashi ithech samparka kartil.",
}
MAX_WORDS = 14


def asks_possession(text: str) -> bool:
    """When the home is handed over, and only that: not a visit asked with it, nor a delay or a certificate."""
    t = text or ""
    return bool(POSSESSION.search(t)) and len(t.split()) <= MAX_WORDS and not NOT_THE_DATE.search(t) and not visit_flow.VISIT_WORD.search(t)


def slug_of(conv: dict) -> str:
    """The project page this chat is about, '' when it is about none."""
    ctx = conv.get("context") or {}
    return (ctx.get("slug") or "") if ctx.get("kind") == "register" else (conv.get("sales") or {}).get("slug") or ""


async def possession(svc, conv: dict, text: str, lang: str) -> Optional[str]:
    """The date the builder filed, as the page says it (the whole project's, rule 11). None when we hold none, or it has passed: what to
    say of a missed date is the grounded answer's, not one line's."""
    if not asks_possession(text) or adapters.states_requirement(text) or not slug_of(conv):
        return None
    now = svc.now()
    try:
        m = await adapters.page_materials(svc.db, slug_of(conv), now)
    except Exception:
        sales.log.exception("whatsapp: possession not read for %s", slug_of(conv))
        m = None
    p = (m or {}).get("possession")
    if not p or not p.get("last") or p["last"] < now.strftime("%Y-%m-%d"):
        return None
    line = sales.possession_line(p, lang)
    visit = conv.get("visit") or {}
    if line and visit.get("stage") == "when":
        visit["stage"] = "waiting"   # their next "ok" answers this, not our "which day?"
    return f"{m['name']}\n{line}" if line else None


async def details(svc, conv: dict, text: str, lang: str) -> Optional[str]:
    """"Send all details": the project card, once more even when it opened the chat; None the time after that."""
    slug = slug_of(conv)
    if svc.channel != "whatsapp" or not slug or not DETAILS.search(text or "") or len((text or "").split()) > MAX_WORDS \
            or visit_flow.asks_visit(text) or slug in (conv.get("details_sent") or []):
        return None
    card = await sales.open_card(svc, conv, lang, again=True)
    if card:
        conv["details_sent"] = (conv.get("details_sent") or []) + [slug]
    return card


async def named(svc, conv: dict, text: str, lang: str) -> Optional[str]:
    """A project's name and nothing else: that project's card, and the chat is about it from here. None when no page, or more than one,
    is as near to what they typed, or it is the project we just showed."""
    if svc.channel != "whatsapp" or not 2 <= len((text or "").split()) <= 6 or adapters.asks_something(text):
        return None
    hit = await adapters.project_page_named(svc.db, text)
    if not hit or hit["slug"] == (conv.get("sales") or {}).get("slug"):
        return None
    before = conv.get("context")
    conv["context"] = {"kind": "register", "ref": None, "slug": hit["slug"], "title": hit["marketed_name"],
                       "came_from": (before or {}).get("came_from") or f"asked about the project “{hit['marketed_name']}”"}
    await svc._from_page(conv)
    card = await sales.open_card(svc, conv, lang)
    if card is None:
        conv["context"] = before
    return card


def when_answered(conv: dict, text: str, lang: str, now: datetime) -> Optional[str]:
    """"When?" while a person is to answer (the caller has checked that): the time the team works to."""
    return L.pick(WHEN_TEXT, lang) if WHEN.match(text or "") else None
