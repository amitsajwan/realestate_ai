# Page facts: one meaning, one count, one sentence

Status: steps 1 to 7 BUILT 2026-12-12; steps 8 to 11 TARGET. Owner's go 2026-12-12: "it's not about one page ... see the core
issue, how it should be handled so we don't have similar in future. Think of pipeline architecture" and "write the plan doc and
get all done". The SEO side is summarised in [seo-system.md](seo-system.md) sections 8 and 11.

## 1. What went wrong

An outside content review of `/pune/wagholi` (2026-12-12) found numbers that disagree on one page. Reading nine Wagholi pages
live the same day showed the same failure on every kind of page:

| Fact | What the pages said |
|---|---|
| Projects on MahaRERA | 345 on the place page; 346 on the area guide and on Kharadi vs Wagholi |
| Projects with a 2 BHK price | 44 in the place page's table; 42 in the 2 BHK list's title; 30 in that list's answer |
| Moved possession dates | 38 of 138, usually 25 months (place page); 25 of 99, 26 months (compare page) |
| What a price holds | "all inclusive, taxes added" (price table, project pages); "taxes usually extra" (place checks and FAQ, 2 BHK FAQ); "some include, others add them" (budget list) |
| Earliest possession | Mainland Valencia, filed for Dec 2018: a project eight years late, named as the earliest |
| New launch | 183 days in the place page's stage groups; 365 on the New launches list, cards and hot banner |
| Project counts on one page | 345 (title, FAQ), 138 + 143 = 281 (intro), 131 (stage list) with nothing saying what each counts |

## 2. The cause

Each page counted again from the raw register rows, with its own definitions, its own copy of the data and its own words:

- **Definitions were constants typed in the module that said them.** "New launch" was 183 days in `areastats/pages.py`, 365 in
  `hot.py`, `plans3d.py` and `seo/facets.py`; "moved its date" was 3 months in most places and 6 in the reels; the TypeScript
  side had its own 3, 5 and 365.
- **The same fact was worked out in two languages.** The place page's answer, checks and FAQ in `frontend/lib/site/placeFacts.ts`;
  the list pages' answers in `seo/facets.py`; the compare page in `areastats/compare.py` and `pages.date_moves`. Each chose its
  own set of projects (with or without past-due ones, sold-out ones, one row per project or per registration).
- **Wording did not follow the data.** On 2026-12-11 every published price became all inclusive (`prices.public`). Nine
  sentences typed before it still said the taxes were extra. Nothing tied a sentence to what the data meant.
- **A count beside a link was not the linked list's count.** The place page's price table counted its own pool; the size list
  it links to counted its members.
- **Checks looked inside one page.** `placeFacts.ts` promised to say "nothing the page's own lists do not show", and the daily
  page check reads project pages one at a time. Nothing set one page's figure beside another's, or a word beside its meaning
  ("earliest possession" pointing at a 2018 date passes every check).

The fix already existed for one fact: CLAUDE.md rule 11 gives a project's whole-project counts one source
(`areastats.pages.project_scope`), one accessor on the site (`lib/site/register`), a test that fails on a direct read, and a
daily check (`scope`). This plan makes that the shape for every fact a page states.

## 3. The pipeline

```
MahaRERA + web readings            (as today: one writer per collection)
        │
  1. Definitions                   app/core/definitions.py  ⇄  shared/site/definitions.ts   (a test keeps them equal)
        │
  2. Facts                         one function per fact, over one set of projects, in the backend
        │                          (TARGET: a daily place_facts snapshot, step 8)
  3. Wording                       one sentence per fact meaning, with guards ("earliest" = still ahead)
        │
  4. Pages                         place page, size, budget, top, ready and launch lists, area guide, compare, FAQ, reels,
        │                          answers to post, llms.txt: they read facts and wording; they never count
  5. Checks                        a fact tagged on two pages has one value per day (weekly audit); a sentence that
                                   contradicts the data's meaning fails a test (price words)
```

Rules that follow from it:

1. **A page word has one definition.** New launch, possession soon, finished, ready to move, moved its date, homes open and price
   freshness are values in `app/core/definitions.py`, mirrored in `shared/site/definitions.ts`; `tests/test_definitions.py`
   fails when the copies differ. A stricter story gets its own name (`BIG_MOVE_MONTHS` for a reel), never the same word.
