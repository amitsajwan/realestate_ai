# Studio as a CRM

STARTED 2026-12-15. Studio already does most of what a real estate CRM does for buyers who came through us. This plan is the
order in which it grows into the one place an agent or the house keeps **every** buyer and every deal, wherever they came from.

## What is already there

| CRM piece | Where it lives |
|---|---|
| Contact and lead record, one per number per account | `contacts` (tracking), `tracking/service.py` |
| Stages: New, Contacted, Site visit, Negotiating, Won, Lost; won/lost outcome with price and lost reason | `tracking/schemas.Stage`, `tracking/outcomes.py` |
| Requirement (BHK, budget, area, timeline, financing), stated or read from messages | `tracking/requirement.py` |
| Score and temperature from site activity | `tracking/scoring.py` |
| Who is waiting for whom; logged calls with a note; follow-up dates | `tracking/contact.py`, `StageUpdate` |
| Response clock and timeline; booked call-backs and site visits with reminders | `inbox/desk.py`, `inbox/appointments.py` |
| WhatsApp, Messenger, Instagram and website chat on the lead | inbox, whatsapp, chat |
| Passing leads to agents; area/project routes; lead board | `inbox/handover.py`, `inbox/board.py` |
| Roles: admin, presales, sales, agent | `docs/plan/studio-roles.md` |
| Listing matches and a follow-up draft | `tracking/matching.py`, `tracking/followup.py` |
| Results: deals, performance, where leads came from | `/studio/results`, `tracking/performance.py`, `/inbox/origins` |

## What is missing, in order

1. **Add a buyer by hand.** DONE 2026-12-15. Until now every lead came from the website, a chat or Meta, so walk-ins, calls to
   the agent's own phone and referrals lived in the agent's head or notebook. Leads > `+ Add buyer`
   (`studio/components/app/AddBuyerSheet.tsx`) posts to `POST /inbox/leads` (`TrackingService.add_by_hand`): name, mobile, how
   they met (walk-in, phone call, referral, past client, site board, other), and optionally BHK, budget, area, timeline and a
   note. The agent ticks that the buyer agreed to be contacted; it is stored as the lead's consent with who recorded it. A number
   already on the account is not added twice: the note goes on that lead and Studio opens it. Stored with `channel: "studio"`,
   `source` = how they met, `added_by` = the signed-in person (a presales person adds to the house account).
2. **Bring in an agent's existing buyers.** DONE 2026-12-15. `/studio/import` (linked from the Add buyer sheet): paste a list, a
   copy from a sheet, or pick a CSV. Studio finds the columns (`lib/app/importBuyers.ts`: by a header like Name, Mobile, Area,
   Budget, BHK, Notes, else by the shape of each line); `POST /inbox/leads/import` (`tracking/importing.py`) checks every row with
   `save` false and says what happens to it (added, already a lead here, repeated in the list, or no name / not an Indian mobile),
   then with `save` true and the consent tick adds the new ones. Up to 500 at a time, one source and one stage (talked to them:
   Contacted; not yet: New) for the batch. A number already on the account is left as it is. Imported buyers carry
   `imported_at`: they start no first-call clock (`inbox/clock.start_of`) and are not leads that came in (`leadcount.is_lead`,
   the weekly report, Today's new enquiries, a listing's daily enquiries), so an import of 300 old clients reads as nothing new
   anywhere but Leads and the pipeline.
