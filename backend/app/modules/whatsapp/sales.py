"""The project conversation on WhatsApp: the whole project at once, what the buyer needs, whether it fits, and the visit
(owner, 14 Dec 2026: "understand buyer, what he needs, budget ... are we there?").

The week's chats (7-14 Dec) showed buyers from a project page write one to three words ("Prices", "Floor plan", "Address",
"Upto 32 lakh 2 bhk"). The bot answered each question, but opened with a menu ("Reply with prices, floor plans, brochure...") that
5 of 13 left at, never learnt their size and budget, never said whether the project fits them, and ended every reply "reply VISIT"
(nobody did). A salesperson does it the other way round:

  1. `open_card`: the first reply is the project itself: prices by size (all-inclusive when the page says so), the possession date
     filed with MahaRERA (the whole project's, rule 11), the builder's brochure or our project sheet as a document, the map pin,
     the page; then one question, "Which size are you looking at, and roughly what budget?", with the project's sizes as buttons.
     What we do not keep is owed with a real time ("today's prices by 1 pm"), never "shortly".
  2. `turn` (stage "need"): their size and budget, typed or tapped ("2 BHK", "45 L", "2 bhk 45", a bare "45"), are kept on the
     chat and the lead; the reply says the price of that size and whether it fits ("within your ₹45 Lakh", "₹6 Lakh above it"),
     with up to two projects nearby that fit when this one does not; a size alone gets its price and one ask for the budget.
  3. Then the bot offers the visit itself, with the next two days as buttons (visit_flow.offer). Asked once; a buyer who goes on
     asking is answered as before.

Everything said comes from the page's own figures (areastats.materials.for_page); nothing here is written by a model. State:
`conv["sales"]` {slug, name, area, sizes: [{label, bhk, lo, hi}], pin, stage: "need" | "fit" | "done", asks}.
"""
import logging
import re
from datetime import datetime, timedelta
from typing import List, Optional, Tuple

from app.modules.tracking import requirement as rq
from app.platform import when as W
from app.platform.text import money

from . import adapters, interest_flow, lang as L, materials, visit_flow

log = logging.getLogger(__name__)

MAX_SIZE_BUTTONS = 3
MAX_ALTERNATIVES = 2
PRICE_LINE = re.compile(r"^(?P<label>.+?)\s+(?:from\s+)?(?P<lo>₹[\d.,]+\s*(?:Lakh|Cr))(?:\s+to\s+(?P<hi>₹[\d.,]+\s*(?:Lakh|Cr)))?\s*$")
BARE = re.compile(r"^\D*?(\d{1,3}(?:\.\d+)?)\s*(?:l|lakh|lakhs|lac|lacs|k)?\D*$", re.I)

HEAD = {"en": "{name}, {area}", "hi": "{name}, {area}", "hinglish": "{name}, {area}", "mr": "{name}, {area}", "mr_latn": "{name}, {area}"}
PRICES_SAID = {
    "en": "Prices {said}.", "hi": "कीमतें: {said}।", "hinglish": "Prices: {said}.", "mr": "किंमती: {said}.", "mr_latn": "Kimati: {said}.",
}
POSSESSION = {
    "en": "Possession date filed with MahaRERA: {when}.",
    "hi": "MahaRERA में दर्ज पज़ेशन तारीख: {when}।",
    "hinglish": "MahaRERA mein filed possession date: {when}.",
    "mr": "MahaRERA कडे नोंदलेली ताबा तारीख: {when}.",
    "mr_latn": "MahaRERA kade nondleli taba tarikh: {when}.",
}
POSSESSION_PARTS = {
    "en": "{first} to {last} ({n} registrations)", "hi": "{first} से {last} ({n} रजिस्ट्रेशन)", "hinglish": "{first} se {last} ({n} registrations)",
    "mr": "{first} ते {last} ({n} नोंदण्या)", "mr_latn": "{first} te {last} ({n} nondnya)",
}
NO_PRICES = {
    "en": "Our page does not have {name}'s prices yet. Our consultant will send today's price sheet here shortly.",
    "hi": "हमारे पेज पर अभी {name} की कीमतें नहीं हैं। हमारे कंसल्टेंट आज की प्राइस शीट जल्द ही यहीं भेजेंगे।",
    "hinglish": "Hamare page par abhi {name} ki prices nahi hain. Hamare consultant aaj ki price sheet jald hi yahin bhejenge.",
    "mr": "आमच्या पेजवर अजून {name} च्या किंमती नाहीत. आमचे कन्सल्टंट आजची प्राइस शीट लवकरच इथेच पाठवतील.",
    "mr_latn": "Aamchya page var ajun {name} chya kimati nahit. Aamche consultant aajchi price sheet lavkarach ithech pathavtil.",
}
DOC_ABOVE = {
    "brochure": {"en": "The builder's brochure is above.", "hi": "बिल्डर का ब्रोशर ऊपर है।", "hinglish": "Builder ka brochure upar hai.",
                 "mr": "बिल्डरचे ब्रोशर वर आहे.", "mr_latn": "Builder che brochure var aahe."},
    "sheet": {"en": "Our project sheet with the floor plans is above.", "hi": "फ्लोर प्लान के साथ हमारी प्रोजेक्ट शीट ऊपर है।",
              "hinglish": "Floor plans ke saath hamari project sheet upar hai.", "mr": "फ्लोअर प्लॅनसह आमची प्रोजेक्ट शीट वर आहे.",
              "mr_latn": "Floor plans sobat aamchi project sheet var aahe."},
}
PIN_ABOVE = {"en": "The location pin is above: tap it for directions.", "hi": "लोकेशन पिन ऊपर है: रास्ते के लिए उसे टैप करें।",
             "hinglish": "Location pin upar hai: raste ke liye tap karein.", "mr": "लोकेशन पिन वर आहे: रस्त्यासाठी त्यावर टॅप करा.",
             "mr_latn": "Location pin var aahe: rastyasathi tyavar tap kara."}
