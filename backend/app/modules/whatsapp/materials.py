"""Project materials selected by a WhatsApp buyer, sent at once when we have them (5 Dec 2026 review: about 12 buyers were told
"Our team will send today's price sheet and floor plans ... shortly" and 5 check-ins came back "No, nobody called").

The project page's WhatsApp opener names the project and page, then asks what the buyer needs (brain.page_ask). `page_ask_reply` reads
what the server keeps for that page (areastats.materials: its floor plans, an agent's brochure PDF, and its prices) and:
  - sends each floor plan as an image and the brochure as a document, in this chat, then the prices and the page in the reply;
  - for anything we do not have, says when a person will send it ("by 5:30 pm today", owed_by: 2 hours inside working hours, else
    noon on the next working day; 14 Dec 2026: "shortly" went out and nothing followed) and leaves a follow-up due then:
    on the chat (`promise`: what, when asked, due_at) and on the lead's call list (a "send" task, service._tasks). The chat stays
    "needs a person" (data.needs_human), and inbox/waiting.py alerts the owner or agent and escalates after 2 hours;
  - when everything was sent, no person is needed for this ask, so the flag page_ask set is taken back.
Inside the 24-hour window only (the buyer just wrote), never over the hourly cap, and dry run sends nothing, as for text replies.
Any failure falls back to the old reply and the follow-up: a buyer is never left without an answer because a picture failed.
"""
import logging
import re
import uuid
from datetime import datetime, timedelta
from typing import Optional, Tuple

from app.platform import when as W

from . import adapters, lang as L
from .graph import WhatsAppGraphError

log = logging.getLogger(__name__)

SENT = ("sent", "dry_run", "already")   # a send's statuses that mean the buyer has it
PROMISE_DUE = timedelta(hours=2)   # inside working hours, the same 2 hours after which a waiting buyer is escalated (inbox/waiting.py)
MAX_PER_HOUR = 30                  # service.MAX_REPLIES_PER_HOUR: pictures count as replies
PAGE_TASK = "Send today's price sheet and floor plans of"   # the line brain.page_ask leaves for the team

SENT_PLANS = {
    "en": "I have sent the floor plans of {name} above.",
    "hi": "{name} के फ्लोर प्लान ऊपर भेज दिए हैं।",
    "hinglish": "{name} ke floor plans upar bhej diye hain.",
    "mr": "{name} चे फ्लोअर प्लॅन वर पाठवले आहेत.",
    "mr_latn": "{name} che floor plans var pathavle aahet.",
}
SENT_BROCHURE = {
    "en": "The brochure is above too.",
    "hi": "ब्रोशर भी ऊपर है।",
    "hinglish": "Brochure bhi upar hai.",
    "mr": "ब्रोशरही वर आहे.",
    "mr_latn": "Brochure pan var aahe.",
}
SENT_SHEET = {
    "en": "Above is our project sheet of {name}: what our page shows, checked with MahaRERA. It is ours, not the builder's brochure.",
    "hi": "ऊपर {name} की हमारी प्रोजेक्ट शीट है: हमारे पेज की जानकारी, MahaRERA से जाँची हुई। यह बिल्डर का ब्रोशर नहीं है।",
    "hinglish": "Upar {name} ki hamari project sheet hai: hamare page ki jaankari, MahaRERA se check ki hui. Yeh builder ka brochure nahi hai.",
    "mr": "वर {name} ची आमची प्रोजेक्ट शीट आहे: आमच्या पेजवरची माहिती, MahaRERA ने तपासलेली. हे बिल्डरचे ब्रोशर नाही.",
    "mr_latn": "Var {name} chi aamchi project sheet aahe: aamchya page varchi mahiti, MahaRERA ne tapasleli. He builder che brochure nahi.",
}
PRICES = {
    "en": "Prices on our page for {name} ({said}):",
    "hi": "{name} की कीमतें हमारे पेज पर ({said}):",
    "hinglish": "{name} ki prices hamare page par ({said}):",
    "mr": "{name} च्या किंमती आमच्या पेजवर ({said}):",
    "mr_latn": "{name} chya kimati aamchya page var ({said}):",
}
PAGE = {
    "en": "Full details and pictures: {page}",
    "hi": "पूरी जानकारी और फोटो: {page}",
    "hinglish": "Poori jaankari aur photos: {page}",
    "mr": "संपूर्ण माहिती आणि फोटो: {page}",
    "mr_latn": "Sampurna mahiti ani photos: {page}",
}
STILL = {   # what we do not have: a person sends it, by a time the chat says (owed_by)
    "en": "Our team will send {what} here {by}.",
    "hi": "{what} हमारी टीम यहीं {by} भेजेगी।",
    "hinglish": "{what} hamari team yahin {by} bhejegi.",
    "mr": "{what} आमची टीम इथेच {by} पाठवेल.",
    "mr_latn": "{what} aamchi team ithech {by} pathvel.",
}
BY = {"today": {"en": "by {t} today", "hi": "आज {t} तक", "hinglish": "aaj {t} tak", "mr": "आज {t} पर्यंत", "mr_latn": "aaj {t} paryant"},
      "tomorrow": {"en": "by {t} tomorrow", "hi": "कल {t} तक", "hinglish": "kal {t} tak", "mr": "उद्या {t} पर्यंत", "mr_latn": "udya {t} paryant"}}

