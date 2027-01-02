"""What a buyer is waiting on us for, for the owner's lead board (owner's design, 5 Dec 2026: the board should answer "who is waiting
on us, and what did we promise?", where it answered "who came in?").

A lead's open request is the oldest thing they asked of us that nobody on our side has done since:
  - a WhatsApp chat waiting for a person (inbox/waiting.py, `lead_waits`), with what it waits for;
  - a site visit the bot took down (`visit_request` on the lead);
  - what the enquiry form asked for: floor plans, a site visit or a call back (handover.ask_of);
  - "No, nobody called" to the week's check-in (whatsapp/checkin.py): a promise we did not keep;
  - a lead passed to an agent who has not told us, a day on, whether they reached the buyer (`agent_report`, from the WhatsApp
    buttons in whatsapp/agentreport.py, or anything they logged in Studio since the pass).
Done means a person acted after it was asked: a call they picked up, a message a person wrote, the floor plans or brochure the bot
sent (for a Send), or the owner's "Mark done" on the board (`lead_board_done`, written only here). A call nobody picked up is a
try, not done (5 Dec 2026: one "No answer", logged by mistake, took a buyer nobody had called off Act now).
A waiting WhatsApp chat is open until waiting.py closes it, which it does when a person writes.

Everything here is pure: board.py reads the leads, chats, waits and marks, and calls these.
"""
from datetime import datetime, timedelta
from typing import Dict, Iterable, List, Optional

from app.modules.tracking.contact import NOT_A_PERSON, worked_note

from . import handover

IST = timedelta(hours=5, minutes=30)
LATE = timedelta(hours=12)   # the board shows a wait in red past this
MAX_HISTORY = 8
MAX_TEXT = 90

# kind -> (the row's main button, what the owner does)
ACTIONS = {"floor_plans": "Send", "price_sheet": "Send", "brochure": "Send", "visit": "Book", "callback": "Call", "reply": "Reply",
           "report": "Call", "new_lead": "Call"}
LABELS = {"floor_plans": "Floor plans", "price_sheet": "Price sheet", "brochure": "Brochure", "visit": "Site visit",
          "callback": "Call back", "reply": "A reply", "report": "Agent hasn't reported", "new_lead": "New enquiry"}
REPORT_AFTER = timedelta(hours=24)   # a passed lead with no word from the agent this long after the pass comes back to Act now
REPORT_SINCE = timedelta(days=7)     # passes older than this are not chased (the agent report began 5 Dec 2026)
_FORM = {"Floor plans": "floor_plans", "A site visit": "visit", "A call back": "callback"}
NEW_LEAD_FOR = timedelta(days=7)     # a form or website-chat lead nobody reached is on Act now this long (older: the morning lists')
_ASKED_TO_BE_CALLED = ("form", "chat")
_SEND = ("floor_plans", "price_sheet", "brochure")


def kind_of(text: Optional[str]) -> str:
    """What a question asks of us, from its words: floor plans, price sheet, brochure, site visit, call back, else a reply."""
    low = (text or "").casefold()
    if "floor plan" in low or "layout" in low:
        return "floor_plans"
    if "price" in low or "cost sheet" in low or "rate" in low.split():
        return "price_sheet"
    if "brochure" in low:
        return "brochure"
    if "visit" in low:
        return "visit"
    if "call" in low:
        return "callback"
    return "reply"


def label_of(kind: str, text: Optional[str]) -> str:
    """'Floor plans and price sheet' when a promise names both, else the kind's label."""
    low = (text or "").casefold()
    if kind in _SEND:
        both = [LABELS[k] for k, w in (("floor_plans", "floor plan"), ("price_sheet", "price"), ("brochure", "brochure")) if w in low]
        if len(both) > 1:
            return " and ".join([both[0]] + [b.lower() for b in both[1:]])
    return LABELS[kind]


def _person_acts(m: dict) -> bool:
    """A message from our side that a person wrote (Studio inbox), not the machine's templates."""
    return m.get("role") == "agent" and m.get("sent_by") not in ("auto", "materials")


