# Studio Desk: team summary and Coverage

**Status: LIVE once merged to `main` (deploys by itself).** Admin and pre-sales open it under More > Desk (`/studio/desk`).

Two screens for the people who manage leads (`roles.manages_leads`: admin and pre-sales). Sales and agents never see them.

## Summary: whose turn is it, and for how long

Every lead of the house (the owner's own and the ones the owner passed; the one lead definition is `tracking.leadcount`) sits in one
bucket, the same wherever it is counted (`inbox/summary.bucket_of`):

| Bucket | Meaning |
|---|---|
| Waiting on us | nobody has called or written, or the buyer wrote last (`contact.state_of`: not_contacted, waiting_you) |
| With the buyer | we reached out and it is their turn, or a talk is going on |
| Moving | site visit booked or price talk (stage `site_visit`, `negotiating`), nothing waits on us |
| Won / Lost | closed |

A lead waiting on us is **late** when its response clock ran past the owner-alert time (`clock.overdue_minutes`: working hours, tighter
for hot leads) or, with no clock, when it has waited 24 hours (`summary.STUCK`). Counts only, no percentages (about three leads a day).
Colour follows waiting, never row size.

Screen: a strip of five numbers, then a matrix grouped by **agent, area or zone** with area chips and a 7/30/90-day window. A row's
number opens the leads behind it, longest waiting first; a lead nobody holds shows who the rule would give it to, with one tap to pass
(the existing pass). Computer: a table; phone: a card per row with a bar. The agent view adds the median time to first call.
Routes: `GET /lead-desk/summary`, `GET /lead-desk/summary/leads` (admin and pre-sales).

## Coverage: which agents get which place

Three levels, edited by an **admin** (pre-sales read):

* **place**: a place in `core/pune_places.py` (the fixed list; a lead's place comes from its project, the page it came from, or what the
  buyer said, so nobody types a new place).
* **area**: a group of places the admin names ("Wagholi belt"); a place is in one area at most. Our eight covered areas
  (`core/areas.py`) are seeded the first time Coverage opens.
* **zone**: pune_places' own zones (East Pune, ...) plus any the admin adds; a place no area holds still has its zone.

A **rule** on an area or zone: `inherit` (the zone decides, the default), `partner` (one agent), `turns` (round robin through an ordered
pool, skipping anyone Away), `presales` (nobody by themselves; stops the search). An area's rule beats its zone's.

Routing: `InboxService.route_for` = project rule, then Coverage, then the owner's old per-area rules (`lead_routes`), which still work
wherever Coverage has no rule. The first open of Coverage turns each old area rule into that area's partner rule. The automatic pass
(`followups.auto_passes`) now also runs on Coverage rules alone, and a lead moved on by the response clock (`desk._pick_next`) goes to
the area's pool, or nowhere when the area says presales decide. **Nothing moves until an admin sets a rule**: a new area starts as
"same as the zone", and a zone starts with no rule. `LEAD_CLOCK_ROUND_ROBIN` and `LEAD_CLOCK_MOVE_OWNER_LEADS` stay OFF as the owner decided
on 31 Oct 2026; Coverage does not change them.

Admin tools: create, rename, retire (zone you added, area with no places), move places between areas (the old area lets go, logged),
merge two areas (places and agents join, the old one is retired and kept), change an area's zone. Only new leads follow a change.
Every change is appended to `coverage_log` (who, what, before, after). The screen lists **places buyers asked about that no area holds**
(unsorted) and **areas with buyers and no agent** (gaps), and "next lead goes to" for each area.

Collections (inbox owns, ARCHITECTURE section 4): `coverage_zones` (only zones an admin renamed, gave a rule or added), `coverage_areas`,
`coverage_log`. Routes (`/coverage`): `GET` (admin + pre-sales); `POST/PATCH/DELETE zones`, `POST/PATCH/DELETE areas`,
`POST areas/{id}/merge`, `PUT rules/{area|zone}/{id}` (admin).

## Not built yet

* An open-lead limit per agent (the pool skips only Away and agents without WhatsApp).
* Teams between zones and agents, and a team lead who sees only their team.
* A trends view (leads in, first call, visits, wins per agent and area).
* Splitting an area in one step (move its places to a new area instead).
