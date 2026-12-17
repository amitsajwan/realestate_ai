# MahaRERA sheet reader and project page fixes (16 Dec 2026)

Verified against `origin/main`, the live site and the saved sheets for P52100023936 (Nivaan Meadows) and P52100015048
(Ravinanda Towers). Do each task as its own commit, with a test that fails before the fix (CLAUDE.md, Definition of done).

## 1. Keep the page text and make the reader correct (do first)
Files: `backend/app/modules/areastats/landsheet.py`, `landview.py`; tests in `backend/tests/modules/areastats/`.
- **Keep the text.** `save()` stores only the figures it reads, so the parsers can't be tested against real pages. Store the
  raw page text in the sheet (`text`, capped at `MAX_TEXT`), and save 5–6 real sheets as test fixtures.
- **Planning authority, buildings and roads are null on every sheet.** `AUTHORITY` and `SECTION_BUILDINGS` expect a line layout
  the browser's copied text doesn't have. Rewrite them against the fixtures.
- **Road widths.** `ROAD` misses "RD", hyphens ("12-Meter-Wide DP Road"), words between the width and "road" ("6.90 M WIDE
  INTERNAL ROAD"), widths in feet (convert ×0.3048), and roads with no width (keep `{side, width_m: None}`).
- **Layout open space on one phase.** Where `layout_sqm > land_sqm`, the phase's open space is
  `open_space_sqm × land_sqm / layout_sqm`. Today the layout's whole figure is divided by one phase (Springshire 47%, Park Eden
  Ph I 41%, Venkatesh Vanaya phases), or dropped when it is ≥ the phase's land (`parse`, lines 134–136; Rohan Yuva B&C, Anshul
  Medora C). Keep the raw figure and add the scaled one; `landview.figures` and `project_land` use the scaled one.
- **0.0 means unknown.** Save `permissible_sqm` and `sanctioned_sqm` of 0 as None.
- **Village.** Read the sheet's village into `village`. Give it to `placecheck` as one more source. Don't move pages by it
  alone, and Kesnand stays under Wagholi (`PART_OF`).
- After deploying, have the owner save the 60 sheets again (`maharera_sheet_next` for kharadi and for wagholi) so they are
  read with the new code.

## 2. Shops are never homes
Files: `landview._homes`, `pages.py` (pace, homes booked line, FAQ).
- Use the residential count for homes per acre and open space per home. MahaRERA's single booked count for mixed-use registrations
  combines homes with shops and offices, so do not describe it as booked homes or use it for residential availability or selling
  pace unless MahaRERA gives a separate residential booking count. The project page now shows a separate combined “units booked”
  count with registration coverage and read date. For Ravinanda Towers it reports 403 homes, 204 shops and offices, and 209
  combined bookings; it does not say how many of the 209 are homes.

## 3. Plotted layouts are plots
- A sheet with sanctioned built-up area of 0 (or None) and fewer than ~20 units an acre, or a register `project_type` of plotted,
  marks the registration as plots. Its page shows plots, not BHK cards. Nivaan Meadows (MahaRERA: plots, 26.46 acres) sells
  "4 BHK from ₹1.29 Cr" today.
- Search descriptions (`meta_description`, written by AI in `enrich.py`) may state acres only from the sheet's `land_acres`, and
  a copy guard drops any other acre figure. Today Nivaan's says 60 against 26.46, and Skylights' says 9.75 against 9.27.

## 4. Small page fixes (frontend)
- **Title price ≠ body price.** Casagrand Caladium: title ₹1.3 Cr, body ₹1.25 Cr. The title uses the body's price formatter.
- **Date row label.** Where MahaRERA's 4-month blanket extension is the whole change (`pages.extension_only`), say "Builder has
  not moved it (MahaRERA added 4 months)", not "Not moved since registration" (`pages._months_text` and the summary chip).
- **Old address served 200.** `/projects/lodha-camelot` returns 200 with a canonical pointing elsewhere: an old slug missing
  from `/public/register/addresses`. In `proxy.ts`, a `/projects/<slug>` that resolves to a page with a different canonical
  answers 308 to it. Point `next.config.js`'s `/agent/avasetu/projects/lodha-camelot` redirect straight to the new address.

## Not bugs: leave as they are
- The sitemap lists only indexable pages, each dated (96 sitemaps, ~2,400 addresses; `/pune/balewadi/schools` and
  `/pune/dhanori/schools` are in). The ~11,000 other project pages carry `noindex` on purpose. Don't add them.
- Old `/projects/<slug>` addresses: 40 of 40 sampled take one 308 hop. "Page with redirect" in Search Console is normal.
- Duplicates are the finder's filtered views and tracking links; canonicals are right, and robots blocks the views.
  `/properties` is blocked on purpose.
- Skylights' 38 months = 42 − the 4-month blanket extension, which the page says. Nivaan shows "moved 48 months".
- Court cases are kept but not shown (owner, 16 Dec). Floor plans go through the form (owner, 11 Dec).
- The reader never reads MahaRERA's pins, and pages don't use them.

## Still to check
Sample-video file paths on pages, own cash against the 80% loan, units missing on Skylights, Evolvus Ph I, Shubh Shagun and
Neco Park Central, Kharadi's "0 m²" middle open space, duplicate pins in `project_pins`, and a "recently updated" block on area
pages (SEO: update `docs/plan/seo-system.md` in the same commit).
