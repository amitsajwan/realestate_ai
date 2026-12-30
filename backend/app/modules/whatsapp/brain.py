"""The brain of every 1:1 chat away from the website (Messenger, Instagram, WhatsApp), 2026-10-18: who is writing and what they ask, read with
where they came from; then the answer from the knowledge that fits. An agent gets our service for agents; a question about a post, guide or
project gets that post's own facts and reply sheet (as a comment would); only someone looking for a home goes through the buyer conversation
(chat/agent.py). The service using it provides db, llm, and `trial_line` (how an agent starts the free trial on that channel)."""
import logging
import re
from typing import Optional

from app.core import keywords
from app.modules.engage.brain import PRICE_DOUBT
from app.modules.engage.config import quiet_topic
from app.modules.tracking import requirement as rq

from . import adapters, appointments, callback_flow, check_flow, intents, lang as L, materials, project_asks, sales, visit_flow, writer
from . import interest_flow
from .finder_link import finder_line

log = logging.getLogger(__name__)

WHO = ("buyer", "agent", "seller", "other")
NEEDS = ("question", "homes", "person", "greeting", "complaint", "spam", "other")
UNDERSTAND = f"""You read one message sent to {adapters.brand_name()} on Facebook Messenger, Instagram or WhatsApp. {adapters.brand_name()} posts about homes
in Pune, guides (government housing schemes such as the MHADA lottery, buying tips, area news) and offers a service to real estate agents.
People type fast, in English, Hindi, Marathi or a mix, with misspellings, and send one thought as several short lines: read all the lines of
MESSAGE together. "passion", "posession", "taba", "kabza" mean possession (when the builder hands over the home): "passion kadhi milel" asks
the possession date, it is a question and never a visit. "kimat", "bhav", "daam", "rate" mean the price.
Use WHERE THEY CAME FROM and the CONVERSATION to understand short or unclear messages ("is it in Nashik?" after a MHADA post asks about MHADA).

Return ONE JSON object: {{"who": one of {list(WHO)}, "need": one of {list(NEEDS)}, "about": "what they ask about, in a few English words"}}
who: agent = a real estate agent, broker or builder's sales person, or anyone asking how to list properties, join, get leads or the free trial;
     seller = wants to sell or rent out their own property; buyer = looking for a home, shop or office to buy or rent, or asking as one who is; other = anything else
     (someone asking about a scheme or a post is "other" unless they say they want a home).
need: question = asks for information (a scheme, the post, a project, a home, an area, prices, the process); homes = wants homes or options, or
     gives what they want (area, BHK, budget); person = wants a call or a person; greeting = hello, thanks; complaint = unhappy, rude or says
     fraud; spam = ads, links, nonsense; other = anything else."""
# The turn planner (2026-12-05 review, item 1.1): the fixed questions (area, size, budget) used to lead every turn before the
# model, so a question about the page got "which area?" and "Visit" got "buy or rent?". With it the model reads the message with
# where they came from, what we know and the conversation, and picks what this turn does; the questions only fill the gaps when
# the turn is theirs ("ask"). The replies still come from our checked answers and the copy guards, and when the model fails the
# turn goes the old way.
ACTIONS = ("answer", "ask", "visit", "handoff", "number")
PLAN = """

Also plan this turn: add "action", one of {actions}:
answer = they ask something (about the page or project they came from, a home, an area, prices, buying): answer it and ask nothing else;
ask = they tell us what they want, want homes or options, or reply to our last question: carry on finding out what they need;
visit = they want to see the site or the home, or to fix a visit time (a question about possession or a date is answer, not visit);
handoff = only a person can do it (send a document or floor plans we do not have, call them back, negotiate, a complaint);
number = they ask for OUR phone or contact number.
WHAT WE KNOW and the CONVERSATION decide short replies: "2" after "how many bedrooms?" is ask; "contact number?" is number."""
TRIAL_LINE = {
    "en": "For agents, open and free to join: {url}",
    "hi": "एजेंट्स के लिए जुड़ना फ्री है: {url}",
    "hinglish": "Agents ke liye judna free hai: {url}",
    "mr": "एजंटसाठी सामील होणं फ्री आहे: {url}",
    "mr_latn": "Agents sathi samil hona free aahe: {url}",
}
SHARED_ASK = ("(They shared this post with us without writing anything.) What is this post about? Say it in one or two sentences, "
              "then ask what they would like to know.")
