# Project identity and sources: implementation plan

Status 2026-12-11. For the teams reviewing and building this. Background and reasoning: `project-identity-pipeline.md`.

Every project page must describe one real project, under the name buyers use, with each fact traced to a page about that
same project. Today neither holds: pages carry MahaRERA's placeholder names ("Hinjewadi Phase 3 - Tower 15" for Lodha
Sylvan) and facts read from area overviews or other projects' pages.

The fix is one pipeline with an explicit identity step before any reading: Register, Identify, Sources, Gather, Publish,
Manage. Identify and the Cloud Run runner are LIVE, with names held off pages. Sources (package B) improves the most pages
and is not built. After launch, pages keep improving through one loop that re-reads the pages with the most wrong or missing
first (package G, see "Continuous improvement").

The architecture review decides:

- the data model for the five levels (Brand, Layout, Project, Registration, Building), above all whether Layout becomes its
  own collection;
- the source rule in package B, and what happens to facts that fail it;
- the bar for showing a settled name on pages (proposed: 98% right on a 100-project answer key);
- which team owns each work package.

## Background: Lodha Sylvan

Lodha Sylvan (MahaRERA PR1260002502408) shows how the current readers fail. Each step made a reasonable local choice, and
together they produced the wrong page.

| Step | What happened | Why |
|---|---|---|
| Name | Page titled "Hinjewadi Phase 3 - Tower 15" | MahaRERA's filed name is a placeholder; the market-name pass refuses names whose words are not in ours |
| Evidence ignored | 9 search results for the number all said "Lodha Sylvan" | No step voted on what the pages printing the number call it |
| Builder site refused | lodhagroup.com not read | The promoter is a project company (Bellissimo Infratech), so the brand did not match |
| Wrong search | Builder search used "Hinjewadi Phase 3" | The name search uses our placeholder name |
| Wrong facts | Facts backed by an area overview and another project's page (PR1260002502131) | Readers accept any page that agrees, not only pages about this project |
| Wrong pin | Pin about 5.5 km off | The pin is the locality centre |
| Disputed counts | We say 108 homes and Apr 2031; a portal says 124 and Dec 2030 | Not yet resolved against MahaRERA |

Production numbers on 2026-12-11:

- 1,531 of 2,303 read pages have no source from the builder.
- Identity report over 2,358 pages with a stored number search: 142 confirmed, 1,305 probable, 687 unknown, 224 conflict.
- 869 pages have a name buyers use that differs from ours.

## What is built

| Part | Status | Where |
|---|---|---|
| Identity vote: the name most pages printing the number agree on, the brand, the builder's page | LIVE, stored on each record | `areastats/identity.py` (`read`, `name_vote`, `brand_vote`, `builder_page`) |
| Analyst model step: who the project is, each claim checked by code against quoted page text | LIVE, merged with the vote | `identity.ANALYST`, `checked`, `settle` |
| Identity in each enrichment round, before the web step | LIVE | `enrich.enrich_one`, `identity.gather` |
| Confirmed builder's page read as the official source | LIVE (about 140 projects) | `webfacts.sources_for`, `webfacts.identity_page` |
| Settled name written to the page | BUILT, OFF (`identity.NAMES = False`) | `identity.gather` |
| Report over production | LIVE | `python -m app.modules.areastats.identity --report` |
| Queue `enrich_batch` and Cloud Run Job `enricher` (6 workers, 6 h limit), started by the VM loop `enrich_dispatch` | LIVE | `areastats/batch.py`, `platform/cloudrun.py`, `worker.py` |
| Queue by hand | LIVE | `python -m app.modules.areastats.batch --hot [N]` or `--regno PR...` |
| Page rebuilt as each record changes | LIVE (existing) | `seo.rebuild` |
| A round that changes what the page shows marks it (`shown_changed_at`), so the rebuild remakes it within minutes | BUILT 1d959423, deploying 2026-12-11 | `enrich.enrich_one` wraps `enrich._round`; `pages.shown_key` fingerprints the page before and after |