PAGE = {"en": "Pictures and full details: {page}", "hi": "फोटो और पूरी जानकारी: {page}", "hinglish": "Photos aur poori jaankari: {page}",
        "mr": "फोटो आणि संपूर्ण माहिती: {page}", "mr_latn": "Photos ani sampurna mahiti: {page}"}
ASK_NEED = {
    "en": "Which size are you looking at, and roughly what budget?",
    "hi": "आप कौन सा साइज़ देख रहे हैं, और आपका बजट लगभग कितना है?",
    "hinglish": "Aap kaunsa size dekh rahe hain, aur budget lagbhag kitna hai?",
    "mr": "तुम्ही कोणता साइज बघत आहात, आणि तुमचे बजेट साधारण किती आहे?",
    "mr_latn": "Tumhi konta size baghat aahat, ani tumcha budget sadharan kiti aahe?",
}
ASK_SIZE = {   # the budget is known from earlier in the chat (15 Dec 2026: "1.10 cr" was asked for again on the next project's card)
    "en": "Which size are you looking at? Your budget of {b} is noted.",
    "hi": "आप कौन सा साइज़ देख रहे हैं? आपका {b} का बजट नोट है।",
    "hinglish": "Aap kaunsa size dekh rahe hain? Aapka {b} ka budget note hai.",
    "mr": "तुम्ही कोणता साइज बघत आहात? तुमचे {b} चे बजेट नोंदवले आहे.",
    "mr_latn": "Tumhi konta size baghat aahat? Tumcha {b} cha budget nondavla aahe.",
}
ASK_BUDGET = {
    "en": "And roughly what budget are you working with?",
    "hi": "और आपका बजट लगभग कितना है?",
    "hinglish": "Aur aapka budget lagbhag kitna hai?",
    "mr": "आणि तुमचे बजेट साधारण किती आहे?",
    "mr_latn": "Ani tumcha budget sadharan kiti aahe?",
}
SIZE_PRICE = {
    "en": "A {size} at {name} is {price}.",
    "hi": "{name} में {size} {price} का है।",
    "hinglish": "{name} mein {size} {price} ka hai.",
    "mr": "{name} मध्ये {size} {price} ला आहे.",
    "mr_latn": "{name} madhe {size} {price} la aahe.",
}
FITS = {
    "en": "A {size} at {name} is {price}, within your {budget}.",
    "hi": "{name} में {size} {price} का है, आपके {budget} के अंदर।",
    "hinglish": "{name} mein {size} {price} ka hai, aapke {budget} ke andar.",
    "mr": "{name} मध्ये {size} {price} ला आहे, तुमच्या {budget} मध्ये बसतो.",
    "mr_latn": "{name} madhe {size} {price} la aahe, tumchya {budget} madhe basto.",
}
SOME_FIT = {
    "en": "A {size} at {name} is {price}: the ones from {lo} fit your {budget}.",
    "hi": "{name} में {size} {price} का है: {lo} वाले आपके {budget} में आते हैं।",
    "hinglish": "{name} mein {size} {price} ka hai: {lo} wale aapke {budget} mein aate hain.",
    "mr": "{name} मध्ये {size} {price} ला आहे: {lo} पासूनचे तुमच्या {budget} मध्ये बसतात.",
    "mr_latn": "{name} madhe {size} {price} la aahe: {lo} pasunche tumchya {budget} madhe bastat.",
}
ABOVE = {
    "en": "A {size} at {name} starts at {lo}, {gap} above your {budget}.",
    "hi": "{name} में {size} {lo} से शुरू होता है, आपके {budget} से {gap} ज़्यादा।",
    "hinglish": "{name} mein {size} {lo} se shuru hota hai, aapke {budget} se {gap} zyada.",
    "mr": "{name} मध्ये {size} {lo} पासून सुरू होतो, तुमच्या {budget} पेक्षा {gap} जास्त.",
    "mr_latn": "{name} madhe {size} {lo} pasun suru hoto, tumchya {budget} peksha {gap} jasta.",
}
OTHER_SIZE_FITS = {
    "en": "Within your budget here: {sizes}.",
    "hi": "यहाँ आपके बजट में: {sizes}।",
    "hinglish": "Yahan aapke budget mein: {sizes}.",
    "mr": "इथे तुमच्या बजेटमध्ये: {sizes}.",
    "mr_latn": "Ithe tumchya budget madhe: {sizes}.",
}
NONE_FIT = {
    "en": "Homes at {name} start at {lo}, above your {budget}.",
    "hi": "{name} में घर {lo} से शुरू होते हैं, आपके {budget} से ऊपर।",
    "hinglish": "{name} mein ghar {lo} se shuru hote hain, aapke {budget} se upar.",
    "mr": "{name} मध्ये घरे {lo} पासून सुरू होतात, तुमच्या {budget} पेक्षा जास्त.",
    "mr_latn": "{name} madhe ghare {lo} pasun suru hotat, tumchya {budget} peksha jasta.",
}
NEARBY = {
    "en": "In {area}, within your budget:", "hi": "{area} में, आपके बजट में:", "hinglish": "{area} mein, aapke budget mein:",
    "mr": "{area} मध्ये, तुमच्या बजेटमध्ये:", "mr_latn": "{area} madhe, tumchya budget madhe:",
}
NO_SIZE_PRICE = {
    "en": "Our page does not have the {size} price of {name}. Our consultant will send it here shortly.",
    "hi": "हमारे पेज पर {name} के {size} की कीमत नहीं है। हमारे कंसल्टेंट जल्द ही यहीं भेजेंगे।",
    "hinglish": "Hamare page par {name} ke {size} ki price nahi hai. Hamare consultant jald hi yahin bhejenge.",
    "mr": "आमच्या पेजवर {name} च्या {size} ची किंमत नाही. आमचे कन्सल्टंट लवकरच इथेच पाठवतील.",
    "mr_latn": "Aamchya page var {name} chya {size} chi kimat nahi. Aamche consultant lavkarach ithech pathavtil.",
}
# shops and offices (the page's `use`, or what they said): never "which size (BHK)", never a home's price
ASK_UNIT = {
    "en": "Are you looking for a shop or an office, and roughly what budget?",
    "hi": "आपको दुकान चाहिए या ऑफिस, और आपका बजट लगभग कितना है?",
    "hinglish": "Aapko shop chahiye ya office, aur budget lagbhag kitna hai?",
    "mr": "तुम्हाला दुकान हवे की ऑफिस, आणि तुमचे बजेट साधारण किती आहे?",
    "mr_latn": "Tumhala dukan have ki office, ani tumcha budget sadharan kiti aahe?",
}
ASK_MIXED = {   # the project sells both, or MahaRERA's filing does not say
    "en": "Are you looking for a home, a shop or an office? And roughly what size and budget?",
    "hi": "आपको घर, दुकान या ऑफिस चाहिए? साइज़ और बजट लगभग कितना है?",
    "hinglish": "Aapko ghar, shop ya office chahiye? Size aur budget lagbhag kitna hai?",
    "mr": "तुम्हाला घर, दुकान की ऑफिस हवे आहे? साइज आणि बजेट साधारण किती आहे?",
    "mr_latn": "Tumhala ghar, dukan ki office have aahe? Size ani budget sadharan kiti aahe?",
}
ASK_MIXED_KIND = {   # as above, for a buyer whose budget we have
    "en": "Are you looking for a home, a shop or an office?", "hi": "आपको घर, दुकान या ऑफिस चाहिए?",
    "hinglish": "Aapko ghar, shop ya office chahiye?", "mr": "तुम्हाला घर, दुकान की ऑफिस हवे आहे?",
    "mr_latn": "Tumhala ghar, dukan ki office have aahe?",
}
WHICH_UNIT = {
    "en": "Are you looking for a shop or an office?", "hi": "आपको दुकान चाहिए या ऑफिस?", "hinglish": "Aapko shop chahiye ya office?",
    "mr": "तुम्हाला दुकान हवे की ऑफिस?", "mr_latn": "Tumhala dukan have ki office?",
}
NO_UNIT_PRICE = {
    "en": "Our page does not have shop or office prices for {name}. Our consultant will send them here shortly.",
    "hi": "हमारे पेज पर {name} की दुकान या ऑफिस की कीमतें नहीं हैं। हमारे कंसल्टेंट जल्द ही यहीं भेजेंगे।",
    "hinglish": "Hamare page par {name} ki shop ya office ki prices nahi hain. Hamare consultant jald hi yahin bhejenge.",
    "mr": "आमच्या पेजवर {name} च्या दुकान किंवा ऑफिसच्या किंमती नाहीत. आमचे कन्सल्टंट लवकरच इथेच पाठवतील.",
    "mr_latn": "Aamchya page var {name} chya dukan kiwa office chya kimati nahit. Aamche consultant lavkarach ithech pathavtil.",
}
UNIT_BUTTONS = ["Shop", "Office"]
# no price for their size: what the page does say about their budget, and no visit pushed before the price (owner, 29 Dec 2026)
HOMES_FROM = {
    "en": "Homes at {name} start at {lo}, within your {budget}.",
    "hi": "{name} में घर {lo} से शुरू होते हैं, आपके {budget} के अंदर।",
    "hinglish": "{name} mein ghar {lo} se shuru hote hain, aapke {budget} ke andar.",
    "mr": "{name} मध्ये घरे {lo} पासून सुरू होतात, तुमच्या {budget} मध्ये.",
    "mr_latn": "{name} madhe ghare {lo} pasun suru hotat, tumchya {budget} madhe.",
}
SIZE_NOT_YET = {
    "en": "We don't have the {size} price yet; our consultant will send it here.",
    "hi": "अभी {size} की कीमत हमारे पास नहीं है; हमारे कंसल्टेंट यहीं भेजेंगे।",
    "hinglish": "Abhi {size} ki price hamare paas nahi hai; hamare consultant yahin bhejenge.",
    "mr": "अजून {size} ची किंमत आमच्याकडे नाही; आमचे कन्सल्टंट इथेच पाठवतील.",
    "mr_latn": "Ajun {size} chi kimat aamchyakade nahi; aamche consultant ithech pathavtil.",
}
BUDGET_NOTED = {
    "en": "Your {budget} is noted.", "hi": "आपका {budget} नोट कर लिया है।", "hinglish": "Aapka {budget} note kar liya hai.",
    "mr": "तुमचे {budget} नोंदवले आहे.", "mr_latn": "Tumcha {budget} nondavla aahe.",
}
BUDGET_WORD = {"en": "budget of {b}", "hi": "{b} बजट", "hinglish": "{b} budget", "mr": "{b} बजेट", "mr_latn": "{b} budget"}


