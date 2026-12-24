# Studio Desk: team summary and Coverage

**Status: LIVE once merged to `main` (deploys by itself).** Admin and pre-sales open Coverage under More > Coverage (`/studio/desk`) and the lead overview on the Dashboard.

Two screens for the people who manage leads (`roles.manages_leads`: admin and pre-sales). Sales and agents never see them.

## Summary: whose turn is it, and for how long

Every lead of the house (the owner's own and the ones the owner passed; the one lead definition is `tracking.leadcount`) sits in one
bucket, the same wherever it is counted (`inbox/summary.bucket_of`):

| Bucket | Meaning |
|---|---|
| Waiting on us | nobody has called or written, or the buyer wrote last (`contact.state_of`: not_contacted, waiting_you) |
| With the buyer | we reached out and it is their turn, or a talk is going on |
| Moving | site visit booked or price talk (stage `site_visit`, `negotiating`), nothing waits on us |
| Won / Lost / Not interested | closed |

A lead waiting on us is **late** when its response clock ran past the owner-alert time (`clock.overdue_minutes`: working hours, tighter
for hot leads) or, with no clock, when it has waited 24 hours (`summary.STUCK`). Counts only, no percentages (about three leads a day).
Colour follows waiting, never row size.

**Where it shows (owner, 21 Dec 2026):** the separate Desk > Summary screen is gone ("looks useless: what I wanted was a better
pipeline"). What a manager reads is a grid on the **Dashboard** (`dashboard/OverallTable`; on top of the Pipeline until 24 Dec 2026): a grid with a column per board stage plus **Waiting**
(open, and `contact.state` is not_contacted, waiting_you or not_delivered), grouped Agent > Zone > Area or Zone > Area > Agent (toggle).
The first row is Everyone and every row sums the rows it opens into. A name or a number opens Leads on exactly those buyers, and ← Dashboard
there comes back. Leads filters by several agents, several areas or whole zones ("East Pune"), waiting on us and search. The grid is a
tree (closed at first, arrows and Open all for the rest) grouped as set up in Coverage: the first area a buyer named is a Pune
place (the lead's `place`, from `core/pune_places.py`), which sits in the zone the admin put it in (`setupOf`). In the Area filter each zone is a tick box that opens with its arrow. It is
worked out in the browser from the leads the board already loads (`lib/app/pipeline.ts`: `overviewOf`, `zonesOf`; `lib/app/leadsView.ts`: `filterLeads`), so
it always agrees with the cards; the board loads at most 1000 leads (200 until 25 Dec 2026), which is enough today. The `/lead-desk/summary` routes and `inbox/summary.py` stay on
the server (the late rule and suggested agent live there) but no screen calls them now. More > Coverage (`/studio/desk`) is Coverage only.

## Coverage: which agents get which place

**Six zones** (owner, 24 Dec 2026): East, West, Central and South Pune, Pimpri-Chinchwad, and Others for the towns outside the city (four
for a few hours before that, with 50 of the 99 areas in Others). `pune_places.Place.region` says where an area starts; it follows
`Place.zone`, the grouping of the public pages and the newsroom, except the five in `SOUTH_FOR_LEADS` (Bibwewadi, Kondhwa, NIBM, Undri,
Mohammadwadi), which go with the south for leads only. **The database decides** (owner, 24 Dec 2026: "fix initial db"): the
first read of Coverage stores every area with its zone and its rule (`Coverage._store`, logged with what was there before), and from then
on `region` only says where an area added to the list later starts. Zones an admin had chosen before that are kept; one stored only
because the area got an agent follows the six (`_zone_kept`). An older zone that had a rule (`coverage.FOLDED`) stays until its rule is cleared.

**Moving an area** is a pick beside its name: every area is listed under its zone, the ones with buyers this month or an agent of
their own in view and the rest folded away. An area with no rule of its own follows its new zone's rule, and the screen says so. Agents' screens
(My team, the area filter) use the same zones through `Coverage.regions` (hook `seats.regions`).
**Pick agent** stands beside every zone and area and lists the agents at once; on a phone the settings open over the list (they used to
open under it, out of sight). Each row says "Agent: House Deal", "Agent: House Deal (from East Pune)" or "Agent: not set" (no rule here, not that there are no
agents), and the zone list beside it is labelled Zone (owner, 24 Dec 2026: the two read as one).

**An area goes only into a zone, never into another area** (owner, 24 Dec 2026: "area can go to zone only"). Until then an area was a
group of places, and Wagholi and Upper Kharadi had been put inside Kharadi, which hid their buyers in its count. Now one area is one
place: groups, merging, renaming an area and typing a new one are gone. A place still stored inside another area is read as an area of
its own with the zone and the rule of the one that held it, so nobody's leads change hands, and is stored that way (`Coverage._stored`, `_store`).

Two levels, edited by an **admin** (pre-sales read):

* **area**: a place in `core/pune_places.py` (the fixed list; a lead's place comes from its project, the page it came from, or what the
  buyer said, so nobody types a new one).
* **zone**: the six above, plus any the admin adds.

A **rule** on an area or zone: `inherit` (the zone decides, the default), `partner` (one agent), `turns` (round robin through an ordered
pool, skipping anyone Away), `presales` (nobody by themselves; stops the search). An area's rule beats its zone's.

Routing: `InboxService.route_for` = project rule, then Coverage, then the owner's old per-area rules (`lead_routes`), which still work
wherever Coverage has no rule. The first open of Coverage turns each old area rule into that area's partner rule. The automatic pass
(`followups.auto_passes`) now also runs on Coverage rules alone, and a lead moved on by the response clock (`desk._pick_next`) goes to
the area's pool, or nowhere when the area says presales decide. **Nothing moves until an admin sets a rule**: a new area starts as
"same as the zone", and a zone starts with no rule. `LEAD_CLOCK_ROUND_ROBIN` and `LEAD_CLOCK_MOVE_OWNER_LEADS` stay OFF as the owner decided
on 31 Oct 2026; Coverage does not change them.

Admin tools: move an area to another zone, set the agent of an area or a zone, add, rename or retire a zone (one you added, with no areas
in it). Only new leads follow a change. Every change is appended to `coverage_log` (who, what, before, after). The screen marks **areas
with buyers and no agent** (gaps), and says who the next lead goes to for each area.

Collections (inbox owns, ARCHITECTURE section 4): `coverage_zones` (only zones an admin renamed, gave a rule or added), `coverage_areas` (every
area), `coverage_log`. Routes (`/coverage`): `GET` (admin + pre-sales); `POST/PATCH/DELETE zones`, `PATCH areas/{place}`
`{zone_id}`, `PUT rules/{area|zone}/{id}` (admin).

## Not built yet

* An open-lead limit per agent (the pool skips only Away and agents without WhatsApp).
* Teams between zones and agents, and a team lead who sees only their team.
* A trends view (leads in, first call, visits, wins per agent and area).