LOAN = re.compile(r"\b(home\s*loan|loan|emi)\b|लोन|कर्ज|ऋण", re.I)
LOAN_TEXT = {
    "en": "We do not give loans. Your bank decides the loan amount from your income and documents; for a home you like, the agent can tell you which banks work with that project.",
    "hi": "हम लोन नहीं देते। लोन कितना मिलेगा, यह आपका बैंक आपकी आय और दस्तावेज़ देखकर तय करता है; जो घर आपको पसंद आए, उसके लिए एजेंट बता सकते हैं कि कौन से बैंक उस प्रोजेक्ट के साथ काम करते हैं।",
    "hinglish": "Hum loan nahi dete. Loan kitna milega, yeh aapka bank aapki income aur documents dekh kar tay karta hai; jo ghar pasand aaye, uske liye agent bata sakte hain ki kaun se bank us project ke saath kaam karte hain.",
    "mr": "आम्ही कर्ज देत नाही. किती कर्ज मिळेल हे तुमची बँक तुमचे उत्पन्न आणि कागदपत्रे पाहून ठरवते; आवडलेल्या घरासाठी कोणत्या बँका त्या प्रोजेक्टसोबत काम करतात हे एजंट सांगू शकतात.",
    "mr_latn": "Aamhi loan det nahi. Kiti loan milel he tumchi bank tumche income ani documents baghun tharavte; avadlelya gharasathi konatya bank tya project sobat kaam kartat he agent sangu shaktat.",
}
NOT_IN_POST = {
    "en": "Our post does not cover that. I have asked our team, and they will reply here.",
    "hi": "यह जानकारी हमारी पोस्ट में नहीं है। मैंने हमारी टीम से पूछा है, वे यहीं जवाब देंगे।",
    "hinglish": "Yeh jaankari hamari post mein nahi hai. Maine hamari team se poocha hai, woh yahin reply karenge.",
    "mr": "ही माहिती आमच्या पोस्टमध्ये नाही. मी आमच्या टीमला विचारले आहे, ते इथेच उत्तर देतील.",
    "mr_latn": "Hi mahiti aamchya post madhe nahi. Mi aamchya team la vicharle aahe, te ithech uttar detil.",
}
# WhatsApp, 2026-12-05 review: "Our post does not cover that" was sent nine times in a week to people who never came from a post,
# often with the link of a guide that only shared a word with the question (the Upper Kharadi guide for "Visit timing tomorrow
# morning"). On WhatsApp a question we cannot answer is a person's to answer: we say so, the lead gets a follow-up, and no link goes
# with it unless it is the page of the project this chat is about.
PERSON_WILL_ANSWER = {
    "en": "I'll get a person from our team to answer this here.",
    "hi": "इसका जवाब हमारी टीम का कोई व्यक्ति यहीं देगा।",
    "hinglish": "Iska jawab hamari team ka koi person yahin dega.",
    "mr": "याचे उत्तर आमच्या टीममधील कोणीतरी इथेच देईल.",
    "mr_latn": "Yache uttar aamchya team madhil konitari ithech deil.",
}
# "the prices on the builder's site are different" (18 Dec 2026): the price is not said again; a person checks it today
PRICE_DOUBT_REPLY = {
    "en": "Thank you for telling us. Prices change, so I won't guess: I've asked our team to check this project's current price and confirm it to you here shortly.",
    "hi": "बताने के लिए धन्यवाद। दाम बदलते रहते हैं, इसलिए मैं अंदाज़ा नहीं लगाऊँगा: मैंने टीम से अभी का दाम जाँचकर जल्द ही यहीं पक्का बताने को कहा है।",
    "hinglish": "Batane ke liye dhanyavaad. Prices badalte rehte hain, isliye main andaza nahi lagaunga: maine team se abhi ka price check karke jald hi yahin confirm karne ko kaha hai.",
    "mr": "कळवल्याबद्दल धन्यवाद. किमती बदलत असतात, म्हणून मी अंदाज सांगणार नाही: मी टीमला सध्याची किंमत तपासून लवकरच इथेच नक्की कळवायला सांगितले आहे.",
    "mr_latn": "Kalavlyabaddal dhanyavaad. Kimti badlat astat, mhanun mi andaaj sangnar nahi: mi team la sadhyachi kimmat tapasun lavkarach ithech nakki kalvayla sangitle aahe.",
}
PRICE_DOUBT_AGAIN = {
    "en": "I've added this to what our team is checking.",
    "hi": "मैंने यह भी टीम की जाँच में जोड़ दिया है।",
    "hinglish": "Maine yeh bhi team ki checking mein jod diya hai.",
    "mr": "हेही मी टीमच्या तपासणीत जोडले आहे.",
    "mr_latn": "Hehi mi team chya tapasnit jodle aahe.",
}
QUIET = {   # a topic the bot must not answer (MHADA, owner 2026-10-20): never a figure or a date, only who to ask; the team is told
    "en": "We are not MHADA and we never take any payment. For your application or payment, please check only with MHADA's official website or office. Our team will read your message.",
    "hi": "हम MHADA नहीं हैं और कोई भी पैसा नहीं लेते। अपने आवेदन या पेमेंट के लिए सिर्फ MHADA की ऑफिशियल वेबसाइट या ऑफिस से ही पूछें। हमारी टीम आपका मैसेज पढ़ेगी।",
    "hinglish": "Hum MHADA nahi hain aur koi bhi paisa nahi lete. Apne application ya payment ke liye sirf MHADA ki official website ya office se hi poochhein. Hamari team aapka message padhegi.",
    "mr": "आम्ही MHADA नाही आणि कोणतेही पैसे घेत नाही. तुमच्या अर्ज किंवा पेमेंटसाठी फक्त MHADA ची अधिकृत वेबसाइट किंवा ऑफिसकडेच चौकशी करा. आमची टीम तुमचा मेसेज वाचेल.",
    "mr_latn": "Aamhi MHADA nahi ani konatehi paise ghet nahi. Tumchya arj kinva payment sathi fakt MHADA chi adhikrut website kinva office kadech chaukashi kara. Aamchi team tumcha message vachel.",
}
GONE = {
    "en": "“{title}” is no longer listed. Here is what I can find for you instead.",
    "hi": "“{title}” अब लिस्टेड नहीं है। इसकी जगह मैं आपके लिए और घर ढूँढ सकता हूँ।",
    "hinglish": "“{title}” ab listed nahi hai. Iski jagah main aapke liye aur ghar dhoondh sakta hoon.",
    "mr": "“{title}” आता लिस्टेड नाही. त्याऐवजी मी तुमच्यासाठी दुसरी घरे शोधू शकतो.",
    "mr_latn": "“{title}” aata listed nahi. Tyaaivaji mi tumchyasathi dusri ghare shodhu shakto.",
}
SELLER = {
    "en": "Thanks! Selling or renting out is handled by our agents. Please share your area, the home's size and your mobile number, and an agent will call you.",
    "hi": "धन्यवाद! बेचने या किराये पर देने का काम हमारे एजेंट करते हैं। अपना एरिया, घर का साइज़ और मोबाइल नंबर भेजें, एजेंट आपको कॉल करेंगे।",
    "hinglish": "Thanks! Bechne ya rent pe dene ka kaam hamare agents karte hain. Apna area, ghar ka size aur mobile number bhejein, agent aapko call karenge.",
    "mr": "धन्यवाद! विक्री किंवा भाड्याने देण्याचे काम आमचे एजंट करतात. तुमचा एरिया, घराचा साइज आणि मोबाईल नंबर पाठवा, एजंट तुम्हाला कॉल करतील.",
    "mr_latn": "Dhanyavad! Vikri kiva bhadyane denyache kaam aamche agent kartat. Tumcha area, gharacha size ani mobile number pathva, agent tumhala call kartil.",
}

