# Lead response system (spec of 6 Dec 2026)

Goal: a person answers every lead within 15 minutes in working hours, and no lead waits over 60 minutes without being escalated.
On 6 Dec 2026, 18 of 19 leads had never been answered by a person, the longest had waited 6 days 21 hours, 5 buyers had told our
check-in "nobody called", and the WhatsApp prepaid balance had hit Rs 0 with login codes failing while Studio said "code sent".

Status labels: **BUILT** = in the code on branch `leads/response-system`, not deployed yet. **OFF** = built, switched off by
default. **TARGET** = not built.

## 1. Response clock (BUILT, shadow mode by default)

`backend/app/modules/inbox/clock.py` (the rules, pure) and `inbox/desk.py` (reads and writes), run every minute by the
`lead_clock` loop (`inbox/clockloop.py`, conversations worker). The same loop rings the follow-up times people set
(`inbox/reminders.py`, one-lead-clock.md section 1), so it runs with `LEAD_CLOCK=off` too.

| Lead | Agent alerted | Reminder | Owner alerted | Reassigned |
|---|---|---|---|---|
| Hot (call back, site visit, several enquiries, "nobody called") | at once: push with sound, WhatsApp | 5 min | 15 min | 30 min |
| Warm | the new-lead push, WhatsApp | 15 min | 45 min | 2 hours |
| Cold (floor plans, price sheet only) | the new-lead push | 1 hour | 4 hours | next working morning |
| Buyer replies in an open chat (`inbox/waiting.py`) | at once: push | 10 min | 30 min (was 2 hours) | stays; the owner can take over |

- **Heat** (`clock.heat_of`): hot = a call back or site visit asked, 2 or more projects asked about (website enquiries and WhatsApp
  "price sheet for X" asks alike), "nobody called", or the lead score is hot; cold = one project's floor plans or price sheet and
  nothing promised; warm = the rest, and always when the bot promised "our team will send ... shortly" and no person has written
  since. Each project asked on WhatsApp also counts as an enquiry in the lead's score (`tracking.due.credit_asks`, by the clock
  loop: 15 for the first, 25 each after), and the board says "Asked about N projects on WhatsApp". (6 Dec 2026: Sagar asked for
  three Wagholi projects in 11 minutes and read "Cold 10".)
- The site's WhatsApp text also carries the visitor's id ("..., src chatgpt, v 3f9a0c11b2d4)"), so the pages they read join the
  lead (`tracking.taps.link_visitor`); the older join by the tap event stays as the fallback.
- Minutes are working minutes, 9 am to 9 pm IST every day; outside them the clock stands still. A hot lead at night gets one
  silent push and is first in the 9 am queue.
- The clock stops only when a person reaches out: a call logged in Studio (picked up or not), a WhatsApp or chat message a person
  typed, or, for a cold lead, the floor plans or brochure sent into the chat. Automatic messages never stop it.
- "No, nobody called" on the week's check-in starts a new hot clock at once, and the owner is told directly.
- Every step is on the lead's timeline (`lead_clocks.steps`): assigned, alerted, claimed, contacted, reminder, owner alerted,
  reassigned, passed back, outcome.
- A lead first seen already past its reassign time (the backlog on the first run) is marked `backlog`: it is on the overdue list
  and in the morning summary, and never sets off a burst of alerts.
- Reassign: a lead the owner passed to an agent comes back to the owner (`InboxService.take_back`). An agent's own lead (from
  their site or listing, never passed by the owner) stays with that agent and the owner is told once (14 Dec 2026: such a lead
  bounced between owner and agent every 31 minutes and sent the owner ~50 paid WhatsApp cards a day). Moving it on to the next
  available agent covering its area (round robin, oldest last assignment first, verified agents with WhatsApp only) is
  `LEAD_CLOCK_ROUND_ROBIN=true`, **OFF**. A lead the owner holds stays with the owner, who is told again;
  `LEAD_CLOCK_MOVE_OWNER_LEADS=true` passes it on instead, **OFF** (the owner decided on 31 Oct 2026 that leads are not passed by
  themselves).