2. **A count beside a link is the linked page's count**, made by the linked page's own function (`facets.members`).
3. **A count says what it counts**: registrations, projects (one page each), on sale, sold out, still before their filed date.
4. **What a price holds is said once**, from the data's meaning (`PRICE_BASIS_NOTE`), never typed beside a price.
5. **A superlative is guarded**: "earliest possession" is the earliest date still ahead; a passed date is said as passed.
6. **A count in an answer is the list's count**, as the title says it, never the rows a page has room for.
7. **A tagged fact is a promise.** A page tags a figure (`data-fact`) only where it reads the one source every page stating it
   reads; the weekly audit fails when two pages tag one fact with two values on one day.

## 4. Steps

1. ~~**Definitions module**~~ BUILT 2026-12-12. `app/core/definitions.py` and `shared/site/definitions.ts`, with the test that
   keeps them equal. Modules read their thresholds from it (values unchanged in that commit; a move, rule 8).
2. ~~**Price words follow the data**~~ BUILT 2026-12-12. The place page's check and FAQ, the size and budget list FAQs and the
   budget answer say `PRICE_BASIS_NOTE`. `tests/test_price_words.py` fails on any sentence in the code that says the taxes come
   on top of a published price (the files that work the taxes out are left out of it).
3. ~~**Earliest is still ahead**~~ BUILT 2026-12-12. The place answer says "the next filed completion date", its FAQ lists
   dates still ahead, and list answers say "the earliest still ahead" or nothing.
4. ~~**Answers count the whole list**~~ BUILT 2026-12-12. `facets.answer` says `count`, not `len(rows)` (capped at MAX_ROWS).
5. ~~**Count beside a link = the link's count**~~ BUILT 2026-12-12. `facets.place_prices` builds each size's row from
   `members(Facet(place, "all", bhk=n))`: count, range and cheapest are the size list's.
6. ~~**Moved dates, one set**~~ BUILT 2026-12-12. The place page counts moved dates among projects still before their filed
   date, as `pages.date_moves` (compare, MahaRERA tracker) does, with the same middle; its sentences say which projects.
   ~~**New launch, one year**~~: the place page's stage group reads `LAUNCH_DAYS`, as the lists and cards do. The satellite
   story's 18-month window is renamed `BASELINE_DAYS`: it is not the page word.
   ~~**Counts say what they count**~~: the intro and FAQ name 345 as MahaRERA registrations, and the stage list says how many
   are on sale and how many sold out.
7. ~~**Checks across pages**~~ BUILT 2026-12-12. Place pages tag per-size counts and cheapest prices in their price table; the
   plain size lists tag the same (`lib/site/facts.ts`). The weekly audit (`seo/audit.py`) reads every place page in the
   sitemap, up to `FACTS_PLACES` (40), with its size lists, and fails on a fact with two values on one day.
8. **Place facts snapshot** (TARGET). One backend function over one set of projects (`pages.listing` for the place, the rows the
   place page already lists) works out every figure a place's pages say: registrations, projects being built, on sale, sold
   out, finished, homes booked, moved dates, past due, possession within `SOON_DAYS`, the next filed dates, prices per size.
   Kept daily as `place_facts` (one writer: areastats; dated, and history kept beside it, seo-system.md section 8b), served at
   `/public/place-facts/<slug>`. The place page's strip, answer, checks and FAQ read it; `placeFacts.ts` keeps only the
   wording. Pin today's place-page numbers with tests first, then move (rule 8).
9. **Area or place: decide one grouping** (TARGET, owner). The area guide, the compare pages and the MahaRERA tracker count by
   `locality` (our covered areas, every record: Wagholi 346); the place page and lists count by `pune_place` (records with a
   page: 345). Both say "MahaRERA lists N projects in Wagholi". Either the area views read the place facts for their place, or
   their sentence names what it counts ("346 registrations under Wagholi's pincodes"). Then the compare page and the area guide
   tag `projects.registrations` and the moved-dates facts, and the audit checks them too.
10. **Lists read the snapshot** (TARGET). The size, budget, top, ready and launch lists' answers state counts the snapshot
    holds (place-level facts) from it; their rows stay their own. The reels (`calendar/number_reels.py`, `delay_reels.py`), the
    answers to post (`seo/answers.py`), `seo/questions.py` and llms.txt read the same figures.
