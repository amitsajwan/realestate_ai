"""The price sheet and floor plans a WhatsApp buyer asks for, sent at once when we have them (5 Dec 2026 review: about 12 buyers
were told "Our team will send today's price sheet and floor plans ... shortly" and 5 check-ins came back "No, nobody called").

The project page's WhatsApp button writes "... price sheet and floor plans for <name> (page <slug>)" (brain.page_ask). Before the
reply goes out, `page_ask_reply` reads what the server keeps for that page (areastats.materials: the page's floor plans, an agent's
brochure PDF, the page's prices) and:
  - sends each floor plan as an image and the brochure as a document, in this chat, then the prices and the page in the reply;
  - for anything we do not have, keeps the old promise ("our team will send ... shortly") and leaves a follow-up due in 2 hours:
    on the chat (`promise`: what, when asked, due_at) and on the lead's call list (a "send" task, service._tasks). The chat stays
    "needs a person" (data.needs_human), and inbox/waiting.py alerts the owner or agent and escalates after 2 hours;
  - when everything was sent, no person is needed for this ask, so the flag page_ask set is taken back.
Inside the 24-hour window only (the buyer just wrote), never over the hourly cap, and dry run sends nothing, as for text replies.
Any failure falls back to the old reply and the follow-up: a buyer is never left without an answer because a picture failed.
"""
import logging
import uuid
from datetime import datetime, timedelta
from typing import Optional

from . import adapters, lang as L
from .graph import WhatsAppGraphError

log = logging.getLogger(__name__)

PROMISE_DUE = timedelta(hours=2)   # the same 2 hours after which a waiting buyer is escalated (inbox/waiting.py)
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
STILL = {   # what we do not have: a person sends it, and the chat says so plainly
    "en": "Our team will send {what} here shortly.",
    "hi": "{what} हमारी टीम जल्द ही यहीं भेजेगी।",
    "hinglish": "{what} hamari team jald hi yahin bhejegi.",
    "mr": "{what} आमची टीम लवकरच इथेच पाठवेल.",
    "mr_latn": "{what} aamchi team lavkarach ithech pathvel.",
}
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


async def send_media(svc, conv: dict, kind: str, link: str, now: datetime, caption: str = "", filename: str = "") -> str:
    """One image or document to the buyer, recorded like a text reply. -> its status (sent | dry_run | refused | failed)."""
    rec = {"direction": "out", "wa_id": conv["wa_id"], "phone_number_id": conv["phone_number_id"], "agent_id": conv.get("agent_id"),
           "type": kind, "text": caption, "link": link, "ts": now, "error": None, "dry_run": svc.cfg.dry_run, "sent_by": "materials"}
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
            rec["_id"] = await svc.graph.send_media(conv["phone_number_id"], conv["wa_id"], kind, link, caption, filename) or None
            rec["status"] = "sent"
        except WhatsAppGraphError as e:
            rec.update(status="failed", error=svc._clean(e))
            log.warning("whatsapp: %s send failed: %s", kind, rec["error"])
    if rec["status"] in ("sent", "dry_run"):
        conv["replies"] = recent + [now]
    rec["_id"] = rec.get("_id") or f"out-{uuid.uuid4().hex}"
    await svc.messages.insert_one(rec)
    return rec["status"]


def _promise(conv: dict, what: list, name: str, now: datetime) -> None:
    """A follow-up a person owes this buyer, due in PROMISE_DUE; the chat stays flagged for a person."""
    data = conv["data"]
    data["needs_human"] = True
    task = f"Send the {' and '.join(what)} of {name}"[:200]
    asked = data.setdefault("questions", [])
    if asked and asked[-1].startswith(PAGE_TASK):   # page_ask's own line says the same in fewer words
        asked.pop()
    asked.append(task)
    conv["promise"] = {"what": task, "at": now, "due_at": now + PROMISE_DUE}
    conv.setdefault("tasks", []).append({"kind": "send", "text": task, "due_at": now + PROMISE_DUE})   # on the lead (service._tasks)


async def page_ask_reply(svc, conv: dict, lang: str, fallback: str, was_needed: bool) -> str:
    """The reply to the project page's WhatsApp ask (brain.page_ask already set the chat's context and flagged it for a person):
    what we have goes now, what we do not becomes a follow-up. `fallback` is page_ask's own reply, kept when we have nothing."""
    now = svc.now()
    ctx = conv.get("context") or {}
    name = (ctx.get("title") or "this project").strip()
    try:
        m = await adapters.page_materials(svc.db, ctx.get("slug") or "", now)
    except Exception:
        log.exception("whatsapp: materials not read for %s", ctx.get("slug"))
        m = None
    if not m:
        _promise(conv, ["price sheet", "floor plans"], name, now)
        return fallback
    name = m["name"] or name
    sent_plans = 0
    for i, url in enumerate(m["plans"]):
        cap = f"{name}: floor plan {i + 1} of {len(m['plans'])}" if len(m["plans"]) > 1 else f"{name}: floor plan"
        sent_plans += await send_media(svc, conv, "image", url, now, caption=cap) in ("sent", "dry_run")
    sent_brochure = bool(m["brochure"]) and await send_media(svc, conv, "document", m["brochure"], now, caption=f"{name}: brochure",
                                                             filename=f"{name} brochure.pdf") in ("sent", "dry_run")
    out = []
    if m["prices"]:
        out.append(L.pick(PRICES, lang, name=name, said=m["prices_said"] or "checked"))
        out += [f"• {line}" for line in m["prices"]]
    if sent_plans:
        out.append(L.pick(SENT_PLANS, lang, name=name))
    if sent_brochure:
        out.append(L.pick(SENT_BROCHURE, lang))
    owed = [w for w, have in (("floor plans", sent_plans or sent_brochure), ("price sheet", m["prices"])) if not have]
    if owed:
        out.append(L.pick(STILL, lang, what=AND.get(lang, " and ").join(WHAT[w].get(lang, WHAT[w]["en"]) for w in owed)))
        _promise(conv, owed, name, now)
    else:
        # all of it went: this ask needs nobody (a flag from an earlier question stays)
        conv["data"]["needs_human"] = was_needed
        asked = conv["data"].get("questions") or []
        if asked and asked[-1].startswith(PAGE_TASK):
            asked.pop()
    conv["materials_sent"] = (conv.get("materials_sent") or []) + [{"slug": m["slug"], "plans": sent_plans, "brochure": sent_brochure,
                                                                     "prices": bool(m["prices"]), "at": now}]
    if m.get("page"):
        out.append(L.pick(PAGE, lang, page=m["page"]))
        conv["page_sent"] = True
    out.append(L.pick(END, lang))
    return "\n".join(out)