3. **Edit a buyer, and merge two leads that are the same buyer.** DONE 2026-12-15. The lead page has Edit (`EditBuyerSheet`):
   name, main number, other numbers, BHK, budget, areas, timeline. Only what changed is sent (`PATCH /inbox/leads/{id}/details`,
   `tracking.service.edit_lead`); what the agent types is stated. A new main number keeps the old one as an other number; a number
   that is already another lead on the account changes nothing and the sheet offers to merge the two. "Same buyer as another
   lead?" searches the account's leads. Merging (`POST /inbox/leads/{id}/merge`, `tracking/merging.py`) keeps the open lead and
   gives it the other's notes, calls and stage changes in time order, its website visits, its chats (wiring relinks
   `whatsapp_conversations`, `dm_conversations` and `chat_sessions`), its requirement, its number, the earlier "came in" date and
   the further open stage. The other lead is removed and `lead_merges` keeps where it went, so an old link or alert opens the kept
   one. Not carried over: the removed lead's response clock (it closes), its buyer-mind brief and board marks (by lead id), and its
   booked call back or visit when the kept lead has one of its own.
   - **One lead per number** (1 Jan 2027). Every path that takes a number looks it up first (`tracking/samenumber.py`): the main or a
     second number, however written, on the house's logins and what they passed on. An agent's own buyer stays separate from the
     house's. The older duplicates are listed on Studio > Leads > Duplicates (owner and admin, `tracking/duplicates.py`,
     `GET /inbox/duplicates`); nothing is merged until Merge is pressed. The lead that stays is the one being worked on, then the
     furthest stage, then the oldest; a real name replaces "WhatsApp buyer"; a STOP or wrong number on either is kept. Every merge,
     the manual one too, keeps a copy of both in `lead_merges`, so **Undo** puts them back, with their chats.