11. **Ready to move, guarded** (TARGET). The "Ready to move" lists hold projects past their filed date with homes open; without an
    occupancy certificate reading, a project registered months before its filed date (Solvista Phase 1: registered Dec 2025,
    filed Sep 2026, 1 of 25 booked) is listed under a title buyers read as "built". Either read the OC (MahaRERA's status or the
    builder's site) and list only those with one, or title the list for what it holds ("past their possession date").

## 4a. Words a person would not write (BUILT 2026-12-12, second review)

A second outside review the same day, then our own read of 13 live pages, found words no person writes, which no check read:
"105 projects for in wagholi" in every place page's finder (and "I am looking for in wagholi." in its enquiry); alt text from
builders' sites that is a code or a file name ("DCYc3jWm", "slide_6.jpg", "DesktopSlider2", "scanner"); "Checked 3/4" badges;
promoters in capitals beside normal-case ones in the FAQ; and the finder's 105 beside the stage list's 131 with nothing saying why.

- The finder says "105 projects in Wagholi" (`finder.afterNoun`, `lookingFor`), with the area's name from a card when the page has
  no area choice; the place page says above it how many of those on sale it holds and why (`placeFacts.finderCount`).
- Alt text: `areastats.text.readable_alt` turns a code, a file name or a widget's name into "", in `pages.shown_pictures` (every page
  and card) and in the captions written when pictures are read; the page then names the project. The record keeps the site's text.
- The badge says "3 of 4 checks"; builder names in the FAQ go through `readableName`.
- The weekly audit warns (`audit.page_words`) on alt text that is a code or a file name and on a sentence with a word left out.
  Warnings first; they become errors after the first clean run.

Rule 8: **a check reads what a visitor reads.** A finding in a review is looked for in the page's visible text, not in its raw
HTML: the words of "105 projects for in wagholi" sit in different tags, and a search of the HTML dismissed it on the first review.

## 4b. Land and comparison definitions (BUILT 2026-12-16, maharera-sheets.md section 7)

`COMPARE_MIN` (8: other projects a comparison needs, used by "Beside other <place> projects" and every star row),
`PACE_MIN_MONTHS` (6: selling pace counts at least this many months since registration), `COMPARE_MIN_HOMES` (20: homes, the
whole project's, before its share booked and selling pace are set beside other projects; fewer says the count alone and is left
out of the others' comparisons) and `COMPLAINTS_SHOWN` (True) are in
`app/core/definitions.py` and `shared/site/definitions.ts`. Land figures (open space a home, homes an acre) have one producer,
`areastats.landview`; the page, its point, its FAQ, the density caution and the stars read it, never the web's land.

## 5. Not done, and why

- **Titles were not changed.** The title hold runs to 2026-12-15 (`core/seo_hold.py`) and titles change through the doctor, one
  change per page per 28 days. The place title's "all 345 on MahaRERA" is a registration count and stays; the page now says so.
- **The month in a list's title** ("(Nov 2026)" in December) is the month the list's data last changed (`facets.facet_view`), on
  purpose: never just today's month. Not a stale title.
- **The finished-projects list stays on the place page**, folded, as the review's "move 143 projects to another URL" would cut the
  links Google follows to those pages. Trimming what each row sends in the HTML (926 KB for Wagholi) is a page-weight task, not
  a facts one.
- **Micro-localities and a livability paragraph** (the review's D) are not in this plan: prose without a source breaks
  seo-system.md section 9. Community pages and sourced research cover them.

## 6. How to check

- `python -m pytest tests/test_definitions.py tests/test_price_words.py tests/modules/seo/test_facet_answers.py
  tests/modules/seo/test_audit.py tests/modules/areastats/test_launch_words.py` (backend) and
  `npx jest __tests__/site/place-good-to-know.test.ts __tests__/site/page-facts.test.ts` (frontend).
- After a deploy: GitHub → Actions → "SEO audit (live site)" by hand; an error starting "`<place>.bhk2.projects`" names the pages.
- By eye: `/pune/wagholi` answer says "The next filed completion date is …" with a date ahead; its 2 BHK row's count equals the
  title count of `/pune/wagholi/2-bhk`; no "usually extra" anywhere on the place, size or budget pages.
