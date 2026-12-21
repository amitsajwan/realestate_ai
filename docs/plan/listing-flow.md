# Adding a listing: short by default (2026-10-19)

Owner, after listing Godrej Ivara: "Adding a listing is so complex. Work on it. Get UX, sales and all involved."
Three reviews (UX, sales/agent operations, data/compliance) read the flow and the Ivara run; this is the merged decision.

## What went wrong on Ivara

- About 8 screens and 40 fields before anything reached Instagram; the same facts asked three times (review form, "About the
  project and area", the marketing run's questions).
- We held the full MahaRERA record for PR1260002502426, but the draft took only number, place and name from it: the agent
  re-checked possession, floors, project or flat.
- The parser misread the text: 13 acres became a 5,66,280 sq ft carpet area, "2, 3 and 4 BHK" became 4, possession became the
  bookings date (Oct 2026), no project name. Fixed in eade18ec.
- The place came from the PIN (our guess, "Kharadi") but carried a MahaRERA badge.
- "About the project and area" asked for Keep/Remove on ~10 lines (from the wrong area's guide) before the facts were settled.
- Ask AI and Post & market sat on other pages after posting; the owner thought Ask AI was lost.

## Decisions

| # | Decision | State |
|---|---|---|
| 1 | A MahaRERA number fills everything the register holds: name, promoter, builder's possession date (MahaRERA's later date is mostly its Aug 2026 +4 months, Order 66/2026), towers, floors, homes booked, whole project when no flat's carpet or floor is given, sale, Pune. These are never flagged "please check". | LIVE |
| 2 | The new-listing check is short (`ReviewForm compact`): one read-only "From MahaRERA" card, then only the agent's fields (price, BHK, carpet for a flat, place when not sure), photos; everything else under "More details", which opens by itself when a field there is required or needs a look. The listing's Details tab keeps the full form. | LIVE |
| 3 | A place from the PIN alone is labelled "Our map: please check" (source `map`), not MahaRERA. Hand-checked places stay in `pune_places.VERIFIED` (Ivara added: Upper Kharadi). | LIVE |
| 4 | "About the project and area" no longer opens after drafting; it is one link on the check screen. | LIVE |
| 5 | Photos, brochure and video are asked once (capture screen); the check screen shows the photo picker only when none were added. The false "At least 1 photo is needed to publish" is gone (photos are optional). | LIVE |
| 6 | A whole project's title is "<Project>, <Place>: 2 BHK and up from ₹1.29 Cr", and the per-sq-ft price warning is skipped for it (a "from" price is not one flat's). | LIVE |
| 7 | After posting, one main button: Start marketing. Ask AI (ChatGPT / Gemini prompts) is the second button. Marketing stays a deliberate tap, never automatic (owner, 2026-10-14). | LIVE |
| 8 | Two doors at the start: "Builder project (MahaRERA number)" and "My resale / rent flat", each asking only its minimum. | TARGET |
| 9 | Several configurations and "from" pricing as data (2/3/4 BHK, price per type) plus one offer line (pay plan, booking amount). | TARGET |
| 10 | A number not in our register: say so, read MahaRERA live, keep the listing a draft until the number is confirmed. A new project with no number is not published (RERA Act). | TARGET |
| 11 | Lead feedback on WhatsApp after each post ("your post went live, 3 people asked"), leads per listing on Home. | TARGET |

## Start from the project's page (2026-11-06, LIVE)

Owner: "when we add a listing we may already have a page in Avasetu; how can an agent get going quickly? We deal mostly with new under
construction projects, resale is fine for later." On 2026-11-06 we held 12,894 project pages and every one of the 53 listings with a number
had one, yet a listing started from a blank text box. This takes decision 8 (two doors) and decision 9's sizes further.

- **First screen: "Which project are you selling?"** Searches name, area or MahaRERA number (`GET /public/register/search`, the site's own
  search). The other door: "Resale or rent flat, or a project not listed here", the old description screen, unchanged.
- **Picking one goes straight to the check** (`POST /listings/ai/draft/project/{regno}`): MahaRERA's facts as for any number, plus the page's
  sizes at their lowest published price and its pictures (`areastats/pagestart.py`, reached through `wiring._project_start`, since pages
  sit above inventory). Prices are marked for the agent to check and carry a warning: they are what is published online, not the agent's.
- **Photos** are the page's own, ticked; only pictures the page may show, so never one copied from another site. Nothing deletes a
  listing's files, so sharing them is safe.
- **"List this project"** on a project page, for a signed-in agent only: a plain link to `/studio/listings/new?project=<regno>`.
- **Publishing reaches the page at once.** `propertyfacts.router.with_sheet` used to need gathered facts, so a listing waited for a
  marketing run. It now builds the offer from the live listing when none was gathered.
- **Two agents, one project:** the page shows the most complete listing (priced sizes, then photos, then newest; `listings/projectlive.py`,
  and `lib/site/offers.ts` on the lists), not the last edited. Page enquiries go on through the existing lead rules, and no agent's number
  is shown. An agent listing a project they already list is sent to their listing; if others list it, they are told what decides.

The guide for agents and channel partners, `/for-agents/guide`, tells this flow, what they get and whose lead is whose, with screenshots of these
screens (`frontend/public/guide/`). It must stay true: change it in the same commit as anything it describes.

