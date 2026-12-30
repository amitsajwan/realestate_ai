# The bot does the first talk, then a person (owner, 30 December 2026)

The owner: "Not does only initial conversation. After wards human replies", "single view for chats and notes", "Remove WhatsApp
outside studio buttons", "we don't need to send on one click, we need to see ourself first".

## When the bot goes quiet

One rule, `tracking/botoff.py`, read by WhatsApp (`whatsapp/takeover.py`), Messenger and Instagram (`whatsapp/dms.py`) and the website
chat (`chat/service.py`). The bot is off for a buyer once any of these happens:

- **A note.** A person on the team adds a note to the lead. Notes the system writes (bot lines, hand-over marks) don't count.
- **A reply.** A person writes to them, from Studio or from the Meta Business Suite.
- **The first talk is done.** The bot has a project or area, a size and a budget, or a visit or call is asked for, or it has answered 8
  times. It says once "Our consultant will reach you shortly." (in their language), with no time promised.

It stays off until someone taps **Turn bot on** on the lead (`PATCH` the lead with `bot: "on"`). The old 12-hour pause is gone. A chat
that has no lead yet has no button, so there the bot stays quiet. STOP and START, "wrong number" and "not interested" work while it is off. An answer to a question our
own side asked (visit reminder, feedback, missed call) is still handled. Scheduled messages (reminders, check-ins, follow-up templates)
are not replies and still go.

A buyer the bot handed over counts as waiting: the lead shows "waiting for you", Needs you lists the chat, and the 5, 10 and 30 minute
alerts run until a person replies, calls or adds a note.

## One timeline, and the AI only suggests

The lead's Chat tab shows chats and team notes together, oldest first, with a tick box for each (`studio/components/app/lead/Timeline.tsx`).
Buyers never see notes. **Suggest next step** reads the chats, the notes and the calls (`buyermind/history.py`, phone numbers removed)
and offers a next step and a reply. A draft that repeats a note's words is dropped. Nothing is sent without a person pressing Send.

## All WhatsApp goes from Studio

Studio has no link that opens WhatsApp on a person's own phone. A buyer who wrote in the last 24 hours can be answered freely; otherwise
only our approved message goes (once a day, WhatsApp's rule). Words for agents and teammates that Studio can't send (codes, passed leads,
the lead board) and links to share are copy buttons.

Brochure and floor plans: the sheet (`GET /lead-desk/{id}/materials`) shows each file and caption to open first; the person ticks,
checks and sends (`POST /lead-desk/{id}/send-materials` with the files picked). Sending needs their 24-hour window.