The name vote was revised on 2026-12-11 after its first production report gave names like "Sparkle Neoworld FAQs". It still
cuts a name at a place word inside it ("Shanti Anand" becomes "Sankalp Shanti"); package A fixes that.

## Pipeline

Each project goes through one round of six stages. Identify runs before anything is read, and Sources decides which pages
Gather may use. Each stage writes to the project record; the next stage and the page rebuild read only what is stored.

```mermaid
flowchart LR
  R["1 Register<br/>MahaRERA record, buildings, counts<br/><i>exists</i>"] --> I["2 Identify<br/>name, brand, builder page<br/>vote + checked analyst<br/><b>LIVE, names off</b>"]
  I --> S["3 Sources<br/>label each page<br/>keep about: this<br/><b>NEW, package B</b>"]
  S --> G["4 Gather<br/>facts, prices, plans,<br/>brochure, position<br/><i>exists, rewired</i>"]
  G --> P["5 Publish<br/>page rebuilt from stored data<br/><i>exists</i>"]
  P --> M["6 Manage in Studio<br/>conflicts, renames with undo<br/><b>NEW, package E</b>"]
  REC[("projects record<br/>only areastats writes")]
  I -.-> REC
  S -.-> REC
  G -.-> REC
  REC -.-> P
```

Runners: the VM loop (`areastats.enrich.loop`, one project at a time) does everyday upkeep. The Cloud Run job `enricher`
(6 side by side) does bulk work: hot projects, re-reads after a rule change, new launches. Both run the same round
(`enrich.enrich_one`) and spend from one Mongo-metered model budget (`areastats.budget`). Writing a record marks its page
changed and the rebuild loop remakes it, so data changes need no deploy.

## Data model

Five levels, each with one reason to exist. Today a Project is a cluster of Registrations joined by `cluster_primary`;
Layout is not built and the cluster primary stands in for it.

| Level | Example | Why it exists | Stored today |
|---|---|---|---|
| Brand | Lodha | A builder group across its project companies | `brands.py`, `identity.brand` |
| Layout | Lodha Sylvan | One marketed project, one page | Not built (proposal below) |
| Project | the cluster primary | The page's record; whole-project figures (rule 11) | `projects`, `cluster_primary` |
| Registration | PR1260002502408 | One MahaRERA number; its own counts and dates | `projects` (`_id` = regno) |
| Building | Tower 15, Wing F | MahaRERA's building rows | `buildings` on the registration |

Fields on a `projects` record. Existing fields are unchanged; `areastats` is the only writer.

```
identity: {                          # LIVE
  state: confirmed | probable | unknown | conflict,
  name, brand, builder_page,         # the settled answer
  sites, name_sites, rival,          # the vote's evidence
  analyst: {name, brand, quotes[]},  # each quote found in the page text
  rules, at
}
market_name, marketed_name_override  # existing; identity writes market_name only when NAMES is on

sources: [                           # package B, new: the only pages readers may use; on the cluster primary
  { url, site,
    kind: builder | project_page | portal_project | area | other_project | news,
    about: this | other | area,
    proof,                           # "prints PR1260002502408" | "confirmed builder page"
    official, read_at, status,
    text_hash }                      # the page text kept in `source_pages` so a rules bump re-runs without the network
]

facts.<field>: {                     # package B: no about:this source, not shown
  value, tier: 1 | 2,                # 1: price, possession, homes, carpet area, plans; 2: amenities, copy, highlights
  status: verified | disputed | stale,
  sources: [{url, kind, quote}],     # every about:this page that says it; disputed when they or MahaRERA disagree
  rules, at
}

position: { lat, lon, from: maharera | builder_page | locality, accuracy_m, at }   # package D, new

gaps: [name_unsettled, no_builder_source, missing:price, disputed:homes, pin_locality, ...]   # package G, by code each round
round: { gaps_before, gaps_after, rules, at }                                                 # package G: did the round help
```