def _acted_after(at: datetime, kind: str, lead: dict, convs: List[dict], done_at: Optional[datetime]) -> bool:
    if done_at and done_at >= at:
        return True
    if any(isinstance(k.get("ts"), datetime) and k["ts"] > at and k.get("outcome") == "answered" for k in lead.get("calls") or []):
        return True
    for c in convs:
        for m in c["doc"].get("messages") or []:
            ts = m.get("ts")
            if not isinstance(ts, datetime) or ts <= at:
                continue
            if _person_acts(m) or (kind in _SEND and m.get("sent_by") == "materials"):
                return True
    return False


def reached(lead: dict, convs: List[dict]) -> dict:
    """Whether a person on our side reached the buyer: a call they picked up, or a message a person wrote. The automatic welcome,
    the bot and the check-in do not count (5 Dec 2026: the 5 buyers who told our check-in "nobody called" had 0 calls and 0
    messages from a person, and 3 of them read "contacted" in Studio, set by the automatic template minutes after they asked).
    A call nobody picked up is only a try (5 Dec 2026: "Person called" stood on a buyer who had never spoken to anyone).
    -> {by: 'call' | 'message' | 'tried' | 'auto' | None, at}: tried = calls, none picked up; auto = only automatic messages so far;
    None = nothing at all."""
    logged = [k for k in lead.get("calls") or [] if isinstance(k.get("ts"), datetime)]
    calls = [k["ts"] for k in logged if k.get("outcome") == "answered"]
    person = [m["ts"] for c in convs for m in c["doc"].get("messages") or [] if _person_acts(m) and isinstance(m.get("ts"), datetime)]
    if calls or person:
        last_call, last_msg = max(calls, default=None), max(person, default=None)
        if last_msg is None or (last_call is not None and last_call >= last_msg):
            return {"by": "call", "at": last_call}
        return {"by": "message", "at": last_msg}
    if logged:
        return {"by": "tried", "at": max(k["ts"] for k in logged)}
    auto = [m["ts"] for c in convs for m in c["doc"].get("messages") or []
            if m.get("role") in ("agent", "assistant", "bot") and isinstance(m.get("ts"), datetime)]
    return {"by": "auto", "at": max(auto)} if auto else {"by": None, "at": None}


def agent_reported(lead: dict) -> bool:
    """The agent a lead was passed to has told us how it went: the WhatsApp buttons, or a call or note they logged since the pass."""
    passed_at, holders = lead.get("passed_at"), {lead.get("agent_id"), lead.get("assigned_to")} - {None}   # or their sales person
    if lead.get("agent_report"):
        return True
    if not isinstance(passed_at, datetime):
        return False
    return any(isinstance(x.get("ts"), datetime) and x["ts"] > passed_at and x.get("by") in holders
               for x in (lead.get("calls") or []) + (lead.get("notes") or []))


def noted_after(lead: dict, at: datetime) -> Optional[dict]:
    """{at, text} of the latest note a person wrote about this buyer after `at`, or None. A note does not close a request (it may
    say "rang, no answer"), but 53 sat open and late on 2 Jan 2027 with a note under many: Studio asks whether it is finished."""
    notes = [n for n in lead.get("notes") or [] if worked_note(n) and isinstance(n.get("ts"), datetime) and n["ts"] > at]
    if not notes:
        return None
    last = max(notes, key=lambda n: n["ts"])
    return {"at": last["ts"], "text": " ".join(last["text"].split())[:MAX_TEXT]}


