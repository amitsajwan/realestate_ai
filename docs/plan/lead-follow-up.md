# Lead follow-up and DM delivery (2026-10-23)

Since 6 Dec 2026 the response clock, Act now, alerts and their health rows have their own page: [lead-response.md](lead-response.md).

Two misses on 2026-10-22/23, found by the owner:

- **Akshay Manjarekar** tapped the "🔍 Check my project's MahaRERA status" ice breaker on Facebook and Instagram (23 Oct, 7:05 IST).
  Meta never called our webhook (no POST to /messenger/webhook, last dm_messages row 18 Oct). The app still receives DMs only from
  app-role users: Messenger App Review submitted 18 Oct, Instagram not submitted. Owner to reply by hand.
- **Rahul Thombare** (Hot 50) asked for the floor plans of Puraniks Abitante Fiore Phase 2A from the project page form (22 Oct, 22:15 IST,
  from Google): 2 BHK, Rs 50-80 L, 3-6 months, home loan. Nothing went to him until the follow-up template was sent by hand on 23 Oct.

## LIVE

- Form leads are stored in `contacts` with requirement (bhk, budget, timeline, financing) and first_touch.
- Studio lead button sends the approved `enquiry_followup_v1` template (inbox/service.py start); the bot then answers his replies.

## TARGET (code, later)

1. **Auto follow-up on form leads.** When a form lead has a WhatsApp-able number, send `enquiry_followup_v1` within minutes, same rules
   as the Studio button (once per 24 h, STOP respected). Today it waits for a person to press the button.
2. **Floor-plan form sends the floor plans.** The enquiry came from the floor-plan form: once the 24-hour window is open (he replies),
   the bot sends the project's floor-plan pictures, or says plainly that we do not have them yet and that the team will get them.
   Needs a project-aware template ("You asked for the floor plans of {{project}}") so the first message names what he asked for,
   not a generic "2 BHK home in Pune".
3. **Unanswered-lead alert.** A lead with no outgoing message after 2 hours goes to Studio Home ("Call today") and to the owner's
   WhatsApp/email, so a Hot lead is never silent overnight.
4. **DM delivery check.** Admin health shows the time of the last webhook POST per platform and whether App Review is approved, so
   "the bot did not reply" is visible as "Meta is not sending us messages" without reading logs.

## Studio gaps found 2026-10-23 (owner: "not clear how to track leads, what messages are going")

LIVE today: Leads = form/chat leads with stage, temperature, notes, site-visit timeline (events only). Inbox = conversations
(WhatsApp, DMs, comments, web chat). The two are separate, so a lead page does not show what was said to the person.