# ---- reading -------------------------------------------------------------------------------------------------------------------
def _inr(s: str) -> int:
    n = float(re.sub(r"[^\d.]", "", s))
    return int(round(n * (10_000_000 if "Cr" in s else 100_000)))


def sizes_of(lines: List[str]) -> List[dict]:
    """The page's price lines ("2 BHK ₹37.8 Lakh to ₹44.28 Lakh", "3 BHK from ₹1.6 Cr", "Homes ₹22 Lakh to ₹23 Lakh") as figures:
    [{label, bhk (None for 'Homes'), lo, hi (None for 'from')}]. Our own lines (areastats.prices.for_chat), so their form is known."""
    out = []
    for line in lines or []:
        m = PRICE_LINE.match(line.strip())
        if not m:
            continue
        out.append({"label": m.group("label").strip(), "bhk": rq.parse_bhk(m.group("label")), "lo": _inr(m.group("lo")),
                    "hi": _inr(m.group("hi")) if m.group("hi") else None})
    return out


def need_of(text: str, asked_budget: bool = False) -> Tuple[Optional[float], Optional[int]]:
    """(bhk, budget top in rupees) from a reply: '2 BHK', '45 L', '2 bhk 45', 'Upto 32 lakh 2 bhk', '1.2 cr', or a bare number
    ('2' is a size; '45' is lakh). A budget given only as a floor ('above 50 lakh') is kept as that figure."""
    t = text or ""
    bhk = rq.parse_bhk(t)
    b = rq.parse_budget(t)
    top = (b[1] or b[0]) if b else None
    if top is None:
        rest = re.sub(r"(?<![\d.])\d(?:\.5)?\s*-?\s*(?:bhk|bedroom)", " ", t, flags=re.I) if bhk else t
        m = BARE.match(rest.strip()) if rest.strip() else None
        if m:
            v = float(m.group(1))
            if bhk is None and v == int(v) and 1 <= v <= 5 and not asked_budget:
                bhk = v
            elif 10 <= v <= 500:
                top = int(v * 100_000)
            elif 0.5 <= v < 10 and v != int(v):
                top = int(v * 10_000_000)
    return bhk, top


