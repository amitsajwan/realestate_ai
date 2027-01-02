# One project, one page: how registrations are merged and how their facts are said (2026-12-11)

Labels: **LIVE** = running in production, **BUILT** = in the code, not deployed, **NEW** = to build.

Owner, 2026-12-11: merges are automatic; "manual only if we have doubts, location mismatch etc."

## 1. Three levels

```
Registration  one MahaRERA number. Its facts are what MahaRERA filed. Never merged, never edited, never copied into another.
Project       the registrations one page stands for (cluster_id on each record; one is the primary, the page's own record).
Page          one per project. The other registrations' addresses answer 301 to it.
```

## 2. Which registrations are one project

Code: `backend/app/modules/areastats/clusters.py` (`assign_clusters`, run by `pages.assign_all` and by every owner decision).

| Order | Rule (`rule_of`) | Decided by |
|---|---|---|
| 1 | `confirmed group`: an agent project's registrations list (`agent_projects`) | an agent |
| 2 | `owner`: Studio → SEO → To do, "Same project" (`owner_group`) | the owner |
| 3 | `name, promoter and pincode`: the name without tower and phase words (`cluster_key`) | code |
| 4 | `web proof`: a page found for one MahaRERA number prints the other's (`samegroup`) | code |
| 5 | `same name and place`: promoter + the name it is sold under + place (`identity_key`) | code |
| 6 | `same name, pin and builder`: a name it is known by, one pincode, pins measured within 150 m, one builder (`same_spot`, 2026-12-18) | code |
| asks | `close name` (BUILT 2027-01-02): one builder ("India" in the firm's name set aside), one area, and names that match without the builder's word in front or with one letter off ("Nivaan Medows", "Nivaan Meadows"). Never merged by code: held for "Same project" in the To do (`near_asks`) | the owner |

Never, whoever asks: two different builders (`brands.one_builder`). One promoter filed with and without spaces is one builder
(`text.builder_id`), and so are companies whose names all say one brand (Goel Ganga India and Goel Ganga Heights); a registration
with no promoter on record says nothing either way, but joins only by rule 6 (measured pins) or the owner's "Same project". Owner,
2026-12-18: "manual finding this is not possible, so we need this thing to be automated". Rule 6 also reads a registration's
selling names and drops a brand's word in front ("Gera Joy On The Tree Tops" is "Joy on the Treetops"). Before 2026-12-18: Goel Ganga Asmi's two Wakad registrations, "SHANTI MOHAN DEVELOPERS LLP" and "SHANTIMOHANDEVELOPERS LLP", were two
cards in every list of the area page. A name group keeps the id `cluster_key` already gave it. The name without tower and phase
words also drops "Part 2", "PART2", "Ph2", "Bldg-A" and a closing "- T4" (Pristine Allure, Raheja Vistas). Never by a rule: registrations the owner said are apart (`split_apart`,
`respect_apart`; BUILT 2026-12-11, before which only rule 4 read it) or split by hand (`cluster_skip`).

### Doubts (BUILT 2026-12-11)

`clusters.doubts` says why a group a rule made (3 to 6) may not be one project:
- the pins measured on the projects (Google's place, checked) are more than `samegroup.FAR_KM` (1.5 km) apart;
- where any registration has no measured pin: different pincodes, or different places.

Close measured pins clear different pincodes: a project can straddle one.

`clusters.hold_doubts`, on a group with doubts:
- **held**: a new group, or one taking in registrations. Not applied: the pages stay as they were, and what was already one
  page stays one. Listed first in Studio's To do with the reason ("Not merged yet: pins 3.3 km apart"). "Same project" makes
  it (an owner group); "Keep separate" ends the question.
- **check**: already one page. Stays merged, so no address 301s back and forth, and is listed with the reason. "Keep merged"
  confirms it; "Split apart" splits it.

Groups 1 and 2 are decisions and are never held. The doubt is on each member's record as `cluster_doubt` {cluster, with,
why, held, rule}; `seo.splits.doubted` makes the To do rows.

### The log (BUILT 2026-12-11)

`project_merges`, append-only, one entry per change: {at, action (merged, split, changed, held, check), cluster_id, rule,
before, after, primary, doubts}. A run that changes nothing writes nothing. Each record of a group logged as merged, split or changed in the last day gets
`shown_changed_at` once (`clusters._date_changed_groups`), so its page's date moves and the rebuild loop remakes the page, the
area list and the builder page within minutes (2026-12-18: before it, Wakad kept both Ganga Asmi cards after the merge until its
copy aged out a day later).

## 3. How facts are said

A fact belongs to the level it describes. A number on a page is either the whole project's ("across its 6 MahaRERA
registrations") or names its registration ("Phase 5: 232 homes"). CLAUDE.md rule 11.

**Registration facts** (MahaRERA): number, promoter, registration date, completion date filed at registration and now, homes,
bookings and their dated readings, buildings, status. The project page's towers table shows them per registration.

**Project figures**, worked out from the registrations in one place, `pages.project_scope`, never stored:

| Figure | Rule | State |
|---|---|---|
| Homes | summed over registrations that report a count | LIVE; shops' registrations still counted (NEW: homes only) |
| Booked | summed over registrations that report both, against their homes | LIVE |
| Booked lately | each registration's window added up over the joint span | LIVE on the page (`pagefacts.sales_of`); top lists BUILT 2026-12-11 |
| Possession | first to last filed date; "passed" only when every part's has | LIVE |
| Finished | only when the last part's date is over a year past (`pages.project_old`) | place lists BUILT 2026-12-11 |
| Date moved | how many registrations the builder moved, up to how far, net of MahaRERA's 2026 extension | top lists BUILT 2026-12-11 |
| Can still buy / sold out | open homes summed; sold out only when every part is | cards LIVE; top lists' `buyable` NEW |

Every reader goes through it: lists, top lists and their picks, place counts, Home Plan, compare, chat, the knowledge index.
Left to move (NEW): `buyable` and the "Builder that keeps its dates" pick in `seo/facets.py`.

**Project facts** (builder's site, property sites, brochure): name, prices, amenities, land and open space, photos, plans. Today
on the group primary's record (`pages.group_primary`); NEW: keyed by the project, so a change of primary loses none. A price
sheet printing several numbers is their project's (`pages.price_family`).

**When sources disagree**: MahaRERA wins on what it files, then the builder's own site, then property sites. A web fact the
register disproves is dropped (`pagefacts.against_register`); the rest show their source and read date.

**A split**: the registrations' facts are untouched (never moved). Project facts stay with the page that keeps them.

## 4. Next

1. Homes-only counts in `project_scope` (a shops' registration counted apart).
2. Move `buyable` and the top list's picks onto `project_scope`.
3. Project facts keyed by the project, not the primary (stored data moves: plan it with the owner).