Limits: on 2026-11-06 only 241 of 871 pages in our five main East Pune areas had photos and 184 had prices, so on most pages the agent still
adds those. Carpet areas are not pre-filled: the page's sizes may be saleable area. A brochure or video is added from the listing afterwards.

## Floor plans apart from photos (2026-12-21, LIVE)

Owner: "the project should have a different section for photos and for floor plans". The project page had them apart, but a listing
did not: an agent's plan image could only go in as a photo and showed in the page's gallery, and plans reached the Floor plans section
only from a brochure PDF with the MahaRERA number printed in it.

- **Listing:** `floor_plans` = [{url, label, order}], our own image uploads only, at most 12. Studio's Files tab has a **Floor plans**
  section apart from Photos (`FloorPlans.tsx`): each plan says which home it draws (the price table's BHKs and "Master plan" are
  offered), and is uploaded at 2400 px, not a photo's 1280, so its small print stays legible.
- **Owner approves each one:** the plans of live listings wait in Studio Admin's floor-plan review beside the ones found on the web
  (`areastats/planlibrary.py`, source `agent`, read through `listings.projectlive.with_floor_plans`). A listing on one tower's number
  waits under the project page. Nothing is checked by a model: the owner looks at each plan.
- **Approved:** it is in the page's Floor plans section and the buyer-chat plans (`planlibrary.public`), credited "From <agent>'s
  listing". It stays when the listing goes off, as a brochure's plans do; the owner can reject it later.

## The agent's note on the project page (2026-12-21, LIVE)

Owner: "let agent text also show on project page". Before, a listing's words reached only its own listing page; the project page took
prices, sizes, photos, videos and (approved) floor plans. A listing's description is mostly our own sentence built from its facts
(`ai_listing/copywriter.py`), which the project page already says, so the page takes a separate field the agent writes.

- **Listing:** `page_note` (up to 1,200 characters). Studio's Details tab, "Your note on the project page", for a listing with a
  MahaRERA number. On read the listing carries `page_note_check` = {shown, dropped: [{text, why}]}, so the agent sees what buyers read.
- **Guards, by sentence** (`listings/pagenote.py`): a sentence is left out for a phone number or email, a link, a price (the price
  table states it), hype or clickbait, an investment or price-rise claim, a value claim, a promise, or a person's name (the copy guards
  of `platform/guards.py`); the first 8 sentences show. Automatic, no owner step: the note is said to be the agent's.
- **Page:** the leading listing's note (`projectlive.best`, the same listing whose name and prices show) sits in the "On offer" box as
  "In <agent>'s words", or "A note from the Avasetu team" on our own listing, marked `data-nosnippet`.
- **When:** within about 20 minutes, as a listing's changed prices and photos do (next section).

## Listing changes reach the page within minutes (2026-12-21, LIVE)

The project page is kept a day and remade when its date (`pages.page_updated`) moves; a listing edit never moved it, so a new
price, photo or note waited for the nightly remake. Now, at the start of every `page_rebuild` round (10 minutes),
`areastats/listingshown.stamp` works out what each project's leading live listing puts on the page (`shown_key`: the agent, price,
size, home types and prices, payment plan, all-in flag, photos, videos and the shown note) and, where it differs from the key the
record kept, sets `listing_shown_key` and `listing_shown_at`. `page_updated` counts `listing_shown_at`, so the page (and its area
list and builder page, dated by their newest project) is remade once the date is 6 minutes old: about 10-20 minutes after the
edit. It compares what is shown rather than watching edits, because listings are written from several modules and not all move
`updated_at`; a change the page does not show (selling points, the marketing note, a second, less complete listing) dates nothing,
and the last live listing going is a change. The first run only recorded the keys, so it did not remake every listed page at once.

## Not taken

- Sales asked for Post = market in one tap with auto-scheduling. Kept as one deliberate tap: the owner decided on 2026-10-14
  that posting must not start marketing by itself.

## Homes and prices, two posts (2026-10-19 evening, owner feedback on the Ivara campaign)

LIVE after this deploy:
- Listing: `configurations` (BHK, carpet, price per home type, smallest first) and `payment_plan` ("20:20:30:30"). Form:
  "Homes and prices" rows or a pasted builder price list; the smallest row sets the listing's BHK, carpet and "from" price.
- Posts: ONE carousel drawn by code from the listing (`propertyfacts/listing_posts.py`; owner: "why a post with just the price? include it in the single"): cover with name,
  place, home types, from-price, payment plan; three pictures combined on one slide from 5 pictures; smart crop on edge energy;
  phone photos lifted; maps, QR codes, clipart, screenshots and small pictures left out) and a details card (price table,
  payment plan, possession, MahaRERA QR) whose caption lists everything.
- Reels: the creative room's ideas only (no "why Avasetu" piece), else two formats the facts support; silent story scenes
  2.6-3 s each (~17 s reel). Calendar: gallery, a reel, details, the other reels, then the walkthrough.
- Walkthrough voice: "Possession Aug 2032" (was "2032-08"), "1 crore 29 lakh rupees" (was "1.29 crore").
- Our own posts carry the WhatsApp line (wa.me link on Facebook, wa.me + number on Instagram, with the post's code).
- MahaRERA badge reads PR + 13-digit numbers too.

TARGET: the AI draft reads a price sheet image into `configurations`; Marathi/Hindi cards (captions are translated now).
