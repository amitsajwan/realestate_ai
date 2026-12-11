# The site from above: a satellite view on project pages (2026-11-16; step 2 LIVE 2026-11-19; steps 3-4 BUILT 2026-11-20, by hand, 4 projects)

Owner, 2026-11-16: "can we get live images of project, like satellite images", then "let's add satellite, create a plan and
developers will follow". Nothing here is built yet. Each step is marked code or owner, and steps are in the order to build them.

Background: [seo-system.md](seo-system.md) section 11 (2026-11-16: a median project page's own text is a third of it; two pages
in three have no checked position), [project-pages.md](project-pages.md) (the location section and the street map picture),
[location-checks.md](location-checks.md) (how a position is checked).

## What we can and cannot have

| Source | How old | Detail | Cost | May we keep the picture? | Use |
|---|---|---|---|---|---|
| Google satellite, shown through Maps Embed | 6 months to 3 years | sharp: the plot, roads, neighbours | free with a browser key | no: shown from Google only, never downloaded | step 2 |
| Sentinel-2 (Copernicus, public) | a pass about every 5 days | coarse, 10 m a pixel: a tower is a few pixels | free | yes, with its credit line | step 3, a trial first |
| Planet, Maxar and other paid imagery | days to weeks | sharp | contracts per area | by licence | not doing |

- Nothing sharp is live. For a project being built, Google's picture often shows bare land. The page must say so, with no date
  we cannot prove: Maps Embed gives no capture date.
- What only we can have is **the same site over time** (Sentinel-2): land cleared, a footprint appearing. That is a dated
  reading of our own, the kind section 8b of seo-system.md says a portal cannot copy. Whether 10 m shows anything a buyer
  understands is not known: step 3 starts with five projects and the owner looks at the pictures.
- For Google ranking the gain is indirect: a real view on pages that have no picture, and one more thing on the page that is
  this project's alone. It is not a ranking signal by itself.

## Rules

- **Only at a checked position.** A satellite view is shown only where `pages.own_position` is true (the project's own Google
  pin, passed by the places check), the same rule as the nearby list. An area's or a pincode's centre shows somebody else's
  land: no view. The wrong plot is worse than no picture.
- **Google's imagery is never downloaded, stored, drawn on or used in a reel or post.** Embed only, with Google's own credit
  as it renders. The server's `google_maps_api_key` never reaches the browser: the embed uses its own key (step 2).
- **Sentinel pictures carry their credit** ("Contains modified Copernicus Sentinel data <year>") on the picture and in the
  caption, and their capture date. A cloudy pass is not shown.
- **Never throw a reading away** (seo-system.md section 9): each Sentinel picture kept is appended, dated, beside the earlier ones.
- No sentence about construction progress is written from a picture by a model. A statement such as "building visible since
  <month>" is made only by code from a measured change, and only after step 3's trial shows the measure is right.
- Config comes from the settings objects, the loop step has its own on/off setting, off until its key is set, and a row on
  Admin → Health if it can fail quietly (CLAUDE.md rule 5, seo-upkeep section 3).
- Before a paid or keyed service is switched on, read its price and terms on the provider's own page and write the date read
  into section 8a of seo-system.md. The figures in the table above are from memory, not from such a read.

## The plan, in order

### 1. More pages with a checked position (code, written 2026-11-16, not yet released)

Nothing below works without a pin, and 26 of 40 sampled pages had none. Cause found: `propertyfacts/pin.py` asked Google Maps
for the registered name and refused a place whose name lacked the tower's code ("Kumar Primeview G2" against "Kumar Primeview").

- `pin.sold_as` cuts the tower, wing and phase labels from the end of a registered name; `pin.also_known` adds the names the
  register knows (`mappins.names_for`, passed in through `wiring.py`); `Pins.find` judges the first search's places against all
  of them and asks once more under the first other name. Pincode, distance and "not a shop or office" checks are unchanged.
- A "not found" kept before the change is asked again on the project's next enrichment round, once.
- Cost: at most one more Text Search per project not found, per 30 days.
- Tests: `tests/modules/propertyfacts/test_pin.py`, and one in `tests/modules/areastats/test_enrich.py`.
- After release, count pages with `map` set on Admin → Health (or from the page check) a week later; write the before and
  after into seo-system.md section 11. Target: more than half of the project pages in search.

### 2. "Map / Satellite" on the location section (BUILT 2026-11-16)

Owner's part done 2026-11-16 (key `avasetu-maps-embed`, GitHub variable `NEXT_PUBLIC_MAPS_EMBED_KEY`). The switch still did not
show until 2026-11-19: `frontend/Dockerfile` had no `ARG` for the key, so the build dropped it. Any new `NEXT_PUBLIC_*` setting
needs its `ARG` and `ENV` there as well as in images.yml.

