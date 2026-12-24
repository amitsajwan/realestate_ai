# Agent teams, one lead page, follow-up alerts, nearby projects (22 Dec 2026)

From Sharad's review and the owner's decisions, 22 Dec 2026. This file is the contract the pieces are built against.

## What was decided

1. **Flow:** buyer → root pre-sales → agent → the agent's sales person. Pre-sales passes to an agent; only the agent assigns inside
   their team. The lead stays the agent's: assigning records who works it, it does not move the lead.
2. **Roles:** pre-sales and sales are for leads only (no listings, content, SEO, settings). An agent adds their own sales people by
   name and mobile number, without asking us. A sales person needs no agent sign-up, site or MahaRERA number; they sign in with
   their number and a code. An agent's own pre-sales is possible later. No role but admin gives house roles.
3. **One person, several chairs:** root pre-sales can also be sales in an agent's team. One login; Studio has a switch.
4. **Numbers:** a sales person sees a buyer's number only once **their agent** shows it to them, whichever way the lead came. The
   agent can only show a number the agent can see: pre-sales approves for the agent first, then the agent for the sales person.
   Hiding it from the agent hides it from the sales person too.
   **Which leads a sales person sees** (owner, 25 Dec 2026: "sales will see only assigned, not all"): only those assigned to them, by hand
   or by area. For a few hours that day they could look at all of their agent's, read only; that is gone.
   **Areas** (owner, 25 Dec 2026: "when agent create a sales, it should select areas that sale will handle, then by default it will go
   to that sales. In case agent can individually move a lead from one sale to another. Similarly pre-sales can move a lead from one
   agent to another"): below, "Areas and moving".
5. **An agent's own buyers** are not visible to root pre-sales.
6. **Follow-up:** any date and time, and an alert when it comes, to the person working the lead.
7. **Not interested:** one tap on the lead; since 24 Dec 2026 a state of its own, not a reason for Lost (docs/plan/studio-crm.md, end); everything that stops for Lost stops.
8. **Nearby projects:** 2 km and 5 km, all projects, sold-out ones marked and last; those of the same area without a checked
   position in their own group, without a distance. The public project page has the same 2 km / 5 km list, measured from the project
   (owner, 22 Dec 2026; `areastats/around.near_page`, docs/plan/seo-system.md section 11).
9. **One page for a lead:** chat, details, projects and activity in one place; nothing sends the person to the Inbox and back.

## Architecture

- `onboarding/seats.py` (identity) answers "who, on whose leads, narrowed to what" for a request. Owns `team_members`. A route that
  touches leads depends on `current_seat` and honours `seat.only`, or on `whole_desk`, which refuses a sales chair. Fail closed.
- `contacts` keeps one writer, tracking. New fields: `assigned_to`, `assigned_by`, `assigned_at` (the agent's sales person),
  `number_shown_to: {for, by, at}` (the agent showed the number to that sales person), `reminder: {at, by, set_at, alerted_at}`.
- `assigned_to`, `assigned_by`, `assigned_at` and `number_shown_to` are cleared whenever the lead changes account (pass, take back,
  hand back, clock reassign) and when the person leaves the team. Reassigning clears `number_shown_to`.
- Who is told about a lead: `tracking.due.worker_of(lead)` = `assigned_to`, else `agent_id`.
- Whether a number shows: `tracking.due.phone_hidden(lead, viewer)` stays the one question. `viewer` is the person for a sales chair
  (hidden unless the account may see it and `number_shown_to.for` is them), the account otherwise.
- Alerts are rows per person. One for a sales chair opens `/studio/...?team=<account id>`, so Studio sits in the right chair.
- `reminder.at` is separate from `follow_up_due_at`, which the system also moves. Setting a reminder sets both; the system moving
  `follow_up_due_at` never changes `reminder`.

## Areas and moving (25 Dec 2026)

- `team_members.areas` are place keys (`core/pune_places.py`), picked in My team when the person is added and changeable there.
  `areas_from` is since when: leads that came earlier stay, unless the agent ticks "also my open leads there that nobody has" (null).
- The agent picks only from **their own areas** (owner, 25 Dec 2026: "agent is given areas like kharadi, wagholi ... when assign a sales,
  it need to check only areas it have"): the places Coverage sends them leads of (`Coverage.places_of`, through the `sent_places`
  hook); an agent given none has the ones named on their site. The server refuses any other. An area taken from the agent later stays
  on the person until the agent takes it off. A person's areas show in My team and in the Assign list.
- **Several leads at once** (owner, 25 Dec 2026): Leads > List > Select, tick (or Select all, after a filter), pick the person, Move.
  `POST /inbox/leads/assign {lead_ids, user_id}` -> {assigned, skipped}, by the same `assigning.assign` as one lead, with one alert.
- An area is one sales person's (owner, 25 Dec 2026: "if one area is already given to a sales person, it should not be checked for other
  one"): the picker shows who has it and the server refuses it (409). Someone switched off holds none; switched on again they have
  those nobody took over.
- `tracking/assigning.by_area` gives each open lead nobody has to the person who handles its place (the first area the buyer named,
  else the project's: `TrackingService._place`, the same area the card shows). It is one pass, every minute in the `lead_clock` loop, so it covers every way a lead reaches an agent and an area
  learnt later. The person gets one alert, however many came at once. The number stays hidden until the agent shows it.
- The agent's hand wins. A lead someone has is never moved by areas, and one the agent took back carries `kept_by_agent` and is left
  alone until they give it by hand; that ends when the lead changes account.
- Between sales people: the agent, on the lead (Change) or from the card's menu. Between agents: pre-sales, "Move to another agent" in
  the menu of a lead given out (`POST /lead-desk/reassign`: take back and pass in one go, checked first so a wrong pick leaves the
  lead where it was, with a note of who moved it). An agent's own buyer cannot be moved.

## API (all under /api/v1, bearer; header `X-Studio-Team: own|<agent account id>`)

| Route | Who | What |
|---|---|---|
| `GET /team/me` | all | as today for the chair in use, plus `team: "own"\|id`, `sales_chair: bool`, `runs_team: bool`, `chairs: [{team, name, role}]` (own desk first, if they have one) |
| `GET /team/mine` | agent at own desk | `{items: [{user_id, name, phone, active, added_at, open_leads, areas, area_names}]}` |
| `GET /team/places` | agent | the agent's own areas: `{items: [{key, name, zone}]}` |
| `PUT /team/mine/{user_id}/areas` `{areas, open_too}` | agent | whose new leads go to them by themselves |
| `POST /team/mine` `{phone, name, areas?}` | agent | adds or switches on a sales person; the same shape as `POST /team/member` (`code`, `whatsapp_message`, `whatsapp_url`) |
| `PUT /team/mine/{user_id}/active` `{active}` | agent | off takes only this chair away; their leads here become unassigned |
| `PUT /inbox/leads/{id}/assign` `{user_id: str\|null}` | agent | assign, reassign, or null to take back. Returns the lead detail |
| `PUT /inbox/leads/{id}/number/team` `{show: bool}` | agent | show the number to the assigned sales person or hide it. 409 when the agent cannot see it. Returns the lead detail |
| `POST /inbox/leads/{id}/number/ask` (exists) | sales chair | asks the agent, not the house |
| `PATCH /inbox/leads/{id}` (exists) | holder | also `reminder_at: datetime\|null` (null removes; past times 422) and `outcome.lost_reason: "not_interested"` |
| `GET /inbox/leads/{id}/nearby?km=2\|5` | who can open the lead | below |

Lead rows and lead detail gain: `assigned: {id, name, at} | null`, `number_shown_to_assigned: bool`, `follow_up: {due_at, overdue}`
(detail has it; rows gain it), `reminder_at: datetime|null`, `last_note: {text, ts, by_name} | null` (rows).

Nearby: `{km, from: {kind: "project"|"area", name} | null, items: [N], same_area: [N], total}` with
`N = {slug, name, url, area, km: number|null, bhk, price_label, possession, sold_out}`; `items` nearest first, sold-out last.

`reminder_at` is given while the reminder is still to ring, null once it has (`follow_up.overdue` says the rest). Taking it off
also clears `follow_up.due_at` when that date came from the reminder.

Nearby, built (22 Dec 2026, `areastats/around.py`): finished projects are left out. A project counts as placed only when its own
position was checked (`pages.checked_pin`), not its area's centre. A buyer's project without one is measured from the middle of its
area (`from.kind` "area"); with no project, from the first area they want.

## UX

- **Lead page.** Always on top: name, heat, project with price, stage, who has it, next follow-up; actions Call, WhatsApp, Follow-up
  (Not interested is under Move to on Details since 24 Dec 2026). Phone: tabs Chat, Details, Projects, Activity (`?view=`), opening on Chat when the buyer waits for a reply, else
  Details. Wide screen: chat in one column, the other tabs in the next. The tab bar and actions stay in reach while scrolling.
- WhatsApp never sends on one tap (owner, 2026-12-22): "Write your own message" opens the AI's draft to edit and send from the person's
  phone, with AI help (other messages, one-tap changes, a note written up; `POST /conversations/lead/{id}/suggest`),
  and our approved message is shown word for word (`GET /conversations/lead/{id}/whatsapp`) with its own Send. The Inbox does the same.
- One box writes every message to a buyer (`MessageComposer`): the chat reply and the person's own message. A one-tap change goes into
  the box with Undo; what they typed meanwhile is never written over. The buyer brief in Details shows its suggested reply and opens this
  box with it; WhatsApp starts from the same words. Once the buyer writes again it is no longer offered until the brief is thought anew.
- One chat view (`ChatLog`), drawn like WhatsApp: photos and files we sent, photos the buyer sent (`GET /conversations/{id}/photo/{key}`,
  read from Meta, not stored, so only while Meta keeps them), buttons, days, and ticks from Meta's receipts. A buyer's photo is held
  back while their number is hidden, since it can show the number. Photos received before 22 Dec 2026 have no id and show as a label.
- Sending our WhatsApp keeps the person on the page and shows the message in Chat. An Inbox chat that has a lead opens the lead page
  on Chat; a chat without a lead keeps the Inbox page.
- **Follow-up:** one sheet: Today 6 pm, Tomorrow 10 am, 3 days, next week, or date and time. Says when the alert will come, and if
  alerts are off on this phone, says so and offers to turn them on.
- **Team:** agent sees "My team" (More). "Assign" on the lead lists their sales people with open lead counts. An agent's list can be
  filtered to "Not assigned". A sales person sees no Lead board, Team, Listings or marketing.
- **An empty Leads or Home says why** (`NoLeadsNote`, 25 Dec 2026): a sales person with none is told the agent has to assign them, or pick their areas, and
  someone with another chair gets a button into it. A person who already had a site of their own starts at their own desk, not the
  agent's team, so without this they saw an empty screen.
- **Switch:** in the header, only for people with two or more chairs, naming the chair: "Avasetu · Pre-sales", "House Deal · Sales".
- Targets 44 px, plain words, no horizontal scroll at 360 px, every state (loading, empty, error, hidden number) designed.

## Who builds what

| Piece | Owns |
|---|---|
| A. Teams and access (backend) | `onboarding/*`, access in every lead route, assignment, numbers, `delivery`/pass clearing, who is told |
| B. Follow-up, not interested, nearby (backend) | new `inbox/reminders.py`, `inbox/nearby.py`; small additions to `tracking/schemas.py`, `outcomes.py`, `service.update_stage`, `push.TITLES`, `clockloop.py` |
| C. Lead page (Studio) | `LeadDetailView`, new `components/app/lead/*`, `LeadsList`, the Inbox thread page, `outcomes.ts`, follow-up and nearby UI |
| D. Team screens (Studio) | `team.ts`, `useIsOwner.ts`, `AppShell`, chair header in the API clients, `components/app/team/*` (My team, `AssignBox`, `TeamNumberBox`, `ChairSwitch`) |

C mounts D's `AssignBox({lead, onChanged})` and `TeamNumberBox({lead, onChanged})`, where `onChanged(lead: LeadDetail)`.
