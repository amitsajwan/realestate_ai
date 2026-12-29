"""Suggested replies for a person answering a buyer from Studio (owner, 2026-12-18: "AI helping in drafting and suggesting").

Two or three short replies the person can tap into the box, change, and send themselves. Nothing here sends anything.

Where they come from, in this order:
  1. The bot's own grounded answer to the buyer's last question (knowledge.answer), when it is sure: the same lookup and checks the
     chat uses, so it can only say what the project page says.
  2. The model's drafts from the conversation and the project's facts, each held to the bot's checks (knowledge.valid_text: no phone,
     link, hype, prediction or brush-off; every number and name must be in the facts or in what the buyer or our team wrote), and one
     more: every money figure must be in the project's facts. The bot's earlier words are not a source, so a wrong price it once said is
     never repeated (owner, 2026-12-18: "why we got wrong price").
  3. Fixed lines that fit the chat (say we will call back, offer a visit, ask for a number on a website chat with none), so the
     box is never empty when the model is down or every draft failed a check.

The person can also steer a draft (owner, 2026-12-18: "studio user want to update it, or say some short cut, ai can help drafting"):
a one-tap change to what is in the box (STEERS: shorter, more formal, add the price, offer a site visit, say we will call back), or a rough
note in their own words that the model turns into a full reply. Those drafts pass the same checks; the note's and the box's words count
as ours for names and times, but a price still has to be on the project page. A price the person knows from elsewhere they type in.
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
    "The bot has usually spoken first and passed the chat to the person: carry on from where OUR BOT stopped, answer what the buyer "
    "still waits for, and do not repeat what OUR BOT already said or asked. "
    "Make the replies different: one answers, one moves towards a call or a site visit, one asks what they still need. "
    "No phone numbers, links, promises, predictions, or words like best, perfect, guaranteed, dream, lowest. "
    'Reply with ONE JSON object: {"replies": ["...", "..."]}.'
)


#: One-tap changes to the reply in the box, and what the model is told for each.
STEERS = {
    "shorter": "Make it shorter: one short sentence if possible, keeping what matters.",
    "formal": "Make it more formal and polite, as to an elder or a senior professional.",
    "price": "Add the price from the FACTS (say it is from the builder's list and today's price can differ). If the FACTS have no price, "
             "say we will share the latest price on a call.",
    "visit": "Offer a site visit and ask which day and time suits them.",
    "call_time": "Say our consultant team will call them back and ask if they have any preferences. Arrange no time.",
}
MAX_NOTE = 300

REWORK = (
    f"You help a person on the {brand.TEAM} write their next message to a home buyer in a chat, in {{lang}}. Write 2 versions of the "
    "message. Start from the DRAFT if there is one and follow the INSTRUCTION. Each is 1 to 3 short, plain, friendly sentences, written "
    "as the person ('I' or 'we'). Use ONLY the FACTS for anything about a project or home: never invent prices, sizes, dates, distances, "
    "offers, discounts or approvals; if the instruction asks for something the FACTS do not have, leave it out. Days, times and names the "
    "person wrote in the DRAFT or INSTRUCTION may be used. Carry on from the chat: do not repeat what OUR BOT already said. No phone numbers, links, promises, predictions, or words like best, perfect, "
    "guaranteed, dream, lowest. "
    'Reply with ONE JSON object: {"replies": ["...", "..."]}.'
)


def _shorter(draft: str) -> Optional[str]:
    """Without the model: the draft's first sentence, when it has more than one."""
    parts = re.split(r"(?<=[.?!])\s+", (draft or "").strip())
    return parts[0] if len(parts) > 1 and parts[0] else None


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
    out += [f"{hi}thank you for writing to us. Our consultant team will call you back{on}. Any preferences we should know?",
            f"Would you like to see the project{' ' + about if about else ''} in person? Tell me a day and time that suits you.",
            "Is there anything else you would like to know before we speak?"]
    return out


def _transcript(msgs: List[dict]) -> str:
    who = {"them": "BUYER", "bot": "OUR BOT", "you": "OUR TEAM"}
    return "\n".join(f"{who.get(m.get('from'), 'OUR BOT')}: {(m.get('text') or '')[:300]}" for m in msgs[-HISTORY:] if m.get("text"))


def _facts_block(g: Optional[Grounding], known: str = "") -> str:
    ours = f"\nOUR RECORD OF THIS BUYER (their budget is not a price): {known}" if known else ""
    if not g:
        return "FACTS: none (no project page is linked to this chat)" + ours
    units = ["They are asking about shops or offices: never say home, flat, house, BHK or bedrooms."] if g.use == "commercial" else []
    return f"SUBJECT: {g.subject}\nFACTS:\n" + "\n".join(f"- {f}" for f in g.facts + g.area_facts + units) + ours


