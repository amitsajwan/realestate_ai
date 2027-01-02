# The shorter phone project page (2026-12-20)

From the build brief "Build brief: shorter phone project page in three steps" (Claude Doc). The project page
(`frontend/components/site/RegisterProjectPage.tsx`) goes from about 20 phone screens to about 8, in three separate pushes to
`main`, a week of numbers between each. Every fact stays in the server HTML; folds are native `<details>`; no new client libraries.

## Step 1: smaller photos and one distance list (BUILT 2026-12-20)

- **Two sizes.** `platform.media.make_small` writes `<name>-small.webp` (640 px) beside any stored picture; `small_url_of` hands the
  page the address only once the file exists. New agent photos get it in `photoquality.store.process_file`, the builder's pictures
  in `areastats.profile` when they are kept, and the `photo_sizes` loop (`projectphotos/sizes.py`, newsroom role) backfills the
  ones kept before. The loop writes files only, so no collection gains a second writer. Owner photos already had a small copy;
  the page now receives it (`projectphotos.public_photos`).
- **Where the photos live** (confirmed 2026-12-20): agent listing photos in `listings.media` (JPEGs in `uploads/images`, enhanced
  copy `-enh.jpg` beside); builder pictures in the project record's `profile.photos[].path` (1,600 px WebP, owned by areastats);
  owner photos in `project_photos` (projectphotos), which had `small_url` already.
- **Page.** Hero, the gallery pictures (`ProfilePictures.Picture`) and the listing carousel (`Gallery`) send
  `src=small_url`, `srcSet="small 640w, full 1600w"`, `sizes`, `width`, `height`. The hero stays `eager` and `fetchPriority=high`;
  the rest are `lazy`. A picture with no small copy yet is sent as before.
- **One distance list.** The commute table moved from Around into Location under the map ("By road, 9 am"). "Nearby" drops what the
  table already names and says "straight line". "Work nearby" is shown only for a project with no road distances. A project with no
  commute research is unchanged.
- **Page speed readings.** `TrackingBeacon.tsx` sends LCP, INP and CLS to GA4 (`gaVital`), only in a production build. That they
  arrive in GA4's reports could not be checked from code: look in GA4 (Reports, Events) before step 1 goes live, and use Search
  Console's Core Web Vitals report beside it.
- **Size baseline for step 3.** `node scripts/page-js-size.mjs` (after `npm run build`): `projects/[slug]` 16 chunks,
  190,361 bytes, 65,927 gzipped, measured at the end of step 1.

## Step 2: folds (BUILT 2026-12-20)

