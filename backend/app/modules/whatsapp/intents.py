"""Short WhatsApp messages the buyer conversation misread (2026-12-05 review), read before it:

- "Contact number?" asks for OUR number. It got "We've got your number": we give the number they can call or WhatsApp, and a person
  is asked to call them.
- "Wrong number" and "not interested": we apologise or thank them, stop (no more messages from the bot or our templates, as with
  STOP) and mark the chat and its lead as not a lead. "I Think This Is A Wrong Number Sorry" had been saved as the buyer's area.

Only short messages count, and never one that also says what home they want ("not interested in Wagholi, show Kharadi").

- Another business selling to us (14 Dec 2026: "Vera's AI receptionist ... Start the trial at Rs 589 today; AutoPay cancellable
  anytime", with links, became a lead and got the week's check-in): `promotion` reads a pitch by its selling words, at any length,
  even when it names BHK and budget (Vera's did, describing its own product)."""
import re
from typing import Optional

from app.core import brand

from . import lang as L

MAX_WORDS = 9
OUR_NUMBER = re.compile(
    r"^\W*(?:(?:please|pls|plz|kindly)\s+)?(?:(?:share|send|give|give me|tell|tell me|what is|what's|whats)\s+)?"
    r"(?:your|ur|aapka|apka|aapki|tumcha|tumhara|the|agent'?s?|team'?s?|office|company|builder'?s?|sales)?\s*"
    r"(?:contact|phone|mobile|calling|call|whatsapp|helpline|customer care)\s*(?:number|no\.?|nmbr|num|details)?"
    r"(?:\s+(?:please|pls|plz|chahiye|dijiye|dya|do|bhejo|send))?\W*$"
    r"|^\W*(?:your|ur|aapka|apka|tumcha|tumhara)\s+(?:number|no\.?)\W*$"
    r"|^\W*(?:number|no\.?)\s+(?:please|pls|plz|chahiye|dijiye|dya|bhejo)\W*$"
    r"|आपका\s+(?:नंबर|नम्बर)|तुमचा\s+नंबर|संपर्क\s+(?:नंबर|क्रमांक)|कॉन्टॅक्ट\s+नंबर|कॉन्टैक्ट\s+नंबर", re.I)
WRONG_NUMBER = re.compile(r"\bwrong\s+(?:number|no\b|num|person|contact)|\bgalat\s+(?:number|no\b)|\bby\s+mistake\b|\bmistakenly\b|"
                          r"\bi\s+(?:did\s*n[o']?t|never)\s+(?:enquire|inquire|ask|message|contact)|\bchukicha\s+number|"
                          r"गलत\s+(?:नंबर|नम्बर)|चुकीचा\s+नंबर", re.I)
NOT_INTERESTED = re.compile(r"\bnot\s+interest(?:ed)?\b|\bno\s+interest\b|\b(?:interest(?:ed)?)\s+nahi\b|\bnahi\s+chahiye\b|"
                            r"\bdo\s*n[o']?t\s+(?:message|msg|disturb|call|contact|send)\b|\bstop\s+(?:messaging|sending|calling)\b|"
                            r"\balready\s+(?:bought|purchased|booked)\b(?!\s+(?:a\s+|the\s+|my\s+|our\s+)?(?:site\s+)?(?:visit|slot|appointment|call|time|meeting))|"
                            r"\bnot\s+looking\s+(?:for|to)\s+(?:a\s+)?(?:home|flat|house|buy)|"
                            r"नहीं\s+चाहिए|रुचि\s+नहीं|इंटरेस्ट\s+नहीं|नको\s+आहे|इंटरेस्ट\s+नाही", re.I)
# "don't call, WhatsApp me" or "already booked a visit for Sunday" is a buyer saying how, not that they are done (18 Dec 2026 review):
# a "don't call" that names another way to reach them is not an ending
ANOTHER_WAY = re.compile(r"\b(?:do\s*n[o']?t|no)\s+call\w*\b.*\b(?:whats\s*app|wa|message|msg|text|chat|mail|email)\b|"
                         r"\b(?:whats\s*app|wa|message|msg|text|chat|mail|email)\b.*\b(?:do\s*n[o']?t|no)\s+call\w*\b", re.I)