`sources` and `facts` live on the cluster primary, as `web_facts` and identity already do; a registration's page reads them
from there, and only the primary's round writes them, so two workers never write one project's sources. A registration's
own MahaRERA figures stay on the registration (rule 11).

Never merge two projects because they share a builder, a promoter company or a place: only a shared MahaRERA number on a
page, or the confirmed builder page listing both, joins registrations. A brand is never carried from one project to another
through its promoter company: joint-development companies build with different brands, so each project's brand comes from
its own pages.

Queue `enrich_batch` (LIVE):
`{_id: regno, state: queued | claimed | done | failed, priority: 30 hot / 20 asked / 10 rest, by, at, claimed_at, tries, note}`.

Answer key (package A, new, in the repo):
`[{regno, right_name, brand, builder_page, checked_from, checked_at}]`.

Layout proposal for review: a `layouts` collection `{_id, name, brand, registrations[], builder_page, position}`, owned by
`areastats`, one page per layout. The alternative keeps the cluster primary as the layout and adds a `layout_name` field.

## The source rule (package B)

A page is about this project only when at least one holds:

1. It prints this MahaRERA number, or the number of another registration of the same project.
2. It is the confirmed builder's own page for the project.
3. It names the settled identity name and the right builder, and prints no other MahaRERA number.

Area overviews, "other projects by this builder" pages and pages printing a different number are labelled `area` or
`other_project`, and their facts never reach the page. This rule alone would have stopped Lodha Sylvan's wrong facts.

A page being about this project does not make every fact on it right. When `about: this` pages disagree with each other or
with MahaRERA, the fact is `disputed`: the page shows MahaRERA's figure (or none, for price), and a disputed Tier 1 fact goes
to the Studio queue (package E). Lodha Sylvan's 108 vs 124 homes is this case.

The gate touches web facts only. MahaRERA's figures (dates, counts, buildings) never pass through it, so a page keeps them
when web facts drop out; price has no MahaRERA fallback, which is why the shadow report counts lost prices on their own.

## Work packages

Each package ships alone behind its own switch. B carries the most page quality; A gates C.

| Package | Scope | Depends on | Done when | Owner |
|---|---|---|---|---|
| A. Answer key and name fixes | 100 projects checked by hand from builder sites and brochures, covering the test cases below, project-company promoters, rebrands, conflicts, unknowns and about 10 non-primary registrations (the name must carry across a cluster); `identity --score` prints right / wrong / no answer; stop cutting names at a place word inside our own name | none | Name precision is a number, run in CI on every vote change | TBD |
| B. Sources | `areastats/sources.py` labels every page `kind` and `about`; readers take only `about: this`; each fact stores its sources, quotes, tier, status and rules version, on the cluster primary; source page text kept by hash (`source_pages`) so a rules bump re-runs offline. Shadow first: a report of facts that would disappear, Tier 1 counted apart from Tier 2 and price apart from the rest; then on for hot projects and re-read. Cap MahaRERA readers at 4 tasks at once | none | Shadow report reviewed; hot pages show only `about: this` facts; no Tier 1 fact lost on a sample of 50 that MahaRERA does not cover | TBD |
| C. Names on pages | Turn on `identity.NAMES` for confirmed, or probable with the analyst agreeing; Studio lists each rename with undo; titles change gradually. The address follows the name through `pages.rename_addresses` (old slug kept in `old_slugs`, answers 308, fewest impressions first, a daily cap). Two changes there: a page moved once (`address_from`) may move again when its settled name is corrected, and undo restores the earlier address by taking it back out of `old_slugs` | A | 98% or more right on the answer key | TBD |
| D. Position | Pin from MahaRERA's position, else the builder's page, else the locality, with `accuracy_m`. A MahaRERA pin more than about 3 km outside its filed village or locality is dropped for the next source (reuse the bounds check in `mappins.py`) | B | Lodha Sylvan's pin within about 500 m; far-off pins listed | TBD |
| E. Studio identity queue | Conflicts, high-value unknowns and disputed Tier 1 facts with one-click choices; overrides stored as `marketed_name_override` and a pinned source; each answer also joins the answer key (`checked_from: studio`) | A | The owner settles a conflict in Studio | TBD |
| F. Remove old paths | Delete `title_brands`, the "official website" search in `builder_results`, naming by `family_name` | B live 2 weeks | Old paths gone, tests and reports unchanged | TBD |
| G. Continuous improvement | `gaps` by code each round; gaps weighted by impressions in the loop's order; triggers into `enrich_batch`; `round` before/after and a weekly better/worse report; longer waits for pages that rounds do not improve (section below) | B | The weekly report shows gaps falling on hot pages, and a rules bump reaches every hot page within a day | TBD |
| Later. Layout level | One page per marketed project across its registrations | C, review decision | Decided in the architecture review | TBD |

