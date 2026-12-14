# Buyer asks: everything a buyer asks for is either given at once or given a real time

Owner, 14 Dec 2026: "buyer gets all they want, and schedule call back timing, site visit etc." The week's review (7-14 Dec, 70 website
chats, 58 WhatsApp chats) found the bot answers prices, possession and MahaRERA well, but:

- "Our team will send the floor plans here shortly" went out in about 8 chats, and no plan or document followed in any of them;
- three buyers answered the week's check-in "No, nobody called", and none of their leads has a call logged since;
- "Contact after 4 p.m" was read as a question nobody could answer, not as a time to call;
- a site visit or a call back is kept as the buyer's words ("tomorrow morning"), so nothing happens *at* that time: no reminder to
  the person who calls, no word to the buyer when the time passes;
- the website chat lost its page on 4 Dec (project and place pages moved to `/pune/...`), so it greets every page the same way.

## The rule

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
4. **At the time** (a loop in `inbox`, every 5 minutes): 10 minutes before `start`, one WhatsApp to the person who will call (the
   agent the lead is with, else the owner) with the buyer's name, number and what they asked. Once per appointment, never repeated.
5. **After the time**: an hour past `end` with no call logged on the lead -> the buyer gets "Sorry, we could not reach you at 4-6 pm.
   Pick another time" with the list (inside the 24-hour window; outside it, the template `callback_missed_v1`), and the owner one alert.
6. **A visit** also gets: the project's address and its location pin (WhatsApp location message, from the map pin we keep) on booking;
   a reminder at 9 am on the day (template `visit_reminder_v1` outside the window); the next day "How was the visit?" with buttons.
7. **Owed things** get a due time said in the reply ("by 1 pm today", "by 11 am tomorrow" after hours), the same due time on the lead.

Templates to submit to Meta (UTILITY): `callback_missed_v1`, `visit_reminder_v1`, `visit_feedback_v1`. Until approved, these steps
happen only inside the 24-hour window, and the owner's alert still goes.

## Phases

1. **LIVE**: the website chat knows `/pune/<place>`, its lists and its projects again (frontend lib/site/chatContext.ts); the website
   enquiry's WhatsApp message points the chat at that enquiry's project (inbox/service.start: one chat answered "Godrej Upper
   Kharadi" for a Baner enquiry).
2. **WhatsApp LIVE (14 Dec)**: the project card as the first reply, size and budget with the fit, the visit offered with day buttons,
   call backs and visits booked as real windows (`callback_at`, `visit_request.start`), the map pin, owed things with a time
   (whatsapp/sales.py, callback_flow.py, visit_flow.py, materials.owed_by). **TARGET**: the same on the website chat; the reminder
   to the person who calls at the booked time and the missed-call step (inbox loop).
3. **TARGET**: visits with location pin, day-of reminder and feedback; owed things with a real due time; the three templates.
