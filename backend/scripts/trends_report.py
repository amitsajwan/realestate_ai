"""Monthly Google Trends read for Pune property searches (docs/plan/search-trends-2026-12.md T10). Read-only; run by hand on the
1st of the month from the owner's PC, never from the server: Google answers datacenter addresses with 429.

  pip install pytrends                                  # for this script only, not in requirements.txt
  cd backend && python scripts/trends_report.py         # prints the tables, writes trends-YYYY-MM.json beside you
  cd backend && python scripts/trends_report.py --out somewhere.json

What it prints, Maharashtra, as multiples of "flats in kharadi" (the anchor every group shares, so groups compare):
  1. our places, "flats in <place>" over 12 months, with the last 3 months against the 3 before (small numbers jump: read the
     multiple first);
  2. the spelling check: the spellings people type for a place beside ours (Hinjewadi, Lohgaon);
  3. topic searches beside the place searches (ring road, Purandar airport, metro, MHADA, RERA);
  4. rising and top related searches over 3 months for each topic.
Then compare the rising ones with Studio > SEO > Gaps (seo_gaps) and the plan's page list. Google limits automated reads: the
script waits between requests, and a 429 midway keeps what it already has.
"""
import argparse
import json
import sys
import time
from datetime import date

GEO = "IN-MH"
ANCHOR = "flats in kharadi"
PLACES = ["flats in baner", "flats in wakad", "flats in hinjewadi", "flats in wagholi", "flats in punawale", "flats in bavdhan",
          "flats in moshi", "flats in hadapsar", "flats in dhanori", "flats in ravet", "flats in lohgaon", "flats in pimple saudagar",
          "flats in kondhwa", "flats in tathawade", "flats in undri", "flats in viman nagar", "flats in balewadi", "flats in charholi"]
SPELLINGS = ["flats in hinjawadi", "flats in hinjewadi", "flats in lohegaon", "flats in lohgaon"]
TOPICS = ["pune ring road", "purandar airport", "mhada lottery pune", "pune metro line 3", "rera pune", "new projects in pune",
          "aqi pune", "malls in pune"]
RELATED = ["flats in pune", "new projects in pune", "pune ring road", "purandar airport", "mhada lottery pune", "pune metro",
           "pmrda", "aqi pune"]
PAUSE_S = 20


def groups(terms):
    """Four terms at a time beside the anchor (Google compares at most five)."""
    for i in range(0, len(terms), 4):
        yield [ANCHOR] + [t for t in terms[i:i + 4] if t != ANCHOR]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=f"trends-{date.today():%Y-%m}.json")
    args = ap.parse_args()
    try:
        from pytrends.request import TrendReq
    except ImportError:
        print("pytrends is not installed: pip install pytrends", file=sys.stderr)
        return 2
    py = TrendReq(hl="en-IN", tz=-330, timeout=(10, 30))
    out = {"read_on": date.today().isoformat(), "geo": GEO, "anchor": ANCHOR, "interest": {}, "related": {}, "errors": []}
    for terms in [*groups(PLACES), *groups(SPELLINGS), *groups(TOPICS)]:
        try:
            py.build_payload(terms, timeframe="today 12-m", geo=GEO)
            df = py.interest_over_time()
            base = df[ANCHOR].mean() or 1
            for t in terms:
                s = df[t]
                out["interest"][t] = {"x_anchor": round(float(s.mean() / base), 2),
                                      "last3m_vs_prev3m": round(float((s[-13:].mean() + 0.1) / (s[-26:-13].mean() + 0.1)), 2)}
        except Exception as e:   # a 429 midway: keep what was read
            out["errors"].append(f"{terms}: {type(e).__name__}: {e}"[:200])
        time.sleep(PAUSE_S)
    for seed in RELATED:
        try:
            py.build_payload([seed], timeframe="today 3-m", geo=GEO)
            rq = py.related_queries().get(seed) or {}
            out["related"][seed] = {k: (v.head(15).to_dict("records") if v is not None else []) for k, v in rq.items()}
        except Exception as e:
            out["errors"].append(f"{seed}: {type(e).__name__}: {e}"[:200])
        time.sleep(PAUSE_S)

    print(f"Google Trends, Maharashtra, read {out['read_on']}: interest as a multiple of '{ANCHOR}'")
    for t, v in sorted(out["interest"].items(), key=lambda kv: -kv[1]["x_anchor"]):
        print(f"  {v['x_anchor']:7.2f}   last 3 months x{v['last3m_vs_prev3m']:<6}  {t}")
    for seed, d in out["related"].items():
        rising = "; ".join(f"{r['query']} ({r['value']})" for r in d.get("rising") or [])
        print(f"\n{seed}\n  rising: {rising or '-'}")
    for e in out["errors"]:
        print("not read:", e, file=sys.stderr)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, default=str)
    print(f"\nwritten: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
