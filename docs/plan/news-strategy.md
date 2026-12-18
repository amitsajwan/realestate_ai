# News strategy

Decided 2026-10-20 (owner: "fix all news, remove what's not required, plan a proper strategy"). Labels: LIVE = running on avasetu.in,
TARGET = decided, not built.

## What we found (2026-10-20)

- 6 stories were live on /news. 4 were one-line summaries of one report (69-80 words): Kharadi DP roads, Nagar Road metro traffic,
  Purandar airport land, HCMTR survey halt.
- The Lohegaon hospital story went out at 02:46 on 20 Oct saying the hospital was "ready to serve residents". A Punekar News report
  of 19 Oct, already collected by us, says the opening is stalled: no inauguration permission since 11 Sept. The research matched
  other reports by headline words, and "Lohgaon hospital ... delays opening" shares one word with "Lohegaon's hospital set to start OPD".
- Search, last 28 days: all /news pages together had about 66 impressions and 2 clicks, out of 7,112 impressions for the site
  (under 1%). A one-day news item does not rank, and nobody searches for it a week later.
- The pipeline read 1,250 reports and kept 6. Since the rebuild on 17 Oct, one story was published.

## The decision

News is not a traffic channel. Its job is to keep what we tell a buyer **true and current** about the things that change a decision
in our areas: roads, metro, hospitals, airport, approvals, rules, loan rates. Search value comes from **durable pages about those
things** (people search "pune ring road status", not "ring road news 7 Oct"), which news keeps up to date.

1. **Trackers (TARGET):** one page per thing that keeps changing (Pune Ring Road east, HCMTR, metro towards Wagholi/Kharadi,
   Lohegaon hospital, Purandar airport, Kharadi DP roads). Each page has the current status in one line, a dated timeline of the
   reports, what it means for the areas and projects near it, and its sources. Lives under /guides (topic pages, docs/plan/topic-pages.md).
2. **A news report updates a tracker (TARGET):** a new report about a tracked thing goes onto that tracker's timeline and, when the
   status changes (approved -> land acquisition -> work started -> open, or delayed), the status line changes. No new page for each report.
3. **Project and area pages show nearby trackers (TARGET):** "Ring Road (east): approved, land acquisition under way, 3.2 km",
   measured from the project pin (docs: project_google_pins), linked to the tracker. This is what helps a buyer, and it links the
   tracker from many pages, which helps it rank.
4. **/news is the dated change log (LIVE, all of Pune since 2026-11-19):** only full reports (2+ sources, or 1 with 5+ facts) about
   any Pune place (`app/core/pune_places`, named in the headline or first sentence) or about city-wide rules and rates (RBI repo,
   stamp duty, MahaRERA rules, property tax). A one-line summary is never published.
5. **Social posts only on a change (TARGET):** a tracker status change or a rule/rate change is one post. Nothing else from the
   newsroom is posted.

Never news: single MahaRERA listings (they go to the project register), crime, weather, restaurants, airport operations,
other cities, general money advice.

2026-11-19, all of Pune: from 12 to 19 Nov 177 of 231 collected items were dropped as "no target area" and 5 were published, while
the site has covered all of Pune since 10-04. A headline or first sentence naming Pune or any Pune place now counts as a Pune story
(`stages/filter.py` `_PLACE_RE`, reason "Pune story"), our area keys are still credited only when the area itself is the subject,
and the editor (`stages/impact.py`) is told the reader buys anywhere in Pune, so which part of Pune is never a reason to score low.
Every later gate is unchanged: crime, ads, denied topics, the score, the editor's 6/10, research and the checks.

## Done 2026-10-20 (LIVE)

- 4 one-line stories withdrawn (their pages now 404 and drop out of Google; each had under 10 impressions).
- Lohegaon hospital story rewritten from all four reports: "Lohegaon's 100-bed hospital is built, but its opening is stuck waiting for
  approval"; the old address redirects. Facebook caption corrected. The Instagram caption cannot be edited through the API: edit it by hand.
- Ring Road story: its Facebook post was on the old Page and no longer loads, so the "Also on Facebook" link is hidden.
- Research: area spellings count as one word (Lohgaon = Lohegaon), and a **later report** that names the same area and shares a subject
  word with the story (hospital, metro, HCMTR) is read with it and comes first (stages/research.py `follow_up`).
