# Project pipeline: identify first, then gather

Status: TARGET (owner 2026-12-11: "create a pipeline that works and is manageable, from identification to gathering").
Replaces how `areastats.webfacts.results_for` / `sources_for` pick sources today; the readers (web facts, profile, prices,
brochures) stay, fed differently.
For the teams building it: `project-identity-implementation.md` (work packages, data model, open decisions).

## Why

Lodha Sylvan (PR1260002502408) shows every way the current flow fails, and all the evidence was already in our database:

| What we had | What we did |
|---|---|
| 9 Google results for the number, every one titled "Lodha Sylvan ... by Lodha" | Read some of them as pages; never concluded the project is called Lodha Sylvan |
| Lodha's own page, printing our number | Read it but marked it "not the builder's": the domain was not "bellissimo..." (MahaRERA's promoter is Lodha's project company) |
| MahaRERA's name "Hinjewadi Phase 3 - Tower 15" | Cut it to "Hinjewadi Phase 3", searched that, got the area's overview page, Wikipedia, Reddit |
| Magicbricks' area overview + Houssed's page of another Lodha registration | Published "30 floors" because the two "agreed" |
| No position from the project | Pinned the middle of Hinjawadi, 5.5 km off |

Across the site: of 2,303 pages whose web was read, 1,531 have no source accepted as the builder's own. That is why few pages
have plans, brochures or a builder's amenities.

The cause is structural: **no step decides who the project is.** Each reader works it out again from name and domain rules,
and a rule that cannot see the answer refuses it. The fix is one stage that settles identity from evidence, stores it with its
proof, and is the only thing that decides what every later stage may read.

## What exists, and why it is not enough

Four parts of the code each settle a piece of identity, by different rules, and nothing joins them:

| Piece | Where | What it decides | Why it missed Lodha Sylvan |
|---|---|---|---|
| Name vote | `seo/marketname.py` (daily, pages in search only) | `market_name` from the titles of pages printing the number | Accepts a name only when all its words are already in our names; a placeholder name ("Hinjewadi Phase 3 - Tower 15") has no word of its own, so no name can ever win |
| Builder's site | `webfacts.builder_words`, `official`, `title_brands`, `builder_results` | which domain is the builder's | Promoter word "bellissimo", a hand list of about 30 brands, and brands before the name in titles; Lodha's project company is in none |
| Brands | `areastats/brands.py` | promoter company -> brand | Hand-made; Lodha only as "Lodha Developers" / "Macrotech Developers" |
| Grouping | `clusters.py`, `samegroup.py` | which registrations are one project | Uses `market_name` (rule 5), so it inherits the name vote's miss |

Identity takes these over: one module (`areastats/identity.py`) owns the vote, the brand and the builder's page; `market_name`,
the brand table and the builder's page are written by it alone; `seo/marketname`, `webfacts.builder_words`/`title_brands` and
`brands.py` read from it (and in P5 lose their own rules). Grouping keeps its order of rules and reads identity's name and
siblings, so a better identity also joins the right registrations.

## The data: five levels

```
Brand         lodha                         promoter_brands: {_id: promoter_key, brand, domains, evidence, by, at}
                                            learned from identity votes; owner can set; brands.py is its seed
 Layout       Lodha Hinjewadi Phase 3       (TARGET, after P3) a builder's master layout holding several sold projects;
                                            set from the builder's site structure or by the owner; a page later
  Project     Lodha Sylvan                  a cluster (cluster_id, its primary record) = one page; identity on the primary:
                                            name, brand, builder_page, state, siblings
   Registration PR1260002502408             the register record: MahaRERA's facts, untouched; its own identity evidence
                                            (what the pages printing THIS number call it: "Lodha Sylvan Tower 15")
    Building  T15-A1, 36 floors, 124 flats  MahaRERA's building/wing rows on the registration (`buildings`, exists)
```

Rules that keep it straight:
- Facts live at the level they describe (rule 11): homes, bookings, dates per registration, summed only through
  `pages.project_scope`; floors and flats per building; name, brand, builder's page, plans, amenities per project.