async def rework(msgs: List[dict], g: Optional[Grounding], llm, name: Optional[str], draft: str, steer: Optional[str], note: str,
                 language: Optional[str] = None, known: str = "") -> dict:
    """The person's steer: the reply in the box changed one way (`steer`, a STEERS key), or written from their rough `note`.
    `language`: the one picked on a lead's follow-up draft; else the words decide. `known`: that draft as our own records write it
    (the buyer's budget, a matching listing and its price), so a change to it may keep those figures."""
    first = _first(name)
    draft, note = " ".join((draft or "").split())[:1000], " ".join((note or "").split())[:MAX_NOTE]
    facts = f"{g.corpus() if g else ''} {known}".strip()
    said = " ".join(m.get("text") or "" for m in msgs[-HISTORY:] if m.get("from") in ("them", "you")) + f" {first or ''} {draft} {note}"
    last = next((m for m in reversed(msgs) if m.get("from") == "them" and (m.get("text") or "").strip()), None)
    lang = language or detect_language(note or draft or (last["text"] if last else "")) if (note or draft or last) else "en"
    out: List[dict] = []
    why = {"shorter": "Shorter", "formal": "More formal", "price": "With the price", "visit": "Offers a visit", "call_time": "Says we will call back"}
    label = (why.get(steer or "") or "From your note") + (", checked against the project's facts" if g else "")

    def add(text: str) -> None:
        t = " ".join((text or "").split())
        if t and fits(t, facts, said) and len(out) < MAX_OPTIONS and all(t.lower() != o["text"].lower() for o in out):
            out.append({"text": t, "why": label})

    if llm is not None and hasattr(llm, "json") and (steer in STEERS or note):
        ask = STEERS.get(steer or "", "") if steer else ""
        if note:
            ask = (ask + " " if ask else "") + f"Write the message from the person's note: \"{note}\""
        try:
            raw = await llm.json(REWORK.replace("{lang}", LANG_NAME.get(lang, "English")),
                                 f"{_facts_block(g, known)}\n\nBUYER'S NAME: {first or 'not known'}\n\nCHAT (oldest first):\n{_transcript(msgs)}"
                                 f"\n\nDRAFT: {draft or '(empty)'}\n\nINSTRUCTION: {ask}")
        except Exception:
            raw = None
        drafts = raw.get("replies") if isinstance(raw, dict) else None
        for d in drafts if isinstance(drafts, list) else []:
            if isinstance(d, str):
                add(d.strip())
    if not out:   # the model is down, or every draft failed a check: the plain changes need no model
        if steer == "shorter" and draft:
            add(_shorter(draft) or "")
        elif steer in ("visit", "call_time"):
            line = (f"Would you like to visit the project{' ' + g.subject if g else ''}? Tell me a day and time that suits you."
                    if steer == "visit" else "Our consultant team will call you back. Any preferences we should know?")
            add(f"{draft} {line}".strip() if draft else line)
    return {"replies": out, "about": g.subject if g else None, "language": lang}


async def suggest(msgs: List[dict], g: Optional[Grounding], llm, channel: str, name: Optional[str], has_phone: bool,
                  language: Optional[str] = None, known: str = "") -> dict:
    """{replies: [{text, why}], about, language}. `msgs` are the thread's messages as Studio shows them (from: them | bot | you)."""
    first = _first(name)
    about = g.subject if g else None
    facts = f"{g.corpus() if g else ''} {known}".strip()
    said = " ".join(m.get("text") or "" for m in msgs[-HISTORY:] if m.get("from") in ("them", "you")) + f" {first or ''}"
    last = next((m for m in reversed(msgs) if m.get("from") == "them" and (m.get("text") or "").strip()), None)
    spoken = detect_language(last["text"]) if last else "en"
    lang = language or spoken
    out: List[dict] = []

    def add(text: str, why: str) -> None:
        t = " ".join((text or "").split())
        if t and len(out) < MAX_OPTIONS and all(t.lower() != o["text"].lower() for o in out):
            out.append({"text": t, "why": why})

    if last and g and lang == spoken:   # the grounded answer comes in the language they wrote in
        try:
            r = await answer(last["text"], g, "chat", llm)
            if r.confident and fits(r.text, facts, said):
                add(r.text, f"From the {g.subject} page")
        except Exception:   # an answer is a help here, never a reason to fail the box
            log.exception("grounded answer failed")
    if llm is not None and hasattr(llm, "json") and (msgs or known):
        try:
            raw = await llm.json(SYSTEM.replace("{lang}", LANG_NAME.get(lang, "English")),
                                 f"{_facts_block(g, known)}\n\nBUYER'S NAME: {first or 'not known'}\n\nCHAT (oldest first):\n{_transcript(msgs)}")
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