def open_request(lead: dict, convs: List[dict], waits: Iterable[dict], done_at: Optional[datetime],
                 now: Optional[datetime] = None) -> Optional[dict]:
    """The oldest thing this buyer asked of us that nobody has done: {kind, label, what, at, action, broken}, or None.
    `broken`: they told our check-in nobody called, so it is a promise we did not keep. With `now`, a lead passed to an agent who
    has not reported a day on is open too."""
    found = []
    passed_at = lead.get("passed_at")
    if (now and lead.get("passed_by") and isinstance(passed_at, datetime) and now - REPORT_SINCE <= passed_at <= now - REPORT_AFTER
            and not agent_reported(lead) and not (done_at and done_at >= passed_at + REPORT_AFTER)):
        found.append({"kind": "report", "what": "Passed a day ago and the agent has not said whether they reached the buyer",
                      "at": passed_at + REPORT_AFTER, "broken": False, "wait": True})
    for w in waits:
        if not w.get("resolved_at") and isinstance(w.get("since"), datetime) and not (done_at and done_at >= w["since"]):
            k = kind_of(w.get("what"))
            found.append({"kind": k, "what": (w.get("what") or "")[:MAX_TEXT], "at": w["since"], "broken": False, "wait": True})
    visit = lead.get("visit_request") or {}
    if isinstance(visit.get("asked_at"), datetime):
        said = visit.get("when") or ""
        if said and not visit.get("start"):   # days they prefer, not a booked slot (since 1 Jan 2027 the bot books none)
            said = f"· prefers {said}"
        what = " ".join(x for x in ("Site visit", f"of {visit['project']}" if visit.get("project") else "", said) if x)
        found.append({"kind": "visit", "what": what[:MAX_TEXT], "at": visit["asked_at"], "broken": False})
    ask = handover.ask_of(lead.get("message"))
    if ask["want"] in _FORM and isinstance(lead.get("created_at"), datetime):
        found.append({"kind": _FORM[ask["want"]], "what": " ".join(x for x in (ask["want"], f"· {ask['topic']}" if ask["topic"] else "") if x)[:MAX_TEXT],
                      "at": lead["created_at"], "broken": False})
    elif (now and lead.get("channel") in _ASKED_TO_BE_CALLED and not lead.get("passed_by") and isinstance(lead.get("created_at"), datetime)
          and now - lead["created_at"] <= NEW_LEAD_FOR):
        # they left their number on a form or in the website chat: that asks to be called, even with no button pressed (14 Dec 2026:
        # Shrenik's Viman Nagar enquiry got only our automatic WhatsApp and was on no tab that asked anyone to act). A lead passed to an
        # agent is theirs to call, and comes back as "report" when they do not say.
        found.append({"kind": "new_lead", "what": " ".join(x for x in ("Enquiry", f"· {ask['topic']}" if ask["topic"] else "") if x)[:MAX_TEXT],
                      "at": lead["created_at"], "broken": False})
    if lead.get("checkin_answer") == "not_reached" and isinstance(lead.get("checkin_answered_at"), datetime):
        found.append({"kind": "callback", "what": "Told our check-in nobody called", "at": lead["checkin_answered_at"], "broken": True})
    # a waiting chat stays open until waiting.py closes it (a person wrote); anything else is open until someone acted after it
    live = [r for r in found if r.get("wait") or not _acted_after(r["at"], r["kind"], lead, convs, done_at)]
    if not live:
        return None
    first = min(live, key=lambda r: r["at"])
    return {"kind": first["kind"], "what": first["what"], "at": first["at"], "label": label_of(first["kind"], first["what"]),
            "action": ACTIONS[first["kind"]], "broken": any(r["broken"] for r in live)}


