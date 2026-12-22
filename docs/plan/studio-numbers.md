# Buyer numbers in Studio: who sees them, who approves, WhatsApp after 24 hours

BUILT 18 Dec 2026. Owner, 18 Dec 2026: "not show number until user ask for call me, or visit ... Admin, presales can see anytime.
agents when assigned can only chat using studio ... they request for phone number admin or pre sales can approve that number ...
if 24 hr passed, then even we should be able to whatsapp, agent if assigned", and "think for future also, when we have more
agents and roles".

Code: permissions `backend/app/modules/onboarding/roles.py` (`CAN`, `can`, `role_can`, `with_permission`); asks, decisions and
the record `backend/app/modules/tracking/numbers.py` (collections `number_requests`, `number_log`); the approval routes
`backend/app/modules/inbox/numberdesk.py` and `inbox/router.py`; Studio `components/app/NumberPanels.tsx`, the lead page, Act now
and the Inbox thread.

## The rules

1. Every check asks for a permission, never a role's name. The table is `roles.CAN` on the server and `ROLE_CAN` in
   `studio/lib/app/team.ts` (the screens; the server decides). A new role is one row in each, plus its name in `ROLES`.

   | Permission | admin | presales | sales | agent |
   |---|---|---|---|---|
   | all_leads (every lead of the house) | yes | yes | no | no |
   | assign_leads | yes | yes | no | no |
   | see_numbers (anytime, on any lead they can open) | yes | yes | no | no |
   | approve_numbers (show, keep hidden, hide again; read the record) | yes | yes | no | no |
   | whatsapp_reply (inside 24 hours, and the website chat) | yes | yes | yes | yes |
   | whatsapp_templates (approved templates, any time) | yes | yes | yes | yes |
   | listings, marketing | yes | no | no | yes |
   | owner_screens, team | yes | no | no | no |

2. A lead the house passes to someone without `see_numbers` arrives with its number hidden (`contacts.phone_locked`). That holds
   for every way a lead is given: by hand, a rule, the lead board, the clock. Claim tells the team the person is on it; it no
   longer shows the number (it did from 6 Dec to 18 Dec, `docs/plan/lead-response.md`).
3. While hidden, the server leaves the number out of every answer to that person: the lead page and lists, the Inbox list and
   thread (the head and every message's text), the lead desk, alerts in Studio and on WhatsApp, the follow-up draft. They cannot
   change the number, merge the lead, or log a call. They can claim it, note it, move its stage and message the buyer from Studio.
4. The person holding the lead can ask for the number with a note ("Ask for the number" on the lead). Everyone with
   `approve_numbers` gets a Studio alert. When the buyer asks for a site visit or a call back (the chat bot's visit and call-back
   answers, WhatsApp, or the site's form), the lead shows on the approvers' Act now list without anyone asking, with the reason.
5. An approver opens the lead and taps "Show it to {name}", "Keep hidden" or, once shown, "Hide it from {name}", each with an
   optional note. The holder gets a Studio alert either way.
6. Leads passed before 18 Dec keep their numbers. An approver can hide one again.
7. The record: every ask and decision (who, when, note) and, once a day per person and lead, each time someone opened a lead
   page that showed them the number. An approver sees it on the lead ("Who asked, decided and saw it"). Text from a buyer's message
   in the record has numbers taken out.

8. **Inside an agent's team (22 Dec 2026)** there is a second step. The lead's sales person sees the number only once their agent
   shows it to them (`PUT /inbox/leads/{id}/number/team`, `contacts.number_shown_to` {for, by, at}), whichever way the lead came, a
   buyer they added themselves included. The agent can show only a number the agent sees (409 otherwise), and hiding it from the
   agent hides it from the sales person; showing it to the agent again does not show it to them. Giving the lead to someone else or
   merging it hides it again. They ask their agent, who alone hears of it; the request (kept under the sales person's id in
   `number_requests`) is the agent's `number.request` while it waits. The record names the person who saw the number.
   `tracking.due.phone_hidden(lead, viewer)` is the one question: `viewer` is the person for a sales chair, else the account.
9. **An id is not a way around it.** The Inbox's WhatsApp thread ids are the stored key in base64, which ends in the buyer's number.
   A sales chair, and since 22 Dec 2026 an agent the number is hidden from, gets `inbox.service.team_tid` instead (the lead and a keyed
   mark). A raw id from them is refused, and an id given while the number was hidden still opens the chat once it is shown. Their
   alerts carry no conversation id and no number, and alerts saved earlier are cleaned as they are read (`notifications.service`).

Not covered: the owner's Claude Desktop assistant already never shows buyer numbers or names. Studio has no lead export.
Agents' own enquiries (from their own site) are theirs and never hidden.

## Scaling to more people

- The lead belongs to whoever it was passed to (`passed_to`), so the holder is per lead, not per role. A team or area scope later
  is one more check in `numbers.holder_of` and `NumberDesk._team_lead`.
- Approvers are found from the team list by permission (`roles.with_permission`), so a new approving role is notified with no
  code change.
- The approvers' list reads the house's open leads with a hidden number, newest 400, and one request per lead (`numbers.waiting`).
  With hundreds of agents that becomes one query over `number_requests` joined to the leads; the shape of the answer stays.

## WhatsApp after 24 hours

WhatsApp allows free text only within 24 hours of the buyer's last message. After that only a template WhatsApp has approved
can go. That is WhatsApp's rule, not ours, so no setting in Studio can send free text after 24 hours.

What Studio sends now:

- Inside 24 hours, and in the website chat: the reply box on the lead and in the Inbox (`whatsapp_reply`).
- After 24 hours, or for a buyer who left a number in the website chat and never wrote on WhatsApp: "Message them on WhatsApp"
  sends our approved enquiry template once per 24 hours (`project_enquiry_v2`, falling back to `_v1`, when a project is known,
  else `enquiry_followup_v2`, falling back to `_v1`). Anyone with `whatsapp_templates` can send it, an agent with a hidden number
  included, because the server sends it and never shows the number. The buyer's reply opens 24 hours of free text in the Inbox.

Templates that would help, for the owner to submit in WhatsApp Manager as Utility (wording below; wiring each one into Studio's
send menu is a small change once WhatsApp approves it):

| Name | When | Wording |
|---|---|---|
| `visit_reminder_v1` | the day before a site visit | Namaste {{1}} ji, this is Avasetu. This is a reminder of your site visit to {{2}} on {{3}}. If you want to change the time, reply here. Avasetu team |
| `callback_reminder_v1` | when a call back was asked for | Namaste {{1}} ji, this is Avasetu. You asked us to call you about {{2}} at {{3}}. If another time suits you better, reply here. Avasetu team |
| `agent_intro_v1` | an agent takes over a lead | Namaste {{1}} ji, this is {{2}} from Avasetu. I will help you with {{3}}, which you asked us about. You can reply here with any question. Avasetu team |
| `project_update_v1` | a correction or update about a project they asked about | Namaste {{1}} ji, this is Avasetu. An update on {{2}}, which you asked about: {{3}}. If you have a question, reply here. Avasetu team |

`lead_checkin_v1` (submitted 30 Nov, "Did anyone reach you with the details you needed?") already exists for the still-looking
case. WhatsApp may move `project_update_v1` to Marketing if the update reads like an offer (a price cut, a discount), and a
Marketing template costs more and needs the buyer's opt-in; a plain correction of a figure stays Utility.