WHAT = {
    "floor plans": {"en": "the floor plans", "hi": "फ्लोर प्लान", "hinglish": "floor plans", "mr": "फ्लोअर प्लॅन", "mr_latn": "floor plans"},
    "price sheet": {"en": "today's price sheet", "hi": "आज की प्राइस शीट", "hinglish": "aaj ki price sheet", "mr": "आजची प्राइस शीट",
                    "mr_latn": "aajchi price sheet"},
}
AND = {"en": " and ", "hi": " और ", "hinglish": " aur ", "mr": " आणि ", "mr_latn": " ani "}
END = {
    "en": "Ask me anything about it here, or reply VISIT to book a site visit.",
    "hi": "इसके बारे में कुछ भी यहीं पूछें, या साइट विज़िट के लिए VISIT लिखें।",
    "hinglish": "Iske baare mein kuch bhi yahin poochhein, ya site visit ke liye VISIT likhein.",
    "mr": "याबद्दल काहीही इथेच विचारा, किंवा साइट व्हिजिटसाठी VISIT लिहा.",
    "mr_latn": "Yabaddal kahihi ithech vichara, kiva site visit sathi VISIT liha.",
}


WHAT["brochure"] = {"en": "the brochure", "hi": "brochure", "hinglish": "brochure", "mr": "brochure", "mr_latn": "brochure"}


def requested_materials(text: str) -> list[str]:
    """The project material(s) the buyer chose after the project page's WhatsApp opener; [] for normal questions or visits."""
    low = text or ""
    wanted = []
    if re.search(r"\b(?:price|prices|pricing|rate|rates|cost|costs|quotation|quote)\b", low, re.I):
        wanted.append("price sheet")
    if re.search(r"\b(?:floor\s*plans?|plans?|layouts?)\b", low, re.I):
        wanted.append("floor plans")
    if re.search(adapters.BROCHURE, low, re.I):
        wanted.append("brochure")
    return wanted


async def send_media(svc, conv: dict, kind: str, link: str, now: datetime, caption: str = "", filename: str = "",
                     extra: Optional[dict] = None) -> str:
    """One image or document to the buyer, recorded like a text reply. -> its status (sent | dry_run | already | refused | failed);
    "already": this chat has it from an earlier message (the project card sends the sheet, then "Broucher" must not send it again)."""
    if link in (conv.get("sent_links") or []):
        return "already"
    rec = {"type": kind, "text": caption, "link": link, **(extra or {})}   # `extra`: who sent it, when a person did
    status = await _send_out(svc, conv, now, rec, lambda: svc.graph.send_media(conv["phone_number_id"], conv["wa_id"], kind, link, caption, filename))
    if status in SENT:
        conv["sent_links"] = (conv.get("sent_links") or [])[-20:] + [link]
    return status


async def send_pin(svc, conv: dict, pin: dict, now: datetime) -> str:
    """The project's map pin ({lat, lon, name, address}), so the buyer taps it for directions. -> its status, as send_media."""
    rec = {"type": "location", "text": pin.get("name") or "", "location": {"lat": pin["lat"], "lon": pin["lon"]}}
    return await _send_out(svc, conv, now, rec, lambda: svc.graph.send_location(conv["phone_number_id"], conv["wa_id"], pin["lat"], pin["lon"],
                                                                               pin.get("name") or "", pin.get("address") or ""))