- Identity is decided per registration (from its own number) and agreed per project: the project's name is the one its
  registrations' votes share. A registration whose vote names another project (Lodha Hinjewadi Phase 3's PR...2131 inside a
  Lodha Sylvan group) is a conflict for the Studio queue, never silently merged or split.
- A layout never merges projects: Sylvan and Lodha Hinjewadi Phase 3 stay two pages linked to one layout.

## The pipeline

```
 1 REGISTER      MahaRERA: legal name, promoter, counts, dates, buildings, position        (truth for figures)
 2 IDENTIFY      who the project is on the web: name buyers use, brand, builder's page   (truth for identity)
 3 SOURCES       every candidate page classified once: builder's / about this / other    (the only gate)
 4 GATHER        readers take only "builder's" and "about this" pages: facts, highlights,
                 plans, pictures, prices, brochure                                        (each with its source)
 5 PUBLISH       page, sheet, chat answers from accepted items only
 6 MANAGE        Studio queue of unsettled identities and conflicts; health numbers daily
```

Each stage stores its result on the project record with `at`, `state`, the evidence and a `rules` version. A later stage reads
only the stored result of the one before: never the web again for the same question. Changing a stage's rules bumps its
version, which marks what follows as due, so a fix reaches every page without a hand re-run.

### 1. Register (exists: `refresh`, `enrich` steps 0-1)

Unchanged, plus: read MahaRERA's own position for the project if the general record carries it (Square Yards shows MahaRERA's
latitude/longitude for this registration; we read neither today). To check: the field names in `responseObject`.

MahaRERA stays the only source for homes, bookings, dates and the promoter. The web never overrides them; where a site differs
(Square Yards: 124 homes, Dec 2030; MahaRERA today: 108, Apr 2031) the page keeps MahaRERA's and the difference is logged.

### 2. Identify (new: `areastats/identity.py`)

Input: the register record and the search for its MahaRERA number (already made, kept 30 days in `web_search_results`).
Output, on the record as `identity`:

```
identity: {
  state: "confirmed" | "probable" | "unknown" | "conflict",
  name: "Lodha Sylvan",                      # the name buyers use; MahaRERA's stays as the legal name
  brand: "lodha",                            # the builder group, may differ from the promoter company
  builder_page: "https://www.lodhagroup.com/projects/.../lodha-sylvan-hinjewadi-phase-3",
  evidence: [{url, site, prints_regno, title_name, brand}, ...],
  siblings: ["PR1260002502131", ...],        # other registrations the builder's page or MahaRERA lists with it
  at, rules
}
```

How, in order, code before any model:

1. **Candidates**: results for the number that print the number (title, snippet or address) and are not lists of many
   numbers (`prints_regno`, at most MAX_REGNOS).
2. **Name vote**: from each candidate's title, the run of words before the place, "in", "by", "|", "-" or a BHK word
   ("Lodha Sylvan Hinjewadi Phase 3, Pune | 2 & 3 BHK" gives "Lodha Sylvan"). Count distinct sites per name, ignoring case and
   spacing. A name wins with at least 3 sites and at least 60% of the candidates.
3. **Brand vote**: "by X" in titles and snippets, the leading word shared by the winning name, and the domain of any candidate
   that is not a portal or marketer. Learned per promoter and kept in a `promoter_brands` table with its evidence (Bellissimo
   Infratech -> Lodha), so the next registration of the same company starts with it. The hand list in `brands.py` becomes
   the seed of that table, not the only knowledge.
4. **Builder's page**: a candidate on the brand's own domain (`official` against the learned brand) that prints the number
   and is not a marketer's (no agent registration, no "channel partner"). If none is among the results, one search
   `site:<brand domain> "<regno>"`, else `site:<brand domain> <name>`. Fetched and checked to print the number.
5. **State**:
   - confirmed: the builder's page prints the number (its name is taken over the vote when they differ);
   - probable: name and brand voted, no builder's page found;
   - unknown: too few candidates (new launches; checked again in 14 days);
   - conflict: two names each with 2+ sites, or the builder's page names a different project.