def waited(at: datetime, now: datetime) -> str:
    """'4 d 20 h', '23 h', '35 min'."""
    mins = max(0, int((now - at).total_seconds() // 60))
    if mins < 60:
        return f"{mins} min"
    hours = mins // 60
    if hours < 24:
        return f"{hours} h"
    return f"{hours // 24} d {hours % 24} h"


def _when(at: datetime) -> str:
    t = at + IST
    return f"{t.day} {t:%b}, {t:%I:%M %p}".replace(" 0", " ").replace("AM", "am").replace("PM", "pm")


def _who(m: dict) -> Optional[str]:
    role = m.get("role") or ""
    if role in ("user", "customer", "buyer", "them"):
        return "buyer"
    if role == "agent":
        return "auto" if m.get("sent_by") in ("auto", "materials") else "team"
    if role in ("assistant", "bot", "system"):
        return "bot"
    return None


WHO_WORD = {"buyer": "Buyer", "bot": "Bot", "team": "Team", "auto": "Sent by us", "site": "On the site", "call": "Call"}


def _caller(k: dict, names: Dict[str, str], owners: Iterable[str]) -> str:
    """Who logged a call: 'you' (an owner account), the agent's name, or that it was not recorded (calls before 5 Dec 2026)."""
    by = k.get("by")
    if not by:
        return "who logged it not recorded"
    return "logged by you" if by in set(owners) else f"logged by {names.get(by) or 'an agent'}"


def _said(note: Optional[str]) -> str:
    """': "Rang twice, switched off"', cut short; '' without a note."""
    text = " ".join((note or "").split())
    if not text:
        return ""
    return f': "{text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1].rstrip() + "…"}"'


def history(lead: dict, convs: List[dict], act: dict, first_view: Optional[datetime],
            names: Optional[Dict[str, str]] = None, owners: Iterable[str] = (), done: Optional[dict] = None) -> List[dict]:
    """What happened with this lead, oldest first, the last MAX_HISTORY steps: pages read, the enquiry, the chat (each side's words
    cut short), our calls and the check-in answer. The owner's view only: their own words stay off every agent's card."""
    rows: List[dict] = []
    if first_view and act.get("page_count"):
        bits = [f"Read {act['page_count']} page{'s' if act['page_count'] != 1 else ''}"]
        if act.get("projects_seen", 0) > 1:
            bits.append(f"compared {act['projects_seen']} projects")
        rows.append({"at": first_view, "who": "site", "what": ", ".join(bits)})
    if isinstance(lead.get("created_at"), datetime):
        want = handover.ask_of(lead.get("message"))["want"]
        rows.append({"at": lead["created_at"], "who": "buyer", "what": f"Enquired{': ' + want.lower() if want else ''} via {handover.source_text(lead)}"})
    for c in convs:
        for m in c["doc"].get("messages") or []:
            who, ts, text = _who(m), m.get("ts"), (m.get("text") or "").strip()
            if who and isinstance(ts, datetime) and text and text != "[reaction]":
                cut = text if len(text) <= MAX_TEXT else text[:MAX_TEXT - 1].rstrip() + "…"
                rows.append({"at": ts, "who": who, "what": " ".join(cut.split())})
    for k in lead.get("calls") or []:
        if isinstance(k.get("ts"), datetime):
            said = "Called them, they picked up" if k.get("outcome") == "answered" else "Called them, no answer"
            rows.append({"at": k["ts"], "who": "call", "call": True,
                         "what": f"{said} ({_caller(k, names or {}, owners)}){_said(k.get('note'))}"})
    for k in lead.get("calls_removed") or []:
        if isinstance(k.get("removed_at"), datetime):
            rows.append({"at": k["removed_at"], "who": "team",
                         "what": f"Removed a wrong call entry{' by you' if k.get('removed_by') in set(owners) else ''}{_said(k.get('removed_note'))}"})
    # a note written on its own (not with a call or a status change, which show it on their own line)
    with_rows = {x["ts"] for x in lead.get("calls") or [] if isinstance(x.get("ts"), datetime)} | {
        x["at"] for x in lead.get("stage_changes") or [] if isinstance(x.get("at"), datetime)}
    # nor a Mark done's, which has its own line below, in the words it was made with
    marked = done["at"] if isinstance(done, dict) and isinstance(done.get("at"), datetime) else None
    for n in lead.get("notes") or []:
        if marked and n.get("by") == done.get("by") and isinstance(n.get("ts"), datetime) and abs(n["ts"] - marked) <= timedelta(seconds=2):
            continue
        if isinstance(n.get("ts"), datetime) and n["ts"] not in with_rows and (n.get("text") or "").strip():
            by = n.get("by")
            if by in NOT_A_PERSON and by:    # "Note by an agent" stood on what the bot had written
                rows.append({"at": n["ts"], "who": "bot", "what": f"Automatic note{_said(n['text'])}"})
                continue
            who = "you" if by in set(owners) else (names or {}).get(by) or ("an agent" if by else "")
            rows.append({"at": n["ts"], "who": "team", "what": f"Note{' by ' + who if who else ''}{_said(n['text'])}"})
    for ch in lead.get("stage_changes") or []:
        if isinstance(ch.get("at"), datetime):
            word = {"auto": "automatically", "system": "automatically"}.get(ch.get("by") or "", None) or (
                "by you" if ch.get("by") in set(owners) else f"by {(names or {}).get(ch.get('by')) or 'an agent'}" if ch.get("by") else "")
            rows.append({"at": ch["at"], "who": "team" if ch.get("by") != "auto" else "auto",
                         "what": " ".join(x for x in (f"Status {ch.get('from')} → {ch.get('to')}", word,
                                                      f"({ch['why']})" if ch.get("why") else "") if x) + _said(ch.get("note"))})
    h = lead.get("handover") or {}
    passed_at = lead.get("passed_at") or h.get("at")
    if lead.get("passed_by") and isinstance(passed_at, datetime):
        how = {"owner": "by you", "board": "from the lead board", "rule": "by a rule", "auto_callback": "automatically, by area"}.get(h.get("by") or "", "")
        to = (names or {}).get(lead.get("agent_id")) or "an agent"
        rows.append({"at": passed_at, "who": "team", "what": " ".join(x for x in (f"Passed to {to}", how) if x)})
    if lead.get("checkin_answer") and isinstance(lead.get("checkin_answered_at"), datetime):
        said = {"reached": "Yes, got the details", "not_reached": "No, nobody called", "not_looking": "Not looking now"}.get(lead["checkin_answer"], lead["checkin_answer"])
        rows.append({"at": lead["checkin_answered_at"], "who": "buyer", "what": f"Check-in: “{said}”"})
    if isinstance(done, dict) and isinstance(done.get("at"), datetime):
        rows.append({"at": done["at"], "who": "team", "what": f"Marked done{' by you' if done.get('by') in set(owners) else ''}{_said(done.get('note'))}"})
    rows.sort(key=lambda r: r["at"])
    return [{**r, "when": _when(r["at"]), "who_word": WHO_WORD[r["who"]]} for r in rows[-MAX_HISTORY:]]


def day_of(at: datetime) -> str:
    return (at + IST).date().isoformat()


def totals(rows: List[dict], leads: Dict[str, dict], owners: Iterable[str], now: datetime, days: int = 7) -> dict:
    """The four numbers across the top. `rows` are the owner's board rows (with `request`, `contact_only`, `lead_id`), `leads` the
    lead documents by id."""
    owners = set(owners)
    since = now - timedelta(days=days)
    waiting = sorted((r for r in rows if r.get("request")), key=lambda r: r["request"]["at"])
    oldest = waiting[0] if waiting else None
    recent = [leads[r["lead_id"]] for r in rows if leads[r["lead_id"]]["created_at"] >= since]
    callbacks = [l for l in recent if handover.ask_of(l.get("message"))["want"] == "A call back"]
    broken = [l for l in leads.values() if l.get("checkin_answer") == "not_reached" and isinstance(l.get("checkin_answered_at"), datetime)
              and l["checkin_answered_at"] >= since]
    by_ref = {r["lead_id"]: r for r in rows}
    today = (now + IST).date()
    per_day = []
    for back in range(days - 1, -1, -1):
        d = today - timedelta(days=back)
        on = [l for l in recent if (l["created_at"] + IST).date() == d]
        wrong = [l for l in on if (l.get("not_a_lead") or {}).get("reason") == "wrong_number"]
        per_day.append({"date": d.isoformat(), "label": str(d.day),
                        "need": sum(1 for l in on if l not in wrong and not by_ref[l["_id"]]["contact_only"]),
                        "contact_only": sum(1 for l in on if l not in wrong and by_ref[l["_id"]]["contact_only"]),
                        "wrong_number": len(wrong)})
    return {
        "days": days,
        "waiting": {"count": len(waiting),
                    "oldest_at": oldest["request"]["at"] if oldest else None,
                    "oldest": (" ".join(x for x in ((oldest["areas"] or [None])[0] or oldest.get("project"), oldest["request"]["label"].lower()) if x)
                               if oldest else None)},
        "callbacks": {"count": len(callbacks), "assigned": sum(1 for l in callbacks if l.get("agent_id") not in owners)},
        "promises_broken": len(broken),
        "new": {"count": len(recent), "need": sum(d["need"] for d in per_day), "contact_only": sum(d["contact_only"] for d in per_day),
                "wrong_number": sum(d["wrong_number"] for d in per_day), "per_day": per_day},
    }
