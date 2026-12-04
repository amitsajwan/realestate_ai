# What Pune searches, and which pages to add for it (2026-12-04, BUILT except T8)

Owner, 2026-12-04: "do fresh, you know the project, Google Trends etc, plan". An earlier Google Trends read was not kept anywhere
we can open, so this one is new. It reads three sources side by side and ends in a short list of page work, in order. Nothing here
is built. [seo-system.md](seo-system.md) stays the one SEO page: when this plan is taken, its rows move there.

Rules this plan keeps: the title hold to 2026-12-15 (`seo/actions.HOLD_UNTIL`); at most 10 new indexable pages a week and 25 new
pages a day into search; never prune an indexed page; no "hot" or "trending" words on a page, only facts with their source; no
effort on finished or 2026-completion projects; sale homes only (we hold no rent, resale or commercial stock).

## 1. The three reads

**A. Search Console, our own searches** (`scripts/demand_report.py` on production, 28 days, 6,376 phrases in `search_demand`).
Almost all our impressions come from people typing **a project's name**, and those pages sit at positions 8 to 10:

| Search | Impressions (28 days before) | Position |
|---|---|---|
| vj indilife wakad | 1,249 (350) | 9.9 |
| nirvana lifecity | 204 (43) | 9.8 |
| avasetu | 192 | 9.1 |
| upper kharadi | 149 (100) | 14.6 |
| m square dreamland | 115 (41) | 10.1 |
| purandar airport latest news | 52 | 4.0 |
| wakad is in pmc or pcmc (+ 2 spellings) | 29 + 18 + 17 | 6.7-11 |
| new projects in wagholi | 29 | 19.1 |
| new projects in kharadi | 21 | 47.6 |
| upcoming projects in kharadi | 19 | 60.7 |
| projects in wakad | 16 | 26.7 |

The general area searches ("new projects in kharadi") are where we are weakest: page 5 and lower.

**B. The weekly gaps report** (`seo_gaps`, 2026-12-02): 211 searches with no page of ours in the top 20, 64 of them with a page
type that fits. The top ones are all Kharadi and Wakad list searches: new projects in kharadi (24), projects in wakad (19),
kharadi new projects (18), upcoming projects in kharadi (15). The rest are autocomplete phrases with no impressions yet (flats /
ready to move / property rates / top / upcoming in each of our areas). The area page growth (`seo_grow`) has made 38 pages.

**C. Google Trends** (Maharashtra, 12 months, pulled 2026-12-04 with pytrends; each number is that search's average interest as
a multiple of "flats in kharadi").

Locality searches ("flats in X"): Kharadi 1.0, Baner 0.84, Wakad 0.72, then a long way down: Hinjewadi 0.34, Punawale 0.16,
Bavdhan 0.16, Moshi 0.15, Hadapsar 0.12, Dhanori 0.11, Wagholi 0.10, Pimple Saudagar 0.08, Lohgaon 0.07, Kondhwa 0.07. Every
other place we tried is near zero. The last-3-months jumps for the small places (Dhanori, Ravet, Moshi) come off near-zero bases
and are noise.

Spelling: "flats in **hinjewadi**" 0.34, "flats in **hinjawadi**" 0.00. "flats in **lohgaon**" 0.07, "flats in lohegaon" 0.01.
People search the other spelling of both places, and our titles use the one nobody types.

Topic searches beside the locality ones (same scale): MHADA lottery Pune **25.9**, flats in Pune 25.1, **Pune ring road 11.9**,
**Purandar airport 8.0**, RERA Pune 5.7, Pune Metro Line 3 5.0, new projects in Pune 2.3, property rates in Pune 0.09.