def _range(s: dict) -> str:
    return f"{money(s['lo'])} to {money(s['hi'])}" if s.get("hi") and s["hi"] > s["lo"] else f"from {money(s['lo'])}"


def _month(day: Optional[str]) -> Optional[str]:
    try:
        return datetime.strptime(day, "%Y-%m-%d").strftime("%b %Y") if day else None
    except ValueError:
        return None


def possession_line(p: Optional[dict], lang: str) -> str:
    """The date(s) filed with MahaRERA as one sentence, '' when the page has none (`p`: areastats.materials.possession)."""
    if not p or not _month(p.get("first")):
        return ""
    said = _month(p["first"]) if p["first"] == p["last"] or not _month(p.get("last")) else \
        L.pick(POSSESSION_PARTS, lang, first=_month(p["first"]), last=_month(p["last"]), n=p.get("registrations") or 2)
    return L.pick(POSSESSION, lang, when=said)


# ---- the card ------------------------------------------------------------------------------------------------------------------
async def open_card(svc, conv: dict, lang: str) -> Optional[str]:
    """The first reply to a project page's WhatsApp opener: the project at once, then what they need. None when the page cannot be
    read (the caller keeps its old reply). Only what is not known is asked: a size or budget they gave here or on the website is
    answered."""
    ctx = conv.get("context") or {}
    now = svc.now()
    try:
        m = await adapters.page_materials(svc.db, ctx.get("slug") or "", now)
    except Exception:
        log.exception("whatsapp: project card not read for %s", ctx.get("slug"))
        m = None
    if not m:
        return None
    # the lead with this number is read before anything is asked (owner, 29 Dec 2026): a size and budget given on the website stand
    await adapters.carry_from_website(svc.db, conv)
    name = m["name"] or ctx.get("title") or "this project"
    area = ctx.get("locality") or (conv["data"].get("page") or {}).get("locality") or ""
    sizes = sizes_of(m.get("prices"))
    use = m.get("use") or ""
    _from_use(conv["data"], use)
    conv["sales"] = {"slug": m["slug"], "name": name, "area": area, "sizes": sizes, "pin": m.get("pin"), "stage": "need", "asks": 0,
                     "at": now, "use": use}
    # one document: the builder's brochure, else our sheet with the builder's plans (materials.for_page draws it only then)
    doc_line = ""
    if m.get("brochure") and await materials.send_media(svc, conv, "document", m["brochure"], now, caption=f"{name}: brochure",
                                                        filename=f"{name} brochure.pdf") in materials.SENT:
        doc_line = L.pick(DOC_ABOVE["brochure"], lang)
    elif m.get("sheet") and await materials.send_media(svc, conv, "document", m["sheet"], now, caption=f"{name}: Avasetu project sheet",
                                                       filename=f"{name} project sheet.pdf") in materials.SENT:
        doc_line = L.pick(DOC_ABOVE["sheet"], lang)
    pin_line = ""
    if m.get("pin") and await materials.send_pin(svc, conv, m["pin"], now) in materials.SENT:
        pin_line = L.pick(PIN_ABOVE, lang)
        conv["sales"]["pin_sent"] = True
    out = [L.pick(HEAD, lang, name=name, area=area) if area else name]
    if sizes:
        out += [f"• {s['label']} {_range(s)}" for s in sizes]
        if m.get("prices_said"):
            out.append(L.pick(PRICES_SAID, lang, said=m["prices_said"]))
    else:
        out.append(L.pick(NO_PRICES, lang, name=name))
        materials._promise(conv, ["price sheet"], name, now)
    out += [x for x in (possession_line(m.get("possession"), lang), doc_line, pin_line) if x]
    if m.get("page"):
        out.append(L.pick(PAGE, lang, page=m["page"]))
        conv["page_sent"] = True
    if (await adapters.project_page_brief(svc.db, m["slug"]) or {}).get("takes_interest"):
        out.append(L.pick(interest_flow.OFFER, lang))
    conv["materials_sent"] = (conv.get("materials_sent") or []) + [{"slug": m["slug"], "card": True, "at": now}]
    out.append("")
    top = conv["data"].get("budget_max")
    bhk = conv["data"].get("bhk")
    kind = conv["data"].get("unit_kind")
    if kind in rq.NOT_HOMES:
        if kind == "commercial":
            out.append(L.pick(WHICH_UNIT if top else ASK_UNIT, lang))
            conv["_buttons"] = list(UNIT_BUTTONS)
        elif not top:
            out.append(L.pick(ASK_BUDGET, lang))
            conv["sales"]["stage"] = "fit"
        else:
            conv["sales"]["stage"] = "done"
        return "\n".join(out)
    if use in ("mixed", "unknown") and not kind and not bhk:
        out.append(L.pick(ASK_MIXED_KIND if top else ASK_MIXED, lang))
        conv["_buttons"] = [*list(dict.fromkeys(s["label"] for s in sizes if s.get("bhk")))[:1], *UNIT_BUTTONS]
        return "\n".join(out)
    if bhk and top and sizes and price_owed(conv["sales"], bhk):
        materials._promise(conv, [f"{rq.bhk_text(bhk) or f'{bhk:g} BHK'} price"], name, now)
        conv["sales"]["stage"] = "done"
        return "\n".join([*out, *owed_size_lines(conv["sales"], bhk, top, lang, said=False)])
    if bhk:   # their size is known: its price, then the budget only if we do not have it
        line, fits = fit_line(conv["sales"], bhk, top, lang)
        if line:
            out.append(line)
        if top is None:
            conv["sales"]["stage"], conv["sales"]["asks"] = "fit", 1
            out.append(L.pick(ASK_BUDGET, lang))
        else:
            conv["sales"]["stage"] = "done"
            if line and fits:
                out.append(visit_flow.offer(conv, name, lang, now))
        return "\n".join(out)
    out.append(L.pick(ASK_SIZE, lang, b=money(top)) if top else L.pick(ASK_NEED, lang))
    labelled = [s["label"] for s in sizes if s.get("bhk")]
    conv["_buttons"] = list(dict.fromkeys(labelled))[:MAX_SIZE_BUTTONS] or ["1 BHK", "2 BHK", "3 BHK"]
    return "\n".join(out)