4. **Pipeline board.** DONE 2026-12-15. Since 22 Dec 2026 a buyer an agent has can be moved by the desk too (admin and presales): the
   card's More, a drag, or the lead's page (`MoveLead.tsx`, one component for all three) changes the stage with a note, or takes the lead
   back (`/lead-desk/{id}/take-over`). `update_stage(passed=)` allows stage, note and deal value on a lead this account gave out; calls
   and the follow-up stay the holder's. A reply a person types in a WhatsApp or website chat moves New to Contacted
   (`tracking/replied.py`), like a logged call and our approved message; the bot's replies move nothing. Leads has a List / Pipeline switch; `/studio/pipeline`
   (rules in `studio/lib/app/pipeline.ts`; the screen has been `components/app/leads/` since 24 Dec 2026, see the end) shows a column per stage. On a computer the
   columns sit side by side and a card is dragged to another; on a phone they scroll sideways and each card has Move. A move asks
   what the lead page asks: a note, and on Negotiating the expected value too; Won and Lost open their sheets (and Won offers to
   mark the listing sold). A card's `+ Value` sets the lead's `deal_value_inr` (`PATCH /inbox/leads/{id}` with
   `deal_value_inr` alone; 0 takes it off). Column counts and worth come from `GET /inbox/pipeline` (`tracking/pipeline.py`) over
   every lead of the account, because the card list stops at 200: open stages add up only typed values and say how many had one
   (nothing is guessed from a budget), Won adds deal prices, and Won and Lost cover the last 30 days.
   Each card says what the buyer asked about (`aboutOf`: the project, else the listing, else their own words, else "Added by
   hand"), where (`area` from the lead: the first area they named, else the project's, `areastats.leadlinks.page_links`), what
   else they want, and where and when they came in (owner, 15 Dec 2026: "from pipeline I don't know what the lead was"). Admin
   and presales (`roles.manages_leads`) also see the buyers the house passed on (`?passed=true` on `/inbox/leads` and
   `/inbox/pipeline`, each with `holder`): such a card says "With <name>", a card nobody has says
   "Not given yet" with Assign (the lead page's `PassBox`), and a row of chips filters the board to everyone, not given yet, or
   one person. Since 22 Dec 2026 a row of Leads and a
   card of the Pipeline are one component, `studio/components/app/LeadCard.tsx` (a new detail is added once), and its rules are in
   `studio/lib/app/leadCard.ts`: one strip says what matters now (they wrote, late, not contacted, due today, waiting on them), the
   buttons follow it (Reply, Call, WhatsApp, Assign, or Message and Ask number while the number is hidden) and open the lead on that
   thing (`?do=call`), so a call is asked about and a message is read before it goes. More holds the move and the deal value. An open
   column lists the newest lead first, unless another sort is picked.
5. **One task list per person.** DONE 2026-12-15. Act now (`/studio/act`, `inbox/desk.py` `queue`) was already each person's
   first calls and today's follow-ups; it is now everything they owe, each lead in one place only:
   - **Buyer wrote** (1 Jan 2027, on top): the buyer's latest chat message, from the last 14 days, that no person has acted on
     (`desk.unanswered`: no message, call or note by a person, no status moved, no Mark done; the bot's replies do not count),
     newest first, however old the lead. Who wrote is read off the chats themselves (`tracking/contact.leads_in_chats`), because a
     website visitor's later messages did not move the lead. One taken off the board comes back when they write after that. A lost or
     not-interested buyer who writes or enquires again becomes New
     (`tracking/stages.reopen`); not after STOP or a wrong number. Leads are ordered by latest from the buyer (`buyer_at`).
   - **Waiting on us**: what a buyer asked for that nobody has done (`promises.open_request`, the rules the owner's lead board
     used alone until now: floor plans or a brochure to send, a visit to book, a call back, a WhatsApp chat waiting for a person,
     an agent who has not reported), broken promises first, then the newest (since 1 Jan 2027; before, the longest wait), with
     how long. On 15 Dec 2026 60 of 61 were
     late and only the lead board showed them. **Mark done** asks what was done and is open to the lead's holder as well as the
     owner (`POST /lead-desk/{id}/done`); the mark stays the board's (`board.mark_done`, the one writer of `lead_board_done`) and
     the words go on the lead as a note.
   - **Follow-ups due**: every follow-up date up to tonight, however late, late ones marked. Before, one more than 14 days late
     fell off every list.
   - The tab's count is all four (`owedCount`). The owner also gets **Who owes what** (`desk.owes`): per person holding leads,
     the first calls past their time, buyers waiting over 12 hours and follow-ups past their date.
6. **Who did what.** DONE 2026-12-15. A note, a call and a stage change record the person signed in (`update_stage(..., by=)`),
   not the account they work on, so presales and sales are told apart on the house's leads; Act now's call outcome and Mark done
   too. Names come from the agent page, else the account (`onboarding.roles.names`), on the lead's notes (`by_name`), the
   board's history and Act now's timeline.
7. **Deal steps for new projects.** After Won: EOI or token, booking, agreement, registration, each with a date and amount, and
   the commission expected and received.
8. **Reports.** Funnel per source and per person (lead to contacted to visit to won), time to first contact, lost reasons,
   pipeline value. The numbers come from `contacts` and `lead_clocks`; nothing new is collected for them.
9. **Groups and messages to them.** Tags and saved filters ("2 BHK Baner under 90 L, warm"), and a WhatsApp template to a group
   only through `social.distribution.send` with its daily caps; nothing is sent by an AI.

## Rules this keeps

- `contacts` has one writer, the tracking module (ARCHITECTURE §4); other modules read it through its query functions.
- A buyer is contacted only with consent: the website asks the buyer, Add buyer asks the agent to confirm it.
- Leads stay per account: every read and write is filtered by `agent_id` (`roles.desk_id` for presales and admins).

## Leads, Dashboard and Home as the team asked (24 Dec 2026)

Where this differs from the steps above, this is what runs. The team's words: tracking was complicated, moving between leads lost your
place, Lost and Not interested are different things, and the agent/area table does not belong on the Pipeline.

**Three places, one question each.** Home: what do I do now. Leads: where is each buyer. Dashboard: how are we doing.

**Seven states.** New, Contacted, Site visit, Negotiating; then Won, Lost, Not interested. *Lost*: we worked on it (a visit, price talk)
and it fell through. *Not interested*: we reached them and they said no before that. Never added together. A buyer who visits and then
says no is Lost; one who never answers stays open with follow-ups, then is closed as Not interested with the reason "not responding".
The list and its rules are in `backend/app/modules/tracking/stages.py` and `studio/lib/app/stages.ts`; nothing else lists states. Leads
saved before as lost with the reason "not interested" move over once at the API's start (`stages.split_lost`), except the ones that had
a visit or price talk, which stay Lost.

**New and Contacted say what a person did** (owner, 27 Dec 2026: "leads status not clear, what is new, what is contacted"). *New*: nobody
on our side has called or written, even if the bot answered. *Contacted*: one of us called, picked up or not, or wrote. The automatic
WhatsApp follow-up used to move a lead to Contacted, so of 34 read as Contacted 23 had only had automatic messages; it now leaves them
New. `tracking/contact.py` sends `person` with the contact status, and while it is false the card says "Bot replied ... nobody has called"
(a note of what somebody did, as Mark done keeps, counts as a person). Such a note, and Mark done, move a New lead to Contacted as a
logged call does (owner, 27 Dec 2026: "Contacted is when human contacts"). A note about the record ("Repeated lead") or of something to
do ("Share the projects list") does not: `contact.worked_note`. New leads a human had contacted before are moved at the API's start.
Every open card says its state, each column says what it means, and Home's New lead is exactly the New column. The Dashboard's Contacted
step does not count automatic moves. The leads from before go back to New once at the API's start (`tracking/untouched.py`, which also puts the lead board's Mark done words on the lead), except those
an agent or a sales person has or had (they may have called from their own phone) and those a person called, wrote to or noted something on.

**What Leads shows is one function.** `leadsIn(leads, view)` in `studio/lib/app/leadsView.ts` holds the filters, the sort and the tabs. The
Pipeline, the List, the arrows on an open lead, Home's groups and every number that can be tapped on the Dashboard ask it, so a number is
always the number of leads it opens (`__tests__/app/pipeline-desk.test.tsx` taps them all). A new filter or sort is added there once.

| Screen | Component (`studio/components/app/`) | What it does |
|---|---|---|
| `/studio/pipeline`, `/studio/leads`, `/studio/leads/<id>` | `leads/LeadsWorkspace` (the layout of all three) | Pipeline or List under the same bar; a lead opens over the right side. ← → follow the order on the screen, ✕ or Escape returns to the same place. The filters stay while the person moves around (this browser tab); named ones become tabs (this device). |
| `/studio/dashboard` | `dashboard/DashboardScreen` | The numbers now, `OverallTable` (by agent or by area), and how far the leads that came in got, by source and by visit (`GET /inbox/reach`, `tracking/reach.py`) |
| `/studio/pipeline/columns` | `leads/ColumnsScreen` | Admin only: rename, order, hide and add columns, for everyone. A column counts as one of the seven states, so no report changes (`tracking/columns.py`, collection `pipeline_columns`) |
| Home | `home/LeadGroups` | New lead, Need attention, Overdue, Scheduled today. A lead is in one at most: a New one is always in New lead, for the rest the first thing its card says (`leadCard.nextStep`) decides |

**Newest first** is the order Pipeline, List and the Lead board open in (owner, 27 Dec 2026), and Home's New lead. The sort is in sight on a phone too.
**Needs us first** is one of the other orders, and the one inside Home's other three groups: waiting on us (longest first), late follow-ups,
today's, then the latest activity.

**Moving a lead** is `MoveLead` everywhere. An open state asks for a note, then "When next?" unless a visit time was given; Won, Lost and Not
interested ask their own question. After a site visit's time has passed the card asks "How did it go?" for 14 days (`VisitSheet`: what
happened, what is stopping them, what next; `tracking/visitresult.py`). A lead with no follow-up, no visit and nothing happening for 3 days
says "No next step".

**The buyer is looking again.** When a warm or hot buyer opens a project page after a day away, whoever works them gets one alert a
day at most (`tracking/comeback.py`).

**Not built, on purpose:** leads from property portals (needs their access), booking and payment steps, call recording, location check-in,
bulk WhatsApp. Act now and the Lead board stay in the menu until the team says Home and the Dashboard replace them.

## The owed list and "is this finished?" (2027-01-02, idea 2 of the ranked plan)

- Act now's "Waiting on us" is split into "Plans and prices to send", "Calls to make" and the rest, with counts.
- A request with a team note written after it asks "Is this request finished?" on its card, and the lead page asks right after a
  note is saved. Only "Yes" marks it done; a note alone closes nothing.
