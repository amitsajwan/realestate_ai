# MahaRERA land sheets: open space, land and roads from the registration page (2026-12-16; steps 1-3 BUILT, not deployed; step 4 waits for sheets)

Labels: **LIVE** = running in production, **BUILT** = in the code, not deployed, **TARGET** = to build.

## 1. Why

An outside "project intelligence" proposal (pasted by the owner, 2026-12-16) asked for open space, density, approach roads and
the builder's record on every project page. Most of it already runs (docs/plan/avasetu-intelligence.md). The missing piece is
the land itself: MahaRERA's registration page holds, for every registration,

| Label on the page | What we keep |
|---|---|
| Total Land Area of Approved Layout (Sq. Mts.) | `layout_sqm` |
| Land Area for Project Applied for this Registration (Sq. Mts) | `land_sqm` |
| Permissible Built-up Area | `permissible_sqm` |
| Sanctioned Built-up Area of the Project applied for Registration | `sanctioned_sqm` |
| Aggregate area (in sq. mts) of recreational open space as per Layout / DP Remarks | `open_space_sqm` |
| Full Name of the Planning Authority | `authority` |
| Boundaries East / West / South / North ("15.00 M wide road, CG-10") | `roads: [{side, width_m}]` |
| Building Details (towers, sanctioned homes, lived-in floors) | `buildings: {towers, homes, floors_max}` |

These are the regulator's figures, filed by the promoter, so they rank above anything `webfacts` reads from websites
(`land_acres`, `open_space_pct`). Godrej Ivara (PR1260002502426), read by hand on 2026-12-16: 52,105 m² of land, 5,322 m² of
recreational open space (10.2%, the legal minimum for a layout this size), 2,792 homes, so **1.9 m² of open space per home** and
**217 homes per acre**; roads 15 m on the east and 6 m on the west. The percentage hardly varies (most layouts file the minimum);
open space per home and homes per acre do, which is what a buyer compares.

## 2. The captcha, and how we read the page

The land section loads only after a captcha. The captcha is drawn and checked in the browser; on a match the page signs in with
a shared public-view account written into its script, and the land endpoint (`getProjectLandHeaderDetails`) answers 401 without
that sign-in. Calling the sign-in from our server, or solving the captcha by code, would get around MahaRERA's gate: we do
neither (owner told 2026-12-16). The figures rarely change after registration, so a person reading each page once is enough:

