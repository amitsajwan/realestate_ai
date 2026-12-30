"""Has the buyer asked to register their interest in a project? (tracking/eoi.py keeps it; owner, 30 Dec 2026.)

Only words that say so plainly count. "Hi, I am interested in <project>" is what our own WhatsApp buttons fill in, and a bare
"interested" answers our offers, so neither is one. A question about it ("is the EOI amount refundable?") is a question, answered
as any other."""
import re

from . import phrases

ASKS = re.compile(
    r"\bexpression\s+of\s+interest\b|\bexpress(?:ing)?\s+(?:my\s+|our\s+|an?\s+)?interest\b|"
    r"\b(?:register|record|note|submit|give)(?:ing)?\s+(?:my\s+|our\s+|an?\s+)?(?:expression\s+of\s+)?interest\b|"
    r"\b(?:my\s+)?interest\s+(?:register|registration|note)\b|\bEOI\b|^\W*(?:register\s+)?interest\W*$|"
    r"इंटरेस्ट\s+(?:रजिस्टर|दर्ज|नोंद)|रुचि\s+दर्ज|इंटरेस्ट\s+द्यायचा", re.I)
NOT_AN_ASK = re.compile(
    r"\?|\b(?:what|how|why|when|amount|fee|charges?|cheque|check|refund\w*|money|pay|paid|token|cancel\w*|don'?t|do\s+not|not|no|nahi|nako)\b|"
    r"क्या|कितना|काय|किती|नहीं|नको", re.I)


def asks(text: str) -> bool:
    t = " ".join((text or "").split())
    if not t:
        return False
    if phrases.is_quick(t, "interest"):
        return True
    return len(t.split()) <= 14 and bool(ASKS.search(t)) and not NOT_AN_ASK.search(t)