| Part | What | Where |
|---|---|---|
| Owner | In the Google Cloud project the site uses: enable **Maps Embed API**; create a second API key restricted to HTTP referrers `https://avasetu.in/*` and to Maps Embed API only. Add it as `NEXT_PUBLIC_MAPS_EMBED_KEY` with `deploy/gcp/keys.ps1` | Google Cloud console, `deploy/gcp/.env` |
| ~~Code~~ BUILT | In `LocationSection`, when `p.map` is set and the key is present, two buttons above the map: **Map** (today's OpenStreetMap embed, the default) and **Satellite** (`https://www.google.com/maps/embed/v1/view?key=…&center=<lat>,<lon>&zoom=17&maptype=satellite`). The satellite frame is created on the first tap, not before: no request to Google and no cost to page speed for a reader who never asks | `frontend/components/site/LocationMapSwitch.tsx` |
| ~~Code~~ BUILT | Under the satellite frame: "Google's satellite picture of the checked position. It can be months or years old, so a site being built may look emptier than it is today." | same |
| ~~Code~~ BUILT | No key, or no checked position: the section renders exactly as today | same |
| ~~Code~~ BUILT | No frame-source rule exists today (none in `next.config` or `deploy/gcp/`, read 2026-11-16), so nothing to allow. If one is added later it must list `www.google.com` | — |
| ~~Tests~~ BUILT | jest: with a pin and a key the switch is there and the satellite frame is absent until tapped; without a pin or without a key there is no switch; the note is shown with the frame | `frontend/__tests__/site/location-map-switch.test.tsx` |

Not in this step: the satellite picture as the hero image or the social card. Those would need a stored picture, which
Google's terms do not give us.

### 3 and 4, as built (2026-11-20): measured, said in code, on four project pages

Owner, 2026-11-20: "use ai to sharpen the images", "3 projects each for our main areas", "can we write some text ... how
building or construction happened over time", then "lets go for it, the best". Trial on 9 large projects in Kharadi, Upper
Kharadi and Wagholi; owner decided yes.

- **Sharpening is not generative.** A generative upscaler would draw towers that are not there. `areastats.pictures.enhance`:
  one colour stretch over all of a place's pictures (`stretch_for`), slight gamma and colour, optional 2x Lanczos, unsharp
  mask. Used by the area script, the `area_pictures` loop and the project script. The page says "nothing is drawn in".
- **The measure** (`areastats/sitepics.py`): one January to March pass a year since 2021 (same sun angle, least cloud); per
  10 m pixel inside 100 m of the pin, Copernicus classes built / bare / green / other from NDBI, NDVI and visible colour, and
  drops cloud by its scene classification. **Haze**: thin winter smog is not in that classification and reads as concrete
  (2026-01-05: AOT 0.6, every project 20 to 30 points "more built"); of up to 8 cloud-free passes the least hazy is used, none
  over AOT 0.4. Colour alone (no infrared) was tried first and was too noisy to write from.
- **The sentence** (`sitepics.story`): code only. Claims a change of 15 points or more; "began to spread by" only from the
  year the rise holds every later year; says "within 100 m of the map pin" and, under it, that the circle takes in
  neighbouring plots and sees ground cover, not floors. Tests: `tests/modules/areastats/test_sitepics.py`.
- **Files, not a store yet**: `backend/scripts/project_from_above.py <slug> ...` writes `frontend/public/from-above/
  <slug>-<year>.webp` and `<slug>.json`; the page reads them (`lib/site/fromAbove.ts`) and shows "<name> from above, 2021
  to 2026" under the location section with ImageObject data, only while the checked pin is within 50 m of where the
  pictures were taken. jest: `__tests__/site/from-above.test.tsx`.
- **On the site**: Yashwin Enchante (4% to 53%), Kohinoor Riverdale (cleared 2023-24, 0% to 22%), VTP Flamante (cleared
  2023-24, 3% to 19%), The Strand (15% to 41%). **Held back**: Palladio (pin on a junction in built-up streets; the new
  towers are outside the circle), My Home Upper Kharadi and Gera 343 Crest (numbers rise but the pictures do not show it
  plainly), Rohan Abhilasha 4 (its pin is on the finished earlier phases: a wrong pin, and no screen corrects a project pin
  yet; `propertyfacts/pin.py` finds them).
- **Next**: a daily pass (`enrich.add_daily`, step 4 above) only for projects of 300+ homes with a Google pin, after a check
  on 20 more sites including finished ones (they must say nothing). Until then, re-run the script by hand each February.

### Timelapse: month by month (2026-11-20)

Owner, 2026-11-20: "images per quarter would have been good.. and a video, with images changing on right side, showing
landscape changing". Costs nothing: a project's ~45 months are a few hundred small Process API requests, inside the free
Copernicus quota.

- **Months**: one pass a dry month, October to May, since Jan 2021 (`sitepics.dry_months`). June to September is left out:
  under cloud on nearly every pass, and the clear ones are green with rain. Per month, of the 4 least cloudy passes, the
  least hazy whose whole 600 m picture shows no cloud (`sitepics.frame_clear`, `clearest_frame`). About 40 months a project.
- **No numbers on months.** The monthly picture carries its date only; the season changes plant cover month to month. The
  measured shares and the sentence stay with the same-season yearly passes above.
- **Drawn in code** (`calendar/site_timelapse.py`): key frames (one a month, the date and a timeline ticking), short
  cross-fades, then the measured sentence held 3.5 s. Two shapes: a 960x540 silent loop for the page (text left, ground
  right, about 1 MB) and a 1080x1920 reel with the brand music (text above, ground below, under 29 s). Tests:
  `tests/modules/calendar/test_site_timelapse.py`.
- **Made by hand**: `project_from_above.py --timelapse <slug> ... [--reels DIR] [--cache DIR]` writes `<slug>.mp4` and its
  poster `<slug>.webp` beside the yearly pictures and records `"video"` in `<slug>.json`; with `--reels`, the reel and its
  code-written caption. The page plays the loop (muted, looping) only once it is near the screen, with VideoObject data.
- **The credit line** "Contains modified Copernicus Sentinel data <years>" is the Copernicus licence's condition for
  using the pictures; it stays, small, on the page, in the video and in the post.

### The video, second look (2026-11-20)

Owner on the first: "too fast and repetition", "is text readable", "with every image change we need interpretation", "minor
image enhancement". Now: one picture a dry season (Oct-Dec, Jan-Mar, Apr-May; `sitepics.by_season`, a year's measured pass
kept), about 17 since 2021, each held about 1.5 s with a 0.5 s fade; square 720 px for the page with the date (58 px) and a
line (32 px) across the top of the picture, readable on a phone; the words switch halfway through a fade, never overlap.
Each line comes from the yearly measure (`sitepics.captions`: "Measured: 22% roofs and concrete" on a year's own pass,
else "Plants and open ground", "Ground being cleared", "Cleared ground, little built yet", "Roofs and concrete
spreading"), not from a model looking at a 10 m picture, which would guess. `pictures.even_out` moves each picture's
brightness and colour towards the set's average so haze does not flicker; linear per channel, nothing added. On the page
the video plays once, stops on the sentence, and has controls to replay. Videos of the first look are made again
(`fromabove.VIDEO_VERSION`). Sharper pictures would need paid satellites (3 m and finer); Google's sharp view is the
Map/Satellite switch, today's only.

### The look that went live: monthly medians, season lines by Gemini (2026-11-20, LIVE)

Decided with the owner by looking, on 15 sites (sheets in docs/content/from-above/: check-core, check-more-1/2,
enhance-ai-trial, llm-pack-*, gemini-v2-lines, sample-yashwin.mp4):

- **What the satellite can and cannot tell.** All bands for 5 sites, 6 years: plants it tells well (near-infrared); "roofs
  and concrete" it does not: a cleared site's pale dry ground reads as concrete and finished towers read dark (Yashwin
  "75% built" while being built, 53% once finished). No percentage is said anywhere.