Tests come from real cases: Lodha Sylvan (project-company promoter, placeholder name), Vraja Vilas (Supra Home to Suma
Shilp), Godrej Ivara (Manjari Housing to Godrej), The Strand (own-name microsite), a new launch with no results (unknown),
and two projects sharing a name (conflict).

## Names first: the order of work (2026-12-11)

Waiting for one 98% bar over every page keeps easy, high-value names (Lodha Sylvan: 8 of 9 sites) behind the hard ones.
Names reach pages in three lanes instead, each measured on its own:

1. **Brand sites count as the builder's page** (package A). A project company as promoter (Bellissimo Infratech for Lodha)
   no longer keeps a project at probable: a page on the voted brand's own domain that names the voted name and prints no
   other MahaRERA number is the builder's page. Lodha Sylvan, Panache, Magnus and Altero become confirmed.
2. **A strong class goes first** (package C, `identity.NAMES_STRONG`, off until scored): 5 or more sites agree, at least
   80% of the sites printing the number, the brand word in the name, the analyst names the same project with no doubts.
   `identity --score` reports this class's precision apart; it is switched on when it reaches 98% on the answer key,
   before `NAMES` for the rest.
3. **The owner clears the valuable rest in Studio** (package E, brought forward): SEO, Names lists pages whose identity
   name differs from the shown name, hot and most seen first, with the evidence. Accept sets `marketed_name_override`
   and adds an answer-key row (`identity_answers`, `checked_from: studio`); Skip and Undo are one click.

Addresses follow names (`pages.rename_addresses`): a page now moves again when its name is corrected, and undo may move it
back to one of its own old addresses. Other pages' link text must follow a rename as fast as the page itself does.

Status 2026-12-11: lanes 1 and 3 and the address change are BUILT (4e0f4997, 299721f1, Studio Names tab); lane 2's gate
`NAMES_STRONG` is BUILT, OFF until `identity --score` passes on the strong class. The answer key holds one project; it grows
from Studio accepts and a hand check of 30 to 40 strong-class projects. Open:

- Pages that show other projects' names (area lists, builder pages, similar projects, llms.txt, compare) remake only on
  their own date or nightly, so a rename reaches their link text up to about 24 h late. Fix: when a page's shown name
  changes, the rebuild loop also queues its place list, builder page and neighbours; and check that `revalidatePath`
  drops the `KEEP_S` fetch data, else tag those fetches.
- DONE: a name read from the web must hold 7 days (`pages.NAME_HOLD_DAYS`) before the address follows it, so a market name
  changing from day to day never moves a page back and forth; the owner's own name moves it at the next pass. The 25-a-day
  cap stays: it limits how many pages a wrong rename can reach, and Google sees a trickle of redirects.

## Continuous improvement (package G)

