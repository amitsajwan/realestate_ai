"""Shared text helpers: copy guards, Indian number formatting, Indian mobile numbers, LLM output clean-up.

Moved unchanged from marketing/facts.py, marketing/polish.py and onboarding/phone.py (MODERNIZATION step 2); their output is
pinned by tests/platform_layer/test_text.py.
"""
import re
from typing import Optional

# ---- copy guards: no hype words, no phone numbers in generated copy -------------------------------------------------
HYPE = re.compile(r"\b(best|guarantee\w*|lowest|cheapest|perfect|dream|unbeatable|no\.? ?1|luxurious)\b", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{9}(?!\d)")

# ---- hashtags: Instagram allows at most 5 per post or reel (since December 2025; it was 30) ---------------------------
IG_MAX_HASHTAGS = 5
_HASHTAG = re.compile(r"#\w+")


def cap_hashtags(text: str, limit: int = IG_MAX_HASHTAGS) -> str:
    """`text` keeping only its first `limit` hashtags; the later ones are removed, and a line left holding nothing is dropped.
    Text within the limit is returned unchanged."""
    if len(_HASHTAG.findall(text or "")) <= limit:
        return text
    seen = 0

    def keep(m: "re.Match") -> str:
        nonlocal seen
        seen += 1
        return m.group(0) if seen <= limit else ""

    out = _HASHTAG.sub(keep, text)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"[ \t]+$", "", out, flags=re.M)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out.strip()

# ---- caption hooks: the first line is what Instagram shows before '... more' -----------------------------------------
HOOK_MAX = 125  # Instagram cuts the caption at about this many characters
# A first line that is only a section label or a greeting wastes the visible part of the caption (the card already carries the label).
_LABEL_ONLY = re.compile(r"^(myth vs\.? fact|fact check|did you know|quick tip|tip of the day|explainer|checklist|poll|"
                         r"sample listing|new listing|just listed|hi|hello|hey|namaste|नमस्ते|नमस्कार)\W*$", re.I)
_GREETING = re.compile(r"^(hi|hello|hey|namaste|नमस्ते|नमस्कार)\b", re.I)


def first_line(caption: str) -> str:
    """The caption's opening line (text before the first line break), stripped."""
    return (caption or "").strip().split("\n", 1)[0].strip()


def hook_problems(caption: str, limit: int = HOOK_MAX) -> list:
    """Why the caption's first line is not a usable hook (empty list = fine): it must fit before Instagram's '... more'
    (<= `limit` characters), have at least 3 words, and not be only a label, an emoji or a greeting."""
    line = first_line(caption)
    out = []
    if len(line) > limit:
        out.append(f"first line is {len(line)} characters (limit {limit})")
    words = [w for w in line.split() if any(c.isalpha() for c in w)]
    if len(words) < 3:
        out.append(f"first line has {len(words)} words (want at least 3)")
    bare = re.sub(r"^[^\wऀ-ॿ]+|[^\wऀ-ॿ]+$", "", line)
    if _LABEL_ONLY.match(bare) or (bare.isupper() and len(words) < 6) or line.rstrip(" \U0001F447⬇️").endswith(":"):
        out.append(f"first line is only a label: '{line}'")
    if _GREETING.match(bare):
        out.append(f"first line opens with a greeting: '{line}'")
    return out


# ---- LLM output clean-up ----------------------------------------------------------------------------------------------
CHATTER = re.compile(r"^(of course|sure|certainly|absolutely|okay|ok|here(?:'s| is| are)|rewritten|below is)\b[^\n]*$", re.I)