- **Pictures: the median of every clear pass**, a request a dry month (`MONTH_EVALSCRIPT`: true colour, infrared, passes
  per pixel). Over 15 sites single passes gave 4 false "plants cleared"; the median none. Seasons and each year's picture
  are medians of the months, made here. About 45 requests a project, then a few a season.
- **Sharper by classic means** (`pictures.classic`: Lanczos, CLAHE, unsharp). Tried and refused: an AI upscaler (EDSR, no
  gain) and Gemini's image model, which drew sheds and blue roofs that are not in the data.
- **The ring is 100 m around the pin**, the ground the words cover.
- **Words: Gemini, given everything** (owner: "send all details we have"): every MahaRERA registration behind the page
  with its dates, homes and buildings, every season's picture and each year's infrared, all in one call
  (`fromabove.describe`, gemini-3.8-flash first). A line a season, a summary, a pin check. Every line goes through
  `checked` (no floors, slabs, progress, rapid, rising, taller, planned...; at most 18 words); a failed line falls back to
  the code's (plants on the ground / being cleared / ground cleared), a failed summary to `sitepics.sentence`. A pin
  Gemini calls doubtful (buildings standing before the first registration: Rohan Abhilasha 4) hides the section. Trial
  v2 on 4 sites matched what we saw; about Rs 2 a project.