Pages already improve on a clock. The VM loop (`enrich.priority`) takes, in order: campaign requests, rewrites of pages
Google shows, new launches, east Pune hot and featured projects, then everything else area by area outward from Kharadi.
It re-reads hot pages every 14 days, the rest every 60, a failed read after 1, a thin page after 7. `areastats.refresh`
re-reads MahaRERA every 30 days, and any record change rebuilds its page.

That clock knows how popular and how old a page is, not what is wrong with it. After B, C and D a page can be popular and
fresh yet have an unsettled name, no `about: this` source, a missing price or a locality-centre pin, and nothing moves it
up. Package G adds four parts to the same loop and queue, with no new loop or collection.

1. **Gaps.** Each round, code works out what the page lacks and stores it as `gaps`: `name_unsettled`,
   `no_builder_source`, `missing:<tier 1 field>`, `disputed:<field>`, `pin_locality`, `name_conflict`. The loop's order
   gains one key after hot/featured: gaps weighted by 7-day impressions, so a seen page with gaps goes before a complete
   quiet one. The existing order stays above it; completed projects stay out (`enrich.worth_model`).
2. **Triggers into `enrich_batch`.** Each queues the affected projects at a priority, hot first, so the Cloud Run job
   takes them that day instead of waiting up to 60 days:

   | Trigger | Who notices | Queued |
   |---|---|---|
   | A rules version bump in identity, sources or a reader | the round compares `identity.rules` / `facts.*.rules` | every page with the old version, hot first |
   | A new registration joins a cluster, or MahaRERA's name or promoter changes | `areastats.refresh` | the cluster primary |
   | An owner decision in Studio (name, pinned source, disputed fact) | package E | that project, at once |
   | A renamed page's 7-day impressions fall by half | the Search Console job | that project, for a look in Studio |

3. **Did the round help.** Each round stores `round: {gaps_before, gaps_after, rules}`. Gaps are worked out inside
   `enrich._round`, where new round logic goes; `enrich_one` stays the thin wrapper that compares the page before and
   after (`shown_key`), and `round` sits beside its `shown_changed_at`. A weekly report counts pages
   better, worse and unchanged, by rules version. A rules change that leaves more pages worse than better is switched off
   with its switch and looked at before it runs again.
4. **Stop spending where nothing changes.** An `unknown` identity with no new search results waits 30 days, not every
   round. A page with two rounds in a row that filled no gap waits like a parked page (`PARK_DAYS`), with its gaps in the
   owner's list. Model calls go where a round can still change something.

Owner answers in Studio feed back too: each becomes an answer-key row (`checked_from: studio`), so `identity --score`
grows past 100 projects, and each pinned builder page teaches the source rule which site is the builder's.

## Measurement and rollout

Nothing reaches pages until its measure passes, and every stage has a switch that falls back to today's behaviour.

| Measure | How | Target |
|---|---|---|
| Name precision | Answer key of 100, `identity --score` | 98% or more right among names given; no answer is acceptable |
| Fact provenance | Share of shown facts whose source is `about: this` | 100% on hot pages |
| Builder coverage | Read pages with a builder source | Up from 772 of 2,303 (2026-12-11) |
| Identity states | Weekly counts of confirmed, probable, unknown, conflict | Unknown and conflict fall |
| Pins | Pins more than 1 km from MahaRERA's position | Listed weekly, falling |
| Tier 1 facts lost to the gate | Shadow report, price apart | 0 on the sample of 50 beyond what MahaRERA covers |
| Pages improving | Weekly `round` report: better, worse, unchanged | Gaps fall on hot pages; no rules version leaves more worse than better |

| Switch | Off means |
|---|---|
| `ENRICH_BATCH=off` | Queue left alone; the VM loop enriches one project at a time |
| `identity.NAMES` (off now) | Identity stored; names come from the old market-name pass |
| `SOURCES_GATE` (package B, new) | Readers accept sources as today |

