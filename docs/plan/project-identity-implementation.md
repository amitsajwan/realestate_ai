# Project identity and sources: implementation plan

Status 2026-12-11. For the teams reviewing and building this. Background and reasoning: `project-identity-pipeline.md`.

Every project page must describe one real project, under the name buyers use, with each fact traced to a page about that
same project. Today neither holds: pages carry MahaRERA's placeholder names ("Hinjewadi Phase 3 - Tower 15" for Lodha
Sylvan) and facts read from area overviews or other projects' pages.

The fix is one pipeline with an explicit identity step before any reading: Register, Identify, Sources, Gather, Publish,
Manage. Identify and the Cloud Run runner are LIVE, with names held off pages. Sources (package B) improves the most pages
and is not built.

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

sources: [                           # package B, new: the only pages readers may use
  { url, site,
    kind: builder | project_page | portal_project | area | other_project | news,
    about: this | other | area,
    proof,                           # "prints PR1260002502408" | "confirmed builder page"
    official, read_at, status }
]

facts.<field>: { value, source_url, source_kind, quote, at }   # package B: no about:this source, not shown

position: { lat, lon, from: maharera | builder_page | locality, accuracy_m, at }   # package D, new
```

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

## Work packages

Each package ships alone behind its own switch. B carries the most page quality; A gates C.

| Package | Scope | Depends on | Done when | Owner |
|---|---|---|---|---|
| A. Answer key and name fixes | 100 projects checked by hand from builder sites and brochures; `identity --score` prints right / wrong / no answer; stop cutting names at a place word inside our own name | none | Name precision is a number, run in CI on every vote change | TBD |
| B. Sources | `areastats/sources.py` labels every page `kind` and `about`; readers take only `about: this`; each fact stores its source and quote. Shadow first: a report of facts that would disappear; then on for hot projects and re-read. Cap MahaRERA readers at 4 tasks at once | none | Shadow report reviewed; hot pages show only `about: this` facts; no good facts lost on a sample of 50 | TBD |
| C. Names on pages | Turn on `identity.NAMES` for confirmed, or probable with the analyst agreeing; Studio lists each rename with undo; titles change gradually | A | 98% or more right on the answer key | TBD |
| D. Position | Pin from MahaRERA's position, else the builder's page, else the locality, with `accuracy_m` | B | Lodha Sylvan's pin within about 500 m; far-off pins listed | TBD |
| E. Studio identity queue | Conflicts and high-value unknowns with one-click choices; overrides stored as `marketed_name_override` and a pinned source | A | The owner settles a conflict in Studio | TBD |
| F. Remove old paths | Delete `title_brands`, the "official website" search in `builder_results`, naming by `family_name` | B live 2 weeks | Old paths gone, tests and reports unchanged | TBD |
| Later. Layout level | One page per marketed project across its registrations | C, review decision | Decided in the architecture review | TBD |

Tests come from real cases: Lodha Sylvan (project-company promoter, placeholder name), Vraja Vilas (Supra Home to Suma
Shilp), Godrej Ivara (Manjari Housing to Godrej), The Strand (own-name microsite), a new launch with no results (unknown),
and two projects sharing a name (conflict).

## Measurement and rollout

Nothing reaches pages until its measure passes, and every stage has a switch that falls back to today's behaviour.

| Measure | How | Target |
|---|---|---|
| Name precision | Answer key of 100, `identity --score` | 98% or more right among names given; no answer is acceptable |
| Fact provenance | Share of shown facts whose source is `about: this` | 100% on hot pages |
| Builder coverage | Read pages with a builder source | Up from 772 of 2,303 (2026-12-11) |
| Identity states | Weekly counts of confirmed, probable, unknown, conflict | Unknown and conflict fall |
| Pins | Pins more than 1 km from MahaRERA's position | Listed weekly, falling |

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
| Identity re-check | Every round; when the number search is over 30 days old; on a rules version bump | On a rules bump and every 30 days |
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