async def _send_out(svc, conv: dict, now: datetime, rec: dict, send) -> str:
    """Anything but a text, with a text reply's rules: inside the 24-hour window, under the hourly cap, nothing in dry run."""
    rec = {"direction": "out", "wa_id": conv["wa_id"], "phone_number_id": conv["phone_number_id"], "agent_id": conv.get("agent_id"),
           "ts": now, "error": None, "dry_run": svc.cfg.dry_run, "sent_by": "materials", **rec}
    recent = [r for r in conv.get("replies", []) if r > now - timedelta(hours=1)]
    if not svc.in_window(conv, now):
        rec.update(status="refused", error="outside the 24-hour customer service window")
    elif len(recent) >= MAX_PER_HOUR:
        rec.update(status="refused", error="hourly reply cap for this buyer")
    elif svc.cfg.dry_run:
        rec["status"] = "dry_run"
    elif svc.graph is None or not svc.cfg.can_send:
        rec.update(status="failed", error="WhatsApp is not connected (no access token)")
    else:
        try:
            rec["_id"] = await send() or None
            rec["status"] = "sent"
        except WhatsAppGraphError as e:
            rec.update(status="failed", error=svc._clean(e))
            log.warning("whatsapp: %s send failed: %s", rec["type"], rec["error"])
    if rec["status"] in ("sent", "dry_run"):
        conv["replies"] = recent + [now]
    rec["_id"] = rec.get("_id") or f"out-{uuid.uuid4().hex}"
    await svc.messages.insert_one(rec)
    return rec["status"]


def _promise(conv: dict, what: list, name: str, now: datetime, due: Optional[datetime] = None) -> None:
    """A follow-up a person owes this buyer, due at `due` (the time the reply said), else at owed_by's; the chat stays flagged for a
    person."""
    due = due or owed_by(now)[0]
    data = conv["data"]
    data["needs_human"] = True
    task = f"Send the {' and '.join(what)} of {name}"[:200]
    before = conv.get("promise") or {}
    if before.get("what") == task and before.get("due_at") and before["due_at"] > now:
        return   # asked again for what we already owe them (the card owed the price sheet, then "Price sheet please"): one task
    asked = data.setdefault("questions", [])
    if asked and asked[-1].startswith(PAGE_TASK):   # page_ask's own line says the same in fewer words
        asked.pop()
    asked.append(task)
    conv["promise"] = {"what": task, "at": now, "due_at": due, "owed": list(what)}
    conv.setdefault("tasks", []).append({"kind": "send", "text": task, "due_at": due})   # on the lead (service._tasks)


def owed_by(now: datetime) -> Tuple[datetime, str]:
    """When we can honestly have something a person sends to the buyer: two hours from now inside working hours, else noon on the
    next day we work. -> (due, "today" | "tomorrow"). 14 Dec 2026: "Our team will send it here shortly" went out in about 8 chats
    and nothing followed; a buyer is told a time, and the follow-up is due at it."""
    lo, hi = W.HOURS["call"]
    local = now + W.IST
    due = now + PROMISE_DUE
    due_local = due + W.IST
    if lo <= local.time() and due_local.time() <= hi and due_local.date() == local.date():
        return due, "today"
    day = local.date() if local.time() < lo else local.date() + timedelta(days=1)
    return datetime.combine(day, datetime.min.time()) + timedelta(hours=12) - W.IST, "tomorrow" if day != local.date() else "today"


def by_when(now: datetime, lang: str) -> Tuple[datetime, str]:
    """(due, 'by 5:30 pm today' in their language)."""
    due, which = owed_by(now)
    t = (due + W.IST)
    clock = f"{t.hour % 12 or 12}{':%02d' % t.minute if t.minute else ''} {'am' if t.hour < 12 else 'pm'}"
    return due, L.pick(BY[which], lang, t=clock)


def missing_now(m: Optional[dict], wanted: list) -> list:
    """What of `wanted` we keep nothing for (a brochure stands in for the plans, as page_ask_reply sends it)."""
    if not m:
        return list(wanted)
    have = {"floor plans": bool(m.get("plans") or m.get("brochure")), "brochure": bool(m.get("brochure")),
            "price sheet": bool(m.get("prices"))}
    return [w for w in wanted if not have.get(w, True)]