Each package rolls out the same way: shadow report, review of a sample, hot projects only, then all.

## Constraints from the codebase

Enforced by CI or review (`CLAUDE.md`, `docs/ARCHITECTURE.md`):

- **One writer per collection.** `areastats` writes `projects`, `enrich_batch` and any new `layouts`; Studio and SEO read
  through its query functions.
- **Layers.** `platform` never imports `modules`; a lower module takes a callback from `wiring.py`; no new `ignore_imports`
  lines; no function-level imports to dodge a cycle.
- **Config.** Switches come from the module's `config.py` `load()`, not new `os.environ` reads.
- **AI output is guarded.** Rules before the model, every claim checked against quoted text, a deterministic fallback.
- **Rule 11.** A page of several registrations states whole-project figures through `areastats.pages.project_scope`.
- **Spend.** Model calls go through `areastats.budget`; searches check the Serper credit floor; finished or 2026-completion
  projects get no model work (`enrich.worth_model`).
- **Moves apart from fixes.** Moved code is pinned with tests first and leaves a shim.
- **Tests.** Plain pytest named after behaviour, fixed `NOW`, fakes from `tests/modules/fakes.py`, no network.

## Open decisions for the architecture review

| Decision | Options | Proposed |
|---|---|---|
| Layout level | A `layouts` collection with its own page; or the cluster primary plus a `layout_name` field | Decide before C; the field is cheaper, the collection fits several phases sold as one project |
| Facts that fail the source rule | Hide; hide and keep for Studio; keep with a lower-trust label | Hide and keep for Studio review |
| Where sources live | Array on the record; a `sources` collection keyed by regno and url | Array on the record; revisit past 20 sources a project |
| Name bar | Confirmed only; confirmed or probable with analyst agreement; any settled | Confirmed, or probable with the analyst agreeing, at 98% on the answer key |
| Identity re-check | Every round; when the number search is over 30 days old; on a rules version bump | On a rules bump and every 30 days, through package G's triggers; an unknown with no new results waits 30 days |
| Analyst when the vote is already confirmed | Always call it (a conflict check); skip it | Always, while confirmed is about 140 projects; skip once the answer key shows the vote alone is right there |
| Source page text | Keep it by hash; read the web again on each rules bump | Keep it (`source_pages`), read again after 30 days or when a new site search is needed |
| Bulk runner scale | 6 workers; more workers; more tasks per execution | 6 until spend and MahaRERA load are watched for a week |
| Studio overrides | Field on the record; an `identity_overrides` collection with history | Field on the record, with who set it and when |

## Risks

| Risk | Effect | Mitigation |
|---|---|---|
| Wrong names reach pages | Buyers and Google see a project under another's name | `NAMES` off until the answer key passes; renames in Studio with undo |
| The source rule removes good facts | Thinner pages; rankings dip | Shadow report and a 50-page sample first; hot projects first |
| Title changes move rankings | Impressions drop on renamed pages | Gradual rename rate; 7-day search numbers per renamed page |
| Spend on bulk runs | Model and search costs jump | Shared Mongo budget and Serper floor inside the job; 6 workers |
| MahaRERA load from parallel reads | Throttling or blocks | Pause per task today; a cap of 4 readers at once is part of package B |
| Two projects share a name | Facts merge across projects | `conflict` writes nothing and goes to the Studio queue |
| Builder sites change or go down | Official source lost | Keep the last read with its date; fall back to project pages printing the number |
| A wrong MahaRERA pin | Map and distances wrong | A pin far outside its filed village is dropped (package D) |
| A promoter company builds with several brands | One project's brand reaches another's page | A brand comes only from the project's own pages, never through its promoter |
| Two workers write one project | Sources or identity overwritten | Only the cluster primary's round writes `identity`, `sources` and `facts` |
| A rules change makes pages worse | Quality falls quietly | Weekly better/worse report by rules version; the change has a switch |