- The fact reader and the writer see each report's date; the newest status leads the article and says what changed.
- A later report about a story we already published is written as the update; once it is out, the old story is withdrawn and its address
  redirects to the update (pipeline `update_of`).
- An approved story that waited more than 48 hours for its posting slot is researched again before it goes out.

## Newsroom makeover, 2026-10-25 (BUILT, deploys with the commit)

Owner: "news room, news content, news editor: lets get proper newsroom setup, a makeover". What we found: in 25 days the pipeline read
1,478 reports and dropped 1,450; 2 stories were live. Most drops were "no target area" (1,028), yet many were exactly what a tracker
needs: 39 Purandar airport reports, 14 Ring Road, 8 HCMTR, 9 Metro Line 3, 8 Lohegaon hospital, 27 on the October repo rate rise.

Decided and built (N1, most of N2 and N3):

- **Eight trackers** (`backend/app/modules/newsroom/tracker_data/<slug>.json`): Purandar airport, Pune Ring Road, HCMTR, Metro Line 3
  (Hinjawadi to Shivajinagar: Hinjawadi, Wakad, Baner), Lohegaon hospital, water in merged villages (Wagholi), home loan rates (RBI repo),
  ready reckoner and stamp duty. Each file holds the name, stages, the areas it touches, the matching rules, what it means for a buyer and
  the dated status history we wrote from the reports. Metro to Wagholi/Kharadi and Kharadi DP roads are left out: under two reports each.
- **Reports attach by rules, not by a model** (`trackers.attach_new`, every newsroom cycle): every collected headline is matched to the
  trackers' `all`/`any`/`not` patterns, whatever the news filter decided; MahaRERA records never. A dry run over all 1,478 stored headlines
  matched 114, none wrong (the Bengaluru and Delhi "ring road" stories and "Mumbai Metro Line 4" are excluded by `not`).
- **The status line is ours** (Studio, Newsroom, **Trackers** tab): the new reports since the last check, "Update the status" (stage,
  sentence, date, sources), "Read them: the status still holds", and "Not about this: hide it" for a wrong match. The older lines stay
  as "How the status changed". Since 2026-11-28 (pune-intelligence.md A.1, `NEWSROOM_TRACKER_AUTO`) the model's suggested line goes
  up by itself once it passes the checks; a line saying the thing opened or runs, or a move to the last stage, still waits for the
  owner: a page must never say "open" because a headline did.
- **Pages:** `/news/track/<slug>` (where it stands, stage bar, what it means, reports newest first with the same story from several
  publishers as one line, status history), `/news` leads with the trackers and keeps "Our full reports" below, area pages show
  "What is changing near <area>" when a tracker names the area (the city-wide rate trackers come along, never alone).
- Mangled text from feeds read as Windows-1252 (the Ring Road headline showed "â‚¹10,502") is put back in `presentation.one_line`.

## Nothing published for 26 days, fixed 2026-11-15 (BUILT, deploys with the commit)

Found while building Google News readiness: `/news-sitemap.xml` was empty because the newest public story was from 20 Oct. From 21 Oct
to 15 Nov the newsroom ran every 2 hours without an error, collected 1,149 items and dropped every one:

| Where | Dropped | Why it was wrong |
|---|---|---|
| Filter, "no target area or corridor" | 952 | Google News items are often a headline alone, so a corridor never met its Pune hint; city-wide stories we keep tracker pages for (Purandar airport, Metro Line 3) named none of our four areas |
| Editor (model, under 6/10) | 32 | Told the reader lives in Kharadi, Upper Kharadi, Wagholi or Lohegaon, it gave the Purandar airport 1-2/10: "unrelated to their area" |
| Check | 19 | 11 only because "Read it here: <url>" spells the publisher's headline (the copy check read links, the name and figure checks did not); others on "Delays", "Higher" or "This" opening a sentence, or "Pune Municipal Corporation" where the source says PMC |