Rising in the last 3 months (Google's related searches):

| Topic | Rising searches |
|---|---|
| Pune ring road | villages list, latest news, map pdf, the project (top: "ring road pune map") |
| Purandar airport | map, location map (top: news, latest news, location, land acquisition) |
| Pune metro | Line 3 stations list, Line 3 map, Line 3 inauguration, pink line stations and route, timings |
| MHADA lottery Pune | 2026 result, result date, application form date |
| PMRDA | metro, GIS, map (top: zone certificate, DP plan, lottery) |
| Flats in Pune | "no brokerage flats" (a breakout, rentals), new flats (top: rent, for sale, 2/1/3 BHK, resale, ready to move) |

What our pages already get from these topics: the Purandar tracker is at position 2 to 6 for a dozen airport searches; the MHADA
guide at 6 to 10; the ring road tracker has only 6 impressions ("pune ring road status", 9.3); metro searches reach a news story
or an insight, not the Line 3 tracker.

## 2. What it means

1. **The traffic we can win soonest is on pages we already have.** Project pages at position 8-10 for their own names, and the
   trackers for searches 8 to 26 times bigger than any locality search. New list pages come after.
2. **Infrastructure searches are where Pune's volume is**, and we already own durable pages for them (`/news/track/<slug>`). But
   the live trackers say "Pune Ring Road status (17 Nov 2026)", "Purandar airport status (16 Nov 2026)", "Metro Line 3 status
   (4 Nov 2026)", in the weeks Line 3 opened stations and Purandar's construction start was due. Line 3 kept getting reports to
   2026-12-04 while its title stood still. A tracker that looks two to four weeks old loses to a news site.
3. **What people ask about those projects is a list or a map** (villages on the ring road, the airport's location, Line 3's
   stations). That fits our data: we have project pins and area boundaries, so "which projects are near it" is ours alone.
4. **Two spellings cost us Hinjewadi and Lohgaon.**
5. **Kharadi, Baner and Wakad are where locality searches are.** Kharadi and Wakad list pages are in the gaps report on page 3-6.
6. **Not for us:** rent and "no brokerage" (no rent stock), resale, commercial, bank auctions, "property rates" (tiny volume), any
   "best" or "trending" page.

## 3. The plan, in order

| # | Work | Page | Why | New URLs |
|---|---|---|---|---|
| T1 | **Trackers current.** Line 3 had 109 reports attached, the last on 2026-12-04, yet its title still says 4 Nov: find why its status line stopped moving. Ring road (last report 11-17) and Purandar (11-16) got no report since, though Purandar's construction start was due in December: check the attacher is not missing their stories. The title date moves with each real change | `/news/track/pune-ring-road`, `purandar-airport`, `pune-metro-line-3` | the biggest searches we already rank for | 0 |
| T2 | **Ring road villages and map section**: the villages on the alignment from the official notification (named source and date), a map drawn from it, and the projects of ours within 2 km of it | ring road tracker | rising "villages list", "map pdf", top "ring road pune map" | 0 |
| T3 | **Purandar location section**: the site on our location map, road distance from each of our areas, the official land-acquisition figures with dates | Purandar tracker | rising "location map", top "location", "land acquisition" | 0 |
| T4 | **Line 3 stations section**: the 23 stations, open or not with the CMRS date, and the projects within 1 km of each open station (from Google pins) | Line 3 tracker | rising "stations list", "map", "inauguration" | 0 |
| T5 | **Hinjewadi and Lohgaon spellings** in the area page titles and H1 ("Hinjawadi (Hinjewadi)"), alias-aware already in `shared/marketing/localities.ts` | `/projects/area/hinjawadi`, `/lohegaon`, their lists | Trends: the spelling we use has no searches | 0, **after the title hold (12-15)** |
| T6 | **Wakad "PMC or PCMC" answer** in the Wakad page's FAQ, with the official ward source | `/projects/area/wakad`, `/localities/wakad` | 64 impressions at 6.7-11 for one question | 0 |
| T7 | **Kharadi and Wakad "new / upcoming projects"**: point the doctor's target search for those list pages at the gap phrases, and check the new-launches list has the projects registered in the last 6 months first | `/projects/area/kharadi`, `/wakad` and their new-launch lists | top 4 gaps; Kharadi is the most searched locality | 0, after the hold |
| T8 | **Projects near Line 3** as one list page once T4 holds: open stations, the projects within 1 km, homes open and possession, MahaRERA-checked | one new list page | the one new page this read supports; nobody else has the station-to-project join | 1 |
| T9 | **MHADA guide**: the 2026 result date and official result link when MHADA publishes them, nothing more (the MHADA series stays stopped, the bot stays silent on MHADA) | `/guides/mhada-pune-lottery` | rising "2026 result", already position 6-10 | 0 |
| T10 | **A monthly Trends read** by hand: a small script (`scripts/trends_report.py`, pytrends, read-only, prints the tables above) run on the 1st, its rising searches compared with `seo_gaps`; not a loop, because Trends has no official API and limits automated reads | script | keeps this page true each month | 0 |

Watch, no work: Baner (0.84, second most searched; `seo_grow` will add "new projects in baner balewadi" if it passes demand),
Punawale, Moshi and Dhanori (low but rising), PMRDA zone certificate and DP plan (big, but a land question, not a home one).

Not doing: rent or "no brokerage" pages, resale, commercial, "property rates in X" pages, a "best projects" page, any page whose
title says hot or trending.

## 3a. Life around the home: pollution, malls, cinemas, concerts, gold (owner, 2026-12-04)

Our own searches (`search_demand`, every source): no search naming air quality or pollution, none for cinemas or concerts, and
"mall" or "gold" only as parts of project names (Ishaan Mall, Keshar Gold). Google Trends refused this PC (429) for these
topics, so no Trends sizes here; the next monthly read (T10) adds them.

| Topic | Fits a home buyer's question? | Verdict |
|---|---|---|
| **Air quality by area** | yes: "is Wagholi polluted", next to a quarry or a garbage depot | **T11**: a monthly figure on each area guide from the nearest official station (CPCB / MPCB / SAFAR), the station named and its distance, like the satellite medians; no score of our own, no "clean" or "polluted" words |
| **Malls and cinemas** | yes, as "what is near" | **T12**: `movie_theater` beside `shopping_mall` in `propertyfacts/surroundings.GOOGLE_TYPES`, so project pages and area guides list them with distance; a "malls near X" page only if `seo_grow`'s demand gate passes |
| Concerts and events | no: a night out, dated, owned by ticket sites | not doing |
| Gold rate | no: money advice outside homes, a daily-price page is the scaled-content pattern the 10-26 filter punished | not doing |

## 3b. News that reads as ours, kept current, and Google News (owner, 2026-12-04)

Read on the live site 2026-12-04: 47 stories published, 45 of them in the last 21 days. Two kinds.

- **From our records** (MahaRERA date moves, new registrations, the weekly homes count), e.g. "Godrej serene project pushes
  completion to october 2028". These are original: no other outlet has them. Their weak point is the look: the title is in
  lower case ("serene", "october"), every one is laid out the same, and the closing "Our view" is general.
- **Written from a news report**, e.g. "Maha Metro advances Pune Metro line 4a tender process": a retelling of Urban Acres and
  MagicBricks, with the source named, then the same "Our view" ("could make nearby neighbourhoods more attractive") and "What to
  check" on every story. Google News ranks the first outlet with the story; a retelling with a general view adds nothing it
  does not already have.

Why we are not in Google News: Google picks sources itself (Publisher Center no longer takes sites). It looks at the news
sitemap, original reporting, clear ownership and steady output, and it follows the whole site's standing, which is still under
the 10-26 filter. One thing on our side is broken:

- **`/news-sitemap.xml` is sometimes empty.** 1 read in 12 on 2026-12-04 (and the first read of the day) came back with no
  `<url>` though 15 stories were in the window. When the news API call fails, `fetchNews` returns `items: []` and the route
  still answers 200 with an empty sitemap, cached `public, max-age=300`. Google can read "no news here" from it.

| # | Work | Why |
|---|---|---|
| N1 | **News sitemap never empty on a failure**: when `fetchNews` fails, answer 503 with `Retry-After` and no cache, so Google tries again instead of reading an empty file; find why the API call fails (`lib/news/data.getJson` timeout under load) | the one broken thing between us and the News tab |
| N3 | **Titles in proper case**: project and month names capitalised ("Godrej Serene … October 2028") | lower-case names read as machine output |
| N4 | **Every outside story carries something only we have**: projects and homes within 2 km of the road or line (pins), their filed possession dates, and the link to the tracker; a story with nothing of ours to add goes onto its tracker as a dated line, not as a story of its own | a retelling alone is what Google News leaves out |
| N5 | **Drop the general "Our view"** unless it names something from our data (a count, a date, a project); "What to check" only when it names the record to open | the same paragraph on every story is a template signal |
| N6 | **Updated means updated**: when a tracker's status changes, its title date and `dateModified` move and the stories it holds link the new state; a story corrected later gets `dateModified` and a dated note | on the stories read 2026-12-04 `dateModified` equals `datePublished`, and the trackers' title dates lag (T1) |
| N7 | **Lead with our own records**: the MahaRERA stories go first on `/news` and in the news sitemap, outside stories second | what makes us a source is what nobody else can print |

Bylines stay "Avasetu team" (owner rule, no personal names); `/about/newsroom` should then say plainly who runs the desk, how
stories are checked, and how to send a correction, since Google News reads that page in place of named authors.

## 3c. Status (2026-12-04, built the same night; seo-system.md section 11 has a line for each)

| Item | Status |
|---|---|
| T1 trackers current | BUILT: open lines go live once a tracker is open, oldest-asked first, tracker searches first, failed searches logged, `as_of` title date; the ring road rule takes the towns on the road |
| T2-T4 reference sections | BUILT: `core/pune_infra` + `core/data/infra/*.json`; MSRDC's 22 Urse-Solu villages (6 placed), Purandar's 7 villages (3 placed), Line 3's stations; our own map, distances from our areas, projects near |
| T5 spellings | BUILT, on by itself 2026-12-15: "Hinjawadi (Hinjewadi)", "Lohegaon (Lohgaon)" |
| T6 Wakad PMC/PCMC | BUILT: the FAQ asks it as people search it |
| T7 Kharadi/Wakad lists | via T13 and the doctor after the hold; nothing separate |
| T8 projects near Line 3 page | WAITING: build once the Line 3 section has been live a week and shows which projects are near open stations |
| T9 MHADA result date | WAITING for MHADA to publish the 2026 result date |
| T10 monthly Trends | BUILT: `scripts/trends_report.py`, by hand on the 1st |
| T11 air quality | BUILT: `neighbourhood/researchers/air.py`, OpenAQ key on the VM |
| T12 cinemas | BUILT |
| T13 rising first | BUILT: the doctor treats rising searches first in each group |
| N1, N3, N5-N7 | BUILT (N2 was a misread: a picture path, not a link) |
| Watch | BUILT: Health "Trackers" row, told by the system watch |

## 4. How we will know

Baseline today (28 days): the numbers in section 1A. Check on 2026-12-15 (title hold ends, T5-T7 go in) and 2026-01-05:
impressions and position for the ring road, Purandar and Line 3 trackers, "flats in hinjewadi" / "lohgaon" searches showing our
pages, and the four Kharadi/Wakad gap searches leaving the gaps report.

Sources: Search Console and the gaps report read on production 2026-12-04; Google Trends via pytrends (geo IN-MH, `today 12-m`
and `today 3-m`), unofficial and sampled, so read the multiples as rough sizes, not counts.