def _from_use(data: dict, use: str) -> None:
    """A project with no home stands for "shop or office" until they say which; one that sells homes drops what an earlier
    shops-only page stood for."""
    if use == "commercial" and data.get("unit_kind") not in rq.NOT_HOMES:
        data["unit_kind"], data["unit_kind_src"], data["bhk"] = "commercial", "page", None
    elif use and use != "commercial" and data.get("unit_kind_src") == "page":
        data["unit_kind"] = data["unit_kind_src"] = None


# ---- which size, after the page's price sheet -----------------------------------------------------------------------------------
WHICH_SIZE = {
    "en": "Which size are you looking for?",
    "hi": "आप कौन सा साइज़ देख रहे हैं?",
    "hinglish": "Aap kaunsa size dekh rahe hain?",
    "mr": "तुम्ही कोणता साइज बघत आहात?",
    "mr_latn": "Tumhi konta size baghat aahat?",
}
CALL_ONLY_IF_ASKED = {
    "en": "We reply here, and call only if you ask.",
    "hi": "हम यहीं जवाब देते हैं; कॉल तभी जब आप कहें।",
    "hinglish": "Hum yahin reply karte hain; call tabhi jab aap kahein.",
    "mr": "आम्ही इथेच उत्तर देतो; तुम्ही सांगाल तरच कॉल करू.",
    "mr_latn": "Aamhi ithech uttar deto; tumhi sangal tarach call karu.",
}
VISIT_BUTTON = "Site visit"