async def page_ask_reply(svc, conv: dict, lang: str, fallback: str, was_needed: bool,
                         requested: Optional[list[str]] = None) -> str:
    """The reply to the project page's WhatsApp ask (brain.page_ask already set the chat's context and flagged it for a person):
    what we have goes now, what we do not becomes a follow-up. `fallback` is page_ask's own reply, kept when we have nothing."""
    if conv.get("awaiting_project_need"):
        return fallback   # the project-aware opener asks what they need before sending any materials
    now = svc.now()
    ctx = conv.get("context") or {}
    name = (ctx.get("title") or "this project").strip()
    wanted = requested or ["price sheet", "floor plans"]
    try:
        m = await adapters.page_materials(svc.db, ctx.get("slug") or "", now)
    except Exception:
        log.exception("whatsapp: materials not read for %s", ctx.get("slug"))
        m = None
    if not m or any(w in ("floor plans", "brochure") for w in missing_now(m, wanted)):
        try:   # nothing to send yet: the project's brochure is looked for now, not when its turn comes
            await adapters.want_materials(svc.db, ctx.get("slug") or "", now)
        except Exception:
            log.exception("whatsapp: materials want for %s not passed on", ctx.get("slug"))
    if not m:
        due, by = by_when(now, lang)
        _promise(conv, wanted, name, now, due=due)
        if fallback:
            return fallback
        what = AND.get(lang, " and ").join(WHAT[w].get(lang, WHAT[w]["en"]) for w in wanted)
        return L.pick(STILL, lang, what=what, by=by)
    name = m["name"] or name
    if "price sheet" not in wanted:
        m["prices"] = []
    sent_plans = 0
    plans = m["plans"] if "floor plans" in wanted else []
    for i, url in enumerate(plans):
        cap = f"{name}: floor plan {i + 1} of {len(m['plans'])}" if len(m["plans"]) > 1 else f"{name}: floor plan"
        sent_plans += await send_media(svc, conv, "image", url, now, caption=cap) in SENT
    send_brochure = "brochure" in wanted or ("floor plans" in wanted and not plans)
    sent_brochure = send_brochure and bool(m["brochure"]) and await send_media(svc, conv, "document", m["brochure"], now, caption=f"{name}: brochure",
                                                                                   filename=f"{name} brochure.pdf") in SENT
    # no builder's brochure: our sheet goes now, and the team still owes the builder's plans or brochure
    sent_sheet = (send_brochure and not sent_brochure and bool(m.get("sheet"))
                  and await send_media(svc, conv, "document", m["sheet"], now, caption=f"{name}: Avasetu project sheet",
                                       filename=f"{name} project sheet.pdf") in SENT)
    out = []
    if m["prices"]:
        out.append(L.pick(PRICES, lang, name=name, said=m["prices_said"] or "checked"))
        out += [f"• {line}" for line in m["prices"]]
    if sent_plans:
        out.append(L.pick(SENT_PLANS, lang, name=name))
    if sent_brochure:
        out.append(L.pick(SENT_BROCHURE, lang))
    if sent_sheet:
        out.append(L.pick(SENT_SHEET, lang, name=name))
    owed = []
    if "floor plans" in wanted and not (sent_plans or (sent_brochure and "floor plans" in wanted)):
        owed.append("floor plans")
    if "brochure" in wanted and not sent_brochure:
        owed.append("brochure")
    if "price sheet" in wanted and not m["prices"]:
        owed.append("price sheet")
    if owed:
        due, by = by_when(now, lang)
        out.append(L.pick(STILL, lang, what=AND.get(lang, " and ").join(WHAT[w].get(lang, WHAT[w]["en"]) for w in owed), by=by))
        _promise(conv, owed, name, now, due=due)
    else:
        # all of it went: this ask needs nobody (a flag from an earlier question stays)
        conv["data"]["needs_human"] = was_needed
        asked = conv["data"].get("questions") or []
        if asked and asked[-1].startswith(PAGE_TASK):
            asked.pop()
    conv["materials_sent"] = (conv.get("materials_sent") or []) + [{"slug": m["slug"], "plans": sent_plans, "brochure": sent_brochure, "sheet": bool(sent_sheet),
                                                                     "prices": bool(m["prices"]), "at": now}]
    if m.get("page"):
        out.append(L.pick(PAGE, lang, page=m["page"]))
        conv["page_sent"] = True
    out.append(L.pick(END, lang))
    return "\n".join(out)
