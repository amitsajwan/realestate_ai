"""The agent's note on the project page: what they would tell a buyer about the project, in their own words (owner, 2026-12-21:
"let agent text also show on project page").

A listing's description is mostly our own sentence built from its facts (ai_listing.copywriter: "A 2 BHK Apartment is available
for sale in Kharadi..."), which the project page already says, so the page takes a separate field, `page_note`, that only the
agent writes. It goes on the page by itself, under the agent's name, sentence by sentence: a sentence is left out when it carries
what our pages never print from an outside hand (a phone number, an email or a link, since enquiries come through us; a price,
which the price sheet states once; hype, a prediction, an investment pitch, a value claim or a promise, the copy guards of
platform.guards). The agent sees each left-out sentence and why (`check`). Pure: no I/O.
"""
import re
from typing import Dict, List, Optional

from app.platform import guards

from .claims import INVEST

NOTE_MAX_CHARS = 1200          # what the agent may write
SHOWN_MAX_SENTENCES = 8        # what the page shows of it: a note, not a second page
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
DIGITS = re.compile(r"(?:\d[\s-]?){8,}")   # a number written with spaces or dashes ("98 34 25 64 06")
_SENTENCE = re.compile(r"(?<=[.!?।])\s+")

# (reason the agent reads, its test), first match wins
RULES = (
    ("a phone number or email: buyers reach you through the page's enquiry form",
     lambda s: guards.PHONE.search(s) or DIGITS.search(s) or EMAIL.search(s)),
    ("a link", lambda s: guards.URL.search(s)),
    ("a price: the price table above says it", lambda s: guards.PRICE.search(s)),
    ("a word like best, lowest or dream", lambda s: guards.HYPE.search(s) or guards.CLICKBAIT.search(s)),
    ("an investment or price-rise claim", lambda s: guards.PREDICT.search(s) or INVEST.search(s)),
    ("a value claim (affordable, good deal)", lambda s: guards.VALUE_CLAIM.search(s)),
    ("a promise to the buyer", lambda s: guards.PROMISE.search(s)),
    ("a person's name", lambda s: guards.TITLE_NAME.search(s)),
)


def _sentences(text: str) -> List[List[str]]:
    """Paragraphs of sentences, blank lines kept as the agent's paragraph breaks."""
    paras = [" ".join(p.split()) for p in re.split(r"\n\s*\n|\n", text or "")]
    return [[s.strip() for s in _SENTENCE.split(p) if s.strip()] for p in paras if p]


def check(text: Optional[str]) -> Dict[str, object]:
    """{shown, dropped: [{text, why}]}: what the project page prints of the note, and each sentence left out with the reason."""
    shown_paras: List[str] = []
    dropped: List[dict] = []
    count = 0
    for para in _sentences(guards.tidy(text or "")):
        kept = []
        for s in para:
            why = next((reason for reason, test in RULES if test(s)), None)
            if why is None and count >= SHOWN_MAX_SENTENCES:
                why = f"past the first {SHOWN_MAX_SENTENCES} sentences: keep the note short"
            if why:
                dropped.append({"text": s, "why": why})
                continue
            kept.append(s)
            count += 1
        if kept:
            shown_paras.append(" ".join(kept))
    return {"shown": "\n\n".join(shown_paras) or None, "dropped": dropped}


def shown(listing: Optional[dict]) -> Optional[str]:
    """The part of a listing's note the project page prints, or None."""
    return check((listing or {}).get("page_note"))["shown"]
