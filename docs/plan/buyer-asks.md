# Buyer asks: everything a buyer asks for is either given at once or given a real time

**1 Jan 2027: the bot books no visit** (owner: "we should not book, human can after checking with sales"). It asks which days suit
the buyer, keeps their words on the lead (`visit_request` with `start` empty) and says our consultant will reach them shortly: no
hour asked, no slot, no map pin with the answer, no reminder or "how was it?". The team is told to check with sales and book it in
Studio. Both chats (`whatsapp/visit_flow.py`, `chat/booking.py`). Call backs are unchanged. Below, what says a visit is booked at a
time the buyer picked is how it worked before.

Owner, 14 Dec 2026: "buyer gets all they want, and schedule call back timing, site visit etc." The week's review (7-14 Dec, 70 website
chats, 58 WhatsApp chats) found the bot answers prices, possession and MahaRERA well, but:

- "Our team will send the floor plans here shortly" went out in about 8 chats, and no plan or document followed in any of them;
- three buyers answered the week's check-in "No, nobody called", and none of their leads has a call logged since;
- "Contact after 4 p.m" was read as a question nobody could answer, not as a time to call;
- a site visit or a call back is kept as the buyer's words ("tomorrow morning"), so nothing happens *at* that time: no reminder to
  the person who calls, no word to the buyer when the time passes;
- the website chat lost its page on 4 Dec (project and place pages moved to `/pune/...`), so it greets every page the same way.

## The rule

**Owner, 29 Dec 2026: we arrange no call time.** A call asked for is answered "Our consultant team will call you back", with any
preferences they have (website chat, WhatsApp, direct messages): no times are offered and none is asked. The lead is marked and due
at once. A time the buyer gives by themselves is noted and reminds the person who calls. Site visits still ask for a day and time.
Where the text below says a buyer picks a call time, this replaces it. One place still asks: the approved WhatsApp template for a
missed call outside 24 hours (`callback_missed_v1`), whose words only Meta can approve a change to.

Every ask ends in one of three states, and the buyer is told which:

| State | What the buyer hears | What we do |
|---|---|---|
| **Given now** | the thing itself: prices, plans, brochure or our project sheet, possession, MahaRERA, the location pin | nothing more |
| **Booked** | a call back or a visit at a time they picked: "We'll call you today between 4 and 6 pm" | the time is a real date and time; the person who calls is reminded at it; if it passes with no call logged, the buyer is told and offered a new time, and the owner is alerted |
| **Owed** | what we don't keep yet, with a real time: "the floor plans by 1 pm today" | a follow-up due at that time (inbox/promises.py); missed, it escalates as a wait does now |

Nothing says "shortly". A buyer who asks for a call or a visit picks a time from buttons, or writes one.

## How it works

1. **Reading a time** (`app/platform/when.py`, pure): "after 4 p.m", "tomorrow morning", "Saturday 11 am", "kal shaam", "udya
   sakali" -> a window in IST (start, end), moved inside working hours (calls 10:00-19:30, visits 10:30-18:00) and never in the past.
   Both the website chat and WhatsApp use it.
2. **Picking a time** (WhatsApp interactive list, at most 10 rows): for a call, the next four two-hour windows in working hours; for a
   visit, the next four days at 11 am and 4 pm. Plus "Another time" (then they write it). A tap comes back as text, which the
   reader above already understands. The website chat shows the same choices as quick replies.
3. **An appointment** on the chat and the lead: `{kind: callback | visit, start, end, project, said, status: booked | due | done |
   missed | moved}`. The lead's follow-up is due at `start`, so Act now shows it when it is time, not when it was asked.
4. **At the time** (`inbox/appointments.py`, in the lead follow-ups loop every 5 minutes; what was done per booking is kept in
   `lead_appointments`): 10 minutes before a booked call, the person the lead is with (passed_to, else its agent, else the owner)
   gets a Studio alert that rings (`callback_due`) and one WhatsApp, and the lead is due at the start. Once per booking.
5. **After the time**: 30 minutes past the end with no call that connected and nothing a person wrote in the chat, the buyer gets
   "Sorry, we didn't call you ... When should we call you?" (or "We tried calling you ... couldn't get through" when a call was
   logged that did not connect) with the next two times as buttons; a tap books the new time. The owner and the person get
   `callback_missed`. Outside the 24-hour window the buyer gets the template `callback_missed_v1` instead.
6. **A visit**: the map pin with the booking; on the day (2 hours before, not before 8:30 am) the buyer gets the time, the pin and
   Confirmed / Change time, and the person gets `visit_today`; 2 hours after the visit (in the evening: the next morning) "How was
   your visit?" with Liked it / Not for me / Couldn't go. Liked it owes a call about price and booking, with no slot or time told; Couldn't go and Change
   time offer new days; Not for me asks what did not fit (whatsapp/appointments.py).
7. **Owed things** have a due time the team is held to (2 working hours, else noon the next working day); the buyer is told only
   "shortly" (owner, 30 Dec 2026: no deadline in any buyer message, website line or comment reply). Each pass, a promised
   price sheet, plan or brochure the project's page has since got is sent to the buyer by itself (`deliver_owed`); else the person
   is reminded 30 minutes before the due time (`promise_due`) and the owner told 30 minutes after it (`promise_late`).
