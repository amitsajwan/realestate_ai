# One project, one page, one address

Status: step 1 **BUILT** 2026-11-27 (not yet deployed); steps 2-3 **TARGET**. Owner 2026-11-27 ("lets get the 1 now, for full project; make sure we dont break SEO, sitemap etc").
Step 1 of the consolidation agreed the same day: one record per project that every page, card, list, sitemap entry and
structured data reads. Step 2 (one price per project) and step 3 (a daily whole-site check) follow.

## Why

The same kind of problem kept coming back, each found by eye and fixed on one page: Lodha Camelot shown at two prices on one
page, two Camelot pages, addresses made of the builder's paperwork name ("kharadi-new-project-tower-5-wagholi"). They have one
cause: MahaRERA registers each tower and phase on its own, we built a page per registration (11,536 pages), and the grouping that
joins them into projects was added later and is partial. Google judges the site as a whole: thin near-duplicate pages under names
nobody searches read as mass-made content and split one project's links and clicks over several pages.

## What already runs (keep it)

- **Groups** (`areastats/clusters.py`, run with the slugs by `pages.assign_all` and `seo.splits`): towers and phases of one
  project share a primary page. A group comes from, in order: a confirmed list (`agent_projects.registrations`, Studio's
  `owner_group`), the web proving two registrations are one project (`samegroup`, `web:` ids), the name rule (promoter + name
  without its tower/phase words + pincode). `cluster_skip` undoes a wrong merge.
- **Redirects**: a member's address and any `old_slugs` serve the primary's page, and the site answers 308 to the primary's
  address (`pages.project_page`, `app/projects/[slug]/page.tsx`). The sitemap lists primaries only.
- **Names** (`pages.shown_name`): search name (`seo.targets`, changes as titles are tuned), else the name sites printing the
  MahaRERA number use (`market_name`), else brand + name, else the group's or the registration's name.

## What is missing

1. **A confirmed group never grows.** Its list is fixed, and the name rule and the web proof both skip its members, so a tower
   registered later stays a page of its own: Camelot's group lists towers 1-4 and 11; tower 5 (PR1260002502039, also "Lodha
   Camelot", same promoter) has its own page and its own price. Measured 2026-11-27: 12 projects (24 indexed pages) where two
   primaries in one place have the same shown name and the same promoter.
2. **Addresses never follow the name.** An address is made once from the registered name. 295 records have a market or search
   name; 54 addresses were ever changed (by the place check). ~1,120 addresses carry a tower or wing, ~1,150 a phase or part
   (most are primaries that stand alone, and stay as they are until a group or a name says otherwise).
3. **A renamed page loses its history.** Search Console counts are matched to a record by its current address only
   (`areastats/searchconsole.refresh`, `seo/targets`), so a rename reads as a page that lost every impression, and the rank loop
   reacts to that.
4. **Two kinds of project page.** Folded on 2026-11-27 (step 1e): every project page is drawn by `RegisterProjectPage`. See
   "How a project page is chosen" below.

## Decisions

- **The address name is stable**: the owner's name for the page, else `market_name`, else the group's name, else the registered
  name without tower/phase words. Never `search_name`, which the rank loop changes. An address is changed at most once by code;
  after that only by the owner.
- **Redirect plus canonical, never canonical alone**: the old address answers 308 to the new one, the new page's canonical is
  itself, the sitemap and every internal link name only the new one.
- **Paced**: at most `RENAMES_PER_DAY` (25) addresses a day, pages with the fewest search impressions first, so a mistake shows on
  pages that matter least and Google sees a steady trickle, not a site-wide move. The daily pace lives in one setting.
- **History follows the page**: Search Console counts and phrases for a record are the sum over its address and its `old_slugs`.
- **Nothing is removed**: merging joins pages and keeps every old address working (owner: never prune indexed pages).

## Steps