`components/site/Fold.tsx` is a native `<details>` with the heading and a one-line summary (`lib/site/foldSummaries.ts`, which reads
the whole project's counts and dates through `lib/site/register`, rule 11). The content is in the HTML closed or open; no
Disclosure or Accordion library, no script.

| Block | Now |
|---|---|
| MahaRERA record | one fold, "1 registration, first filed 21 Feb 2024, date not moved" |
| How it compares | its own fold, "Selling pace 24% a year; The area's middle is 26%" |
| Around: being built, schools, rent, air, what is changing | a fold each, the count in the summary ("34 projects being built within 2 km") |
| Satellite pictures under the Location map | a fold; a page with the from-above block keeps them inside it as before |
| Sample flat videos and the short project video | one "Video" section |
| FAQ | unchanged, now the last block of the main column |

Never folded: the status warnings at the top, and "Check before you book" (open, and since 2026-12-27 right under "In short").
Open: hero, summary, prices and sizes, floor plans, the form, photos, Location with the road distances.

A saved-copy check without the live site: the same fixture rendered on the step 1 code and on this code and compared word by word
lost none ("Air in November 2026" was the one the first try dropped; the fold's title keeps it). Do the same on three live pages
once this is deployed (the brief's "Done when").

Open links to a folded block: `#how-it-compares` and the section bar's MahaRERA item land on the fold's heading with its summary
showing; a buyer taps to open it (Chrome also opens the fold itself when the link points at something inside it).

## Step 3: the new look (BUILT 2026-12-20)

What changed, all in `frontend/` (no backend change):

- **Hero facts** (2027-01-02, in place of the four tiles): a price box (`price-box`: price all in, the home it is for, whose price and from when,
  EMI, and per sq ft against the area's middle, `chip-sqft`, from the lowest all-in price over its carpet area; absent on plots, shops and
  pages with no size; no area figure beside a saleable or unstated size) and MahaRERA's record as a table (`record-box`: possession, booked).
  On a phone the buttons stay above both. The old "Homes" tile is gone: the
  sizes and carpet range are one line under the name (`hero-sizes`, from the live price sheet), else the phone's key-facts line keeps the sizes.
- **Section bar:** Prices, Photos, Location, MahaRERA, Nearby (added 2026-12-22, the projects within 2 and 5 km), FAQ, in page order; a section the page lacks is not listed (Photos needs photos,
  FAQ needs questions, Prices needs a priced home page).
- **"In short" box:** `ProjectPoints` is a navy card, at most three points, same text, same server render. The dated line sits under the points.
- **Prices on a phone:** the price sheet's table cells are laid out by CSS under `sm` as one row per size (size, carpet and rate on the left, the price
  on the right), a table from `sm` up. One set of cells, so each price is in the HTML once. "Request cost breakup" stays a small link on each row.
- **Photos:** one swipe row (CSS scroll-snap, no script) on a phone, four across on a desktop, "All N photos" for the rest. Every photo is a real `<img>`.
- **Map:** `LocationMapSwitch` shows the street-map picture with "Tap to open the map"; the frame (and the Satellite switch) is created on the tap.

Checks: jest 1341 pass, `npm run build` passes. Page JavaScript for `projects/[slug]` (`node scripts/page-js-size.mjs`): before step 3
190,361 bytes (65,930 gzipped), after 190,653 (66,055 gzipped), **292 bytes (125 gzipped) more**: the tap gate is client code. The
brief's "no bigger" is not met by that much; the gate's code is the only client change.

Not checked from here: the three live pages on a phone and a desktop (Pristine O2 World, Zen Elite, Goel Ganga Asmi): the
price list on the second phone screen and the first desktop screen. Amit looks after the deploy.


## Follow-up after the first look at the live pages (2026-12-20)

Fixed in `frontend/` only (no backend change):

- **Hero photo:** `sizes` is `(max-width: 639px) 100vw, 1600px`, so a desktop takes the 1,600 px copy and only a phone takes the 640 px one
  (the old `40vw` value picked the small copy for a 1x desktop screen and stretched it).
- **Hero line:** the price and possession line shows on every screen size, not only phones.
- **Chat button:** the price column of the phone rows keeps a gutter on the right, so the floating chat button never covers a price.
- **Booked count in "In short":** a stored point that says how many homes are booked is said again from `homesOf(p)` (the whole project's count,
  rule 11), or left out when the page has no count. Pristine O2 World said 548 of 778 in the box and 1,136 of 2,072 in the tile.
- **A price out of line:** a size priced over 1.3 times the middle per sq ft of the others carries "ask the agent to confirm it". The agent's
  price is not changed or hidden: the 3.5 BHK at ₹2.8 Cr above the 4 BHK's ₹2.49 Cr has to be corrected in the agent's listing.
- **Videos:** the sample videos and the project video are one swipe row of narrow players on a phone (two full-height players were two screens).
- **From above:** the film, the story and the season lines fold behind one line ("N seasons from Sentinel-2, ..."); the picture box with its
  year buttons and the latest reading stay open. All of it is in the HTML.

Page JavaScript for `projects/[slug]` is unchanged by these: 190,653 bytes (66,055 gzipped).

## Folds that look like they open, one enquiry block (2026-12-27)

The owner read the folds as "heading and nothing to open": the only sign was a grey arrow at the far right.

- **Fold bar:** `components/site/FoldBar.tsx`, last inside every `<summary>`: "See the full record", then "Hide". `Fold` requires the words
  (`action`). No script: CSS reads the fold's own open state. The area page's closed lists use the same `Fold` with `level={0}` (no heading added).
- **Finding first:** `foldSummaries` says faster than, slower than or as fast as the area's middle project, and whether the date moved.
- **Order:** "Check before you book" under "In short". Similar projects before Price only when every home is booked (`soldOutOf`).
- **Prices:** `PriceBox` is one table (home, size, price) and one fold with each size's breakdown, what a site quoted, the EMI example.
- **One enquiry block:** no "Get the exact price" panel and no "Call me back" above the form. An agent's price sheet keeps its own line.
- **Drive times:** no least width, so the 6 pm column is on the screen at 412 px.
