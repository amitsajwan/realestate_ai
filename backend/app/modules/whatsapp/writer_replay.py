"""A real chat run through the AI writer without doing anything, so the owner can compare what was sent with what it would send
before switching it on (owner, 30 Dec 2026). Nothing is stored or sent and no booking is made: each buyer turn is composed and
checked (writer.compose) against the chat as the buyer saw it, with the page's facts as they are now.

The stored chat keeps its last 20 messages and only its latest state, so size and budget are rebuilt from the messages with the
rules; a turn the writer never gets (the project page's first message, STOP, START, our number) is marked as unchanged.
"""
import asyncio
import copy
import time
from datetime import datetime
from typing import List, Optional

from . import adapters, brain, intents, lang as L, service, turns, writer

AT_ONCE = 3
UNCHANGED = "(fixed reply, the same as now)"
FELL_BACK = "(no AI reply passed the checks: the old reply would be sent)"


def default_llm():
    return adapters.writer_llm()


def _turns(messages: List[dict]) -> List[dict]:
    """[{said, at, old}]: each run of buyer messages with what we answered."""
    out: List[dict] = []
    for m in messages:
        role = m.get("role")
        if role == "user":
            if not out or out[-1]["old"]:
                out.append({"said": [], "at": m.get("ts"), "old": []})
            out[-1]["said"].append(m.get("text") or "")
            out[-1]["at"] = m.get("ts")
        elif out and role == "bot":
            out[-1]["old"].append(m.get("text") or "")
    return out


def _snapshots(doc: dict) -> List[dict]:
    """The chat as it stood before each buyer turn."""
    data = adapters.new_chat_state("+" + str(doc.get("wa_id") or ""), doc.get("name"))
    conv = {"_id": "replay", "wa_id": "", "data": data, "messages": [], "context": None, "language": None}
    out = []
    for t in _turns(doc.get("messages") or []):
        text = turns.joined(t["said"])
        lang = adapters.asked_language(text) or L.sticky(conv.get("language"), adapters.detect_language(text), text)
        conv["language"] = lang
        opener = bool(brain.PAGE_ASK.search(text))
        if opener:
            brain.page_ask(conv, text, lang, adapters.site_url())
        elif not conv.get("context"):
            conv["context"] = copy.deepcopy(doc.get("context"))
        fixed = bool(opener or adapters.asked_language(text) or service.STOP_RX.match(text) or service.START_RX.match(text)
                     or intents.asks_our_number(text))
        out.append({"text": text, "lang": lang, "at": t["at"], "old": "\n\n".join(t["old"]), "fixed": fixed, "conv": copy.deepcopy(conv)})
        bhk, top = writer.need(conv, text, t["at"] if isinstance(t["at"], datetime) else datetime.utcnow()) if not opener else (None, None)
        if bhk is not None:
            data["bhk"] = bhk
        if top is not None:
            data["budget_max"] = top
        conv["messages"] = conv["messages"] + [{"role": "user", "text": text}] + [{"role": "bot", "text": x} for x in t["old"]]
    return out


async def _one(db, turn: dict, llm, gate: asyncio.Semaphore) -> dict:
    row = {"at": turn["at"], "buyer": turn["text"], "old": turn["old"]}
    if turn["fixed"]:
        return {**row, "new": UNCHANGED}
    calls: list = []
    async with gate:
        started = time.monotonic()
        adapters.meter_calls(calls.append)   # this task's own copy of the context: no other turn's calls land here
        conv = turn["conv"]
        now = turn["at"] if isinstance(turn["at"], datetime) else datetime.utcnow()
        facts = await writer.gather(db, conv, turn["text"], now)
        draft = await writer.compose(conv, turn["text"], turn["lang"], facts, llm)
    row.update(seconds=round(time.monotonic() - started, 1), calls=len(calls), tokens_in=sum(c["prompt_tokens"] for c in calls),
               tokens_out=sum(c["output_tokens"] for c in calls), cost_inr=round(sum(adapters.call_cost_inr(c) for c in calls), 3),
               models=sorted({c["model"] for c in calls}))
    if draft is None:
        return {**row, "new": FELL_BACK}
    does = {k: v for k, v in draft.want.items() if k != "reply" and v not in (None, False, "", [], "none", "buyer")}
    return {**row, "new": draft.reply or "(nothing to say)", "does": does, "checked": draft.check}


async def replay(db, doc: dict, llm, last: int = 8) -> dict:
    shots = _snapshots(doc)[-max(1, min(last, 20)):]
    gate = asyncio.Semaphore(AT_ONCE)
    rows = list(await asyncio.gather(*(_one(db, t, llm, gate) for t in shots))) if llm is not None else []
    asked = [r for r in rows if "seconds" in r]
    return {"turns": rows, "summary": {
        "model_ready": llm is not None, "asked": len(asked), "fell_back": sum(1 for r in asked if r["new"] == FELL_BACK),
        "seconds_average": round(sum(r["seconds"] for r in asked) / len(asked), 1) if asked else None,
        "seconds_longest": max((r["seconds"] for r in asked), default=None),
        "cost_inr_per_message": round(sum(r["cost_inr"] for r in asked) / len(asked), 3) if asked else None}}