async def ask_size(svc, conv: dict, reply: str, lang: str) -> str:
    """The page's price-sheet reply, then which size they want (owner 2026-12-27: the page's button says "(all sizes)", so we did not
    know), with the project's sizes as buttons. `turn` reads the answer. Not asked when they have said, or the project has one size."""
    now = svc.now()
    ctx = conv.get("context") or {}
    try:
        m = await adapters.page_materials(svc.db, ctx.get("slug") or "", now)
    except Exception:
        log.exception("whatsapp: sizes not read for %s", ctx.get("slug"))
        m = None
    sizes = sizes_of((m or {}).get("prices"))
    labels = list(dict.fromkeys(s["label"] for s in sizes if s.get("bhk")))
    called = L.pick(CALL_ONLY_IF_ASKED, lang)
    await adapters.carry_from_website(svc.db, conv)   # as open_card: never a size they gave on the website
    use = (m or {}).get("use") or ""
    _from_use(conv["data"], use)
    kind = conv["data"].get("unit_kind")
    shop = kind in rq.NOT_HOMES
    if (kind in ("shop", "office")) or (not shop and (conv["data"].get("bhk") or (len(labels) == 1 and use not in ("mixed", "unknown")))):
        return f"{reply}\n{called}"
    conv["sales"] = {"slug": ctx.get("slug"), "name": (m or {}).get("name") or ctx.get("title") or "this project",
                     "area": ctx.get("locality") or "", "sizes": sizes, "pin": (m or {}).get("pin"), "stage": "need", "asks": 0, "at": now,
                     "use": use}
    if shop:
        conv["_buttons"] = [*UNIT_BUTTONS, VISIT_BUTTON]
        return f"{reply}\n\n{L.pick(WHICH_UNIT, lang)} {called}"
    if use in ("mixed", "unknown") and not kind:
        conv["_buttons"] = [*labels[:1], *UNIT_BUTTONS]
        return f"{reply}\n\n{L.pick(ASK_MIXED_KIND if conv['data'].get('budget_max') else ASK_MIXED, lang)} {called}"
    if labels:
        conv["_buttons"] = (labels[:MAX_SIZE_BUTTONS - 1] + [VISIT_BUTTON]) if len(labels) < MAX_SIZE_BUTTONS else labels[:MAX_SIZE_BUTTONS]
    return f"{reply}\n\n{L.pick(WHICH_SIZE, lang)} {called}"


# ---- what they need, and the fit -----------------------------------------------------------------------------------------------
def _budget(top: int, lang: str) -> str:
    return L.pick(BUDGET_WORD, lang, b=money(top))


def price_owed(sales: dict, bhk: Optional[float]) -> bool:
    """The page names no price for the size they want."""
    return bool(bhk) and not any(s.get("bhk") == bhk for s in sales.get("sizes") or [])


