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

## How the owner gives a role

Studio > More > Team: the person's mobile number and a role. They must have signed in to Studio once (`/join`), so an account
exists on that number. The change is stamped `studio_role_by` / `studio_role_at` on the user.

## Not done yet

- Who passed which lead is still recorded as the house (a pass's `by`). Notes, calls, stage changes, Act now's call outcomes and
  Mark done record the person since 15 Dec 2026 (docs/plan/studio-crm.md step 6).
- The owner's Claude Desktop assistant (`modules/assistant`) still only answers the owner's device key.
