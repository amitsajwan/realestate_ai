# One clock owns a waiting buyer (design, 18 Dec 2026)

Goal: every buyer who is waiting on us has exactly one clock, one deadline at a time and one person who is told, and the owner
reads one number for "late". Today five mechanisms watch the same buyer, each with its own store and its own minutes, and two
different measures say how hot the buyer is. On 18 Dec 2026 Health read 48 overdue leads (18 hot, the oldest 7 d 14 h) and 0 site
visits in 30 days, while the clock that computed "overdue" was still in shadow mode: nobody had been rung by it.

Status labels as in lead-response.md: **BUILT** = in the code, **SHADOW** = built and writing what it would do, **TARGET** = not built.
Nothing in this file is built yet; it is the plan. Each step below ships alone, behind a flag, with tests pinned first (CLAUDE.md
rule 8: moves are separate from fixes).

## 1. What runs today

| # | Mechanism | Store | Runs | Starts when | Who hears, how | Stops when |
|---|---|---|---|---|---|---|
| A | Response clock (`inbox/clock.py`, `inbox/desk.py`, `inbox/clockloop.py`) | `lead_clocks` | `lead_clock` loop, every 60 s (`desk.py:52`, conversations worker) | a lead comes in (`clock.start_of`, `clock.py:199`) or the check-in says "nobody called" | **SHADOW** by default (`LEAD_CLOCK`, `inbox/config.py:44`): writes `steps` with `shadow: true` and `would` text. With `on`: hot alert at once (`desk.py:292`, push `hot_lead` + WhatsApp to holder for hot/warm), `remind` holder (`lead_remind`), `owner` (`lead_overdue`, push + WhatsApp), `reassign` (`desk.py:359`). Ladder: hot 5/15/30, warm 15/45/120, cold 60/240/next morning, in working minutes 9:00 to 21:00 IST (`clock.py:46`) | a person calls, types in a chat, or (cold) materials go out (`clock.first_response`, `clock.py:216`), or the board's Mark done |
| B | Waiting alert (`inbox/followups.py:314`) | a field on the lead, `contacts.waiting_alert_for` | `lead_followups` loop, every 300 s, **always on** | contact state `not_contacted` or `waiting_you` (`tracking/contact.state_of`) for more than 2 h (`followups.py:70`), wall clock, leads under 14 days | the lead's `agent_id`, in-app `lead_waiting` only | the state changes; told again for each new wait |
| C | WhatsApp waits (`inbox/waiting.py`) | `lead_waits` (`_id` `wa:<conversation>`) | same `lead_followups` loop (`followups.py:400`) | a WhatsApp chat handed to a person (`needs_human`) or whose last message is the buyer's (`waiting.waiting_since`, `waiting.py:70`) | 5 min: holder `buyer_waiting` in Studio + WhatsApp card (`waiting.py:95`); 10 min: `lead_remind`; 30 min: owner and holder `buyer_waiting_escalated` + WhatsApp to the owner, and the lead is made due now (`tracking.due.followup_due`); 9:00 IST: owner's `buyers_waiting_daily` list. Wall clock, any hour | a person writes in the chat, or the buyer opts out |
| D | Booked times (`inbox/appointments.py`) | `lead_appointments` | same `lead_followups` loop (`followups.py:403`) | a booked call (`callback_at`), a booked visit (`visit_request.start`), a promised send (`promise.due_at` on the chat) | call: 10 min before, holder `CALL_DUE` + WhatsApp; 30 min after its end with no call, owner and holder `CALL_MISSED`, buyer gets new times. Visit: buyer and holder the morning of (`VISIT_TODAY`), feedback 2 h after. Send: holder 30 min before due, owner and holder 30 min late (`appointments.py:276`, `:281`) | each step once per booking |
| E | Promises list (`inbox/promises.py:120`) | none of its own (derived from leads, chats, `lead_waits`, `lead_board_done`) | read when the board or Act now is opened | the oldest open ask: a C wait, a visit request, a form's call back / plans / visit, a new form or chat lead under 7 days, "nobody called", a pass not reported in 24 h | nobody is pushed; it orders Act now and paints a wait red after 12 h (`promises.py:24`) | a person acted after it (`_acted_after`) or Mark done |

