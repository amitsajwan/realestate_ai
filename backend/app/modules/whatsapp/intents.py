"""Short WhatsApp messages the buyer conversation misread (2026-12-05 review), read before it:

- "Contact number?" asks for OUR number. It got "We've got your number": we give the number they can call or WhatsApp, and a person
  is asked to call them.
- "Wrong number" and "not interested": we apologise or thank them, stop (no more messages from the bot or our templates, as with
  STOP) and mark the chat and its lead as not a lead. "I Think This Is A Wrong Number Sorry" had been saved as the buyer's area.

Only short messages count, and never one that also says what home they want ("not interested in Wagholi, show Kharadi")."""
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
                            r"\balready\s+(?:bought|purchased|booked)\b|\bnot\s+looking\s+(?:for|to)\s+(?:a\s+)?(?:home|flat|house|buy)|"
                            r"नहीं\s+चाहिए|रुचि\s+नहीं|इंटरेस्ट\s+नहीं|नको\s+आहे|इंटरेस्ट\s+नाही", re.I)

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
    if NOT_INTERESTED.search(t):
        return "not_interested"
    return None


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