| # | Step | State |
|---|---|---|
| 1a | Same-name rule (`clusters.same_project`, `identity_key`): two groups (or a group and a single registration) in one place with the same promoter and the same stable name are one project; a confirmed group takes in a registration this way, never loses one; two confirmed groups are never joined; `cluster_skip` stays alone. Dry run on production 2026-11-27: 8 groups change, 13 registrations join (Lodha Camelot towers 5, 6, 9; Rohan Abhilasha D, F, 2-A; Green Hive Plus A2; Venkatesh Skydale 1; Ashtavinayak City 1-2; Shubh Tristar C; Aria; Aditya Vivaaz), no promoter crossed | BUILT |
| 1b | History follows renames: `searchconsole.page_paths` / `summed` (counts, the week's counts, position weighted by impressions) and `seo.targets` (phrases, conflicts) read every address a page has had | BUILT |
| 1c | Addresses from the stable name: `pages.address_name` / `address_slug` (also the place check's, so a rename is never undone); `pages.rename_addresses` in the register step after the groups, `settings.project_renames_per_day` (25; 0 stops), least-seen pages first, once per page by code (`address_from`, `address_at`), never onto an address another page has or had or a catalog page's. Banner picks, site visits and the chat find a page by an old address | BUILT |
| 1d | One redirect, never a chain: a tower's or an old address goes straight to the project page at its final address, `/pune/<place>/<slug>` (`app/projects/[slug]/page.tsx`, `proxy.ts` address map, which maps a tower straight to its project's page, `pages.addresses`); fixed redirects in `next.config.js` and retired slugs (`lib/site/retired.ts`) name `/pune/` addresses, a test fails on a `/projects/` one | BUILT 2026-12-18 |
| 1e | One layout and one address: an agent-listed project is drawn by `RegisterProjectPage` from its register record at the register page's address; its catalog address (`/projects/lodha-camelot`) answers 308 there. Before 2026-12-18 the listed address was kept, and the two addresses named each other (canonical one way, 308 the other), so Google indexed neither cleanly. The old catalog layout is kept only for a listing the register has no record of | BUILT 2026-12-18 |
| 2 | One price per project, one resolver every surface reads | TARGET |
| 3 | Daily whole-site check: two pages for one project, a price that differs between pages, a paperwork-name address with a known name, anything over the first screen, an agent called our partner | TARGET |

## How a project page is chosen (LIVE)

`frontend/app/projects/[slug]/page.tsx`, for `/projects/<slug>`:

1. A retired House Deal address (`RETIRED`) 308s to the project's own page.
2. **An agent catalog project** (`/api/v1/public/projects/<slug>`, an `agent_projects` row with agents): the register record of its
   MahaRERA number (`registerOfListing`, by regno, so a tower finds its project) is the page, at its own final address; the
   catalog address 308s there (2026-12-18). Only when the register has no record does the old catalog layout (agents box,
   catalog FAQ) draw it at the catalog address.
3. **Any other slug** is a register page. A tower's or an old address 308s to its project's page at its final address, whether
   or not an agent lists it; one redirect, never a chain.

Every link names the final address: the agent's listing page and its canonical (`projectPageOfListing`, a `/pune/` address),
the sitemap (`finalOnly` drops a moved or old address), `/llms.txt`, the hot strip (`spotlight` sends `path`), the "marketed
together" link (`project_page` sends the group at its primary's address) and the newsroom's checked-project links. A page out of
search keeps its video watch page out of the video sitemap and its `/from-space` page out of search too.

Who sells it shows from the price sheet, not from the layout: `property-facts` returns the newest agent listing's `offer`
(price sheet, photos, videos) and, when that agent is a partner (not the house account), the page says "Listed by <agent>"
with a link to the listing on the agent's own page. Ivara and Camelot are both House Deal's that way. Enquiries go to the
Avasetu team (`projectLead`), never straight to the partner.

The sub-pages (`/video`, `/from-space`) and the picks pages (`/compare`, `/shortlist`) read a slug through `getPageRegister`,
which accepts the old catalog slug too. A sub-page keeps the register slug in its canonical (the address the video sitemap lists);
compare and shortlist keep the slug the buyer picked.

## What we watch

Search Console, weekly: impressions and clicks of renamed pages (old + new address together) against the four weeks before;
"Page with redirect" in the Pages report rising by the renames and nothing else; no new 404s. Stop the renames
(`RENAMES_PER_DAY=0`) if renamed pages lose more than the site as a whole over two weeks.