# A message that is a post's code alone, or with "interested / info / price list" (the text Facebook's wa.me link fills in, what our captions
# and comment replies tell people to send), gets that post's price lines and page at once, taken from the post's facts, never written by the
# model (2026-10-20: the bare code got no answer and "price list please" was told to go and comment INFO)
CODE_FILLER = re.compile(r"\b(?:hi+|hello|hey|namaste|namaskar|i|am|im|interested|intrested|in|info|details?|prices?|list|sheet|floor|plans?|"
                         r"please|pls|plz|send|me|the|and|of|for|code|want|share)\b|[^\w\s]", re.I)
CARD_FACT = re.compile(r"₹|\bBHK\b|payment plan|possession|MahaRERA|price", re.I)
CARD_NOT_PRICE = re.compile(r"\bloan\b|\bemi\b|a month|per month|/month|% for \d+ years", re.I)   # an EMI post is not a price list
CARD_CAUTION = re.compile(r"before you book|confirm|today's price", re.I)   # a line without a figure is kept only as the price caution
CARD_MAX_FACTS = 12
WHICH_PROJECT = {   # a word two live projects share
    "en": "Which project do you mean: {names}? Reply with its name.",
    "hi": "आप कौन सा प्रोजेक्ट पूछ रहे हैं: {names}? उसका नाम लिखें।",
    "hinglish": "Aap kaunsa project pooch rahe hain: {names}? Uska naam likhein.",
    "mr": "तुम्ही कोणता प्रोजेक्ट विचारत आहात: {names}? त्याचे नाव लिहा.",
    "mr_latn": "Tumhi konta project vicharat aahat: {names}? Tyache nav liha.",
}
CARD_PAGE = {
    "en": "Full details and pictures: {page}",
    "hi": "पूरी जानकारी और फोटो: {page}",
    "hinglish": "Poori jaankari aur photos: {page}",
    "mr": "संपूर्ण माहिती आणि फोटो: {page}",
    "mr_latn": "Sampurna mahiti ani photos: {page}",
}
CARD_PLANS = {   # no page of ours carries a project's floor plans yet: a person sends them, and the team is told (needs_human)
    "en": "Floor plans: our team will send them here shortly.",
    "hi": "फ्लोर प्लान: हमारी टीम जल्द ही यहीं भेजेगी।",
    "hinglish": "Floor plans: hamari team jald hi yahin bhejegi.",
    "mr": "फ्लोअर प्लॅन: आमची टीम लवकरच इथेच पाठवेल.",
    "mr_latn": "Floor plans: aamchi team lavkarach ithech pathvel.",
}
CARD_END = {
    "en": "Ask me anything about it here, or reply VISIT to book a site visit.",
    "hi": "इसके बारे में कुछ भी यहीं पूछें, या साइट विज़िट के लिए VISIT लिखें।",
    "hinglish": "Iske baare mein kuch bhi yahin poochhein, ya site visit ke liye VISIT likhein.",
    "mr": "याबद्दल काहीही इथेच विचारा, किंवा साइट व्हिजिटसाठी VISIT लिहा.",
    "mr_latn": "Yabaddal kahihi ithech vichara, kiva site visit sathi VISIT liha.",
}

# The project page's WhatsApp button (frontend lib/site/links pageWhatsApp) names the project and its page, then the bot asks what they
# need. Legacy links that explicitly ask for a price sheet and plans still use the direct materials reply. Since 6 Dec 2026 links may add
# "(page <slug>, src google)"; "(page <slug>, alt)" (similar options) is handled separately and does not match.
PAGE_ASK = re.compile(r"\(page\s+([a-z0-9][a-z0-9-]{1,120})(?:,\s*src\s+[a-z0-9_.-]{2,40})?(?:,\s*v\s+[0-9a-f]{8,32})?\)", re.I)
PAGE_NAME = re.compile(r"\b(?:for|at|about)\s+(.+?)\s*\(page\s", re.I | re.S)
PAGE_MATERIAL_REQUEST = re.compile(r"\b(?:price\s*(?:sheet|list)?|prices?|rates?|costs?|floor\s*plans?|plans?|layouts?)\b|"
                                   + adapters.BROCHURE, re.I)
PAGE_INTRO_REPLY = {
    "en": "What would you like to know about {name}? Reply with prices, floor plans, brochure, site visit, or ask your question. If you would like a call, tell me.",
    "hinglish": "{name} ke baare mein kya jaanna chahenge? Price, floor plans, brochure, site visit, ya apna sawaal bhejein. Call chahiye to batayein.",
    "hi": "{name} के बारे में आप क्या जानना चाहेंगे? कीमत, फ्लोर प्लान, ब्रोशर, साइट विज़िट या अपना सवाल भेजें। कॉल चाहिए तो बताएं।",
    "mr": "{name} बद्दल तुम्हाला काय जाणून घ्यायचे आहे? किंमत, फ्लोअर प्लॅन, ब्रोशर, साइट भेट किंवा तुमचा प्रश्न पाठवा. फोन हवा असल्यास सांगा.",
    "mr_latn": "{name} baddal tumhala kay janun ghyayche aahe? Price, floor plans, brochure, site visit, kiva tumcha prashna pathva. Call hava asel tar sanga.",
}
PAGE_ASK_REPLY = {
    "en": "Thanks! Our team will send today's price sheet and floor plans for {name} here shortly. Meanwhile, ask me anything about it, "
          "or reply VISIT to book a site visit.",
    "hi": "धन्यवाद! हमारी टीम {name} की आज की प्राइस शीट और फ्लोर प्लान जल्द ही यहीं भेजेगी। तब तक इसके बारे में कुछ भी पूछें, या साइट विज़िट के लिए VISIT लिखें।",
    "hinglish": "Thanks! Hamari team {name} ki aaj ki price sheet aur floor plans jald hi yahin bhejegi. Tab tak iske baare mein kuch bhi "
                "poochhein, ya site visit ke liye VISIT likhein.",
    "mr": "धन्यवाद! आमची टीम {name} ची आजची प्राइस शीट आणि फ्लोअर प्लॅन लवकरच इथेच पाठवेल. तोपर्यंत याबद्दल काहीही विचारा, किंवा साइट व्हिजिटसाठी VISIT लिहा.",
    "mr_latn": "Dhanyavad! Aamchi team {name} chi aajchi price sheet ani floor plans lavkarach ithech pathvel. Toparyant yabaddal kahihi "
               "vichara, kiva site visit sathi VISIT liha.",
}