- Away agents (the Available / Away switch, `lead_desk`) are skipped, and their open hot leads go back to the owner at once.

Settings (`inbox/config.py`): `LEAD_CLOCK` = `shadow` (default: every step is written down with what it would have done; nobody is
told and nothing moves), `on` or `off`; `LEAD_CLOCK_WHATSAPP` (default on, takes effect with `on`).

**Before `LEAD_CLOCK=on`:** agree with House Deal on working hours, the backup agent, and that unclaimed leads will move.
Read the shadow steps for 3 days (Studio > Act now, each card's timeline) and tune the minutes in `clock.LADDERS`.

## 2. Alerts (BUILT)

- Phone push (Web Push, already live since 3 Nov 2026): new kinds `hot_lead`, `lead_remind`, `lead_overdue`, `lead_reassigned`,
  `lead_handed_back`, `visit_tomorrow`. Hot leads and escalations stay on the lock screen until tapped and vibrate longer;
  in quiet hours they arrive silent (`studio/public/studio/sw.js`). A web page cannot pick an Android notification channel, so
  "a separate loud sound for hot leads" is the phone's own setting for Chrome's notifications.
- Studio's own sounds (`studio/lib/app/alertSound.ts`): Web Audio, no files. Hot lead = double chime, buyer reply = message tone,
  escalation = alarm. The unread count is in the tab title, "(3) Studio". Read every 30 s; nothing from 9 pm to 9 am; hot and reply
  sounds can be muted one by one per device; escalations cannot. Since 18 Dec 2026 (owner: "I see sound, but no way to stop it"):
  each sound shows a note for 20 s saying what rang, linked to it, with "Sounds off for 1 hour" and "Turn sounds off"; one switch
  in the sidebar (computer) and at the top of More (phone) turns every sound off on the device, escalations included, for an hour
  or until turned back on, and shows the last sound (`studio/components/app/SoundControl.tsx`). Badges and phone push still show.
- WhatsApp from our number to the agent (hot and warm leads) and to the owner (every escalation): free text inside the person's own
  24 hours, else the approved `lead_passed_v2` card with the alert in its "asked for" line, at most once a day per lead per
  person (`lead_clocks.wa_cards`; the Studio push goes every time). TARGET: a dedicated utility template
  "New hot lead: {project}, {area}, wants {need}. Tap to open: {link}" once Meta approves one.
- No paid calling service: the automatic call (Exotel/Twilio) was dropped from the spec on 6 Dec 2026.

## 3. Agent screen: Act now (BUILT)

`/studio/act` (`studio/components/app/ActNow.tsx`), on the phone bar for everyone (it took Listings' place for agents and Content's
for the owner; both are first under More). Phone alerts open it.
- Leads with a clock running, least time left first, a red countdown under 5 minutes; then "Call again today" (follow-ups due).
- Each card (owner 2026-12-06: "it says act, but not what, who was the lead, what was going on") says first why it waits, in one
  line (`desk.why_here`: "Enquired from Google search, 3 Nov, 9:37 am; nobody has called yet", "Told us on WhatsApp that nobody
  had called them (30 Nov, ...)", "Call again (...): last call was "no answer""), then what the buyer last wrote in a chat
  ("They wrote: "Over budget"", `desk.buyer_words`, only to the owner and the lead's holder); the name opens the lead page
  (chats, visits, calls) and "Project page" opens the project on the site. Studio's messages name each conversation's project
  too (`inbox.service._with_projects`: the page a website chat was on, else its lead's project; linked in the open conversation).
- Each card also: project and area, what they want, budget, source, signals; Claim, Call (dialler), WhatsApp (ready message "Hi, this
  is {agent} from Avasetu about {project}. Is now a good time for a 2-minute call?"), Send price sheet (the page's floor plans and
  brochure into their open WhatsApp chat).
- Back from the dialler, "How did it go?": Spoke, interested · Visit booked (asks the date) · No answer · Spoke, not interested ·
  Wrong number. Logged as the lead's call. No answer: try again in 2 working hours, then the next day at 10 am, then day 5,
  then cold (parked 30 days). Visit booked: the agent is reminded the day before at 10 am, and the buyer too when their WhatsApp
  window is open.
- Quick replies (6 saved messages), Pass ("I can't take this one": back to the owner at once), Available / Away.
- Owner: the overdue strip, response times per agent, Take over, Reassign, and bulk move for a backlog.

API: `/api/v1/lead-desk` (`inbox/router.py` desk_router): queue, overview, brief, claim, outcome, pass, materials, send-materials, take-over,
reassign, availability.

### The number only after Claim (BUILT 6 Dec 2026, REPLACED 18 Dec 2026)

Replaced by `docs/plan/studio-numbers.md`: the number now shows only when someone with `approve_numbers` shows it, and Claim no
longer shows it. The section below is the earlier rule.

- Every lead passed to an agent (by hand, by a rule, a call back, the clock) arrives with its number locked (`contacts.phone_locked`,
  written through `tracking.due.lock_phone`). The pass card on WhatsApp and in Studio says "Tap Claim in Studio > Act now to see
  it"; Leads, the lead page, Today and Act now show no number, Call or WhatsApp; the follow-up draft is refused.
- Claim (Act now, or the lead page's "Claim and show the number") shows it (`unlock_phone`, `phone_claimed`), and the clock records
  the claim. The clock keeps running until the first call.
- Not locked: a lead given from the lead board (the agent asked for it, which is the claim), an enquiry on the agent's own site
  (theirs), and every lead the owner looks at. Leads passed before this change keep their numbers.
- The Inbox already showed agents numbers masked; the alerts the desk and `waiting.py` send to an agent carry no number while it
  is locked.

## 4. Owner view and morning summary (BUILT)

- Lead board (owner): the red strip "3 leads overdue: 1 hot (32 min), 2 warm" (opens Act now) and "Response times by agent":
  median working minutes to first contact over 7 days, % within the limit (contacted before the owner alert), leads moved away.
- Morning summary at 9:30 IST (it was 9:00): the system watch's daily message now starts with the leads ("Yesterday: 6 new leads
  (2 hot). First contact: median 11 min, 5/6 within the time limit. Overdue now: 1 ... Visits booked: 2. "Nobody called"
  replies: 0.") then the health line. Studio push always; WhatsApp to the owner only inside the owner's own 24 hours with our
  number (no template carries it yet: TARGET).
- Studio Home: "This week" is now "Your pages this week", with "Your own listings and agent page only, not the whole site".
- Inbox: a "Needs you" with no reply for 7 days moves to an Expired tab and off the badge.
- Inbox (18 Dec 2026): a website visitor who left without a number or email (not on the site now, nothing written for an
  hour, no lead saved) is no longer in Needs you, because nobody can reach them. The chat stays under All, marked "Left, no
  number", and the Needs you tab says how many there were this week. A reply written there still waits in case they come back.
  Website chats get their own quick replies (ask for the number, price sheet, visit) instead of ones that promise a call.
- Follow-up "Overdue" (30 Dec 2026): when the system puts a lead on the call list (a call asked for, a chat waiting 30 minutes,
  a question the bot could not answer) it is due 2 working hours later (`tracking.due.call_by`, 9 am to 9 pm), so a lead from
  9:54 pm reads due at 11 the next morning. A booked call that was missed, a promise past its time and "nobody called" are still
  due at once. Alerts and the Act now countdown are not changed by this.
- Act now and lead cards (18 Dec 2026): a countdown past a day says days ("Overdue 6 days", "Overdue 1 day 19 h"), not
  "163 h 15 min". The owner's tick boxes for moving overdue leads show only after "Move several". A buyer's message shows without
  the "(page x, src chatgpt, v 3)" tag a project page adds, and a sticker, voice note or "[unsupported]" is said in words, on
  cards, lead pages, Inbox rows and chat bubbles. "They wrote" on Act now leaves out that tag and a bare "ok". "Enquired from
  Opened the link directly" reads "Enquired after opening the link directly", and "No number yet: reached us on WhatsApp" reads
  "No number yet (came from WhatsApp)".
- The bot's "I'm sorry, I didn't understand that!" is not in our code: our WhatsApp bot already hands a chat it cannot answer to a
  person (`brain.PERSON_WILL_ANSWER`, `inbox/waiting.py`). That line is most likely Meta's own automated reply on the Facebook Page
  or Instagram inbox. TARGET: check Meta Business Suite > Inbox > Automations and turn it off.

## 5. Health rows (BUILT)

Admin > Health, each alarmed by the system watch (`admin/watch.py`; red rows always, these warnings too: WhatsApp balance, Google
impressions), to the owner's Studio and phone, and on WhatsApp inside the owner's 24 hours.

| Row | Warn | Red | Source |
|---|---|---|---|
| Leads overdue | any overdue (hot over 15 min) | a hot lead over 60 min, or 10+ untouched | `inbox/desk.health_row` |
| WhatsApp balance | under Rs 50, or no reading yet | under Rs 15, or any send refused for payment (Meta 131042) in 24 h | `whatsapp/health.py` |
| WhatsApp delivery | 3+ failed in an hour | a failed login code or alert to an agent in 24 h | `whatsapp/health.py`, `onboarding.invites` |
| Google impressions | a day under 50% of the 7 before | under 20% two days running | Search Console by date, read every 6 h |
| robots.txt | | does not load, or blocks / for Googlebot | fetched every 14 min |
| Server memory | swap over 1 GB | an OOM kill of the backend in 24 h | `/proc/meminfo`, the container's cgroup `memory.events` |

- Meta has no API that reads a WhatsApp prepaid balance: the owner types it in Admin (under Health) from Meta Billing, and the row
  counts the paid messages sent since. A refusal for payment is red at once whatever the reading.
- The OOM row sees the backend container's own kills; the Studio assistant's `oom_events` reads the VM's kernel log for all.
- The outside watchdog's own result is not sent to the server, so the robots row is the server's own check. TARGET: have
  `.github/workflows/watchdog.yml` post its result so Health can show it.
- Login code really sent: when WhatsApp refuses a code, `/join/otp/request` answers `sent: false` and the code screen says "We
  couldn't send your code on WhatsApp. Try again in a minute."

## 6. Lead source (BUILT)

- The site remembers where each visit came from (already: `frontend/lib/site/tracking.ts`, per tab). On a tap of any WhatsApp link
  the message gets it: "(page maitri-meadows-lohegaon, src google)", or "(src chatgpt)" at the end (`lib/site/sourceTag.ts`).
- A new WhatsApp lead keeps it as its source (`whatsapp/adapters.src_of`) and `whatsapp` as its channel; an existing WhatsApp lead
  with no source gets it. The bot still reads the page ask (`brain.PAGE_ASK` accepts the src tag; "(page x, alt)" still does not
  match).
- Facebook and Instagram posts: links to our site get `utm_source=facebook|instagram&utm_medium=social&utm_campaign=<src or post>`
  as they are posted (`platform/meta_graph/utm.py`), so GA4 stops counting them as Unassigned. Our own `?src=` stays.

## 7. Studio assistant tools (BUILT; the PC needs the new server.py and a Claude Desktop restart)

`leads_overdue`, `agent_stats(days)`, `whatsapp_status`, `daily_brief` (reads); `lead_assign(ref, to)`, `lead_note(ref, text)`,
`index_ask_done(url)` (acts, owner says yes in the chat first; a move to an agent sends them the usual pass card); `oom_events(days)`
(gcloud on the PC); paging (offset/limit) on `hot_projects`, `search_week`, `area_pages` when an answer passes 50 KB.
The owner's full board was already `lead_board_owner`; `leads_board` stays the agents' view and now says so.
Not done on purpose: phone numbers in `lead_detail`. The assistant's rule since 4 Dec 2026 is that it never sees buyers' names or
numbers; that is the owner's call to change.

## 8. Weekly measures

Read on Act now and the lead board: overdue count, median first contact per agent, % within the limit, leads moved. Not built yet
(TARGET): site visits per 10 leads as a number, and days WhatsApp was down.