**Not a sixth clock (BUILT 22 Dec 2026): a person's own follow-up time** (`inbox/reminders.py`, `contacts.reminder` {at, by, set_at,
alerted_at}). A to E work out that a buyer is waiting and chase somebody about it; this is a date and time someone picked on the lead,
so it has no ladder, no escalation and no owner copy. The `lead_clock` loop rings it once, at that minute, whatever `LEAD_CLOCK` says
(off and shadow too) and in quiet hours, as `followup_due` to the person working the lead (the agent's sales person it is assigned
to, else its agent; on the house account whoever set it). It stays apart in section 3's one clock: a person asked for it. A logged
"no answer" keeps a time still ahead instead of its own next try; closing the lead removes it; one found over 6 hours late (the
server was down) is marked, not sent, and shows as overdue on Today.

Also on the same buyer at intake, outside the five: the `new_lead` push for a form lead (`tracking/service.py:231`), `new_whatsapp_lead`
(`whatsapp/service.py:375`) and `new_chat_lead` (`chat/service.py:399`), and the desk's own visit reminder the day before
(`desk.py:446`, live mode only), which repeats D's visit reminder.

Two heats:
- `tracking/scoring.py`: points per event, decayed by age, `temperature` hot at 35, warm at 15 (`scoring.py:21`). Read by the lead
  list (`tracking/service.py:469`) and the owner's board (`inbox/board.py:247`).
- `inbox/clock.heat_of` (`clock.py:178`): hot for a call back, a visit, 2+ projects, "nobody called", or a hot score; cold for one
  project's plans or price sheet with nothing promised; else warm. Read by the clock and the board's late rows.

## 2. Where they overlap or contradict

1. **The same WhatsApp buyer is alerted three times.** A buyer whose question the bot handed on is a C wait (holder at 5 min,
   owner at 30 min, wall clock), a B wait (`waiting_you`, holder at 2 h) and, if their lead is new, an A clock (warm: holder at
   15, owner at 45 working minutes). With `LEAD_CLOCK=on` the owner would hear "overdue" from both A and C for one buyer, at
   different times, and the holder would hear `lead_remind` from both (A `desk.py:329`, C `waiting.py:158`) with different texts.
2. **Different deadlines for the same promise.** "Nobody has answered" is 5/10/30 wall-clock minutes in C, 2 h wall clock in B,
   and 5 to 240 working minutes in A. A message at 22:00 IST escalates to the owner at 22:30 in C and waits until 9:05 in A.
3. **Different ideas of "answered".** A stops on a logged call or a person's message after the clock started; C closes only on a
   person's message in that WhatsApp chat (a call does not close it); B looks at `contact.state_of`, where a call that was not
   picked up still reads `no_answer`, not waiting; E treats a call nobody picked up as a try, not done. A buyer can be "contacted"
   on the clock, "waiting" in C and "late" in red on the board at the same moment.
4. **Different ideas of who holds the lead.** A tells the clock's own holder (`lead_clocks.agent_id`, which moves on a reassign);
   B tells the contact's `agent_id` and ignores a pass (`followups.py:333`); C and D tell `passed_to`, else `agent_id`, else the
   owner (`waiting.py:142`, `appointments.py:167`). After a pass, B still rings the agent who passed the lead on.
5. **A site visit gets two reminders.** D reminds the buyer and the holder on the morning of the visit (`VISIT_TODAY`,
   `appointments.py:235`); with `LEAD_CLOCK=on` the desk also reminds them the day before at 10:00 IST (`desk.py:446`). Neither knows
   the other ran.
6. **Two heats disagree.** A form call back with no page views scores 25 (+ timeline points), so the board shows it warm
   (`scoring.py`), while `clock.heat_of` calls any call back hot. The board's lead list and its late rows can paint the same buyer two
   colours.
7. **Health's "overdue" is a shadow number.** The 48 overdue leads on 18 Dec come from A's clocks, which are in shadow mode, so A
   itself has rung nobody about them. The alerts that did go out came from B and C, which Health does not count.

## 3. Target: one clock per waiting buyer

**TARGET.** One store and one loop own "a buyer is waiting on us":

- `lead_clocks` keeps one clock per lead, as now, and adds **why** the buyer is waiting (`reason`: new lead, WhatsApp question,
  booked call, booked visit, promised send, nobody called) and **since when**. A new reason on an open clock does not start a second
  clock: it keeps the earlier start (the buyer has waited since then) and takes the stricter ladder.