- **No Gemini, no publishing.** A busy Gemini (503) is asked again after 90 s; still nothing, the pass stops for the day
  and says so (`MARK.stopped`). Studio > Admin > Health "Site from above" goes red after 2 days and the system watch alerts.
- **Two Copernicus accounts** (owner's choice): `COPERNICUS_CLIENT_ID_2`/`_SECRET_2`; when one refuses for quota the pass
  carries on with the next, and stops only when all are spent. Parallel runs split pages by `in_shard`.
- **Video**: a picture a month dissolving into the next (~0.5 s each), the date and the season's line large over the
  picture, the summary at the end, plays once on the page with controls.
- **On the page**: right after the prices, with a "Watch the site from space" link in the hero; the newest six season lines
  as page text (earlier ones fold away), the yearly row, then today's sharper view through Google's own satellite embed.
- **For search** (the selling point): the season lines are the VideoObject's transcript, /video-sitemap.xml lists every
  video (robots.txt names it), and /projects/from-space lists every project with its timeline (linked from /projects and
  from each section).
- **Watch pages** `/projects/<slug>/from-space`: the video first, then the summary and every season line. Google shows a
  video result only from a page where the video is the main thing; the video sitemap and the hub point here, the project
  page's section links to it ("Open the full timeline"). Owner's part: submit video-sitemap.xml in Search Console.

### Kept, growing, and new launches (2026-11-20)

Owner: "why we decreased images, more is better??", "for new launches we can have current satellites, and we grow with
project", "we are saving the images?? we can reuse??".

- **Kept**: every pass read (its cloud, haze and circle shares) in `uploads/from_above/<regno>/reads.json` with the last
  day searched, and every month's true-colour picture as fetched in `raw/<day>.png` (about 2 MB a project; 13 GB free on
  2026-11-20). A later look searches only passes after `searched_to`, reads only days not read, fetches only pictures not
  kept (`fromabove.read_new`, `picture`): about 10 requests instead of about 150. A new video style or a slider through
  every month costs nothing. A pin moved over 50 m starts afresh.
- **Growing**: a page with pictures is looked at again every 85 days (`REDO_DAYS`), so each season adds a picture; a page
  with no change every 120 (`REDO_NONE_DAYS`).
- **Why a season per picture in the video**: more pictures in the same length flash by (the first version), and 41 at a
  readable pace would run past a minute; at 10 m consecutive months look alike but for the season's green. Every month is
  kept for a slider a buyer drives (next).
- **New launches** (registered in the last 548 days, `fromabove.new_launch`) show their ground from the first season even
  with no change measured: `sitepics.baseline` says when it registered and that a picture is added each season, no claim
  of building. The captions still come from the measure.

### On every page that qualifies: the daily pass (2026-11-20)

Owner, 2026-11-20: "lets get it for all pages". `areastats/fromabove.py`, a once-a-day pass inside the enrichment loop
(`enrich.add_daily("site from above")`, wired in `wiring.py`, which also passes in the video drawer
`calendar.site_timelapse.page_video`). On by itself wherever the Copernicus keys are set.

- **Which pages**: a checked Google pin of its own (`pages.own_position`), 300+ homes across the project's registrations,
  not finished. 232 on 2026-11-20 (33 in our 8 areas). Our areas first, then by hot score. Redone after 330 days, or at
  once when the pin moves more than 50 m.