Changed: a headline that matches a tracker's own rules counts as ours (`tracker_topics.topic_of`, read from `tracker_data`; the
rest of the filter still applies); the editor is told "Tracked topic: <slug>" and that distance from our areas is no reason to
score low, while a political demand or naming is still 0-4; MahaRERA rulings ("MahaRERA rejects/dismisses/fines…") are rules news;
the copy and headline checks leave links out; the long forms of PMC, RBI, PMRDA, MSRDC, MADC, NHAI, SBI, PNB, PMPML and MahaRERA
count when the short form is in the source; a sentence-opening word used in lower case in the source or the draft, or on the list
of ordinary openers, is not a name; the model's non-breaking hyphen joins a word; the "This is our view" line always follows a full
stop. What is checked did not change: invented figures, dates and names, copying, hype, forecasts and age are refused as before.
MHADA stays out (stopped 2026-10-20). Metro Line 3 news is kept now: it has a tracker (the 2026-09-30 fixture said off-topic).

Replayed on production's own items: the filter now keeps 142 of the 1,149 (on the same texts the old one kept 60), and 4 of the
19 failed drafts pass the check before the one redraft each gets: MahaRERA orders Gera to pay Wagholi buyers interest, the Ring
Road cost rise, Lohgaon's development plan changes, the Pune-Ahilyanagar highway protest. The daily cap (4 on the VM) and
auto-approval of full reports are unchanged. Watch: stories published a day, and any correction.

Later the same day (owner: "publication needs to be automated"): the weekly digest is auto-approved too once it has passed
its check (`runner._weekly_digest`), and every published story and digest also goes to YouTube as a Short drawn from its cards
(`adapters.to_youtube`, after Facebook or Instagram, never in a dry run, shared 5-a-day cap). Nothing waits for the owner now.

## Trust pages, 2026-11-28 (BUILT on branch news/trust, not deployed)

