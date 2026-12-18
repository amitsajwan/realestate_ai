"""Suggested replies for a person answering a buyer from Studio (owner, 2026-12-18: "AI helping in drafting and suggesting").

Two or three short replies the person can tap into the box, change, and send themselves. Nothing here sends anything.

Where they come from, in this order:
  1. The bot's own grounded answer to the buyer's last question (knowledge.answer), when it is sure: the same lookup and checks the
     chat uses, so it can only say what the project page says.
  2. The model's drafts from the conversation and the project's facts, each held to the bot's checks (knowledge.valid_text: no phone,
     link, hype, prediction or brush-off; every number and name must be in the facts or in what the buyer or our team wrote), and one
     more: every money figure must be in the project's facts. The bot's earlier words are not a source, so a wrong price it once said is
     never repeated (owner, 2026-12-18: "why we got wrong price").
  3. Fixed lines that fit the chat (ask for a good time to call, offer a visit, ask for a number on a website chat with none), so the
     box is never empty when the model is down or every draft failed a check.
"""
import logging
import re
from typing import List, Optional

from app.core import brand
from app.modules.knowledge import Grounding, answer, detect_language, valid_text
from app.modules.knowledge.reply import LANG_NAME
from app.platform.text import greeting_name

log = logging.getLogger(__name__)

MAX_OPTIONS = 3
MAX_LEN = 400
HISTORY = 12
MONEY = re.compile(r"(?:₹|\brs\.?|\binr)\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s*(?:l\b|lakhs?\b|lacs?\b|cr\b|crores?\b)", re.I)
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
DAYS = "Monday Tuesday Wednesday Thursday Friday Saturday Sunday Today Tomorrow Namaste Hi Hello WhatsApp Pune"

SYSTEM = (
    f"You help a person on the {brand.TEAM} answer a home buyer in a chat. Write {MAX_OPTIONS} different replies the person could send "
    "next, in {lang}. Each is 1 or 2 short, plain, friendly sentences, written as the person ('I' or 'we'). "
    "Use ONLY the FACTS for anything about a project or home: never invent prices, sizes, dates, distances, offers, discounts or "
    "approvals. If the buyer asked something the FACTS do not answer, say you will check and let them know, or offer a call. "
    "Make the replies different: one answers, one moves towards a call or a site visit, one asks what they still need. "
    "No phone numbers, links, promises, predictions, or words like best, perfect, guaranteed, dream, lowest. "
    'Reply with ONE JSON object: {"replies": ["...", "..."]}.'
)


def _nums(text: str) -> set:
    return {n.replace(",", "").rstrip(".") for n in NUM.findall(text or "")}


def money_ok(text: str, facts: str) -> bool:
    """Every money figure in `text` appears, as a number, in the facts."""
    known = _nums(facts)
    return all(_nums(m) <= known for m in MONEY.findall(text or ""))


def fits(text: str, facts: str, said: str) -> bool:
    """A draft the person may be offered: the bot's checks over the facts and what the buyer and our team wrote, and money from the facts."""
    return valid_text(text, f"{facts} {said} {DAYS} {brand.NAME} {brand.TEAM}", "chat", MAX_LEN) and money_ok(text, facts)


def _first(name: Optional[str]) -> Optional[str]:
    return greeting_name(name)


def fallbacks(channel: str, name: Optional[str], about: Optional[str], has_phone: bool) -> List[str]:
    """Lines that fit any chat with a buyer: no facts in them, so nothing to check."""
    hi = f"Hi {name}, " if name else "Hi, "
    on = f" about {about}" if about else ""
    out = []
    if channel == "website" and not has_phone:
        out.append(f"{hi}thank you for your message. Could you share your 10-digit mobile number so we can call you{on}?")
    out += [f"{hi}thank you for writing to us. When is a good time to call you{on}?",
            f"Would you like to see the project{' ' + about if about else ''} in person? Tell me a day and time that suits you.",
            "Is there anything else you would like to know before we speak?"]
    return out


def _transcript(msgs: List[dict]) -> str:
    who = {"them": "BUYER", "bot": "OUR BOT", "you": "OUR TEAM"}
    return "\n".join(f"{who.get(m.get('from'), 'OUR BOT')}: {(m.get('text') or '')[:300]}" for m in msgs[-HISTORY:] if m.get("text"))


def _facts_block(g: Optional[Grounding]) -> str:
    if not g:
        return "FACTS: none (no project page is linked to this chat)"
    return f"SUBJECT: {g.subject}\nFACTS:\n" + "\n".join(f"- {f}" for f in g.facts + g.area_facts)


async def suggest(msgs: List[dict], g: Optional[Grounding], llm, channel: str, name: Optional[str], has_phone: bool) -> dict:
    """{replies: [{text, why}], about, language}. `msgs` are the thread's messages as Studio shows them (from: them | bot | you)."""
    first = _first(name)
    about = g.subject if g else None
    facts = g.corpus() if g else ""
    said = " ".join(m.get("text") or "" for m in msgs[-HISTORY:] if m.get("from") in ("them", "you")) + f" {first or ''}"
    last = next((m for m in reversed(msgs) if m.get("from") == "them" and (m.get("text") or "").strip()), None)
    lang = detect_language(last["text"]) if last else "en"
    out: List[dict] = []

    def add(text: str, why: str) -> None:
        t = " ".join((text or "").split())
        if t and len(out) < MAX_OPTIONS and all(t.lower() != o["text"].lower() for o in out):
            out.append({"text": t, "why": why})

    if last and g:
        try:
            r = await answer(last["text"], g, "chat", llm)
            if r.confident and fits(r.text, facts, said):
                add(r.text, f"From the {g.subject} page")
        except Exception:   # an answer is a help here, never a reason to fail the box
            log.exception("grounded answer failed")
    if llm is not None and hasattr(llm, "json") and msgs:
        try:
            raw = await llm.json(SYSTEM.replace("{lang}", LANG_NAME.get(lang, "English")),
                                 f"{_facts_block(g)}\n\nBUYER'S NAME: {first or 'not known'}\n\nCHAT (oldest first):\n{_transcript(msgs)}")
        except Exception:
            raw = None
        drafts = raw.get("replies") if isinstance(raw, dict) else None
        for d in drafts if isinstance(drafts, list) else []:
            if isinstance(d, str) and fits(d.strip(), facts, said):
                add(d.strip(), "AI draft, checked against the project's facts" if g else "AI draft")
            elif isinstance(d, str):
                log.info("suggested reply dropped by the checks")
    for line in fallbacks(channel, first, about, has_phone):
        add(line, "Ready line")
    return {"replies": out, "about": about, "language": lang}
