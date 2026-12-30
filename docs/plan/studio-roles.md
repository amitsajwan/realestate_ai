# Studio roles

BUILT 2026-12-15. Code: `backend/app/modules/onboarding/roles.py` (rules and the one writer of `users.studio_role`),
`/team` routes in `onboarding/router.py`, Studio `lib/app/team.ts`, `components/app/agents/useIsOwner.ts` (`useRole`),
`components/app/admin/TeamScreen.tsx` (`/studio/team`).

## The four roles

| Role | Who | Leads | Assign leads | Listings | Marketing | Owner screens (SEO, site, content, newsroom, press, admin, agents, team) |
|---|---|---|---|---|---|---|
| admin | the owner, and anyone the owner makes admin | every lead of the house | yes | own list, any by its address; delete only own | yes | yes |
| presales | the house's lead desk | every lead of the house, not the buyers an agent brought in themselves | yes, to agents and sales | any agent's: add, edit, publish, sold or paused; no delete | no | no |
| sales | an in-house closer | the ones given to them | no | the house's: add, edit, publish, sold or paused; no delete | no | no |
| agent | a partner agent (default) | their own | no | own | yes | no |

- **Listings for presales and sales (30 Dec 2026, owner: "Give to sales and pre-sales add listing and related access by
  default").** They have no website of their own, so what they add is the house account's (`roles.listings_account`), with its
  photos, floor plans, brochure and facts to tick, and enquiries on it come to the house desk. They can't delete a listing
  (`remove_listings`) or market it: the campaign and reel routes stay on the person's own account. A sales chair in an agent's
  team gets none of this. Sales see no listing activity: those numbers are of the leads on their own account.
- **Presales work any agent's listings** (same day, owner: "Pre-sales can update and add any listings"; `all_listings`,
  `listings/access.py`). Their Listings screen starts on the house's, with a switch for every other agent (`GET
  /listings/accounts`, `?agent=`), and Add listing asks whose it is. What they change shows on that agent's pages. Activity, views
  and enquiries stay the house's listings only: an agent's buyers are not presales' to see.

- A user with no `studio_role` is admin if they are a superuser or in `CONCIERGE_OWNER_IDS`, else agent. Nothing changed for
  any account until the owner gives it a role. The owner's own account is always admin and cannot be changed from Studio.
- Presales, and an admin who is not the owner, work on the house account: the account that holds leads nobody was given yet
  (`WHATSAPP_OWNER_AGENT_ID`, else the first owner id; the lead desk's owner). That account is `Seat.account` on every lead route
  (`/inbox/*`, `/conversations`, `/lead-board`, `/lead-desk`, `/buyer-mind`), so they see and act on the owner's leads.
  Each person's own "available" switch on the lead desk stays theirs.
- **Every house account is one desk** (`roles.desk_accounts`, 25 Dec 2026). What the desk sees after giving a lead out covers leads given
  by any owner login, not only the one the house account uses: the lists, the Pipeline's totals, the lead itself and its chats. Leads
  and Home keep a given-out lead on presales' screens, with who has it; on Home the ones nobody has come first.
- Sales are passed leads like agents, and need no agent page: everyone switched on with the role sales is in the pass list, in Coverage
  and in the rules (`roles.sales_people`, 25 Dec 2026; before that they were in no list, so nothing could be given to them). Leads show
  for them once one is given. The lead clock's own hand-over still picks only verified agents.

Since 18 Dec 2026 every check asks for a permission (`roles.CAN`: see_numbers, approve_numbers, whatsapp_reply,
whatsapp_templates and the rest), not a role's name, and buyer numbers follow `docs/plan/studio-numbers.md`: admin and presales see
them; sales and agents see a lead's number once an approver shows it.

## How the owner adds someone to the team

Studio > More > Team > Add a team member: their mobile number, name and role (`POST /team/member`). Since 18 Dec 2026 they need
not have signed in before: the server makes their Studio account when the number has none, and in invite mode
(`JOIN_MODE=invite`, production) their sign-in invite, returning their personal code once with a WhatsApp message for the owner
to send. They sign in at `/join` with their number (a code also comes on WhatsApp each time) and go straight into Studio, with
no website step (`LoginResult.staff`). Adding a number already on the team changes its role and keeps its sign-in.

Each member has a switch (`PUT /team/member/{id}/active`). Off: `users.is_active` false, so every Studio route refuses them and
the sign-in screen says the account is switched off; in invite mode their invite is revoked. On again: a fresh invite and code.
The owner's account, and your own, can't be switched off. The list says when an on member can't sign in yet (no invite), which
adding them again fixes. Changes are stamped `studio_role_by/_at` and `active_by/_at` on the user.

A role change on a member's row still uses `PUT /team/role`.

## An agent's own sales people (22 Dec 2026)

The plan and the API are in `docs/plan/agent-teams.md`; the code is `onboarding/seats.py`, which alone writes `team_members`.

- **A chair, not a role.** One login can sit in several chairs: their own desk (the roles above) and sales in the teams of agents
  who added them. Studio names the chair in `X-Studio-Team`; the server checks it on every request. Without the header a person sits
  at their own desk, or, with no desk of their own, in their first team. The role that counts is the chair's: root presales in an
  agent's sales chair has none of the house's powers there.
- **What a sales chair sees:** a lead only while `contacts.assigned_to` is them, and a chat only through such a lead. Another lead
  answers 404, the same as one that does not exist. A route either depends on `current_seat` and passes `seat.only` on, or depends
  on `whole_desk` (or `runs_team`, `lead_manager`, `owner_seat`, built on it), which refuse the chair with 403.
  `tests/modules/test_agent_teams.py` lists the narrowed routes and fails on a new one that does neither.
- **The agent's team:** `GET/POST /team/mine`, `PUT /team/mine/{user_id}/active`, at most 30 people switched on. Adding someone
  never changes an account they already have (role, name, on or off), and the answer is the same whether they had one: `code` is
  always null, since a personal code would sign in to everything that number is ever given. They sign in at `/join` with their number
  and the code WhatsApp sends them, and go straight into Studio.
- **Switched off:** that chair is refused from the next request and their leads there go back to the agent. The sign-in invite ends
  only when it was made for a team and they have no other chair, no house role and no site of their own. An invite the house
  revoked is not opened again by an agent adding the number.
- **Giving a lead:** `PUT /inbox/leads/{id}/assign` (tracking/assigning.py). The lead stays the agent's. `assigned_*` and
  `number_shown_to` end when the lead changes account or the person leaves the team (`due.CLEAR_TEAM`).
- **Who is told:** `due.worker_of(lead)`. Reminders of the response clock, waiting buyers, booked calls and visits, and what the buyer
  writes go to the sales person, open in the right chair (`?team=`), and reach them on WhatsApp at the number they sign in with.
  The clock itself stays on the agent's account, so its limits and hand-backs are the agent's.

## Not done yet

- Who passed which lead is still recorded as the house (a pass's `by`). Notes, calls, stage changes, Act now's call outcomes and
  Mark done record the person since 15 Dec 2026 (docs/plan/studio-crm.md step 6).
- The owner's Claude Desktop assistant (`modules/assistant`) still only answers the owner's device key.

**Desk (admin and pre-sales).** Studio > More > Coverage (`/studio/desk`) says which agents get which area; pre-sales read it, only an admin changes it. The leads per agent and area are the overview on top of Leads > Pipeline, with filters for agent, area, waiting on us and a search. See docs/plan/studio-coverage.md.