1. **Worklist (code), "what to read next and why"** (owner 2026-12-16: "MCP should be able to tell which projects we should
   work on next"). `GET /newsroom/insights/maharera-sheets`: the top `TOP = 300` hot registrations of projects with possession
   from `AI_FROM` (2027), every registration of such a project together (an older phase too: whole-project land needs them
   all). Order: a sheet MahaRERA re-certified since we read it; then by pages given stars per read: an area with `TARGET`
   (= `COMPARE_MIN` + 1 = 9) projects read (the page gets its own stars at once), an area one short (9 pages at once), two short,
   ...; areas the list cannot bring to 9 last, by hot score. Each item carries `why` in words; `areas` lists each area's
   projects read, those left in the list and whether its stars are on. `GET .../maharera-sheets/{regno}` (`maharera_sheet_get`)
   shows a sheet and what its page now says (land, roads, how it compares).
   **Batches by area** (owner, 2026-12-16: "captcha is time consuming"): say an area ("kharadi") and the assistant asks `maharera_sheet_next {place, limit 30}`, opens all 30 pages as tabs, every captcha is passed (below), then it saves every tab. `place` takes every hot project in that area, not only the top 300; the next "kharadi" gives the next ones. A sheet read 3 months ago comes back on the list (`REREAD_AFTER`). **Who passes the captcha** (owner, 2026-12-19: "Complete captcha yourself", "Let's change the rules, we are avasetu"): the owner types it, or the assistant completes it in its browser only after the owner allows that one check on the assistant's captcha card. Never by code, and never through MahaRERA's sign-in.
2. **Capture (a person and Claude in Chrome).** The owner says "do the next 20". Claude opens each MahaRERA page in the owner's
   Chrome; **the captcha is passed** by the person, or by Claude after the owner allows that check on its captcha card (since 2026-12-19); Claude takes the page's text and calls
   `maharera_sheet_save {regno, text}`. About 15 seconds a project: 300 in about an hour, over a few sittings.
3. **Parse and check (code, no model; rule 7).** `areastats.landsheet.parse`: the page must carry the registration number asked
   for, else nothing is saved ("not this project's page, or the captcha was not passed"). Each figure is read by its label.
   Checks: land > 0, open space and layout no smaller than sense allows (open space < land, land <= layout + 1%), the homes
   within 10% of the register's `units_total`; a figure that fails is left out and the reason kept in `problems`. When the
   layout covers more land than this registration, the saved `open_space_sqm` remains the layout figure and
   `open_space_phase_sqm` is its share for this registration. The page and comparisons use the phase share. Zero built-up
   figures mean unknown. The village is kept as a location source, but cannot move a page by itself; Kesnand counts as Wagholi.
   Complainants' names on the page are never kept.
4. **Store.** `maharera_sheets` (areastats is the only writer), `_id` = registration number. Land data and page text stay in
   this collection: every project page loads all ~13k register records (docs reference: register load cost), and reads sheets
   separately. The parsed village is also copied to the register record so `placecheck` can use it without a per-registration
   sheet join. The bounded page text is kept for parser regression tests with complaint details redacted; other stored fields
   include `captured_at`, `captured_by`, `url`, `certificate_at` (the record's latest certificate date when captured) and
   `problems`.
5. **Figures (code).** `landsheet.figures`: open space % of the registration's land, open space per home (m² and sq ft), homes
   per acre, built-up over land. Definitions in `app/core/definitions.py` (and `shared/` once the site says them).
6. **Project scope (rule 11).** A page for several registrations adds land and homes over the registrations that have a sheet,
   and counts an open-space figure once per layout (phases of one layout often repeat the same layout figure: same
   `layout_sqm` and `open_space_sqm` = one layout). The parts of one layout never add up to more than the layout:
   phases that each file the whole layout as their own land are counted as the layout once (2026-12-26). Registrations on the same
  survey numbers never add up to more than their largest layout (a layout revised between phases is filed as two figures), and
  a phase that filed its own share of the open space is counted as filed, not pro-rated a second time, also when every phase did
  so in the same proportion to its land (2026-12-26). A layout that covers all the
   registrations' land is the one the page names, and an open-space figure already counted in full is not added again. Figures are shown for the whole project only when every registration has a
   sheet; otherwise for the named registration.
7. **Re-capture.** `refresh.details` keeps `latestCertificateGenerationDate` as `maharera_certificate_at`. A certificate newer
   than the sheet's `certificate_at` (a correction or extension) puts the registration back on the worklist.
   A sheet saved before the register knew any date (`certificate_at` empty) is compared with the day it was read instead, so a
   date learnt later but issued on or before that day does not ask for another read (2026-12-26: it listed read pages again).

## 3. On the page (after the first sheets)

- `project_page` reads the sheets for its registrations in one query and sends `maharera_land`; where it has a figure, the web's
  `land_acres` and `open_space_pct` are dropped (MahaRERA wins, as webfacts already promises).
- `cautions.py` takes density from the sheet first, the web second.
- Beside the area: only once `AREA_MIN = 8` projects in that area have sheets, the area's median open space per home and homes
  per acre. Never "good" or "bad": the figures and the median.
- Wording states the source and date: "Recreational open space 5,322 m² (10% of the land, 1.9 m² a home), as filed on MahaRERA,
  read 16 Dec 2026".

## 4. Complaints and extensions: read automatically, public counts shown

Both are open without the captcha:
- **Extensions:** `getProjectPreviousExtensionDetails` gives every date move since registration (original, revised, reason).
  It backfills `completion_history`, which starts in October 2026.
- **Complaints:** the complaint service's `getComplaintByProjectId` gives each complaint's number, type, date and status
  ("Order Approved", "Bench Assigned", "Roznama Approved"). What a complaint is about is not open (its details and orders need
  the sign-in). Stored on the register record as numbers, dates and statuses, **no names**.

**Owner review, 2026-12-17:** show aggregate complaint counts and statuses on project pages. Never show complainant names,
contacts, complaint text or orders: those are not read from the open endpoint. Counts are scoped to the registration unless every
registration in the project was read. The litigation endpoint still requires sign-in and is not read by this service.

**Facts from the kept page (owner, 2026-12-26: "Let's do stuff we can build", with what is stored, no second reading).**
`areastats/sheetfacts.FACTS` is the list: one entry per fact, with where it is in the page's text and how it is checked
(`read`) and how a page says it (`show`). A new fact is an entry there and its tests: it is read off the text of the sheets
already saved, and the site draws it with its date and MahaRERA link (`sheet_facts`, `SheetFacts`). A fact with no `show` is
kept and not shown.

- **Court cases** (owner: "let's have court cases also"): the count and whether MahaRERA says ongoing or closed; no names,
  court or case numbers, no judgement. A count only where every case is there (the page's table, or a note that is nothing
  but the list); otherwise only that MahaRERA lists litigation. "Declares no litigation" only when every registration of the
  page was read and says No; a registration never read says nothing. One case filed under several registrations counts once.
- **Financial encumbrance**: kept, not shown.

**Figures that cannot be true (2026-12-26)** are held back from the page, never replaced (`sheetchecks.impossible`,
`landview.project_land`): built-up area over 10 times the land, or over 400 homes an acre (the land is a footprint: no land,
open space or density is shown, for the whole project when any one part is so), and open space over half the land. They are
listed on Studio's Health ("MahaRERA figures") and in `maharera_sheet_get` (`held`).

## 5. Order

Step 1 BUILT 2026-12-16: `areastats/landsheet.py` (tests: `tests/modules/areastats/test_landsheet.py` on Godrej Ivara's page,
with the complainants' names replaced), `GET`/`POST /newsroom/insights/maharera-sheets`, the assistant tools on the PC and the
remote connector, and `maharera_certificate_at` kept by `refresh.details`. Nothing is shown on a page yet.


1. `landsheet.py` (parse, checks, figures, store, worklist) with tests on Godrej Ivara's page; the two owner routes; the
   assistant tools (`allowlist.py`, the remote description, `tools/studio-mcp/server.py`).
2. Extensions and complaint counts in `refresh.details` (open endpoints, stored; aggregate counts shown without names or complaint text).
3. The page: `maharera_land` in the project view, the cautions density, the frontend section; `seo-system.md` in the same commit.
4. The area medians once 8 projects in an area have sheets.

## 6. Not doing

- Solving or skipping the captcha by code, or using the shared sign-in from our server.
- Reading the layout or building-plan PDFs (behind the same sign-in) or measuring open space from them.
- Construction quality, water supply, fire safety: no source we can read; the report's "what we could not check" says so.
- Ratings in words ("good open space", "risky") or an overall score. The owner asked for stars (2026-12-16, "we will do stars
  based on what we think"); they are built as positions, not opinions: section 7.

## 7. How it compares: stars by rule (owner, 2026-12-16)

"How it compares with other <place> projects" is the first block of a project page's MahaRERA record. Each row is one figure and
the project's place among the other projects in the same place (Pune place, else locality), each project counted once:

| Row | Figure | Better |
|---|---|---|
| Open space a home | recreational open space / homes, from the land sheets | more |
| Room | homes an acre, from the land sheets | fewer |
| Date kept | months the filed date moved since registration (net of MahaRERA's 2026 order) | fewer |
| Selling pace | share of homes booked a year since registration (at least `PACE_MIN_MONTHS`); under `COMPARE_MIN_HOMES` = 20 homes the count alone, "Too few homes to compare" | faster |
| Builder's record | share of the builder's Pune projects that kept their date (`delivery`) | more |

Stars = the fifth it falls in (`areastats/stars.py`: top fifth 5, bottom fifth 1; ties share the better place). Under
`COMPARE_MIN` = 8 others with the figure: "Not enough projects to compare yet", never 0 stars; a block with no row compared is
hidden and the older "Beside other <place> projects" stays. The figure and a count ("More than 14 of 22 other ...") are the
text; the stars are a picture beside them. No stars for price, quality, legal or water, no overall star, none for offices or
finished projects, and the same rule for projects we sell. The rule is written once on /about#how-we-compare. Stars and area
medians change when other projects change, so they never move a page's sitemap date; the nightly remake refreshes them.
Not structured data: Google's self-serving reviews policy forbids rating markup on our own pages.

Step 2 BUILT the same day: extensions (every date move since registration) and complaints (number, date, status, no names)
read by `refresh.details` from the open endpoints, at most `EXTRAS_PER_STEP` records a step. Aggregate complaint counts and
statuses are shown on project pages; names and complaint text remain private. Step 3 BUILT: `landview.py` (sheets cached a minute, project scope, roads, medians),
the project view's `maharera_land`, `roads`, `compare_stars`, the page blocks, `land_sheet_at` in `page_updated`.

## 8. Reading desk and sheet checks (2026-12-19; BUILT, desk OFF until `MAHARERA_DESK=on`, not deployed)

A person still passes every captcha in their own browser, on MahaRERA's own page. We never solve it by code, never show it from our
server and never call MahaRERA's sign-in (section 6 stands). What is code now:

- **Checks on what a page says** (`areastats/sheetchecks.py`, read by `landsheet.parse`): a sheet carries `flags` and, beside the
  old `problems`, a plain sentence for each. `footprint_land` (over 400 homes an acre: the land is the towers' footprint, so no
  density or open-space share), `abeyance` (status abeyance, lapsed, deregistered, revoked), `commercial` (project type, or a PC
  number), `same_land_as` (another registration of the same project filed exactly these figures), `map_point_zero` and
  `map_point_far` (the map point is dropped). `abeyance`, `commercial` and `same_land_as` keep the project's open-space and room
  rows off "How it compares" (they say "no figure"); a flag a page reads moves the page's date like any other sheet change.
- **Read from the page:** the planning authority also when the page has no "Full Name" line (PMRDA), the village only when the
  value is a name (a plot text that mentions a village is not one), and the status, project type and MahaRERA's map point
  (`lat`, `lon`; the location finder will use them).
- **Reading the saved pages again:** `scripts/maharera_reparse.py` (dry run; `--apply` saves). The kept page text is never changed,
  so any later parser fix can be applied to every sheet without a captcha. A sheet keeps its capture time; a page's date moves only
  when what it shows changed.
- **The day's list** (`areastats/reads.py`, collection `maharera_reads`): `MAHARERA_READS_PER_DAY` (100) registrations from
  `worklist`, a claim per person that lapses after 2 hours, each result kept (saved, refused with its reason, skipped), and a stop
  after 3 refusals in a row for a person to look at. It fills itself when the desk asks for today's list; no background loop.
  Routes beside the sheet routes in `seo/router.py` (owner only): `GET /insights/maharera-reads/today`, `POST .../claim`,
  `.../skip`, `.../release`; the existing sheet save now records its result on the list.
- **What a re-read found different** (`areastats/sheetchanges.py`, collection `maharera_sheet_changes`): homes, towers, land, layout,
  open space and built-up area, saved only when a figure read both times moved; a move over 5% of a figure, or any change in homes,
  is `big`. Owner route `GET /insights/maharera-changes` (`big_only=true`). Turning a big change into a tracker or story draft is
  not wired: a person makes it from the list (rule 6).
- **Health:** a "MahaRERA desk" row (`admin/health.desk_row`, read from `reads.summary`): warns when nothing was read for 3 days while
  the list waits, or when over a fifth of the last 3 days' pages were refused; not an alarm (it is a person's work).
- **Floor plans by what they show** (`photoquality/checks.plan_like`, used by `profile.pictures`; `PLAN_DETECT=off` to stop): a
  picture the file name calls a photo that is white paper with long straight walls and no colour goes to the plans. Tested on
  drawn pictures only, not on Suyog's real plans: look at the first project round's plans before trusting it.
- **Not built yet:** the Studio desk screen, the browser extension (needs a scoped device key, not Studio's cookie), looking up a page
  address for registrations that have none (Alapshree Kothrud), the location finder, and the nightly photo audit with its list.
- **Rollback:** `MAHARERA_DESK=off` stops the list filling; sheets already saved stay. The re-parse is undone by running the older
  parser again over the same kept text.