def page_ask(conv: dict, text: str, lang: str, site: str) -> Optional[str]:
    """The reply to the project page's WhatsApp message, once per page per chat; None when the message is not one."""
    m = PAGE_ASK.search(text or "")
    if not m:
        return None
    slug = m.group(1).lower()
    named = PAGE_NAME.search(text)
    name = " ".join((named.group(1) if named else slug.replace("-", " ").title()).split())[:80]
    asked = conv.setdefault("pages_asked", [])
    conv["context"] = {"kind": "register", "ref": None, "slug": slug, "title": name,
                       "came_from": f"started a WhatsApp chat from the project page {site}/projects/{slug}"}
    material_request = bool(PAGE_MATERIAL_REQUEST.search((text or "")[:m.start()]))
    if slug in asked and material_request:
        return None   # a repeated explicit materials ask goes through the ordinary follow-up flow
    if slug not in asked:
        asked.append(slug)
    data = conv["data"]
    said_size = rq.parse_bhk((text or "")[:m.start()])   # a size card's button names its home ("the 3 BHK, 989 sq ft carpet")
    if said_size:
        data["bhk"], data["bhk_src"] = said_size, "stated"
    if material_request:
        data["needs_human"] = True   # legacy links explicitly asked for materials (WhatsApp service: whatsapp_needs_you)
        data.setdefault("questions", []).append(f"Send today's price sheet and floor plans of {name}"[:200])
        return L.pick(PAGE_ASK_REPLY, lang, name=name)
    conv["awaiting_project_need"] = True
    return L.pick(PAGE_INTRO_REPLY, lang, name=name)


def card_facts(facts) -> list:
    """The lines of a post a buyer asking for its price list wants: prices, configurations, payment plan, possession, MahaRERA."""
    out = []
    for f in facts or []:
        f = (f or "").strip()
        if f and len(f) <= 200 and CARD_FACT.search(f) and not CARD_NOT_PRICE.search(f) and (re.search(r"\d", f) or CARD_CAUTION.search(f)) \
                and f not in out:
            out.append(f)
    return out[:CARD_MAX_FACTS] if any("₹" in f for f in out) else []


def person_awaited(conv: dict) -> bool:
    """True when our last word in this chat was that a person will answer, and no person has written since (15 Dec 2026: "Yes please"
    and "Alright" after "I'll get a person from our team to answer this here." were each handed on again, with a note and an alert)."""
    told = tuple(v for d in (PERSON_WILL_ANSWER, NOT_IN_POST) for v in d.values()) + tuple(project_asks.WHEN_TEXT.values())
    for m in reversed(conv.get("messages") or []):
        if m.get("role") == "agent" and m.get("sent_by") not in ("auto", "materials"):
            return False
        if m.get("role") == "bot" and (m.get("text") or "").strip():
            return (m.get("text") or "").startswith(told)
    return False


def _once(text: str) -> str:
    """'…aapka budget kya hai? Aapka budget kya hai?' -> said once."""
    seen, lines = set(), []
    for line in text.split("\n"):   # lines stay lines (home cards are one per line)
        kept = []
        for part in re.split(r"(?<=[.!?।])\s+", line):
            sig = " ".join(re.sub(r"\W+", " ", part.lower()).split()[-4:])
            if sig and sig in seen and part.rstrip().endswith("?"):
                continue
            if sig:
                seen.add(sig)
            kept.append(part)
        if kept or not line:
            lines.append(" ".join(kept))
    return "\n".join(lines)


