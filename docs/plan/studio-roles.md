# Studio roles

BUILT 2026-12-15. Code: `backend/app/modules/onboarding/roles.py` (rules and the one writer of `users.studio_role`),
`/team` routes in `onboarding/router.py`, Studio `lib/app/team.ts`, `components/app/agents/useIsOwner.ts` (`useRole`),
`components/app/admin/TeamScreen.tsx` (`/studio/team`).

## The four roles

| Role | Who | Leads | Assign leads | Listings, marketing | Owner screens (SEO, site, content, newsroom, press, admin, agents, team) |
|---|---|---|---|---|---|
| admin | the owner, and anyone the owner makes admin | every lead of the house | yes | yes | yes |
| presales | the house's lead desk | every lead of the house | yes, to agents and sales | no | no |
| sales | an in-house closer | the ones given to them | no | no | no |
| agent | a partner agent (default) | their own | no | yes | no |

- A user with no `studio_role` is admin if they are a superuser or in `CONCIERGE_OWNER_IDS`, else agent. Nothing changed for
  any account until the owner gives it a role. The owner's own account is always admin and cannot be changed from Studio.
- Presales, and an admin who is not the owner, work on the house account: the account that holds leads nobody was given yet
  (`WHATSAPP_OWNER_AGENT_ID`, else the first owner id; the lead desk's owner). `roles.desk_id(user)` is that account on every
  lead route (`/inbox/*`, `/conversations`, `/lead-board`, `/lead-desk`, `/buyer-mind`), so they see and act on the owner's leads.
  Each person's own "available" switch on the lead desk stays theirs.
- Sales are passed leads like agents, so a sales person needs an agent profile (they sign up at `/join`) to show in the pass list.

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

## Not done yet

- Who passed which lead is still recorded as the house (a pass's `by`). Notes, calls, stage changes, Act now's call outcomes and
  Mark done record the person since 15 Dec 2026 (docs/plan/studio-crm.md step 6).
- The owner's Claude Desktop assistant (`modules/assistant`) still only answers the owner's device key.

**Desk (admin and pre-sales).** Studio > More > Coverage (`/studio/desk`) says which agents get which area; pre-sales read it, only an admin changes it. The leads per agent and area are the overview on top of Leads > Pipeline, with filters for agent, area, waiting on us and a search. See docs/plan/studio-coverage.md.
