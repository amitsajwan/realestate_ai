# MahaRERA and photo upkeep, built into the system (19 Dec 2026)

Goal: Avasetu runs almost all MahaRERA sheet reading and photo upkeep by itself. A person types each MahaRERA captcha, on
MahaRERA's own page in their own browser, and approves changes to what a page shows. We never solve the captcha by code, show it
from our server, or call MahaRERA's sign-in (maharera-sheets.md section 6). An agent that solves it is an open decision for the
architecture team and is not designed here.

Status labels: LIVE, BUILT (code and tests, not deployed), OFF (built, a switch keeps it off), TARGET (not built).

## How it is built

One shape for every piece: **gather evidence, decide in a pure function, propose, apply through the existing tool, keep an undo.**

- Deciders are plain functions over plain data (`sheetchecks`, `sheetchanges`, `photoquality/checks`, `platform/rotation`): no
  database, clock or network, so each is tested from a case found by hand.
- Writers stay single: `maharera_sheets`, `maharera_reads` and `maharera_sheet_changes` are areastats'; photo changes go only
  through `projectphotos.service` (every change has a `change_id`).
- Reaching up a layer is a callback in `wiring.py`, never an import or an event. Nothing here runs a new background loop yet: the
  desk's list fills when asked for.
- **Rotation, not nightly sweeps.** A project is checked, left for months, and comes back early only when it changed
  (`platform/rotation.pick_due`: never checked, changed since, or older than the interval; the best `budget` by score).

## Status

| Item | Status | Notes |
|---|---|---|
| 1.1 Parser reads authority (PMRDA), village, status, type, map point; flags footprint land, abeyance, commercial, copied phases | BUILT | `sheetchecks.py`, `landsheet.parse`; flagged sheets keep a project off "How it compares" |
| 1.1 Re-read saved pages | BUILT | `scripts/maharera_reparse.py` (dry run; `--apply`) |
| 1.2 Dates row from the extensions history | already BUILT | `pages.completion_moves` merges `maharera_extensions`. The four stale projects are likely a data gap: `refresh.EXTRAS_PER_STEP` reads 15 records a step. Check their `maharera_extensions` first. |
| 1.3 Daily list, claims, 3-refusal stop | OFF (`MAHARERA_DESK=on`) | `reads.py`; 100 a day; a registration with no page address is not discovered yet |
| 1.4 Studio desk screen | TARGET | routes exist (`/insights/maharera-reads/*`, owner only); needs Studio roles (a381e1c5, not pushed) for others |
| 1.5 Reader extension | TARGET | needs a scoped device key (not Studio's cookie); MahaRERA's map point is already in the page text |
| 1.6 What a re-read changed | BUILT | `sheetchanges.py`; list at `/insights/maharera-changes`; tracker drafts are made by a person |
| 1.7 Health row | BUILT | "MahaRERA desk": nothing read for 3 days, or over 20% refused |
| 1.8 Location finder | TARGET | design in the 19 Dec plan; the map point is now kept (`lat`, `lon`) |
| 2.1 Floor plans by what they show | BUILT (`PLAN_DETECT=off` to stop) | pixel test only, tested on drawn pictures, not Suyog's real ones; vision tie-break and a `plan` label in the photo tool are TARGET |
| 2.2 Photo checks | pure checks BUILT; the audit loop and list TARGET | `plan_like`, `has_qr`, `alt_problem`, `names_other`, `too_small`, `printed_text` |
| 2.3 Better photos | TARGET | builder's site only by code: the Places API gives no posts, and Google's terms bar keeping its photos; `builder_maps_post` stays a person's pick |
| 2.4 Photos to fix, 2.5 no-taps mode, Phase 3 | TARGET | |

## Decisions (owner, 19 Dec 2026)

- Vision on **20 projects a night** (new launches, then most homes left, then recent interest), at most one project in the cheap
  pass for each; the cheap checks (OCR, QR, hash, alt text) can cover more. A picture is tagged once (cached by file hash).
- **A project comes back after months**, not nightly: about 120 days, or sooner when its pictures change, it becomes a new launch,
  or its source site changes. A builder site that now redirects elsewhere is checked weekly by domain, not per project.
- OCR for adverts reuses `propertyfacts/listing_posts` (confident words, `PRINTED = 4`): a finding for a person, never a hide.

## Not doing

Solving the captcha by code, OCR or a service; a screen that shows MahaRERA's captcha and sends the answer from our server;
downloading Google users' photos; AI publishing anything.
