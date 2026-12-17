# Project pages that turn visitors into WhatsApp leads (2026-12-05 spec)

Almost every lead comes through the WhatsApp button on a project page (~3.5% of real visitors, ~21 leads from ~600 visitors a
week). The 2026-12-05 spec asked for six changes to the one project page template, so each applies to all project pages.
Reference pages: VJ IndiLife Wakad, Nirvana Lifecity Lohegaon, Maitri Meadows Lohgaon, Dream Velmore Baner, Goyal My Home
Sanctuary Ravet. Status as of 2026-12-06.

| # | Change | Status | Where |
|---|---|---|---|
| 1 | Similar projects on pages 90%+ booked or sold out | LIVE with this push | backend `areastats/alternatives.py` (pick), `pages._alternatives` (sent as `alternatives`); `components/site/SimilarOptions.tsx` |
| 2 | Phone first screen (name, key facts, WhatsApp, MahaRERA badge) and one full-width sticky WhatsApp bar | LIVE with this push | `RegisterProjectPage` Hero, `StickyJoinBar whatsappOnly`; hot banner under the hero (`afterHero`) |
| 3 | A passed possession date said as a status, "Is <project> delayed?" FAQ, MahaRERA re-read first | LIVE with this push | `register.possessionStatus`, `projectFaq`; backend `refresh._late` |
| 4 | Alt text on every content image | LIVE with this push; photo scout needs `AREA_PHOTO_SCOUT=true` on the VM | `ProfilePictures` fallback, `EsriTiles` |
| 5 | Title and description templates (max 60 / 155) | BUILT, goes live by itself 2026-12-15 (title hold) | `projectSeo.templateTitle`, `searchTitle`; backend `seo/doctor.log_templates` |
| 6 | Footer labels not headings; lighter HTML | Footer LIVE; HTML partly (see below) | `SiteFooter`, `ContactBlock`, `TeamBlock`; `app/not-found.tsx`, `EsriTiles` |

## How each works

**1. Alternatives.** When the whole project (`card_counts` over its registrations) is 90% or more booked, or sold out, and it is
not finished, the page gets up to 3 cards from its own area: not 90% booked, the same flat sizes, a price within 30%, the
nearest possession, in that order of preference. Fewer than 3: the places next to it in its zone (`near_places`). None: the block
keeps only its button. The hero's first button becomes "Similar options on WhatsApp"; the block's button, the hero's and the
sticky bar's share one link whose text ends "(page <slug>, alt)", so these leads can be told apart.

**2. Phone first screen.** Below `md` the hero's text column is a flex column ordered: name, key-facts line ("2 BHK · from ₹80 L
· possession Jun 2027"), buttons, MahaRERA badge, the rest, the number chips, Compare/Save. The map, logo or photo sits below
the text. From `md` up the order is as written. The sticky bar is one green 56 px WhatsApp button from the first screen, hidden
while the enquiry form is on screen; it is fixed and slides, so it moves nothing (no layout shift). It is a plain wa.me link, so
GA4's `whatsapp_click` counts it.

**3. Possession passed.** MahaRERA's public page shows no occupancy certificate, and a newer extended date would make the filed
date a future one, so the only status said is "Was due <month>", "Check status · MahaRERA, checked <date>". The FAQ answer
gives the filed date, the registration date when it moved, and the record's link; FAQPage carries it.

**5. Templates.** Nearly sold: "<Project>, <Area>: availability, price & similar projects". Possession passed: "...: possession
status & price". Priced: "...: 2 BHK from ₹43.07 L · Price list & plans", the price written exactly as the hero says it, never rounded (2026-12-18: a rounded ₹1.3 Cr in the title sat above ₹1.25 Cr on the page). Else: "...: price, floor plans & possession". The least
important part goes first to fit 60. The area is said once: a name ending in it (in any spelling, "Lohgaon" for Lohegaon) loses
it. The page doctor's own description still wins. On its first round after the hold the doctor writes one `template` line per
page Google shows into `seo_actions`, so the results table measures the change.

**6. Page weight.** Measured on VJ IndiLife Wakad 2026-12-05: 340 KB HTML, of which 212 KB was Next.js's page data. Two cuts in
this push: the 404 page that Next.js sends inside every page no longer carries the hot banner (~9 KB), and the satellite
"year by year" pictures send one tile each instead of nine (~43 KB of data plus their HTML). Still well above the 150 KB target.
The next step is below-the-fold sections (Around the project, the builder record, schools) loaded when scrolled to: that changes
what Google reads on first load, so it needs its own test, not part of this push.

## Measuring (from the spec)

GA4 `whatsapp_click` and `generate_lead`, WhatsApp messages ending "alt)", Studio leads ÷ GA4 users, Search Console CTR on
`/pune/` pages (3–4 weeks after 2026-12-15), Crawl stats response time (884 ms on 2026-12-05). Record the numbers here two
weeks after each change.
