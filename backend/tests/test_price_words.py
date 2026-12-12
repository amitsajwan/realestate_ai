"""No page says a published price leaves the taxes out (docs/plan/page-facts.md, "Wording follows the data").

Every published price is all inclusive since 2026-12-11 (areastats.prices.public), yet the Wagholi page said "all inclusive" in
its price table and "parking, stamp duty, registration and GST are usually extra" two sections below, and the size and budget
lists said the same in their answers and FAQs: the data changed and nine sentences typed by hand did not. What a price holds is
said with definitions.PRICE_BASIS_NOTE; this test fails on any sentence in the code that says the taxes come on top."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WHERE = [ROOT / "backend" / "app" / "modules", ROOT / "frontend" / "lib", ROOT / "frontend" / "app", ROOT / "frontend" / "components",
         ROOT / "shared"]
TAX = r"(?:GST|stamp duty|taxes)"
OUT = r"(?:usually extra|are extra|come on top|left out|leave out|leaves out|not included|excluding|others add them)"
SAYS_OUT = re.compile(rf"{TAX}[^.;:`'\"\n]{{0,60}}{OUT}|{OUT}[^.;:`'\"\n]{{0,60}}{TAX}", re.I)
# where taxes are worked out from a quoted price, the words are about that calculation, not about a published price
CALCULATES = {"allin.ts", "stampDuty.ts", "prices.py", "CostBreakdown.tsx", "pricing.py", "sheets.py"}


def _sentences():
    for base in WHERE:
        for f in base.rglob("*"):
            if f.suffix not in {".py", ".ts", ".tsx"} or f.name in CALCULATES or "__tests__" in f.parts or "node_modules" in f.parts:
                continue
            for n, line in enumerate(f.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
                if SAYS_OUT.search(line):
                    yield f"{f.relative_to(ROOT)}:{n}: {line.strip()[:160]}"


def test_no_page_sentence_says_a_published_price_leaves_out_the_taxes():
    assert list(_sentences()) == []