- **Cost**: one class map a pass over the whole 600 m square serves both the month's cloud check and the year's measure;
  then the true-colour pictures. About 130 requests a project, about the same when nothing changed (the class maps are
  most of it). No project starts once 2,000 are spent that day (`REQUESTS_PER_DAY`; the free account gives 30,000 requests a month, not 10,000 as first read, owner's dashboard 2026-11-20; superseded by the AWS source, below); a started one may run 200 past it
  (`OVERRUN`) so its requests are not wasted. About two projects a day, about 8,000 of the free 10,000 requests a month:
  the first round of 232 takes about four months. A quota refusal (HTTP 402/403/429) ends the day. First live round
  2026-11-20: 229 due, the first (no change) took 129 requests.
- **Stored** as `from_above` on the register record (`{lat, lon, at, story, where, credit, frames, video}`, or
  `{none: true}` when there is no change of 15 points); files under `uploads/from_above/<regno>/` (`<year>.webp`,
  `months.mp4`, `months.webp`). `areastats/fromabove_view.py` turns it into the page's `from_above` (URLs only, only
  within 50 m of the page's pin); the site reads it with `lib/site/fromAbove.ts fromRecord`. The four hand-made projects'
  files in `public/from-above/` take precedence on their pages.
- **Faster**: Copernicus grants extended quotas on request; the same Sentinel-2 pictures are also on AWS open data with no
  quota (needs an image library on the server).
- Tests: `tests/modules/areastats/test_fromabove.py`, `__tests__/site/from-above.test.tsx`.

### Today first, then how it got there (2026-11-20, LIVE)

Owner: "you show live google satellite view, that is it: start with it and end with it". Google's picture cannot go inside our
video or be its thumbnail (rule above), so the page does it: the section opens with Google's live satellite view (embed), then
"How it got here, month by month" plays our video. The watch page /projects/<slug>/from-space keeps the video first (Google's
condition for a video result) with the live view under it. The video now ends on the newest pass alone, "Now <month>", with
nothing but the ring and the credit over it (`site_timelapse.page_keys`), and that frame is the poster. Videos drawn before
(VIDEO_VERSION < 4) are drawn again by the daily pass from the kept months and the stored lines: no request, no Gemini.

### Google first, the timeline as proof (2026-11-21)

Owner, with an outside note: "keep the Copernicus imagery on the page, but stop treating it as a primary visual feature;
demote it to a secondary verification badge below the clear Google Maps view", "analyse current satellite view to provide
current update", and "remember the possession date: after 5 years why check from 2021".

- **Order on the project page** (`ProjectFromAbove.tsx`): "<name> from above, today"; Google's satellite embed; the latest
  reading (the newest season's line, its season and the day of the last look, then "Registered with MahaRERA <month> ·
  possession filed for <month>", the possession through `possessionLabel`, the whole project's); the summary; the three
  seasons before. Then a closed badge, "Construction proof from space: <from> to <to>, Copernicus Sentinel-2"
  (`FromAboveProof.tsx`): opening it makes the video and the yearly row (neither is in the page before, so nothing
  downloads), and holds the earlier season lines, the method and the links.
- **For search nothing is lost**: every season line is in the server HTML (the earlier ones inside the badge), and the
  ImageObject and VideoObject data with the transcript stay. The watch page `/projects/<slug>/from-space`, the hub and the
  video sitemap are unchanged.
- **"Current update"**: from the newest Sentinel season, not from Google's picture. Google's imagery may only be shown through
  its embed (Rules above: never downloaded or read), and it carries no date: it can be older than our newest pass. The
  caption under it says so.
- **The window**: a timeline starts in January of the year before the project's first registration, the earliest across the
  page and the registrations behind it (`fromabove.registered`, `first_year`): one look at the ground before work could
  start. It starts earlier only when that would leave fewer than three January to March seasons, the yearly row's minimum
  (`window`), so a new launch still shows. A look reads two spare years before the window, not every month since 2021 (fewer
  Copernicus requests). The record keeps `registered`; the page shows it.
- **Looks made before**: VIDEO_VERSION 5 makes the daily redraw cut each to its window from the kept pictures, with the
  stored lines (no request, no Gemini): yearly row, season lines, video and credit years. Its summary stays as written until
  the next look (85 days), and may still name an earlier year.
- Tests: `test_fromabove.py` (window, new launch, redraw cut), `__tests__/site/from-above.test.tsx` (order, closed badge
  downloads nothing, latest reading with registration and possession, every line in the page).

### The video in the open while the project is being built (2026-11-21)

Owner, on seeing the video hidden in the badge: show it. On a project still being built (`!p.finished`) the video sits in
the open right under the latest reading, before the summary: the latest line says where the ground is now, the video shows
how it got there. The badge then holds only the yearly row, the earlier lines and the method. A finished project keeps the
video in the badge as before. The video still loads only when it nears the screen (`FromAboveVideo`), so the open place
costs no download for a reader who stops at the prices. Test: `from-above.test.tsx` (open under the latest reading, drawn
once).

### One picture a season in the video (2026-11-21)

Owner: neighbouring months "look same, don't matter much". A video drawn from now shows one picture a season (the median of
its months, the picture the season's line was written from), dated by its season ("Jan-Mar 2024"), for projects and areas
alike: about 15 pictures where there were 40-odd. The video record keeps `months` (clear months behind it) and adds
`seasons` (pictures in it); the pages say "season by season, N seasons" for these and "month by month" for a video drawn
before (`videoPace`). Owner: "don't change existing videos, their turn will come later": no version bump, so a video is
drawn the new way at its project's next look (each season) or redraw, never all at once for this.

### No "Little change" lines (2026-11-21)

Owner, on Kharadi's area section: 23 seasons of "Little change." "don't make sense ... I see green going down and construction
happening" (its measured green fell from 28% in 2021 to 18% in 2026). Gemini was told to compare each season with the one
before, where change is too slow to see; 38% of all project season lines said the same (80 of 205 pages, half or more).
- Gemini now compares each season with the same season a year before, and leaves a season with nothing new empty ("");
  "Little change" and "No change" are named only as forbidden (projects and areas).
- A line saying nothing changed (`fromabove_view.quiet`) is never shown, on the page, in the transcript or on a video frame,
  and the code's own words do not stand in for an empty season. This hides the stored ones at once, with no new Gemini call.
- Areas: areaspace VERSION 2 looks at both areas again under the new words (their pictures are kept: one Gemini call each).
  Projects keep their lines until their next look (85 days), with the "Little change" ones hidden.
- Areas, second look the same day: Kharadi's lines came right; Upper Kharadi's came back with one line and a summary of
  "minimal visible structural transformation" over pictures where the north and east filled with buildings. So an area's
  answer that sees almost nothing (lines for under a third of its seasons, or a summary saying nothing changed,
  `areaspace.SAYS_NONE`) is asked once more, pointed at the first and last pictures; a summary saying nothing changed is never
  kept (the code's sentence stands, measured from the greenest year when the first was dry: Kharadi 28% in 2021, 18% in 2026).

### From AWS open data (2026-12-11, BUILT)

Owner, 2026-12-11, after a review of a "100% free satellite pipeline" proposal: "AWS move ... go for it", and "last 2022 is
fine for projects if they were started even before". The Copernicus quota was the bottleneck: about two projects a day, the
first round of 232 about four months. The same Sentinel-2 passes are on AWS open data (Element 84's Earth Search) with no
account and no quota.

- **Same pictures, worked out here.** `areastats/earthsearch.py` gives the same answer as the Copernicus month request: it
  reads each pass's cloud classes (SCL) and haze (AOT) first, skips a pass with nothing of the frame clear, reads the four
  colour bands only for the rest, and takes the per-pixel median with numpy, with MONTH_EVALSCRIPT's rules (SCL 0, 1, 3, 8,
  9, 10 and AOT over 0.4 left out; gains 2.5 and 2). The passes call `month()` as before; nothing after it changed.
- **Which collection.** From 2022, `sentinel-2-l2a` (complete over Pune); the reprocessed `sentinel-2-c1-l2a` has one
  pass of January to November 2022. Before 2022 (the areas, from 2019), `c1` first and `sentinel-2-l2a` where it has none
  (c1 has no February 2019). A pass listed twice counts once; a frame on a tile edge is pieced from both tiles.
- **The offset trap.** Each item's `raster:bands` says offset -0.1 and `earthsearch:boa_offset_applied` is often false,
  but compared pass by pass on Kharadi, 2022 to 2026, `sentinel-2-l2a` reads exactly 1000 lower than `c1` on every one:
  its values already have ESA's +1000 taken out. Read as written, 2025 came out a third as bright. The offset is set by
  collection (`c1` -0.1 from baseline 04.00, `sentinel-2-l2a` 0), pinned by `test_earthsearch.py`.
- **Projects from 2022** (`sitepics.FIRST_YEAR`), however long before they registered; `window` never reaches back past
  it. Areas still start in 2019.
- **One timeline, one source.** Kept months and looks record their `source`; months kept from Copernicus are not mixed with
  AWS ones but read again, and a look from the other source is due again (it stays on the page until the new one is made).
  Every existing project and area timeline is remade once, at the switch, within the daily caps.
- **Cost, measured 2026-12-11** from a cloud machine: about 64 MB and 6 seconds a month (five clear passes, the 1024-pixel
  file blocks are the floor whatever the frame), so about 2.3 GB for a project's first look (36 months). Free to read;
  the server's network carries it. `AWS_MONTHS_PER_DAY` = 400 (about 25 GB, under an hour, about 11 first looks): the day's
  Gemini budget (about Rs 2 a project) describes about that many anyway, so the first round takes about three weeks, not
  four months.
- **The switch.** `SENTINEL_SOURCE` = `aws` (default) or `copernicus` (the accounts, two as before). With AWS the pass is on
  without any Copernicus key. When AWS does not answer, the day stops (`stopped.reason` "aws", Studio > Admin > Health
  "Site from above") rather than keep an unread month as a cloudy one, and tries again the next day.
- **New dependency**: `rasterio` (its wheel carries GDAL), imported only inside `earthsearch.rasterio_read`.
- Not changed: the area "then and now" pair (`pictures.py`, `picturesloop.py`) still asks Copernicus.

### Satellite and sharp, side by side (2026-12-11, BUILT)

Owner, 2026-12-11: the Sentinel video "remains distorted", then "see how we use Google and Esri to enhance ours". Blending a
sharp picture into ours was refused: Esri's captures come about once a year and Google's have no date, so a sharpened
2026 frame would show another year's ground. Sample sheets (Godrej Ivara, VJ IndiLife Wakad, Gera's Avive) were approved:
"looks better".

- **On the project section, one picture box** (`FromAboveViewer`, pairs from `lib/site/esriPast.pairUp`; owner 2026-12-11:
  "make satellite full block look good ... you decide best for users"): the latest reading first, then tabs **Sharp**
  (default: Esri's picture nearest the chosen year, dated, ring, with our 10 m picture of that year small in the corner),
  **Google live** (the embed made on the first tap) and **Satellite 10 m** (ours, at most 320 px wide), with year chips
  switching both pictures. Then the video beside the season lines on a laptop. The section went from about 2.8 screens to
  about 1.2. Each sharp picture is used once, closest pairs first, within 12 months; a year with none says so. Without any
  pair, the section is as before (Google first, then the plain sharp pictures).
- The launching-soon corner card steps aside while the picture box is on screen (`data-dock-clear`).
- The sharp pictures are still drawn from Esri's tiles in the reader's browser; nothing is stored or blended.
- Seen on the samples: Gemini's "white structure or shed along the southern ring edge" (Ivara, Jan-Mar 2026) is the site
  sheds in Esri's Apr 2026 picture; and Wakad's ring sits on the highway, so a wrong pin now shows at a glance.
- The from-space video shows at most 320 px wide (60 satellite pixels across look less blurred small).
- Not yet on the area guides.

### Esri's sharp past pictures, on tap (2026-11-21)

Owner, 2026-11-21: "embed esri". Under Google's view on the project section, a **Compare sharp past pictures** button makes
Esri's public World Imagery Wayback viewer in a frame, centred on the checked pin in its swipe mode
(`EsriWaybackOnTap.tsx`, `https://livingatlas.arcgis.com/wayback/#mapCenter=<lon>,<lat>,17&mode=swipe`, the hash read from the
viewer's own code 2026-11-21; it sends no frame-blocking header). Sharp (about 1 m a pixel at level 17), dated per release, with
a list of the releases that changed at this spot: on Kohinoor Riverdale's pin, 2014 against Nov 2026, newest local change
Sep 2026. On a phone the viewer opens in its plain explore view.

- Shown from Esri's viewer with Esri's credits, never stored or read by us (the same rule as Google's). Made on the first tap,
  so a reader who never taps costs no request; the tap is sent as `satellite_open`.
- Only where the section shows, so only at a checked pin.
- The caption says two releases may look the same: Esri does not refresh every spot each release, so no years are promised.
- **Terms not confirmed.** Esri's product terms (E300, read 2026-11-21) say nothing about framing the public Wayback viewer,
  and the World Imagery item's terms page renders by script and could not be read here. Owner: check Esri's World Imagery
  terms of use, or ask Esri; if framing is not allowed, the button becomes a link to the same address.

### Esri's sharp past pictures, year by year (2026-11-21, replaces the framed viewer where looked up)

Owner, 2026-11-21, on the framed viewer: "can we not have screenshot last 3 years. This ui of Wayback is not very user
friendly", then "have esri also ... think seo and user advantage. Don't worry about license if it don't cost".

- **Which pictures** (`areastats/esripast.py`, a daily pass in enrichment): Esri's public metadata service says, for a point
  and a release, when that release's picture of the point was taken (`SRC_DATE2`). The date only moves forward release by
  release, so each change is found with a galloping search over the ~110 releases since 2019: about 58 questions a page, up
  to 30,000 a day (about 500 pages, four at a time), redone monthly. Kept: the newest capture, then about one a year back three and a half
  years, four at most (Kohinoor Riverdale: Nov 2022, Jan 2024, Feb 2025, Apr 2026, about 0.3 m a pixel, Maxar and Vantor).
  Stored as release numbers and dates only (`esri_past` on the record; on `area_from_space` for an area). No picture is
  stored or read by us.
- **Which pages**: every project page with its own checked pin, not only those with a Sentinel timeline (the areas showing
  theirs first, then pages showing their site from space, then our areas' and the hottest), and every area showing its
  ground from space (at its middle).
- **On the page** (`EsriPastPictures.tsx`): a 2 x 2 grid, oldest to newest, each picture drawn in the reader's browser from
  Esri's tile service for its release (three by three tiles, two across, centred on the pin: about 580 m at zoom 17, the
  Sentinel frame's size; an area 1.2 km at zoom 16, since further out the sharp pictures blur to Sentinel's level), with the
  100 m ring on a project. In the from-space section it takes the framed viewer's place; on a page without a timeline it sits
  under the location map; on the area section and the area watch page likewise. Until a page is looked up, the framed
  viewer stays.
- **For search**: the dates are page text ("Sharp satellite pictures taken in Nov 2022, Jan 2024, Feb 2025 and Apr 2026"),
  and each picture's middle tile has an alt naming the place and the month. When the captures shown change (a new Esri
  release with a newer picture), `changed_at` moves and so does the page's sitemap date (`pages.page_updated`).
- **Credit**: Esri's standard wording, "Map image is the intellectual property of Esri and is used herein under license.
  Copyright © <year> Esri and its licensors (imagery: Maxar, Vantor). All rights reserved." (2026-11-21), and a link to Esri's
  viewer ("Compare every release"). The owner
  was ready to drop it; it stays, as it costs nothing and showing the pictures without it is what would get the tiles blocked.
- **Terms**: still not confirmed for a commercial site; the owner accepts that. If Esri ever blocks the tiles,
  the pictures fail to load and the "Compare every release" link still works; remove the section then.



1. A script, not a loop: `backend/scripts/sentinel_trial.py --regno <n>`. For the checked pin, a 1 km square, it asks the
   Copernicus Data Space for the least cloudy true-colour picture of each quarter since the project's registration date, and
   writes them side by side as one PNG with dates and the credit line. Stub `httpx` in its test; no network in tests.
2. Run it for five large projects being built in Kharadi, Upper Kharadi and Wagholi whose registration is 2 or more years old
   (enough passes to show change). The owner looks at the five pictures.
3. **Owner decides.** If a buyer can see the site change: step 4. If it is a blur: mark this step DROPPED here with the five
   pictures' date, and stop. Nothing on the site changes in this step.

### 4. If the trial passes: "Seen from space" on the page (code, about three days)

- A daily step inside the enrichment loop (`add-background-loop` skill is not needed: it is a pass added with
  `enrich.add_daily`, like `locmap`), `areastats/sitepics.py`: for up to N projects a day with a checked pin, being built, the
  hottest first, keep one picture a quarter. Stored as an appended list `site_pictures` = [{path, at, cloud, lat, lon}] on the
  register record (areastats owns it); a pin that moves 50 m starts a new series (`pages.MAP_MOVED`).
- The page shows the first and the newest picture side by side with their months ("Jan 2024" / "Oct 2026"), the credit, and a
  line of method. `ImageObject` data with `contentUrl`, `datePublished` and the credit, so image search can read it.
- For a page with no picture of its own, the newest site picture may replace the street map as the hero (it is ours to store).
- Setting `SITE_PICTURES` (off by default), a Health row "site pictures: newest within 120 days", and a line in the operator guide.
- Tests: fixed `NOW`, fakes for the store, a stubbed tile response; a cloudy pass is skipped; a moved pin starts a new series;
  a reading is appended, never replaced.

## What the owner does

1. Step 2: enable Maps Embed API and create the restricted browser key (10 minutes).
2. Step 3: look at five pictures and say yes or no.

## How we judge it (four weeks after step 2 is live)

- Share of project pages in search with a checked position: above a half (step 1).
- Studio → Leads → visits: readers who tap **Satellite**, and enquiries from those visits against the rest (the tap is sent
  as a tracking event, `satellite_open`).
- Search Console: no fall in the pages' Core Web Vitals (the frame loads on tap, so none is expected).

## Not doing

- Downloading or screenshotting Google, Bing or Esri imagery; paid imagery; drone pictures we do not own.
- A satellite view at an area's centre for a page without its own pin.
- Any model-written sentence about what a picture shows.
- **Project boundary overlay.** MahaRERA gives survey numbers and a text description of what lies on each side, not a shape. A boundary drawn in the wrong place on a money-decision page is the kind of checkable error we have been removing; a wrong boundary is worse than none. It also cannot be drawn on Google's free embedded map — it needs a paid map product or a different satellite source with its own terms. A checked pin on the right plot gives most of the value with none of that risk. If a builder's own layout plan is available for a specific project, a boundary for that project could come later.
