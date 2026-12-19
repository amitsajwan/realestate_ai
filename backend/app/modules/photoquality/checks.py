"""What is wrong with a project picture, judged without a model (docs/plan/maharera-photo-upkeep-2026-12-19.md, 2.1 and 2.2).

Pure functions over one picture or one alt text: no database, no network, no clock. Each says what it saw and never changes the
picture; the caller decides whether that means a floor plan, a note for a person or nothing. They are cheap enough to run on every
picture a page shows; the vision model (tagging) is only for what these cannot tell.

  plan_like        a floor plan drawn on white: mostly white, thin dark lines, almost no colour
  has_qr           a QR code is printed on the picture (a builder's advert panel)
  alt_problem      alt text that is empty or reads as a file name ("dw godrej hillside3 pune overview image x810")
  names_other      a text (alt or file address) that names a sibling project and not this one (VJ IndiLife Pashan on Kharadi)
  too_small        too narrow for a page's main picture
  printed_text     how many words are printed on it (a count the caller measured with OCR) reads as an advert
"""
import re
from typing import Iterable, Optional

import cv2
import numpy as np
from PIL import Image

SIDE = 160                    # measured on a copy this big: fast, and thin lines survive
WHITE = 232                   # a pixel whose three channels are all at least this is paper
PLAN_WHITE = 0.55             # a plan drawn on white is more than this white,
PLAN_COLOUR = 0.12            # has less than this of its pixels coloured (a photo or a render is mostly colour),
PLAN_INK = (0.02, 0.35)       # and has some linework (pixels clearly off white; thin walls fade when shrunk), but is not mostly drawn
PLAN_WALLS = 8                # long straight horizontal or vertical strokes: walls. A logo or an icon has two or three at most.
LINES_SIDE = 320              # walls are counted on a copy this big, where a 1-pixel wall is still a stroke
HERO_MIN_WIDTH = 800          # a page's main picture narrower than this looks soft on a phone
PRINTED_WORDS = 4             # confident OCR words at which a picture is an advert (as propertyfacts.listing_posts.PRINTED)


def _small(im: Image.Image) -> np.ndarray:
    im = im.convert("RGB")
    im.thumbnail((SIDE, SIDE))
    return np.asarray(im)


def plan_like(im: Image.Image) -> bool:
    """A line drawing on white: a floor plan, unit plan or site plan. A 3D render or a photo is coloured throughout, and a logo is flat
    (the reader rejects those already), so the test is white paper, little colour and a little dark ink."""
    a = _small(im).astype(int)
    white = float(np.mean((a >= WHITE).all(axis=2)))
    spread = a.max(axis=2) - a.min(axis=2)
    coloured = float(np.mean((spread > 48) & ~(a >= WHITE).all(axis=2)))
    ink = float(np.mean(a.min(axis=2) < 200))
    if not (white >= PLAN_WHITE and coloured <= PLAN_COLOUR and PLAN_INK[0] <= ink <= PLAN_INK[1]):
        return False
    return walls(im) >= PLAN_WALLS


def walls(im: Image.Image) -> int:
    """How many separate long horizontal or vertical strokes of ink the picture has: a plan's walls and room edges. Counted as the
    connected pieces left after keeping only ink that runs straight for an eighth of the picture's side."""
    g = im.convert("L")
    g.thumbnail((LINES_SIDE, LINES_SIDE))
    ink = (np.asarray(g) < 170).astype(np.uint8) * 255
    k = max(12, min(ink.shape) // 8)
    total = 0
    for shape in ((k, 1), (1, k)):
        kept = cv2.morphologyEx(ink, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, shape))
        total += cv2.connectedComponents(kept)[0] - 1
    return total


def has_qr(im: Image.Image) -> bool:
    """A QR code anywhere on the picture. Looked for on the whole picture and on each half, because a small code beside a large render
    is not found on a downscaled whole."""
    rgb = np.asarray(im.convert("RGB"))
    h, w = rgb.shape[:2]
    det = cv2.QRCodeDetector()
    for part in (rgb, rgb[:, : w // 2], rgb[:, w // 2:], rgb[: h // 2], rgb[h // 2:]):
        if min(part.shape[:2]) < 40:
            continue
        try:
            found, _ = det.detect(np.ascontiguousarray(part))
        except cv2.error:
            continue
        if found:
            return True
    return False


_FILE_END = re.compile(r"\.(?:jpe?g|png|webp|avif|gif)\b", re.I)
_SIZE = re.compile(r"\b\d{3,4}\s*x\s*\d{2,4}\b|\bx\d{3,4}\b", re.I)
_MIXED = re.compile(r"\b(?=[a-z0-9]*\d)(?=[a-z0-9]*[a-z])[a-z0-9]{4,}\b", re.I)   # "hillside3", "dsc0042"
_CAMERA = re.compile(r"\b(?:img|dsc|dscn|image|photo|pic|dw|hd)[-_ ]?\d*\b", re.I)


def alt_problem(alt: Optional[str]) -> Optional[str]:
    """'empty' for no alt text, 'file_name' when it reads as one (a size, an extension, or letters mixed with digits beside a camera or
    upload word), else None. A written alt text ("Godrej Hillside 3 towers, artist's impression") passes."""
    text = (alt or "").strip()
    if not text:
        return "empty"
    if _FILE_END.search(text) or _SIZE.search(text):
        return "file_name"
    if _MIXED.search(text) and _CAMERA.search(text):
        return "file_name"
    if "_" in text and " " not in text:
        return "file_name"
    return None


def _tokens(text: str) -> list:
    return re.findall(r"[a-z0-9]+", (text or "").lower())


def names_other(text: str, own: str, others: Iterable[str]) -> Optional[str]:
    """The sibling project `text` names instead of this one, or None. A sibling is named when every word that tells it from this
    project ("Pashan" against "Kharadi") is in the text and none of this project's own telling words are."""
    have, mine = set(_tokens(text)), set(_tokens(own))
    for other in others:
        theirs = set(_tokens(other))
        apart, ours = theirs - mine, mine - theirs
        if apart and apart <= have and not (ours & have):
            return other
    return None


def too_small(width: int, height: int, hero: bool = True) -> bool:
    return bool(hero) and width < HERO_MIN_WIDTH


def printed_text(words: int) -> bool:
    """`words` confident OCR words on a picture: an advert or a price banner, not a render (which reads 0 to 2)."""
    return words >= PRINTED_WORDS