LIVE 3af3d9ce (2026-10-23): items 5, 6 (messages shown on the lead, reply stays in the Inbox thread), 7 (Answered / No answer;
"call back at" = the existing follow-up date) and the lead-page half of 9. Contact status = tracking/contact.py. The follow-up
template no longer starts the 12-hour bot hold (only a person's typed reply does), and moves a New lead to Contacted
(until 27 Dec 2026: now only a person's message or call does, studio-crm.md).

LIVE 52588f4d (2026-10-23): items 1 (auto follow-up, LEAD_AUTO_FOLLOWUP=true on the VM, owner's form leads, 2 min after they
come in, leads of the last 24 h only), 3 (one Studio alert per 2 h+ wait, kind lead_waiting; Home "Call today" lists waiting
leads live; no owner WhatsApp/email yet: that needs a paid alert template) and 11 (timeline points in the score). Loop:
inbox/followups.py, role conversations.

LIVE 2026-11-08: **the follow-up's questions go once.** A buyer told the bot "Kothrud, ready to move, to live in" and got the same three
questions from the Studio button 35 hours later. Now a lead who has replied on WhatsApp, or was already sent a template, gets the
approved `project_enquiry_v2` words ("Thank you for asking about 2 BHK homes in Kothrud ... You asked for a shortlist of homes. Our
team will call you shortly"). If it fails the person is told; the questions do not go instead. `inbox/service.py` start.

2026-12-29: **only what is missing is asked** (owner: a Ravet buyer asked for a call back and the follow-up asked which part of Pune).
The three questions go only to a buyer who named no area, asked for nothing and was never asked. Everyone else gets
`project_enquiry_v2` about what they told us ("homes in Ravet ... You asked for a call back"), and a refused send no longer falls back
to the questions. On WhatsApp the project card and the size question read the website lead first, a shortlist sent from an area list
keeps that area, and "In next month" after "Another day" books the visit for a person instead of repeating the question.
Same day, from a GT Pride chat that ended in STOP: a vague time ("next month", "after 2 months") is noted for a person, never
read as an hour or asked again; when the page has no price for their size, the reply says where its homes start against their
budget and offers no visit before the price.

LIVE 2026-11-06: **the follow-ups offer Marathi as well as Hindi.** `enquiry_followup_v2` and `project_enquiry_v2` say "Hindi ya Marathi
mein baat karna ho to bataiye"; until Meta approves them the send fails and the v1 templates go ([chat-reach.md](chat-reach.md)).

LIVE 2026-10-30: **a project page enquiry is answered as one.** Subhash Girase asked for a site visit on the 96 Arrcade, Kharadi page
(from ChatGPT) and the follow-up asked him which part of Pune he wanted. Now an enquiry on `/projects/<slug>` gets UTILITY template
`project_enquiry_v1` ("Thank you for asking about 96 Arrcade, Kharadi ... You asked for a site visit. Our team will call you
shortly"; submitted 2026-10-30, id 1363081072448084; approved since, so since 2026-12-29 nothing falls back to the questions). The lead record also gets the page's area (project page or
`/projects/area/<area>/...`) when the buyer names none (tracking `_page_area`, the project lookup passed in by `wiring.py`).

TARGET, in this order:
5. **Contact status on every lead**, worked out by code, shown on the list row and the lead page:
   "Not contacted · 14 h" (red after 2 h) / "Follow-up sent 7:45, no reply" / "Replied 9:08 · waiting for you" / "Bot is talking".
   Leads list gets a "Not contacted" tab first. Stage moves New -> Contacted by itself when a person messages or logs a call.
   LIVE 2026-12-18: a WhatsApp message Meta reports undelivered (status webhook "failed", e.g. 131026 not on WhatsApp) is marked
   failed in the chat, reads "WhatsApp did not reach them (131026 ...) · call instead" (state `not_delivered`, red, in "needs you"),
   puts back to New a lead that message had moved to Contacted (tracking/delivery.py), and alerts the owner at once to call.
6. **Conversation on the lead page**: the WhatsApp/DM/web chat messages (ours, the bot's, theirs, held ones) inline, with the
   24-hour window ("free replies until 9:08 tomorrow") and a reply box; the timeline mixes page visits and messages.
7. **Log a call** button: Answered / No answer / Call back at..., saved as a timeline entry, so calls made outside the app count.
8. **One WhatsApp button**: the list row button opens the person's own phone (wa.me) and is not tracked; the lead page has two.
   Keep "WhatsApp from Avasetu" (tracked) as the main one, "from my phone" as a small secondary link that asks to log it.
9. **Bot hold visible**: a thread where the bot is holding back says so ("Bot paused for you until 19:45") in the Inbox and on the lead.
10. **Messages log** (Studio > Inbox > Sent): every outgoing message across channels with status sent / failed / held / refused,
    plus "last message received from Meta" per channel (item 4), so silence from Meta is visible.
11. **Score check**: a form lead with timeline "now" scored 25 (Veebha) while "3-6 months" scored 50 (Rahul, floor-plan form);
    timeline should count more than which form was used.

## Passing leads to agents (2026-10-26)

Owner: Saket's Mansha Phase-II lead (2 BHK, Google) reached House Deal as a name and a phone, and went to the retired House Deal
account (both read "House Deal" in the picker). The old message was built from the chat's state, empty in a chat our follow-up started.

LIVE (this change):
- **Handover card** (`inbox/handover.py`): every fact on the lead: name, phone, project + MahaRERA number, what they asked for
  (price sheet / visit / floor plans), BHK, budget, when, home loan, areas, their own words, page, source, time (IST), pages seen,
  what we already sent, owner notes, and "not known yet, please ask: ...". The agent's lead page shows it ("Passed to you").
- **Pass from the lead page or a chat**: the owner sees the card first; the lead and all its chats move together.
- **Since 2026-11-07 the agent template is `lead_passed_v2`** (id 3083367448668990): it adds a link to every page the buyer read, what they wrote, and "for you only, please do not share or forward". `lead_passed_v1` below is the old copy.
- **WhatsApp to the agent from our number**: UTILITY template `lead_passed_v1` (submitted 2026-10-26, id 1459495656106326; until
  Meta approves it the send fails, the pass still happens and the owner gets the wa.me button with the full card).
- **Rules** (`lead_routes`): "pass every Wagholi lead / every <project> lead to House Deal by itself", picked in the pass box or added in
  Leads > Passed. The follow-ups loop passes a matching lead 4 minutes after it comes in (after the auto follow-up), once per lead,
  and alerts the owner (`lead_auto_passed`).
- **Retired accounts** (slug `*-retired-*`, profile or user switched off) are left out of the picker and refused.
- **Leads > Passed** (owner): the last 14 days' passes, card, WhatsApp status, resend from my phone, the rules.

LIVE 2026-10-30: **an enquiry on an agent's own site is theirs.** The form there says "Enquire with <their business>" and the buyer
agrees to be contacted by them. Every 5 minutes the follow-ups loop sends each new one to the agent's office WhatsApp
(`branding_data.office_phone`, else the profile phone) from our number as UTILITY template `agent_site_enquiry_v1` ("New buyer enquiry
on your <business> website", no Studio line, since the office phone may have no login; submitted 2026-10-30, id 1096997010008481).
Until Meta approves it, `lead_passed_v1` goes instead. The owner gets an `agent_site_enquiry` alert and sees it in Leads > Passed
("enquired on their site", read only).

TARGET: tell the buyer who will call them (needs a buyer template naming the agent); the agent's outcome back to the owner.

## Lead board (2026-10-31, LIVE 3f025910)

**Its Studio screen was removed on 30 Dec 2026** (owner: "no need we have pipeline"), for the owner and for agents. Old links
open the Pipeline. The server routes and data are kept, so `git revert` brings the screen back. With it went the only way an
agent could see and ask for buyers, and the only way to remove a call logged by mistake. The rest of this section is history.

Owner: agents have signed in but listed nothing, while our own leads wait. `/studio/lead-board` (backend `/lead-board`,
inbox/board.py) shows signed-in agents every open owner lead from the last 30 days that left an Indian mobile: project or area,
BHK, budget, when, how they pay, wants, where they came from, how old, and why it is genuine (wrote back, picked up our call, gave
their own budget, read 5+ pages). Never the name, the number or their own words. An agent asks, with an optional sealed offer
(a fee in rupees, or a share of brokerage on closing) and a note; the owner gets a `lead_asked` alert, sees every ask on the same
page and taps "Give to ...", which is the normal pass (`by: board`): lead, chats and card move, the others get `lead_ask_closed`.
The owner shares the link from the board's green box (WhatsApp text counts buyers and areas). Sign-in returns to the link (?next=).
Tests stay off: a lead whose number is a Studio sign-in or an agent page's number, or "test" in the name; the owner removes any
other with "Remove from board" (`lead_board_off`). The page is live: it reads the board every 30 s while open (and on return to
the tab), shows "Live · <time>", and marks leads that came in since the viewer last opened it as New.
Passed leads are on the board too (owner, 2026-10-31): a lead passed by hand or by a rule shows "already shared with one agent"
to agents (the owner sees who has it), its holder does not see it, and giving it moves it from the holder (passed_by stays the
owner). A lead given from the board does not come back.

All leads (owner, 2026-10-31: "show all leads even if passed to House Deal before, we will manage leads from there"): no 30-day
limit; every passed lead (by hand, rule or board) shows and is never dropped as a test; lost leads show marked "Marked lost"; a
lead with no number shows when it gave a BHK, budget, area or date (a bare comment stays in the Inbox, like Studio Leads); won
deals are off. Each card has its stage. On 2026-10-31 that is 18: 7 the owner's, 11 with House Deal.

From scratch (owner, 2026-10-31: "start from scratch, as if nothing shared"; "think how it can be sold, not information that is not
required"; "show numbers against areas"): no card says a lead was shared, who has it, or its stage; any agent (the holder too)
can ask, and giving it to the holder just keeps it with them. Only "Spoke with us on the phone" (an answered call) or "Replied on WhatsApp" (they wrote back to our message) is highlighted;
the first version said "spoke with us" for a WhatsApp reply, and none of the five had been called. The area chips carry
lead counts, busiest first. Any lead whose number is ours or an agent's is off, passed or not: every Studio sign-in, every agent
page's number and office number (House Deal's team WhatsApp), our WhatsApp line +91 98342 56406 and the owner's 9767971656. An
ask alerts the owner, also for a lead an agent holds.

Send from the owner's WhatsApp (owner, 2026-10-31: "how will I get the agent list, there should be a button to select agents"):
the board's green box lists the live agents with a WhatsApp number (GET /lead-board/agents, owner only), those with no listings
first and ticked; tapping "Send to <agent>" opens wa.me with the board message greeting them by name. One tap per agent (WhatsApp
opens one chat at a time); sent ones are ticked on that device for a day. Our number cannot message them outside 24 h without a
template, so this is the free way. TARGET: a lead_board template on our number.

Real activity, never made up (owner, 2026-10-31, asked for dummy leads to make the system look busy; we show the real week
instead): a "Last 7 days" strip (people who read our pages, enquiries, new leads) and the most-read areas with readers and
enquiries, from events (robots and staff browsers out, cached 10 min); on 2026-10-31: 166 people, 14 enquiries, 11 new leads,
Ravet/Kharadi 10 readers each. A lead given from the board shows the other agents "Given to an agent N hours after it came in" and
its ask button reads Taken. No made-up leads on the board, ever.

What they looked at (owner, 2026-10-31: "more details, what the visitor was checking, what pages"): each card has the pages in
order with minutes read (project pages by their shown name, area lists, guides, news), visits and days, phone or computer, the
city of the visit (an NRI in Bahrain shows "Manama"), and taps on WhatsApp/call; signals add "came back on N days", "sent N
enquiries", "compared N projects". Events are read by the lead and by its browsers (anon_ids), so visits before or after the
enquiry count. A browser that opened our agent pages (/agents, /for-agents, /trial, /join, /studio) gets a caution "may be an
agent, not a buyer"; one signed in to Studio (staff events) is a test and stays off. Leads from before visit tracking reached
them have no pages (most of the 4+ day old ones on 2026-10-31).

Automatic pass OFF (owner, 2026-10-31: "we will not pass it automatically to House Deal for now"): the six area rules (Upper
Kharadi, Kharadi, Wagholi, Mundhwa, Hadapsar, Keshav Nagar -> House Deal 6abf5cacd2c1e770709ab741) were deleted from `lead_routes`;
backup on the VM at /tmp/lead_routes_backup_20261031.json. The code is unchanged: adding a rule (Leads > Passed, or "Next time" in
the pass box) turns it back on. Enquiries on House Deal's own site still go to them (step 4 of followups).

TARGET: agent asks via WhatsApp (a template with the board link when new leads arrive); auto-give to the best offer after N hours.

## Ice breakers OFF (2026-10-23)

The three DM starter buttons (scripts/set_dm_menu.py) were removed from Messenger and Instagram on 23 Oct: a tap sent a message
nobody could answer while Meta does not deliver public DMs. /check stays reachable as a link (Instagram profile Links). After
App Review is approved and a non-role test DM reaches the webhook, put them back with `python -m scripts.set_dm_menu --apply`.

## Owner (not code)

- Meta App Review: check Messenger status (App Review > Requests); submit Instagram (instagram_manage_messages, instagram_basic).
  After approval, test from an account with no app role.

## Chat leads get the follow-up too (2026-11-18)

A buyer asked Sai Hemant's prices in the website chat, left their number, and was told the team would WhatsApp the price sheet;
nothing went, because the automatic follow-up took form leads only. Website chat leads now get it on the same terms
(`followups.AUTO_CHANNELS`: form and chat; WhatsApp and DM leads are already in a chat). A chat on a project page gets the project
template. A lead with no name (the chat saves "Website visitor") is greeted "Sir", never "Website ji" (`inbox.service._first_name`).
The same day the chat also learned to take a mobile typed with the leading 0 ("09767971656"), which it had refused.


## The week's check-in (2026-11-30)

Owner, after reading the chats: "connect to our visitors after a week, asking if someone connected you with details, a humble query,
and see if they are still interested". Most leads are passed to an agent, and until now nothing told us whether anyone called.

- **Who**: a lead of the owner's, or one he passed to an agent, 7 to 30 days old, not won or lost, with consent (not withdrawn) and an
  Indian mobile. Once per lead (`checkin_at`, `checkin_status`) and once per phone (`checkin_sent_at` on the chat). Not a buyer who
  replied STOP, nor one who wrote to us in the last 3 days (they are in touch). Step 5 of `inbox/followups.py`, every 5 minutes.
- **What**: UTILITY template `lead_checkin_v1` from our number (`whatsapp/checkin.py`): "Namaste {{1}} ji, this is Avasetu. On {{2}}
  you asked us about {{3}}. Did anyone reach you with the details you needed? If you are still looking, reply here and we will help.
  Avasetu team", with three buttons.
- **The answers** (`whatsapp/checkin.py`, kept on the lead as `checkin_answer`):
  - "Yes, got the details": thanked.
  - "No, nobody called": the owner and the agent the lead was passed to each get a `lead_checkin_not_reached` alert at once ("Asha
    says nobody has reached them since they asked about Kohinoor Riverdale, Kharadi. Please call them today"), the lead is due today,
    and the buyer is told someone will call today. The bot stays in the chat.
  - "Not looking now": thanked and never asked again. The stage is left for a person.
  - Anything typed goes to the bot as usual.
- **Until Meta approves the template** the send fails with 132001: the lead is left for later, the failed record is removed, and no send
  is tried for an hour. The 24 leads aged 7 to 30 days on 2026-11-30 go out once it is approved.

## Promises kept (5 Dec 2026 review, LIVE)

The review found chats flagged "needs human" with nobody made to act. What runs now:

- **Price sheet and floor plans at once.** A project page's WhatsApp ask gets the page's floor plans as images, an agent's brochure
  PDF as a document and the page's prices in the reply (`areastats/materials.py`, `whatsapp/materials.py`). What we do not keep
  stays a promise: a follow-up on the chat (`promise`) and on the lead, due in 2 hours. The website chat links the page's floor
  plans when asked (`chat/plans_link.py`).
- **Buyers waiting for a person** (`inbox/waiting.py`, collection `lead_waits`): a WhatsApp chat handed to a person, or with a
  message nobody answered, alerts its agent (the owner for his own) in Studio and on WhatsApp after 5 minutes (free text inside
  their own 24 hours with us, else the approved `lead_passed_v2` card marked WAITING), escalates to the owner after 2 hours with
  the lead due now, and is on the owner's 9:00 IST list and Studio Home's To do (`GET /conversations/waiting`) until a person
  writes in the chat. A wait first seen over 6 hours old (the backlog on the first run) goes only on the list.
- **Call backs by area** (`followups.auto_callbacks`): an owner's "Call me back" no rule took goes to a MahaRERA-verified agent
  who covers its area; with none, the owner is told it is his to call. The lead board says "Waiting since ..." on a lead nobody
  has reached, and lists contact-only leads (nothing known of what they want) below real buyers.
- **The check-in names the chat's own project** (`InboxService.checkin`, WhatsApp leads keep `project_slug`).
- **One lead definition** (`tracking/leadcount.py`): Health, leads by source and the lead board count the same thing.
- **Boost / Keep / Remove** taps on the post results are confirmed to the agent and become the owner's Studio task
  (`propertyfacts/run_news.answered`); a boost waits for the owner's budget, nothing spends by itself. The results' enquiry count
  includes comments that ask and leads on the listing.

## Every change says what happened; agents report back (5 Dec 2026, LIVE)

Owner, 5 Dec: a Meridian Business Bay lead read "Contacted · Person called 23 h ago". Nobody had called: a "No answer" was logged
from the owner's login, with one tap, 1.5 minutes before the lead was passed to House Deal. And of 53 leads passed to House Deal
(50 cards to their office WhatsApp, 49 read), not one had a call, note or status from them afterwards: their phone has no Studio
login, and the card gave no way to answer.

- **A note with every change.** A status change or a logged call is saved only with a note (`tracking/schemas.StageUpdate`, 422
  without one); Won and Lost write theirs from the sheet ("Marked lost: bought elsewhere"). The note is kept on the call
  (`calls[].note`), the status change (`stage_changes[].note`) and in `notes`, each with who wrote it. Studio asks for it in a
  short form (`NoteConfirm`) on the lead page, the Today call log and the board's "Mark done" (`lead_board_done.note`).
- **A call nobody picked up is a try.** The board says "Tried calling 23 h ago, no answer", not "Person called", and only a call
  that was picked up closes what the buyer asked for (`inbox/promises.py`).
- **The owner removes a wrong call.** "Logged by mistake? Remove" on a call in the board's history, with a note
  (`POST /lead-board/{ref}/remove-call`). The call moves to `calls_removed`; when it is what made the lead Contacted and no other call
  is left, the lead goes back to its earlier status.
- **The agent reports on WhatsApp.** 4 hours after a pass, in the day (10:00-20:00 IST), the agent's WhatsApp (where the pass card
  went) gets the UTILITY template `lead_report_v1` with three buttons: Spoke to them / No answer / Not interested
  (`followups.agent_reports`, `whatsapp/agentreport.py`). A tap goes on the lead in the agent's name (`agent_report`, a call and a
  note: "House Deal on WhatsApp: called, no answer"); Spoke makes a New lead Contacted. Until Meta approves the template the sends
  wait as the check-in's did.
- **No word in a day is the owner's to chase.** A lead passed in the last 7 days whose agent has not reported (the buttons, or a call
  or note they logged in Studio) is back on Act now 24 hours after the pass as "Agent hasn't reported".

Approved templates seen delivering in the 30 days to 5 Dec: agent_post_live_v1, lead_passed_v2, lead_checkin_v1,
project_enquiry_v2, enquiry_followup_v2, agent_post_results_v1, agent_site_enquiry_v1, agent_listing_update_v1. No phone has
Studio's push alerts on (push_subscriptions empty on 5 Dec), so the WhatsApp alert is the one that reaches the owner off Studio.
