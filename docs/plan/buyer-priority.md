# Who we call first: value, behaviour and buyers abroad

Started 2026-12-29 (owner: "below 20 lakh, we dont need to entertain much.. high value clients needs preference .. hot cold warm, but
behaviour"). Counts are from production that day.

## LIVE: value (`backend/app/modules/tracking/prospect.py`)

- Under ₹20 lakh by the buyer's own stated budget: never hot, on the cold response clock (no urgent alerts), last in every list.
- ₹1 crore and up, by their budget or the price of the project they asked about: first in Act now, Leads and the lead board.
- Unknown budget: treated as normal, never as small. 137 of 157 leads had stated none.
- A call or visit already booked is still reminded, whatever the budget.

## TRIED, NOT RUNNING: hot, warm and cold from behaviour

Chance of a serious buyer = 1 / (1 + e^-z). z starts at -2.0 (about 1 in 8) and adds, for what they did:

| Evidence | Weight | Evidence | Weight |
|---|---|---|---|
| Asked for a visit | +1.6 | Same project on 2 or more days | +0.5 |
| Asked for a call | +1.1 | Asked about 2 or more projects | +0.5 |
| Buying now / 1-3 / 3-6 months | +1.0 / +0.6 / +0.2 | Told us a budget | +0.5 |
| Wrote on WhatsApp | +0.8 | Read 3 minutes or more | +0.4 |
| Told us nobody called | +0.8 | Told us how they will pay | +0.3 |
| Spoke on a call | +0.7 | Only exploring | -0.6 |
| Came back on 2 days / 4 days | +0.7 / +0.3 more | Did not pick up 3 calls | -0.7 |
| | | Opened our pages for agents | -1.2 |

Evidence in favour halves every 14 quiet days. Order of calling = chance x square root of the home's price in crore.

Run over all 157 leads it did not work: "not interested" leads averaged 0.28, open ones 0.21, new ones 0.12. Someone has to answer us
before we can mark them not interested, so answering looked like a bad sign. The weights are judgement, and no lead was marked bought or
had a recorded reason, so there was nothing to learn them from.

Before it can run:
1. Every called lead gets a result: visit done, booked, or why not. About 50 good and 50 bad results are enough to test the order.
2. Score each lead as it stood when it came in, not with what happened after.
3. It replaces `scoring.py` only if its top third holds clearly more visits and bookings than today's "hot" does.

## Buyers abroad

- LIVE from 2026-12-29: the website forms, the website chat and Studio's Add and Edit buyer take a number from abroad typed with + or 00 and its
  country code (`platform.text.normalize_phone`, `frontend/lib/site/phone.ts`). Sign-in and agents' own numbers stay Indian. Until that day
  only Indian mobiles were taken, and all 5 leads with a foreign number (UAE 2, US or Canada 3) reached us on WhatsApp. 4 are marked not interested; one gave a budget of ₹1.1 crore.
- 1,445 visitors came from outside India, but only 49 read more than a glance, and many of those were company or cloud networks. US visits were
  mostly Linux desktops and Facebook's link checks. The country alone must never raise a lead's score.
- The raw IP is dropped on purpose; its city, country and network name are kept on each event.
- Too few real visitors to state a pattern (UAE 5 engaged, UK 6, Germany 5, US 14). UAE reading was mostly 11 am to 2 pm their time.

## The "Abroad" tag (built 2026-12-29)

`tracking/abroad.py`. A lead shows "Abroad: UAE, now 3:40 pm in Dubai" when the buyer's number has a foreign country code (sure), or
"Maybe abroad" when at least half of what they read on the site was read from another country, for 2 minutes or more or on two days.
Robots, our own browsers and networks that hide the place (company proxies, VPNs, data centres) are left out. It shows on the lead
cards, the lead page and the lead board, and never changes how hot a lead is. On the day it was built it marked 5 of 157 leads, all by
their number. A buyer abroad with an Indian number and little reading shows nothing: only asking them tells.

## Points fade from the buyer's own last act (LIVE from 29 Dec 2026)

- `tracking/scoring.buyer_at`: came in, wrote, visited the site, asked for a visit, or picked up our call. Our notes, edits and unanswered
  calls no longer refresh a lead (`last_activity_at` still moves with them, for lists sorted by last activity).
- Two calls in a row nobody picked up (logged, or noted as "Not received call", "Ringing", ...) halve the points until the buyer does something.
- On the day: 118 open leads went from 17 hot, 48 warm, 53 cold to 5 hot, 31 warm, 82 cold.