Owner: Google credits the outlets we summarise; we are building news authority. The byline stays "Avasetu team" (chosen over a
named editor): no person is named anywhere. Trust comes from a masthead and published policies (`frontend/lib/news/policies.ts`):
`/about/newsroom` (masthead), `/editorial-policy` (coverage, sources, how AI is used, how we make money, what we never do),
`/how-we-check` (each kind of fact), `/corrections` (report a mistake, fixed within 1 working day with a dated note, and the log from
`GET /api/v1/public/news/corrections`). Linked from the footer, from every story's "About our reporting" box and from /about.
Stories now say what they are: report (our summary), analysis (the report plus an "Avasetu checked" box) or data ("From our
records", with its table and records, based on no outlet), each with its own structured data, and corrections at the end.
## Original reporting (BUILT 2026-11-28 on `news/desk`, not deployed)

Owner, 2026-11-28: our news was summaries of other outlets ("creativeWorkStatus: Summary", isBasedOn the outlet), so Google credits
the outlet. Authority comes from publishing what only we have. Byline stays "Avasetu team" (owner's choice over a named editor;
never a personal name). Every item now says what it is (`kind` in `GET /public/news[/{id}]`):

| kind | What | Its source |
|---|---|---|
| `report` | an outside report, summarised (as before) | the outlet (isBasedOn) |
| `analysis` | an outside report with `our_check` beside it | the outlet, plus our records for `our_check` |
| `data` | a story from our own records (`desk.py`, `original.py`) | MahaRERA records and our pages (`records`); no outlet |
| `digest` | the weekly digest and the MahaRERA roundup | the stories in it |

How a `data` story is made: code picks it and gathers its facts from the register, as "label: value" lines with their records; the
model may write the prose only through the article writer (`stages/draft.write_article`) from those lines, and the text must pass
the same check as every story (`stages/check.check`: no figure, date or name outside the facts, nothing copied, no hype, no
forecast). When the model has nothing or fails the check, the story's fixed text, written by code from the same facts, is
checked and used; when that fails too the story is not written and is tried again after 20 hours. Checked stories are
auto-approved as checked reports are (`NEWSROOM_AUTO_APPROVE`), so they reach /news at once and the social channels within the
shared daily cap. Switches in `newsroom/config.py`: `NEWSROOM_DATA_STORIES` (on), `NEWSROOM_DATA_DAILY_CAP` (3), `NEWSROOM_ANALYSIS` (on).

1. **Launch stories (BUILT):** a Pune registration of 50+ homes (the whole project's, when its page stands for several
   registrations) with a page of ours, registered with MahaRERA in the last 3 days: builder (promoter, and brand where we know
   it), project, place, homes, buildings and floors when read, the filed completion date, the MahaRERA number and record, our
   page. Biggest first; a registration (or any registration of its project) is told once. A MahaRERA record alone is still not
   news: under 50 homes, outside Pune, without a page, deregistered or in abeyance, or MHADA, it is left out. Wording: "registered
   with MahaRERA", never "launched" (the check refuses "launch" on a MahaRERA source).
2. **Filed completion date moved (BUILT):** a registration of 50+ homes whose filed completion date moved 3+ months later, seen in
   the last 7 days (`completion_history`, read by `areastats.pages.completion_moves`), not MahaRERA's own 2026 extension, the new
   date not yet passed: project and registration (named, rule 11), old and new date, months, homes and homes booked in that
   registration, the day we saw it. 3+ in one place in one ISO week are one story with a table. Wording: "filed a later completion
   date with MahaRERA"; never fault, blame or a legal claim.
3. **The week's numbers (BUILT):** Monday from 07:00 IST, "Pune homes this week": projects registered and homes by place, and
   filed dates moved, Monday to Sunday of the week before, with a table (`table.rows`, `table.total`). When the neighbourhood
   research has an earlier reading of a place (kept on `newsroom_status` `desk_research`, as the research keeps only its latest),
   the asked rent medians and 9 am drive times that moved go in a second table (`table.more`); with none, that part is left out.
4. **Our check on outside reports (BUILT):** a report checked for publishing that is about a place or a tracked road (pillars
   infrastructure, locality life, new supply, or a tracker of kind project) gets `our_check`: for the tracker's places, else the
   places its headline names, else its areas (3 at most): projects being built within 2 km of the place's centre (pinned only),
   their homes, the nearest 3 with filed completion dates, and the 9 am drive times from the research; and for each project the
   report names (MahaRERA number, or linked by name), what its record says and whether the report carries the same homes count
   and completion year. Such an item is `kind: "analysis"`; the outlet stays its source.
5. **Corrections (BUILT):** the owner adds one in Studio (`POST /newsroom/items/{id}/corrections {text}`, 10-600 characters, no
   phone number, a public story only); it is dated, shown on the story (`corrections`), moves `updated_at`, and is listed by
   `GET /public/news/corrections` for the site's corrections log.

The register and the research rules belong to areastats and neighbourhood, which sit above the newsroom: `app/wiring.py` passes them
in (`desk.configure`).

Replayed on production's register for 2026-10-29 to 2026-11-28 (read only, a cycle every 3 hours, cap 3 a day): 53 stories,
37 launches and 16 filed dates moved, about 1.8 a day; 32 registrations of 50+ homes and 16 moves of 3+ months on registrations
of 50+ homes in that time (29 moves of any size; 100 more were MahaRERA's blanket extension). No three moves in one place fell in
one week before the first was written, so no group story formed. The four weekly stories: 20, 27, 10 and 13 projects registered
(1,970, 3,515, 608 and 1,529 homes) and 0, 0, 18 and 8 dates moved. Watch: data stories published a day, model text against
fixed text (`desk.written_by`), and corrections.

## Next (TARGET, in order)

- **All of Pune** (2026-12-18): a story's place is any Pune place, one answer in `newsroom/places.py`; the rest of the plan (sources per
  zone, trackers and roundup by place, news on place pages, balance across zones) is [newsroom-pune-wide.md](newsroom-pune-wide.md).
- ~~N2b~~ BUILT 2026-10-26 (`trackers.suggest_due`, at most 3 model calls a newsroom cycle, checked by `stages.check.check_status_line`): a model *suggests* a new status line when new reports arrive (shown in the Trackers tab with the headlines it read; the owner
  accepts or edits). Rules first, the copy guards on the suggestion, and no suggestion when the model fails.
- N2c: a status change makes one social post (through `social.distribution.send`, dry run outside production).
- N3b: nearby trackers on project pages by distance from the project pin (needs a checked line or point per tracker; area-based today).
- New trackers when a thing gets two reports in a month (Metro to Wagholi/Kharadi, Kharadi DP roads, PMRDA inner ring road).
- Measure weekly: impressions and clicks on tracker pages, clicks from area pages to trackers, and corrections (target: none).