6. **The analyst (every project, owner 2026-12-11: "a proper LLM prompt that does proper analysis with facts as a step")**:
   one model call reads all the evidence together, as a person would: the registration as MahaRERA files it, then each page
   printing the number as a numbered item (title, snippet, and the text of the pages fetched). It answers the name buyers use,
   the builder group, the builder's page, other registrations of the same project and a larger layout, each with the items it
   cites and quotes copied from them (`identity.ANALYST`). Code then keeps only what the evidence carries (`identity.checked`):
   every quote must be in the item it cites; a name needs its words quoted from two sites or the builder's page; the builder's
   page must be one of the items, on the brand's own domain; a sibling registration needs its number in a quote. Merged with the
   code vote (`identity.settle`): agree -> the state stands (confirmed with the builder's page); different names -> conflict for
   the owner; the model failed or is out of budget -> the vote alone. About one small call a project (a few thousand tokens),
   cached by its question in `enrich_answers` like the other model steps.
7. **The legal name is not thrown away**: MahaRERA's name stays on the page as "registered as"; a real legal name (not a
   placeholder like "Hinjewadi Phase 3 - Tower 15", "Kharadi New Project - Tower 1") is kept as the page's name and the voted
   one added as "also sold as".

**Placeholder and place names**: a name made only of place, phase, tower, wing, building and number words is never used to
search or to match a page. Today's `family_name` cut is kept only when what is left is not a place (`app.core.areas`,
`pune_places`).

### 3. Sources (new: `areastats/sources.py`, replaces `sources_for`)

Every page any reader may open is classified once per project and stored as `sources: [{url, site, kind, why}]`:

| kind | rule | who reads it |
|---|---|---|
| builder | `identity.builder_page`, or a page on the brand's domain that names the project | everyone, first; one source is enough for a fact |
| about | prints the number, or names `identity.name` (or the legal name if real) and the place | everyone; facts need two of these from different, not copied, sites |
| other_project | names another registration's number or another project's name | nobody (logged) |
| area | a place overview, blog, wiki, social post | nobody |
| unrelated | everything else | nobody |

Searches by name use `identity.name` with the place ("Lodha Sylvan Hinjewadi Pune"), never a placeholder.

### 4. Gather (exists: `webfacts`, `profile`, `prices`, `brochure_once`, `plans3d`)

The readers keep their model prompts and checks, and take their pages from `sources` instead of finding them. New rules:

- a fact "agreed" by two `about` sources must have each quote on a page of that kind (today any two ranking pages);
- plans, pictures and the brochure only from `builder` pages and the builder's PDFs (as today, but the builder's page is now
  found);
- the builder's page is also where the map pin comes from when MahaRERA gives none.

### 5. Publish

Pages show `identity.name` as the heading when the state is confirmed or probable, with "Registered with MahaRERA as
<legal name> (<regno>)" under it, and the brand ("by Lodha"). Titles change gradually (`seo-system.md`: no more than
SEARCH_ENTRY_PACE a day), and a title change is logged with its old title for the rank check.

### 6. Manage (Studio)

- **Identity queue**: conflict and unknown, ordered by leads waiting, hot, in search. One screen per project: the candidates
  with their titles, the voted name and brand, the builder's page, buttons Confirm / Pick another / Set builder's page (the
  existing `builder_pages` pin). Owner's choice is stored as `state: confirmed, by: owner` and never overwritten by a vote.
- **Health, daily**, in Rankings or To do: share of hot pages confirmed; share with a builder's page; facts dropped by the
  sources gate; pages with conflicts. The numbers that tell us the pipeline works, not just runs.

## How it runs: fast, on Cloud Run, pages refreshed as they finish

Today one VM loop takes one project every 5 minutes, and the model steps wait for budget: about 7 hot projects per 25
minutes, so the 161 hot projects take most of a day and the 4,342 building ones weeks. Each project's work is independent, so
it runs in parallel the way reels already do (`reels/render_job.py`):

- **Queue**: `enrich_batch` (owned by areastats) {_id: regno, stage, priority, state, claimed_at, tries}; filled by the VM
  (hot first, then leads waiting, pages in search, the rest) and by a rules version bump.