# a pitch to a business: each pattern is one kind of selling word; PROMO_MIN of them, or PROMO_WITH_LINK with a link, is a pitch
PROMO_SIGNS = [re.compile(p, re.I) for p in (
    r"\b(?:free\s+trial|start\s+(?:the|your|a)\s+(?:free\s+)?trial|trial\s+(?:at|for|@)\s*(?:rs|₹|inr)|trial\s+pack)\b",
    r"\bauto\s*-?pay\b|\bcancel(?:lable|\s+it)?\s+any\s*time\b|\bno\s+(?:hidden|setup)\s+(?:charges?|fees?|cost)\b|\b(?:per|/|a)\s*month\b|\bsubscri(?:be|ption)\b",
    r"\b(?:your|ur)\s+(?:business|team|brand|shop|store|company|agency|google\s+(?:profile|business|listing)|free\s+website|website\s+is\s+ready)\b",
    r"\b(?:ai|virtual|digital)\s+(?:receptionist|assistant|agent|employee)\b|\bchat\s*bot\b|\bwhatsapp\s+(?:automation|marketing|api\s+(?:service|provider))\b",
    r"\b(?:more|get|generate|quality|genuine|verified)\s+(?:property\s+)?leads\b|\blead\s+generation\b|\bturns?\s+chats?\s+into\s+leads\b",
    r"\b(?:digital|social\s+media|instagram|facebook)\s+marketing\b|\bseo\s+(?:services?|agency|package)\b|\b(?:nearby|google|meta|facebook)\s+ads\b|\bads?\s+(?:campaign|that\s+bring)\b",
    r"\b(?:we|i)\s+(?:offer|provide)\s+(?:services?|solutions?|software)\b|\bour\s+(?:services|software|platform|packages?|plans?\s+start)\b|\b(?:book|get)\s+(?:a\s+)?(?:free\s+)?demo\b",
    r"\b(?:limited|special|festive)\s+(?:time\s+)?offer\b|\b(?:starting|only)\s+(?:at|from|@)\s*(?:rs\.?|₹|inr)\s*\d|\b24\s*x\s*7\b",
)]
LINK = re.compile(r"https?://|\bwww\.", re.I)

# A bare yes (15 Dec 2026: "Yes please" to "Would you like to see it in person?", then "Alright" to "a person will answer here", each
# handed to a person again): a yes answers the offer it follows, and a yes or a thank-you while a person is to answer needs no reply.
YES = re.compile(r"^\W*(?:(?:oh\s+)?(?:yes|yess+|yeah|yep|yup|ya|yaa|sure|ok|okay|okk+|ok\s+ok|alright|all\s+right|fine|haan?|haa|ho|hoy|"
                 r"ji(?:\s+haan?)?|han\s+ji|definitely|of\s+course|why\s+not|please\s+do|go\s+ahead|done|interested)"
                 r"(?:\s+(?:please|pls|plz|sure|ji|sir|madam|mam|ma'am))*"
                 r"|हाँ|हां|हो|होय|ठीक\s+है|ठीक\s+आहे|चालेल)\W*$", re.I)
THANKS = re.compile(r"^\W*(?:(?:ok(?:ay)?|alright|fine)\W*)?(?:thanks?|thank\s*(?:you|u)|thx|tnx|ty|dhanyavaa?d|shukriya|great|good|cool|"
                    r"noted|got\s+it|nice|👍|🙏|👌)(?:\s+(?:a\s+lot|so\s+much|sir|ji|madam))*\W*$|^\W*[👍🙏👌]+\W*$|धन्यवाद", re.I)
PROMO_MIN, PROMO_WITH_LINK = 3, 2

