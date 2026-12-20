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

Never folded: the status warnings at the top, and "Check before you book" (now open beside the record fold, not inside it).
Open: hero, summary, prices and sizes, floor plans, the form, photos, Location with the road distances.

A saved-copy check without the live site: the same fixture rendered on the step 1 code and on this code and compared word by word
lost none ("Air in November 2026" was the one the first try dropped; the fold's title keeps it). Do the same on three live pages
once this is deployed (the brief's "Done when").

Open links to a folded block: `#how-it-compares` and the section bar's MahaRERA item land on the fold's heading with its summary
showing; a buyer taps to open it (Chrome also opens the fold itself when the link points at something inside it).

## Step 3: the new look (not built)