def clean_llm_text(out: str) -> str:
    """Drop what chatty models wrap around the answer: code fences, surrounding quotes and 'Here is the rewritten post:' lines."""
    text = (out or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-z]*\n?|```$", "", text).strip()
    lines = text.split("\n")
    while len(lines) > 1 and (CHATTER.match(lines[0].strip()) or not lines[0].strip()):
        lines.pop(0)
    text = "\n".join(lines).strip()
    if len(text) > 1 and text[0] in "\"'“" and text[-1] in "\"'”":
        text = text[1:-1].strip()
    return text


# ---- Indian number formatting ------------------------------------------------------------------------------------------
def model_text(value) -> str:
    """The text in one field of a model's JSON answer. A model sometimes gives a list of sentences where one string was asked for;
    str() of that sent a buyer "['2 chi site visit ...']", brackets and quotes and all (Dec 2026). Anything else is no text."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple)):
        return " ".join(v.strip() for v in value if isinstance(v, str) and v.strip())
    return ""


LAKH = 100_000
CRORE = 10_000_000


def _trim(v: float) -> str:
    return f"{v:.2f}".rstrip("0").rstrip(".")


def money(n: int, rent: bool = False) -> str:
    """8500000 -> '₹85 Lakh', 12500000 -> '₹1.25 Cr', 45000 -> '₹45,000' (+ '/month' for rent)."""
    if n >= CRORE:
        s = f"₹{_trim(n / CRORE)} Cr"
    elif n >= LAKH:
        s = f"₹{_trim(n / LAKH)} Lakh"
    else:
        s = f"₹{n:,}"
    return s + "/month" if rent else s


def sqft(n: int) -> str:
    return f"{n:,} sq ft"


def price_label(price_inr: int, transaction: str = "sale") -> str:
    """8500000 -> "₹85 lakh", 12500000 -> "₹1.25 crore"; rent 25000 -> "₹25,000 a month" (the posts' price words; `money` is
    the cards')."""
    n = int(price_inr)
    if transaction == "rent":
        return f"₹{n:,} a month"
    if n >= 1_00_00_000:
        return f"₹{_two_places(n / 1_00_00_000)} crore"
    if n >= 1_00_000:
        return f"₹{_two_places(n / 1_00_000)} lakh"
    return f"₹{n:,}"


def _two_places(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def bhk_label(b: float) -> str:
    return f"{int(b)} BHK" if float(b).is_integer() else f"{b:g} BHK"


# ---- Indian mobile numbers ---------------------------------------------------------------------------------------------
_INDIAN_MOBILE = re.compile(r"^[6-9]\d{9}$")


def phone_label(raw: str) -> str:
    """'+919921993099' -> '+91 99219 93099'; anything else is returned trimmed."""
    d = re.sub(r"\D", "", raw or "")
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    return f"+91 {d[:5]} {d[5:]}" if len(d) == 10 else (raw or "").strip()


def normalize_indian_mobile(raw: str) -> str:
    """Return the number as +91XXXXXXXXXX or raise ValueError.

    Accepts '+91 98765 43210', '098765-43210', '919876543210', '9876543210'.
    """
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not _INDIAN_MOBILE.match(digits):
        raise ValueError("Enter a valid 10-digit Indian mobile number")
    return f"+91{digits}"


# a number from outside India as buyers type it: with + or 00 and the country code ("+971 50 123 4567"), never +91
_ABROAD = r"(?:\+|(?<!\d)00)[\s-]?(?!91)[1-9](?:[\s().-]{0,2}\d){7,14}(?!\d)"
ABROAD_PHONE = re.compile(_ABROAD)


def normalize_phone(raw: str) -> str:
    """A buyer's number: an Indian mobile as normalize_indian_mobile stores it, or one from abroad as + and its digits, which must be
    written with + or 00 and the country code (without it, ten digits are read as Indian). Raises ValueError otherwise. Buyers abroad
    could reach us only on WhatsApp until 29 Dec 2026, because every form and the chat refused their number."""
    text = (raw or "").strip()
    if ABROAD_PHONE.fullmatch(text):
        return "+" + re.sub(r"\D", "", text).lstrip("0")
    try:
        return normalize_indian_mobile(re.sub(r"^00(?=91)", "", text))
    except ValueError:
        raise ValueError("Enter a valid 10-digit Indian mobile number, or start with + and your country code")


_MADE_UP = re.compile(r"(\d)\1{7}")


def made_up_mobile(number: str) -> bool:
    """A number typed to get past the ask, not to be called: one digit eight times or more in a row (9999999999, 9000000000).
    A real series number like 9800000001 has seven at most."""
    return bool(_MADE_UP.search(re.sub(r"\D", "", number or "")[-10:]))


def greeting_name(name: Optional[str]) -> Optional[str]:
    """The first name to greet someone by, or None to greet them without one ("Namaste", "Thanks"). A name needs two letters or
    more (2026-12-05: profile names like "A" or "." were greeted as "Namaste A ji"); emoji, digits and initials are no names."""
    first = (name or "").strip().split()[0] if (name or "").strip() else ""
    first = first.strip(".,!'-")
    if not re.fullmatch(r"[A-Za-zऀ-ॿ.'-]{2,30}", first or "-"):
        return None
    letters = re.findall(r"[A-Za-zऀ-ॿ]", first)
    return first if len(letters) >= 2 else None


def share_pct(part: float, whole: float) -> int:
    """A share as a whole number, 100 only when it is all of it: 545 of 546 homes rounds to 100, and a card said "100% booked"
    with a home still open (Pristine Allure, 2026-12-27). The site's own rule is frontend lib/site/booked.bookedPct."""
    return 100 if part >= whole else min(99, round(100 * part / whole))


# ---- private words ----------------------------------------------------------------------------------------------------
_WORD = re.compile(r"[0-9A-Za-zऀ-ॿ₹]+")
ECHO_WORDS = 4   # this many words in a row, copied, is a quote


def echoes(text: str, private: list, public: str = "") -> bool:
    """Whether `text` repeats a run of words from any of the `private` texts that `public` does not also hold. A private text of
    three words counts whole."""
    def words(s: str) -> list:
        return [w.lower() for w in _WORD.findall(s or "")]

    said, known = " " + " ".join(words(text)) + " ", " " + " ".join(words(public)) + " "
    for note in private:
        w = words(note)
        n = min(ECHO_WORDS, max(3, len(w)))
        for i in range(len(w) - n + 1):
            run = " " + " ".join(w[i:i + n]) + " "
            if run in said and run not in known:
                return True
    return False