- **Inputs, not alarms.** C (`waiting.py`) stops alerting and becomes an input that opens or restarts a clock with reason
  `whatsapp_question`. D (`appointments.py`) keeps its buyer-facing messages (the buyer's own reminders and new times) and its
  holder-facing steps become clock deadlines (`call_due`, `visit_today`, `send_due`). E (`promises.py`) reads the clocks for its
  order and red marks instead of working them out again.
- **B, the 2-hour waiting alert, is removed** once A runs live: it is a weaker copy of A with its own holder rule.
- **One rule for "answered"**: a person's call (picked up or not counts as a try; picked up stops the clock), a person's message in
  any chat with the buyer, or the board's Mark done. One function, `clock.first_response`, used by every reader.
- **One rule for who holds the lead**: `passed_to`, else the clock's holder, else `agent_id`, else the owner. One function in
  `inbox/clock.py`, used by A, C's input, D and the board.
- **One heat**: `clock.heat_of`, with the score from `tracking/scoring.py` as one of its inputs (as it already takes "a hot score").
  The board's colour and the lead list read it; `scoring.temperature` stays for the score's own column only.
- **One visit reminder**: D's morning-of reminder; the desk's day-before reminder is folded into the clock as one deadline, sent once.
- **One deadline clock**: working minutes 9:00 to 21:00 IST for the team (`clock.py:35`), with one exception kept from C: a buyer
  who writes at night gets the bot's answer and a morning-first place in the queue, not a 22:30 owner alert.

## 4. Migration

Eight small steps, each its own commit or pull request, each behind a flag that defaults to today's behaviour, with tests pinned
first (CLAUDE.md rules 7 and 8). Removals come in their own commits after the flag has run on for a week.

1. **Pin today.** Tests that fix what A, B, C and D send for one WhatsApp buyer, one form call back and one booked visit, in shadow
   and live mode, so every later step shows exactly what it changes.
2. **One holder rule.** `clock.holder_of(lead, conv)` and its tests; B, C and D call it. Behaviour changes only for B after a pass
   (it now tells the person the lead was passed to). Flag `LEAD_ONE_HOLDER`.
3. **One "answered".** `clock.first_response` becomes the only reader of "a person answered"; C and B use it. Flag `LEAD_ONE_ANSWER`.
4. **Reasons on the clock.** `lead_clocks.reason` and `waiting_since`, written in shadow mode beside the current fields. No alert
   changes.
5. **C feeds the clock.** With `LEAD_CLOCK_WAITS=input`, a C wait opens or restarts a clock with reason `whatsapp_question` and C
   stops sending its own alerts; with `alert` (the default) nothing changes.
6. **D's holder steps become clock deadlines.** Buyer-facing messages stay in D. Flag `LEAD_CLOCK_BOOKINGS`.
7. **One heat on the board.** The board and the lead list read `clock.heat_of`. Flag `LEAD_ONE_HEAT`.
8. **Remove B and the desk's day-before visit reminder**, in two separate commits, once `LEAD_CLOCK=on` has run a week with
   steps 5 to 7 on.

## 5. The owner's check before `LEAD_CLOCK=on`

The clock already writes what it would do (`steps` with `shadow: true` and a `would` text). Before turning it on:

1. Read one week of shadow steps:
   `db.lead_clocks.find({"steps.shadow": true, "started_at": {$gte: ISODate("<a week ago>")}}).sort({started_at: -1})`
   and open five of those leads on the Studio timeline (`/studio/leads/<id>`).
2. Look at five things:
   - **Heat.** Is each lead's heat what you would have said, reading its timeline?
   - **Alerts it would have sent.** Does each `would` text name the right person and the right buyer, at a sensible time?
   - **Stops.** Did every clock stop when someone called or wrote, and stay stopped?
   - **Old leads.** Which leads already overdue would ring on the first day? Clear or mark them done first, or the first morning is
     a flood.
   - **Double alerts.** Which buyers would hear from both A and C (section 2, item 1)? Until step 5 ships, expect those twice.
3. **"Looks right" means:** the heat is right on 9 of 10 leads you read; every owner alert names the right person; no clock stays
   open on a lead someone called; and the number of owner alerts a day is one you accept.

Then set `LEAD_CLOCK=on` in production and watch the first two working days in Health and on the board.