def owed_size_lines(sales: dict, bhk: float, top: int, lang: str, said: bool) -> List[str]:
    """For a buyer whose size the page does not price: where its homes start against their budget (only when the page gives no size
    for any price, so the start may be theirs), and that the price is still to come, unless the message already says so (`said`)."""
    sizes = sales.get("sizes") or []
    budget = _budget(top, lang)
    start = min((s["lo"] for s in sizes), default=None) if sizes and not any(s.get("bhk") for s in sizes) else None
    if start is None:
        out = [L.pick(BUDGET_NOTED, lang, budget=budget)]
    else:
        out = [L.pick(HOMES_FROM if start <= top else NONE_FIT, lang, name=sales["name"], lo=money(start), budget=budget)]
    if not said:
        out.append(L.pick(SIZE_NOT_YET, lang, size=rq.bhk_text(bhk) or f"{bhk:g} BHK"))
    return out


def fit_line(sales: dict, bhk: Optional[float], top: Optional[int], lang: str) -> Tuple[str, bool]:
    """What the page's figures say about this buyer: (the sentence, whether anything here fits). '' when there is nothing to say."""
    name, sizes = sales["name"], sales.get("sizes") or []
    size = next((s for s in sizes if bhk and s.get("bhk") == bhk), None)
    if bhk and size:
        if top is None:
            return L.pick(SIZE_PRICE, lang, size=size["label"], name=name, price=_range(size)), True
        if top >= (size.get("hi") or size["lo"]):
            return L.pick(FITS, lang, size=size["label"], name=name, price=_range(size), budget=_budget(top, lang)), True
        if top >= size["lo"]:
            return L.pick(SOME_FIT, lang, size=size["label"], name=name, price=_range(size), lo=money(size["lo"]), budget=_budget(top, lang)), True
        line = L.pick(ABOVE, lang, size=size["label"], name=name, lo=money(size["lo"]), gap=money(size["lo"] - top), budget=_budget(top, lang))
        others = [s for s in sizes if s is not size and s["lo"] <= top]
        if others:
            line += " " + L.pick(OTHER_SIZE_FITS, lang, sizes=", ".join(f"{s['label']} {_range(s)}" for s in others))
        return line, bool(others)
    if top is not None and sizes:
        within = [s for s in sizes if s["lo"] <= top]
        if within:
            return L.pick(OTHER_SIZE_FITS, lang, sizes=", ".join(f"{s['label']} {_range(s)}" for s in within)), True
        return L.pick(NONE_FIT, lang, name=name, lo=money(min(s["lo"] for s in sizes)), budget=_budget(top, lang)), False
    return "", True


async def _nearby(svc, conv: dict, bhk: Optional[float], top: int) -> List[dict]:
    """Up to two projects in the same area that fit the size and budget, never this one (chat.projects.project_cards)."""
    sales = conv["sales"]
    if not sales.get("area"):
        return []
    req = {"localities": [sales["area"]], "budget_max_inr": top, **({"bhk": bhk} if bhk else {})}
    try:
        cards = await adapters.area_project_cards(svc.db, req, svc.now())
    except Exception:
        log.exception("whatsapp: nearby projects not read")
        return []
    return [c for c in cards if not str(c.get("url") or "").rstrip("/").endswith("/" + sales["slug"])][:MAX_ALTERNATIVES]


async def turn(svc, conv: dict, text: str, lang: str) -> Optional[str]:
    """The reply to what the buyer says about their size and budget after the card; None when the message says neither (it is
    answered as anything else, and the card's question is not asked again)."""
    sales = conv.get("sales") or {}
    if sales.get("stage") not in ("need", "fit"):
        return None
    data = conv["data"]
    told = sales["stage"] == "fit"   # their size was answered on an earlier message: its line is not said again
    bhk, top = need_of(text, asked_budget=sales["stage"] == "fit")
    kind = rq.parse_unit_kind(text)
    if kind and not (kind == "commercial" and data.get("unit_kind") in ("shop", "office")):
        data["unit_kind"], data["unit_kind_src"] = kind, "buyer"
    shop = data.get("unit_kind") in rq.NOT_HOMES
    if shop:
        bhk = data["bhk"] = None
    if bhk is None and top is None and not (shop and kind):
        sales["stage"] = "done" if sales["stage"] == "fit" else sales["stage"]
        return None
    if bhk is not None:
        data["bhk"], data["bhk_src"] = bhk, "stated"
    if top is not None:
        data["budget_max"] = top
    bhk = bhk if bhk is not None else data.get("bhk")
    top = top if top is not None else data.get("budget_max")
    now = svc.now()
    if shop:
        return _unit_turn(conv, sales, top, lang, now)
    out = []
    line, fits = fit_line(sales, bhk, top, lang)
    size_known = any(s.get("bhk") == bhk for s in sales.get("sizes") or []) if bhk else False
    if bhk and not size_known and sales.get("sizes") is not None:
        label = rq.bhk_text(bhk) or f"{bhk:g} BHK"
        line = L.pick(NO_SIZE_PRICE, lang, size=label, name=sales["name"])
        materials._promise(conv, [f"{label} price"], sales["name"], now)
    if line:
        out.append(line)
    if top is not None and not fits:
        cards = await _nearby(svc, conv, bhk, top)
        if cards:
            out.append(L.pick(NEARBY, lang, area=sales["area"]))
            out.append(adapters.card_lines(cards))
    if top is None and sales["stage"] == "need" and sales.get("asks", 0) < 1:
        sales["asks"], sales["stage"] = 1, "fit"   # the size alone: its price, then the budget, asked once
        out.append(L.pick(ASK_BUDGET, lang))
        return "\n".join(out)
    sales["stage"] = "done"
    if top is not None and price_owed(sales, bhk):
        said = bool(line) and not told
        nearby = out[1:] if line else out   # `line` is first when there is one; the nearby projects stay
        return "\n".join([*([line] if said else []), *owed_size_lines(sales, bhk, top, lang, said), *nearby]).strip()
    out.append("")
    out.append(visit_flow.offer(conv, sales["name"], lang, now))
    return "\n".join(out)