8. **The website chat** (`chat/booking.py`): once a visitor who asked for a visit or a call has left their number, the next two
   visit days or call windows are offered as quick replies (a call time they already wrote is booked at once); the booked time goes
   on the lead (`tracking.due.book_time`), where steps 4-6 pick it up (the person is told to call: a website lead has no WhatsApp
   chat with us). Since 18 Dec 2026: a lead who asked for neither is asked when to call, with "Any time" to skip (a question or
   anything else lets the offer go); a call time said later ("call me after 6 pm") is booked; a visit asked for after the number
   is offered its days.
9. **A day with no time** ("Saturday"), on the website and WhatsApp: its hour is asked once, with Morning / Afternoon / Evening;
   the answer is read on that day (`when.read_on`), and anything else books the day, as before, for a person to fix the hour.

Templates (UTILITY, English, submitted to Meta 14 Dec 2026, PENDING at submit): `callback_missed_v1` (id 1030447030139428; buttons
Call me today / Call me tomorrow), `visit_reminder_v1` (4723632747892674; Confirmed / Change time), `visit_feedback_v1`
(1145196624963897; Liked it / Not for me / Couldn't go). Bodies in whatsapp/appointments.TPL_BODY, word for word. Outside the 24-hour
window steps 5 and 6 send these; until one is approved its send fails and the person's alert says to call.

## Phases

1. **LIVE**: the website chat knows `/pune/<place>`, its lists and its projects again (frontend lib/site/chatContext.ts); the website
   enquiry's WhatsApp message points the chat at that enquiry's project (inbox/service.start: one chat answered "Godrej Upper
   Kharadi" for a Baner enquiry).
2. **WhatsApp LIVE (14 Dec)**: the project card as the first reply, size and budget with the fit, the visit offered with day buttons,
   call backs and visits booked as real windows (`callback_at`, `visit_request.start`), the map pin, owed things with a time
   (whatsapp/sales.py, callback_flow.py, visit_flow.py, materials.owed_by).
3. **BUILT (14 Dec)**: steps 4-8 above: reminders at the booked time, the missed-call step, the visit day and feedback, owed things
   sent by themselves or chased, and the website chat booking times; outside the 24 hours the three templates are sent (pending Meta's
   approval since 14 Dec).
4. **BUILT (15 Dec)**, from a ChatGPT buyer's chat passed to House Deal: "talk with broker / an agent / someone" books a call (call
   times as buttons), a bare yes to our visit or call offer brings its buttons back once, and a yes, ok or thanks while a person is to
   answer gets no reply and no second hand-off (whatsapp/intents.says_yes, brain.person_awaited). A project card asks only the size
   when the budget is known. Studio shows a reply's buttons and a map pin as a pin (inbox thread `buttons`, `kind`, `map`); the
   agent's card leaves out the website chat's summary, the page opener and bare yeses from "They wrote"; a lead's expected price
   reads an agent's price sheet first, as the page and the bot do (areastats.leadlinks).

## The AI writer (BUILT 30 Dec 2026, off until the owner switches it on)

The 29 Dec chats showed the fixed lines at their worst: "our page does not have the 2 BHK price" twice in a row, and "In next
month" answered with "Please write the day and time" until the buyer typed Stop. With the switch on (Studio > Admin > Controls >
"AI writes WhatsApp replies"), `whatsapp/writer.py` has the model (Gemini first) read every buyer message with the chat, write
the reply and say what should happen; the code does it (visit and call bookings, floor plans and brochure, the map pin, the lead,
a follow-up for the team), with the same functions the rules use.

- **Facts only**: the project page's facts, prices and possession date, what we can send, the fit against their budget, projects
  nearby that fit, the time their words read as. A project named inside a message is read too.
- **The project, its surroundings, the buyer** (`whatsapp/writer_facts.py`, owner 30 Dec 2026): the page's details (builder,
  MahaRERA counts for the whole project, amenities, specifications and carpet areas where a brochure or a site gives them, the
  land sheet's facts and roads); metro, hospitals, malls, colleges and work hubs by straight line from the project's pin (else
  the area's middle); the neighbourhood research's schools, drive times and asked rent (`neighbourhood.views.chat_lines`, wired
  in). What is not held is listed as not held, so the model says a consultant will tell them.
- **Site activity** (`tracking.seen.of_lead`): pages the lead read and buttons they tapped, only for browsers joined to the lead.
  It picks the subject of a reply and is never spoken of; a reply that shows we watched is refused. Their searches are not
  recorded, so none are read.
- **Checked before it goes** (`writer.problem`, then `knowledge/review.py`): no figure or name we do not hold, no price of the
  wrong size, no phone, link or sales word, no deadline, no question about when to call, nothing already said, the chat's
  language, nothing claimed as sent or booked that the code is not doing. A failing reply is written once more.
- **Falls back**: no model, or a reply that fails twice, and the rules above answer as before.
- **Unchanged**: STOP and START, blocked senders, agents with an account, the project page's first message (the card), the
  price-complaint line, our contact number, MahaRERA status checks, post codes, visit reminders.
- **Replay before switching on**: the assistant's `conversations` with `replay=<chat ref>` writes what the AI would have answered
  to each message of a real chat beside what was sent, with seconds and rupees each; nothing is sent or stored
  (`whatsapp/writer_replay.py`).
- **Cost**: two model calls a message (write and check), a third and fourth when a reply is written again. Priced by replay, not
  assumed; Gemini 3.8 Flash's list price doubles on 1 Jan 2027.