CALL_US = {
    "en": "You can call or WhatsApp the {brand} team on {number}. Our team will also call you on this number.",
    "hi": "आप {brand} टीम को {number} पर कॉल या WhatsApp कर सकते हैं। हमारी टीम भी आपको इसी नंबर पर कॉल करेगी।",
    "hinglish": "Aap {brand} team ko {number} par call ya WhatsApp kar sakte hain. Hamari team bhi aapko isi number par call karegi.",
    "mr": "तुम्ही {brand} टीमला {number} वर कॉल किंवा WhatsApp करू शकता. आमची टीमही तुम्हाला याच नंबरवर कॉल करेल.",
    "mr_latn": "Tumhi {brand} team la {number} var call kinva WhatsApp karu shakta. Aamchi team suddha tumhala yach number var call karel.",
}
THIS_NUMBER = {   # no public number set: this chat is our number
    "en": "This WhatsApp chat is the {brand} team's number: write here any time. Our team will also call you on this number.",
    "hi": "यही WhatsApp चैट {brand} टीम का नंबर है: कभी भी यहीं लिखें। हमारी टीम भी आपको इसी नंबर पर कॉल करेगी।",
    "hinglish": "Yahi WhatsApp chat {brand} team ka number hai: kabhi bhi yahin likhein. Hamari team bhi aapko isi number par call karegi.",
    "mr": "हीच WhatsApp चॅट {brand} टीमचा नंबर आहे: कधीही इथेच लिहा. आमची टीमही तुम्हाला याच नंबरवर कॉल करेल.",
    "mr_latn": "Hich WhatsApp chat {brand} team cha number aahe: kadhihi ithech liha. Aamchi team suddha tumhala yach number var call karel.",
}
SORRY_WRONG = {
    "en": "Sorry for the trouble. We will not message you again.",
    "hi": "तकलीफ़ के लिए माफ़ कीजिए। हम आपको फिर संदेश नहीं भेजेंगे।",
    "hinglish": "Takleef ke liye maaf kijiye. Hum aapko phir message nahi karenge.",
    "mr": "त्रासाबद्दल माफ करा. आम्ही तुम्हाला पुन्हा मेसेज करणार नाही.",
    "mr_latn": "Trasabaddal maaf kara. Aamhi tumhala punha message karnar nahi.",
}
THANKS_NOT_INTERESTED = {
    "en": "Thank you for telling us. We will not message you again. If you look for a home in Pune later, write START here.",
    "hi": "बताने के लिए धन्यवाद। हम आपको फिर संदेश नहीं भेजेंगे। बाद में पुणे में घर ढूँढें तो यहाँ START लिखें।",
    "hinglish": "Batane ke liye dhanyavaad. Hum aapko phir message nahi karenge. Baad mein Pune mein ghar dhoondhein to yahan START likhein.",
    "mr": "कळवल्याबद्दल धन्यवाद. आम्ही तुम्हाला पुन्हा मेसेज करणार नाही. नंतर पुण्यात घर शोधायचे असल्यास इथे START लिहा.",
    "mr_latn": "Kalavlyabaddal dhanyavaad. Aamhi tumhala punha message karnar nahi. Nantar Punyat ghar shodhayche aslyas ithe START liha.",
}


def _short(text: str) -> bool:
    return 0 < len((text or "").split()) <= MAX_WORDS


def says_yes(text: str) -> bool:
    """"Yes please", "ok", "sure", "haan ji": a yes with nothing else in it."""
    return bool(YES.match((text or "").strip()))


def acknowledges(text: str) -> bool:
    """A yes, an ok or a thank-you with nothing else in it: no question and no new ask."""
    t = (text or "").strip()
    return bool(t) and (says_yes(t) or bool(THANKS.match(t)))


def asks_our_number(text: str) -> bool:
    t = (text or "").strip()
    return _short(t) and not re.search(r"\d{5}", t) and bool(OUR_NUMBER.search(t))


def not_a_lead(text: str, states_requirement: bool = False) -> Optional[str]:
    """"wrong_number" | "not_interested" for a short message saying so; None otherwise (and always when it also says what they want)."""
    t = (text or "").strip()
    if not _short(t) or states_requirement:
        return None
    if WRONG_NUMBER.search(t):
        return "wrong_number"
    if NOT_INTERESTED.search(t) and not ANOTHER_WAY.search(t):
        return "not_interested"
    return None


def promotion(text: str) -> bool:
    """Another business selling to us: PROMO_MIN kinds of selling words, or PROMO_WITH_LINK with a link. A buyer saying what they
    want ("2 BHK in Wagholi under 60 L, send brochure") has none."""
    t = text or ""
    signs = sum(1 for rx in PROMO_SIGNS if rx.search(t))
    return signs >= PROMO_MIN or (signs >= PROMO_WITH_LINK and bool(LINK.search(t)))


def pretty(number: Optional[str]) -> str:
    """'919834256406' -> '+91 98342 56406'."""
    d = re.sub(r"\D", "", number or "")
    if len(d) == 12 and d.startswith("91"):
        return f"+91 {d[2:7]} {d[7:]}"
    return f"+{d}" if d else ""


def our_number_reply(lang: str) -> str:
    number = pretty(brand.posts_whatsapp_number())
    if number:
        return L.pick(CALL_US, lang, brand=brand.NAME, number=number)
    return L.pick(THIS_NUMBER, lang, brand=brand.NAME)


def ending_reply(kind: str, lang: str) -> str:
    return L.pick(SORRY_WRONG if kind == "wrong_number" else THANKS_NOT_INTERESTED, lang)