class ChatBrain:
    trial_line = None   # {lang: text with {url}}; None: the link line (TRIAL_LINE)
    channel = "dm"      # "whatsapp" (WhatsAppService) or "dm" (Messenger and Instagram)

    async def _answer(self, conv: dict, text: str, lang: str) -> str:
        """The reply to what they wrote, which may be several messages joined, a line each (turns.py). "Price?", "Location?" and
        "Possession?" sent one after the other are three asks, and the first rule to know one used to answer it and drop the rest: the
        lines that ask the place or the possession date are answered each, after the rest."""
        lines = [x.strip() for x in text.split("\n") if x.strip()]
        apart = [x for x in lines if len(x.split()) <= 8 and (project_asks.asks_possession(x) or sales.WHERE.search(x)) and not visit_flow.asks_visit(x)]
        if not project_asks.slug_of(conv) or not apart or len(lines) < 2 or await writer.takes(self, conv, text):
            return await self._answer_one(conv, text, lang)
        rest = "\n".join(x for x in lines if x not in apart)
        said, buttons = [], None
        for ask in ([rest] if rest else []) + apart:
            reply = await self._answer_one(conv, ask, conv.get("language") or lang)
            buttons = buttons or conv.pop("_buttons", None)
            if reply and reply not in said:
                said.append(reply)
        if buttons:
            conv["_buttons"] = buttons
        return "\n\n".join(said)

    async def _answer_one(self, conv: dict, text: str, lang: str) -> str:
        """Who is writing and what they ask, read with where they came from; then the answer from the knowledge that fits:
        an agent gets our service for agents, a question about a post, guide or project gets that post's own answer sheet (as a comment
        would), and only someone looking for a home goes through the buyer conversation."""
        data = conv["data"]
        data.pop("no_ask", None)   # the turn planner's "answer" holds for the turn it was read in only
        ref = adapters.chat_ref_in(text)   # 'Continue on WhatsApp' from the website chat: that chat comes with them
        if ref:
            text = adapters.without_chat_ref(text)
            before = await adapters.carry_from_website(self.db, conv, ref)
            if before and lang == "en":
                conv["language"] = lang = before
        adapters.take_list_area(data, text)
        chosen = adapters.asked_language(text)   # 'Marathi', as our follow-up invites: every reply from here on is in it
        if chosen:
            conv["language"] = conv["language_asked"] = chosen
            return adapters.language_ok(chosen)
        if PRICE_DOUBT.search(text):   # our price is wrong, they say: a person checks it, the price is not said again
            data["needs_human"] = True
            data.setdefault("questions", []).append(f"Price complaint: {text[:180]}")
            if self.channel == "whatsapp":
                conv.setdefault("tasks", []).append({"kind": "handoff", "text": f"Price complaint: {text[:180]}"})
            again = conv.get("price_doubt")
            conv["price_doubt"] = True
            return L.pick(PRICE_DOUBT_AGAIN if again else PRICE_DOUBT_REPLY, lang)
        was_needed = bool(conv["data"].get("needs_human"))
        asked = page_ask(conv, text, lang, adapters.site_url())   # the project page's WhatsApp button
        if asked is not None:   # what we keep goes now, the rest becomes a follow-up (materials.py)
            await self._from_page(conv)
            if conv.get("awaiting_project_need"):   # "I am looking at X": the project at once, then what they need (sales.py)
                card = await sales.open_card(self, conv, lang)
                if card:
                    conv.pop("awaiting_project_need", None)
                    return card
            body = await materials.page_ask_reply(self, conv, lang, asked, was_needed)
            return await sales.ask_size(self, conv, body, lang) if self.channel == "whatsapp" else body
        noted = await interest_flow.turn(self, conv, text, lang)
        if noted is not None:
            return noted
        written = await self._written(conv, text, lang)
        if written is not None:
            return written
        if conv.pop("awaiting_project_need", False):
            requested = materials.requested_materials(text)
            if requested:
                return await materials.page_ask_reply(self, conv, lang, "", was_needed, requested=requested)
        if PAGE_ASK.search(text):
            text = PAGE_ASK.sub(" ", text).strip()
        when = await project_asks.possession(self, conv, text, lang)   # before the visit: "when will I get possession" is not one
        if when is not None:
            return when
        # a day and time for the visit or call we offered (a tapped button comes as its words), then a new ask for either
        now = self.now()
        booked = appointments.turn(conv, text, lang, now)   # an answer to our visit reminder or our "how was the visit?"
        if booked is None and (conv.get("visit") or {}).get("stage") == "when":
            booked = visit_flow.turn(conv, text, lang, now, self.channel)
        if booked is None:
            booked = callback_flow.turn(conv, text, lang, now)
        if booked is None:
            booked = visit_flow.turn(conv, text, lang, now, self.channel)   # VISIT, or the day and time we asked for
        if booked is not None:
            return await self._with_pin(conv, booked, lang)
        if (conv.get("sales") or {}).get("slug"):   # plans, brochure or prices asked after the card: sent, or owed with a time
            requested = materials.requested_materials(text)
            if requested and not visit_flow.asks_visit(text):
                return await materials.page_ask_reply(self, conv, lang, "", was_needed, requested=requested)
        sold = await sales.turn(self, conv, text, lang)   # their size and budget after the project card: the fit, then the visit
        if sold is not None:
            return sold
        where = await sales.where(self, conv, text, lang)   # "Address", "location": the map pin
        if where is not None:
            return where
        project = await project_asks.details(self, conv, text, lang)   # "send all details": the project card
        if project is not None:
            return project
        checked = await check_flow.turn(self.db, conv, text, lang)   # "check my project's status" (docs/plan/project-check.md)
        if checked is not None:
            return checked
        project = await project_asks.named(self, conv, text, lang)   # a project's name alone
        if project is not None:
            return project
        code = (conv.get("context") or {}).get("code")
        named = None
        if not (code and re.search(rf"\b{re.escape(code)}\b", text, re.I)) and not adapters.codes_in(text):
            # a project's word ('IVARA', what Instagram captions and replies ask for): as if they had sent its newest post's code
            found = await keywords.listings_named_in(self.db, text)
            if len(found) > 1:
                return L.pick(WHICH_PROJECT, lang, names=" / ".join(keywords.full_word(keywords.project_name(d)) for d in found))
            ctx = await adapters.listing_word_context(self.db, found[0]) if found else None
            if ctx:
                conv["context"], named, code = ctx, found[0], ctx["code"]
                if ctx.get("agent_id") and conv.get("routed_by") in (None, "owner"):
                    conv["agent_id"], conv["routed_by"] = ctx["agent_id"], "project_word"
        if code and (named or re.search(rf"\b{re.escape(code)}\b", text, re.I)):
            rest = keywords.without_word(text, named) if named else re.sub(rf"\b{re.escape(code)}\b", " ", text, flags=re.I)
            # the website's WhatsApp button fills in "Hi, I am interested in <title> (ref <code>)" (WhatsAppButton.waText)
            prefilled = re.search(rf"\binterested in\b.*\(ref\s+{re.escape(code)}\)", text, re.I | re.S)
            if prefilled:
                rest = text[:prefilled.start()] + text[prefilled.end():]
            if not CODE_FILLER.sub(" ", rest).strip() and code not in (conv.get("cards") or []):
                card = await self._post_card(conv, lang)
                if card:
                    return card
            # read without the code (a bare code once looked like spam and got no reply); a post without prices (a guide) is told in
            # a sentence or two with its page, instead of the buyer questions ("which area?") an "I am interested" alone would get
            if not named:   # a question naming the project keeps the name ("is camelot near the metro?")
                text = rest.strip(" -:,") if CODE_FILLER.sub(" ", rest).strip() else SHARED_ASK
            elif not CODE_FILLER.sub(" ", rest).strip():
                text = SHARED_ASK
        if intents.acknowledges(text) and person_awaited(conv):
            return ""   # "Yes please", "Alright" while a person is to answer: no second hand-off, no new task, no reply
        soon = project_asks.when_answered(conv, text, lang, now) if person_awaited(conv) else None
        if soon:
            return soon
        u = await self._understand(conv, text)
        who, need = (u or {}).get("who"), (u or {}).get("need")
        action = (u or {}).get("action") if self._planning() else None
        if who in ("agent", "seller") and not conv.get("role"):
            conv["role"] = who
        elif who == "buyer" and conv.get("role") == "seller":
            conv["role"] = None
        if conv.get("role") == "agent":
            return await self._agent_answer(conv, text)
        if conv.get("role") == "seller" and need not in ("homes",):
            data["needs_human"] = True
            return L.pick(SELLER, lang)
        if need == "spam":
            return ""
        ctx = conv.get("context") or {}
        if quiet_topic(text, ctx.get("slug"), ctx.get("came_from"), (u or {}).get("about")):
            data["needs_human"] = True
            data.setdefault("questions", []).append(text[:200])
            return L.pick(QUIET, lang)
        if LOAN.search(text) and need in ("question", "other", None):
            return L.pick(LOAN_TEXT, lang)
        planned = await self._planned(conv, text, lang, action)
        if planned is not None:
            return planned
        ctx = conv.get("context") or {}
        if need in ("question", "other", None) and ctx.get("kind") != "listing":
            groundings = await self._topic_groundings(conv, text)
            for g in groundings:  # the post they came from first, then our other posts on it: the first that answers
                said = await adapters.facts_reply(text, g, lang, self.llm, self._history(conv), self._checks(conv))
                if said and getattr(g, "loose", False) and not (conv.get("context") or {}).get("kind"):
                    found = g.found
                    conv["context"] = {**found, "came_from": (conv.get("context") or {}).get("came_from") or found["came_from"]}
                if said:
                    return self._grounded_text(conv, g, said, True)
            # none answered: the rules' answer when it is sure, else plainly that a person will answer. A guide that only shares words
            # with the message is no subject of the chat: its rules' answer is its title (seen 2026-12-05), so it never answers by rule,
            # and a buyer saying what they want ('I want to buy', '2 BHK in Upper Kharadi') goes on to the buyer conversation, not to
            # a person: only a question or an ask for what a person sends is handed over
            own = [g for g in groundings if not getattr(g, "loose", False)]
            asks = (need == "question" or adapters.asks_something(text)) and not adapters.states_requirement(text)
            if own:
                r = await adapters.grounded_answer(text, own[0], self.llm, self._history(conv), self._checks(conv))
                if r.confident:
                    return self._grounded_text(conv, own[0], r.text, True, text)
                if asks:
                    return self._not_answered(conv, own[0], text)
            elif asks and adapters.asks_for_materials(text):
                # A document request with no matching source still needs a team follow-up; normal questions continue through the answer planner.
                return self._not_answered(conv, groundings[0] if groundings else None, text)
        return await self._buyer_answer(conv, text, lang)

    async def _written(self, conv: dict, text: str, lang: str) -> Optional[str]:
        """The AI's reply when the owner's switch is on (writer.py); None and the rules below answer."""
        if PAGE_ASK.search(text) or not await writer.takes(self, conv, text):   # the site's own pre-filled words stay with the rules
            return None
        ctx = conv.get("context") or {}
        if quiet_topic(text, ctx.get("slug"), ctx.get("came_from"), None):
            return None
        booked = appointments.turn(conv, text, lang, self.now())   # our visit reminder or "how was it?": its own answers
        if booked is not None:
            return await self._with_pin(conv, booked, lang)
        written = await writer.turn(self, conv, text, lang)
        if written is not None:
            conv.pop("awaiting_project_need", None)
        return written

    async def _from_page(self, conv: dict) -> None:
        """The project page they wrote from stands for what they want until they say otherwise (2026-12-05: a buyer from a Kamshet
        project's page was asked to pick Kharadi, Upper Kharadi or Wagholi): its area and name fill the chat's, and the chat knows
        the page, as the website chat does."""
        ctx = conv.get("context") or {}
        p = await adapters.project_page_brief(self.db, ctx.get("slug") or "")
        if not p:
            return
        ctx["title"], ctx["locality"] = p["name"], p.get("area")
        data = conv["data"]
        data["project"] = p["name"]
        data["page"] = {"kind": "project", "name": p["name"], "locality": p.get("area"), "site": "house", "use": p.get("use")}
        if p.get("area"):
            data["area_hint"] = p["area"]
            if not data.get("locality") or data.get("locality_src") in ("page", "history", "listing", "project"):
                data["locality"], data["locality_src"] = p["area"], "page"

    async def _with_pin(self, conv: dict, reply: str, lang: str) -> str:
        """A visit just booked goes with the project's map pin, so the buyer has the way there with the time (visit_flow `_send_pin`)."""
        if not conv.pop("_send_pin", False):
            return reply
        line = await sales.send_pin(self, conv, lang)
        return f"{reply}\n{line}" if line else reply

    def _planning(self) -> bool:
        return self.channel == "whatsapp" and bool(getattr(getattr(self, "cfg", None), "turn_planner", False))

    async def _planned(self, conv: dict, text: str, lang: str, action: Optional[str]) -> Optional[str]:
        """The turn the model planned, for the plans the rules carry out themselves: a visit booked, our number given, a person
        asked to answer. "answer" lets this turn answer without the next fixed question; "ask" (or no plan) goes on as before."""
        if action == "visit" and not project_asks.asks_possession(text):
            return await self._with_pin(conv, visit_flow.start(conv, text, lang, self.now(), self.channel), lang)
        if action == "number":
            data = conv["data"]
            data["needs_human"] = True
            data.setdefault("questions", []).append(f"Asked for our contact number ({text[:60]}): please call them")
            conv.setdefault("tasks", []).append({"kind": "handoff", "text": text[:60],
                                                 "note": "WhatsApp bot: they asked for our contact number, please call them"})
            return intents.our_number_reply(lang)
        if action == "handoff" and not adapters.states_requirement(text):
            g = await adapters.grounding_for(self.db, conv.get("context"), None)
            return self._not_answered(conv, g, text)
        if action == "answer":
            conv["data"]["no_ask"] = True   # chat/agent.py: this turn answers and asks nothing (the questions wait)
        return None

    @staticmethod
    def _checks(conv: dict) -> list:
        """How this turn's written replies were checked (knowledge/review.py), kept on the bot's message by _finish."""
        return conv.setdefault("_checks", [])

    @staticmethod
    def _take_check(conv: dict) -> dict:
        """{"check": {status, why}} for the message being sent: the last look decides, since an answer held from one source may be
        given from the next. {} when no reply was written by the model."""
        checks = conv.pop("_checks", None)
        return {"check": checks[-1]} if checks else {}

    @staticmethod
    def _history(conv: dict) -> str:
        return "\n".join(f"{'Person' if x['role'] == 'user' else 'Us'}: {x['text'][:300]}" for x in (conv.get("messages") or [])[-8:])

    async def _understand(self, conv: dict, text: str) -> Optional[dict]:
        if self.llm is None or not hasattr(self.llm, "json"):
            return None
        ctx = conv.get("context") or {}
        history = "\n".join(f"{'Person' if x['role'] == 'user' else 'Us'}: {x['text'][:300]}" for x in (conv.get("messages") or [])[-8:])
        system = UNDERSTAND + PLAN.format(actions=list(ACTIONS)) if self._planning() else UNDERSTAND
        try:
            u = await self.llm.json(system, f"WHERE THEY CAME FROM: {ctx.get('came_from') or 'they wrote to us directly'}\n"
                                                f"WHAT WE KNOW: {conv.get('role') or 'nothing yet'}\nCONVERSATION:\n{history or '(first message)'}\n\n"
                                                f"MESSAGE:\n{text[:1000]}")
        except Exception as e:
            log.info("dm: understand failed: %s", self._clean(type(e).__name__))
            return None
        if not isinstance(u, dict) or u.get("who") not in WHO or u.get("need") not in NEEDS:
            return None
        if u.get("action") not in ACTIONS:
            u.pop("action", None)
        conv["last_understood"] = {k: u.get(k) for k in ("who", "need", "about", "action")}
        return u

    async def _topic_groundings(self, conv: dict, text: str) -> list:
        """What a question may be answered from, best first: the post or link they came from, a project they name, our guide post on it."""
        ctx = conv.get("context") or {}
        out, seen = [], set()
        if ctx.get("kind") in ("calendar", "post", "project", "register"):
            g = await adapters.grounding_for(self.db, ctx, None)
            if g is not None:
                out.append(g)
                seen.update(x for x in (ctx.get("ref"), ctx.get("slug")) if x)
        earlier = " ".join(x["text"] for x in (conv.get("messages") or [])[-4:] if x["role"] == "user")
        project = await adapters.project_for(self.db, text)
        # A project-page/register chat has a specific source. If it cannot answer,
        # do not fill the gap with an unrelated guide post.
        guide = None if ctx.get("kind") == "register" else await adapters.guide_for(self.db, text, earlier, exclude=seen)
        for found in (project, guide):
            if found and found["ref"] not in seen and found.get("slug") not in seen:
                g = await adapters.grounding_for(self.db, found, None)
                if g is not None:
                    g.loose = found is not project   # a guide that only shares words with the question: never its link unasked
                    seen.update(x for x in (found["ref"], found.get("slug")) if x)
                    out.append(g)
                    if not ctx.get("kind") and not g.loose:   # a loose guide becomes the chat's subject only once it answers
                        conv["context"] = ctx = {**found, "came_from": ctx.get("came_from") or found["came_from"]}
                    g.found = found
        return out

    async def _post_card(self, conv: dict, lang: str) -> Optional[str]:
        """The price lines of the post behind the code, its page, and who sends the floor plans; None for a post without prices (a guide),
        which the normal answer handles. Once per code per chat."""
        ctx = conv.get("context") or {}
        g = await adapters.grounding_for(self.db, ctx, None)
        lines = card_facts(g.facts) if g is not None else []
        title = (ctx.get("title") or "").strip()
        for other in await adapters.listing_posts_groundings(self.db, ctx):   # a reel's caption has one price; its listing post has them all
            more = card_facts(other.facts)
            if sum("₹" in x for x in more) > sum("₹" in x for x in lines) or \
                    (more and getattr(other, "subject", "").endswith("-listing") and sum("₹" in x for x in more) == sum("₹" in x for x in lines)):
                g, lines, title = other, more, ""   # the listing post's own headline leads, not the reel's hook
        if not lines:
            return None
        out = [title] if title and not lines[0].startswith(title[:24]) else []
        out += [lines[0]] + [ln if ln.startswith("•") else f"• {ln}" for ln in lines[1:]]
        page = g.links.get("page") if isinstance(g.links, dict) else ""
        if page:
            out.append(L.pick(CARD_PAGE, lang, page=page))
            conv["page_sent"] = True
        out.append(L.pick(CARD_PLANS, lang))
        data = conv["data"]
        data["needs_human"] = True   # the team is told to send the floor plans (WhatsApp service: whatsapp_needs_you)
        data.setdefault("questions", []).append(f"Send the floor plans of {title or 'this project'}"[:200])
        out.append(L.pick(CARD_END, lang))
        conv.setdefault("cards", []).append(ctx["code"])
        return "\n".join(out)

    def _grounded_text(self, conv: dict, g, reply: str, confident: bool, question: str = "") -> str:
        """An answer from a post's, project's or guide's facts, in the person's language; one we could not answer tells the team."""
        data = conv["data"]
        if not confident:
            data["needs_human"] = True
            data.setdefault("questions", []).append(question[:200])
        page = g.links.get("page") if isinstance(g.links, dict) else ""
        if page and page not in reply and not conv.get("page_sent"):
            conv["page_sent"] = True   # the page link once per chat
            return f"{reply}\n{page}"
        return reply

    def _not_answered(self, conv: dict, g, question: str) -> str:
        """A question no fact of ours answers: the team is told (needs_human, and on WhatsApp a follow-up on the lead), and the person
        is told a person answers. The page goes with it only when it is the page of what this chat is about, never a guide's that
        merely shared a word with the question."""
        data = conv["data"]
        data["needs_human"] = True
        data.setdefault("questions", []).append(question[:200])
        lang = conv.get("language") or adapters.detect_language(question)   # the chat's own language, as every other reply
        if self.channel == "whatsapp":
            conv.setdefault("tasks", []).append({"kind": "handoff", "text": question[:200]})
            said = L.pick(PERSON_WILL_ANSWER, lang)
        else:
            said = L.pick(NOT_IN_POST, lang)
        page = g.links.get("page") if g is not None and isinstance(g.links, dict) else ""
        if page and not getattr(g, "loose", False) and not conv.get("page_sent") and page not in said:
            conv["page_sent"] = True
            return f"{said}\n{page}"
        return said

    async def _agent_answer(self, conv: dict, text: str) -> str:
        g = adapters.agents_grounding()
        lang = adapters.detect_language(text)
        out = await adapters.facts_reply(text, g, lang, self.llm, self._history(conv), self._checks(conv))
        confident = bool(out)
        if not out:
            r = await adapters.grounded_answer(text, g, self.llm, self._history(conv), self._checks(conv))
            out, confident = r.text, r.confident
        if not conv.get("trial_sent") and adapters.trial_url():
            conv["trial_sent"] = True
            out = f"{out}\n\n{L.pick(self.trial_line or TRIAL_LINE, lang, url=adapters.trial_url())}"
        if not confident:
            conv["data"]["needs_human"] = True
        return out

    async def _buyer_answer(self, conv: dict, text: str, lang: str) -> str:
        data = conv["data"]
        before = await adapters.carry_from_website(self.db, conv)   # the lead with this number: what they told us and read on the website
        if before and lang == "en" and not conv.get("messages"):
            conv["language"] = lang = before
        data["localise"], data["lang"] = True, lang   # the model writes in their language, not English to be translated
        ctx = conv.get("context") or {}
        gone = ""
        if ctx.get("listing_id") and not ctx.get("listing_read"):
            ctx["listing_read"] = True
            state = await adapters.listing_state(self.db, ctx["listing_id"])
            if state.get("tx") and not data.get("tx"):
                data["tx"] = state["tx"]
            if state.get("locality") and not data.get("locality"):
                data["locality"], data["locality_src"] = state["locality"], "listing"
            if state.get("bhk") and not data.get("bhk"):
                data["bhk"], data["bhk_src"] = float(state["bhk"]), "listing"
            if not state.get("live"):
                gone = L.pick(GONE, lang, title=ctx.get("title") or "")
                await adapters.prefill_from_title(data, ctx.get("title") or "")
        grounding = await adapters.grounding_for(self.db, conv.get("context"), data.get("locality"))
        if grounding is not None and getattr(grounding, "locality", None) and not data.get("locality") and ctx.get("kind") in ("project", "register"):
            data["locality"], data["locality_src"] = grounding.locality, "project"
        # what the buyer mind looked up and checked for this lead (price range, what to tell them): the reply may say it
        found = await adapters.brief_facts(self.db, conv.get("lead_id"))
        if found:
            data["checked_for_them"] = found
        else:
            data.pop("checked_for_them", None)
        try:
            t = await adapters.chat_turn(data, text, self.llm, grounding, finder=await adapters.homes_finder(self.db, conv.get("agent_id")),
                                        history=conv.get("messages") or [])
            if data.get("callback_requested") and not data.get("callback_task_saved"):
                when = data.get("call_time")   # never asked (owner, 29 Dec 2026): only a time they gave themselves
                conv.setdefault("tasks", []).append({"kind": "callback", "when": when,
                                                      "text": f"Call buyer at their requested time: {when}"[:200] if when else "Call back"})
                data["callback_task_saved"] = True
        finally:
            data.pop("no_ask", None)
            said = data.pop("reply_check", None)
            if said:
                self._checks(conv).append(said)
        # the homes sit between what we found and what we ask next, as on the website; the links are never translated
        parts = [await self._say(t.reply, lang), adapters.card_lines(t.cards), await self._say(t.follow_up, lang) if t.follow_up else ""]
        reply = _once("\n".join(p for p in [gone] + parts if p))
        # every project that fits what they told us, as the site's finder link: once for each new ask (2026-10-30)
        line = finder_line(data, adapters.site_url(), lang, await adapters.places_with_pages(self.db))
        if line and data.get("finder_sent") != line:
            data["finder_sent"] = line
            reply = f"{reply}\n\n{line}"
        if t.link and adapters.site_url():   # the home plan: no buttons here, so its link goes in the message
            reply = f"{reply}\n\n{t.link['label']}: {adapters.site_url()}{t.link['url']}"
        opts = L.options_line([q for q in t.quick if q and "whatsapp" not in q.lower()], lang)
        return f"{reply}\n{opts}" if opts else reply

    async def _say(self, body: str, lang: str) -> str:
        reply, english_left = L.localise_fixed(body, lang)
        if english_left and self.llm is not None:
            translated = await adapters.translate(body, lang, self.llm)
            if translated != body:
                reply = translated
        return reply