- **Job**: Cloud Run Job `enricher`, the backend image, `python -m app.worker --enrich-drain`, N tasks in parallel
  (ENRICH_PARALLEL, 6). Each task claims one project at a time (`find_one_and_update`), runs identity, then `enrich_one` for that
  project, writes, and takes the next; exits when the queue stays empty. Reaches Mongo and the uploads the way the renderer does.
- **Limits stay shared**: the model spend is the same Mongo-metered budget (`areastats.budget`, daily caps in rupees); the
  Serper credit floor is checked before each search; MahaRERA reads keep their pause per task and at most 4 tasks read
  MahaRERA at once.
- **Pages refresh as each project finishes**: the write marks the page changed and the existing rebuild loop remakes it
  (`/internal/rebuild`, minutes), so a buyer sees the new name, plans and facts without waiting for a deploy or the daily remake.
- **Dispatch**: the VM's dispatcher starts the job when the queue has work and no execution runs (the renderer's code path).
- **Rollback**: `ENRICH_BATCH=off`: the queue is left alone and the VM loop works as today.

Rough time: identity is one search (kept), one fetch and code, under 30 s a project; a full enrichment with model reads 2 to 4
minutes. 8 tasks: the 161 hot projects in under an hour, the 4,342 building ones in about a day, inside the daily model cap.

## Cost

Identity uses the number search we already make (1 search per project per 30 days) and at most one more search and one fetch
for the builder's page. The model is called only for conflicts. The readers read fewer pages than today (no area or other
project pages), so model spend should fall.

## Order of work

| Step | What | Shippable alone |
|---|---|---|
| P0 | Measure: `python -m app.modules.areastats.identity --report` runs the vote over the stored number searches, no new searches, no model. Report: how many pages have a voted name different from ours, a builder's page we refused, facts backed by `area`/`other_project` pages | yes, read only |
| P1 | `identity.py` in each round (BUILT 2026-12-11, owner: "high priority"): stored as `identity` on the record; a confirmed builder's page is read as the project's official page, its brand joins the builder words. Names held back (`identity.NAMES` off): the first production report gave names like "Sparkle Neoworld FAQs", "Collection", "Well", "Bramhacorp August", and vote counts above the site count; the vote's naming is fixed and checked against the report before names reach pages. Studio queue still to do | yes |
| P1b | Cloud Run `enricher` job and the `enrich_batch` queue; hot projects first (BUILT 2026-12-11: `areastats/batch.py`, 6 workers, 6 h job limit; queue by hand with `python -m app.modules.areastats.batch --hot [N]` or `--regno PR...`; the VM's `enrich_dispatch` loop starts the job) | yes |
| P2 | `sources.py`: readers take sources from it; hot projects read again; facts and pictures that only `area`/`other_project` pages backed are removed | yes |
| P3 | Names on the page and in titles, gradually | yes |
| P4 | MahaRERA position; pin from it or the builder's page | yes |
| P5 | Remove the old paths: `title_brands`, `builder_results`'s "official website" search, name search by `family_name` | after P2 holds for 2 weeks |

Each step has tests built from real cases: Lodha Sylvan (SPV promoter, placeholder name), Vraja Vilas (Supra Home -> Suma
Shilp), Godrej Ivara (Manjari Housing -> Godrej), The Strand (own-name microsite), a new launch with no results (unknown), and
a conflict (two projects sharing a name).

## What could go wrong

- **Portals copy each other**, so 3 sites can repeat one mistake. The builder's page outranks any vote; copied text
  (`webfacts.copied`) counts as one site.
- **Marketer sites on builder-like domains** (vilasjavdekar.com). The existing marketer and agent-number checks stay on the
  builder's page.
- **One marketed name across several registrations** (Lodha Sylvan towers, Lodha Hinjewadi Phase 3). Identity is per
  registration. Registrations are grouped into one page only when the builder's page or MahaRERA lists them together, never
  by name alone.
- **New launches with nothing online** stay `unknown`, show MahaRERA's facts only, and are checked again in 14 days.