def _unit_turn(conv: dict, sales: dict, top: Optional[int], lang: str, now: datetime) -> str:
    """A shop or office buyer's answer: the page's published figures are homes' prices, so theirs are owed by a person; then the
    budget, asked once, and the visit."""
    out = []
    if not sales.get("unit_owed"):
        out.append(L.pick(NO_UNIT_PRICE, lang, name=sales["name"]))
        materials._promise(conv, ["shop or office price"], sales["name"], now)
        sales["unit_owed"] = True
    if top is None and sales.get("asks", 0) < 1:
        sales["asks"], sales["stage"] = 1, "fit"
        out.append(L.pick(ASK_BUDGET, lang))
        return "\n".join(out)
    sales["stage"] = "done"
    out.append("")
    out.append(visit_flow.offer(conv, sales["name"], lang, now))
    return "\n".join(out)


# ---- where it is ---------------------------------------------------------------------------------------------------------------
WHERE = re.compile(r"\b(?:address|location|loc|where\s+is\s+(?:it|this|the\s+project|the\s+site)|exact\s+place|map|directions?|google\s+map|"
                   r"kaha\s+(?:hai|pe)|kuthe\s+aahe|patta)\b|पता|लोकेशन|कुठे", re.I)
IS_IN = {
    "en": "{name} is in {area}, Pune.", "hi": "{name} {area}, पुणे में है।", "hinglish": "{name} {area}, Pune mein hai.",
    "mr": "{name} {area}, पुणे येथे आहे.", "mr_latn": "{name} {area}, Pune yethe aahe.",
}
NO_PIN = {
    "en": "We do not have its exact pin checked yet; our consultant will share the location here shortly.",
    "hi": "इसकी सही लोकेशन अभी जाँची नहीं गई है; हमारे कंसल्टेंट जल्द ही यहीं लोकेशन भेजेंगे।",
    "hinglish": "Iski exact location abhi check nahi hui hai; hamare consultant jald hi yahin location bhejenge.",
    "mr": "याचे नेमके लोकेशन अजून तपासलेले नाही; आमचे कन्सल्टंट लवकरच इथेच लोकेशन पाठवतील.",
    "mr_latn": "Yache nemke location ajun tapaslele nahi; aamche consultant lavkarach ithech location pathavtil.",
}


async def _pin_and_name(svc, conv: dict) -> Tuple[Optional[dict], Optional[str], Optional[str]]:
    """(pin, name, area) of the project this chat is about: from the card, else read from the page."""
    s = conv.get("sales") or {}
    if s.get("slug"):
        return s.get("pin"), s.get("name"), s.get("area")
    ctx = conv.get("context") or {}
    if ctx.get("kind") not in ("register", "project") or not ctx.get("slug"):
        return None, None, None
    try:
        m = await adapters.page_materials(svc.db, ctx["slug"], svc.now())
    except Exception:
        log.exception("whatsapp: project pin not read for %s", ctx.get("slug"))
        m = None
    return (m or {}).get("pin"), (m or {}).get("name") or ctx.get("title"), ctx.get("locality")


async def send_pin(svc, conv: dict, lang: str) -> str:
    """The project's map pin to the buyer; -> the line saying it is above, '' when there is no pin or it did not go."""
    pin, _, _ = await _pin_and_name(svc, conv)
    if pin and await materials.send_pin(svc, conv, pin, svc.now()) in materials.SENT:
        return L.pick(PIN_ABOVE, lang)
    return ""


async def where(svc, conv: dict, text: str, lang: str) -> Optional[str]:
    """'Address', 'location', 'where is it': the pin (Vishwanath's buyer asked "Address" and was told only the area, 14 Dec).
    None when the message is not that, or the chat is about no project."""
    if not WHERE.search(text or "") or len((text or "").split()) > 8:
        return None
    pin, name, area = await _pin_and_name(svc, conv)
    if not name:
        return None
    now = svc.now()
    head = L.pick(IS_IN, lang, name=name, area=area) if area else name
    if pin and await materials.send_pin(svc, conv, pin, now) in materials.SENT:
        return f"{head}\n{L.pick(PIN_ABOVE, lang)}"
    materials._promise(conv, ["location"], name, now)
    return f"{head} {L.pick(NO_PIN, lang)}"
