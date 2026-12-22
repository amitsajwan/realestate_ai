# Every component of the project page, reviewed (2026-12-22)

Asked for by the owner ("Have a full review of each component in page"). Three reviews, UX, visual design, and SEO and facts, of
live pages on phone and desktop: Zen Elite, Riverdale Grand, Kohinoor Riverdale, The Strand and Palm Drive, all in Kharadi. The nearby list, A1 to
A9 (but the read dates and season counts in A9), the form's sample number, the hero's buttons, the empty map box, phone copies of the
owner's chosen photos and Location before From above are **BUILT 2026-12-22**. The rest is not built. "Checked" means it was confirmed a second time against the live page or the code.

Files are in `frontend/components/site/` unless a path is given; RPP is `RegisterProjectPage.tsx`.

## A. Wrong or contradicting facts (first)

| # | Page | What it says | What is true, or the fix | Checked |
|---|---|---|---|---|
| A1 | Kohinoor | 7 complaints "For registration P52100056021" | They are P52100079217's (Phase II). `pages.complaints_view` picks a registration and does not say which: return its number and date, and print those | yes |
| A2 | All five | World Trade Center 3.1 km, "Driving from the project's pin" | Measured from the area's centre (`neighbourhood/researchers/commute.py` sends `from`): RPP says the pin. Say "from the Kharadi centre" | yes |
| A3 | Kohinoor | "72% booked, 466 of 648 ... similar Wagholi projects" | The page's own figure is 672 of 1,076 (62%). Hide the stored "read" when its count, area or verdict no longer matches (CLAUDE.md rule 11) | yes |
| A4 | Riverdale Grand | Its only floor plan is an empty frame | The file is missing (404). Hide a picture that fails, and the section when none load; restore the file | yes |
| A5 | The Strand | Title and hero "from ₹3.75 Cr"; 3 BHK at ₹1.9 Cr further down | BUILT: the lowest price across all sizes, the agent's price against its own size (owner: yes) | no |
| A6 | Palm Drive | 106 homes, and 200 homes; also in the search description | One home count (`homesOf`) in points, FAQ and description, or say what each counts | no |
| A7 | Palm Drive | 0 m² of open space, "the same as 12 of 31" | Probably blank filings: say the sheet shows 0, and leave zeros out of the comparison | no |
| A8 | Riverdale Grand | "Slower than nearby projects", and "faster than 16 of 34" | Same fix as A3 | no |
| A9 | Several | Rent "within 2 km" is the area's; season counts 15 and 17; read dates differ; "maharera added" | Label by what was measured; one count; `details_read_at`; upper-case the first letter only | no |

## B. Each component, top to bottom

| Component | File | Verdict | What to change |
|---|---|---|---|
| Title, description, JSON-LD | `lib/site/projectSeo.ts` | Fix | A5, A6; name every registration in `identifier` |
| Header and menu | `marketing/SiteHeader` | Fix | Logo 64 px right of the content on desktop; the open phone menu runs behind the sticky bar |
| Breadcrumb | RPP | Good | Taller tap area |
| Hero and its buttons | RPP | Fix | Phone: WhatsApp full width, the other two side by side; tiles higher. The Strand's photo has no phone copy (LCP about 7 s in a lab test, 2 s on Zen Elite) |
| Tiles | RPP | Good | |
| Listed by | RPP | Fix | Amber is the warning colour: make it neutral |
| Section bar | StickySubNav | Fix | FAQ is cut off on a phone: tighter items, a fade at the edge |
| In short | ProjectPoints | Fix | A3, A8 |
| Prices, on offer | RPP, PriceBox | Good | Neutral card for the offer; fold the small print |
| What the price holds | CostBreakdown | Fix | One fold for the section, not a box per size |
| Price guide, area rate | PriceIdea, PlaceRate | Fix | One line, the rest folded; "middle", not "average" |
| Price help | RPP | Merge | A second ask straight above the form |
| Floor plans | ProjectProfile | Fix | A4 |
| Enquiry form | EnquiryForm, `styles/mobile.css` | Fix | Phone: the sample number is near-black and looks typed in; two headings say the same |
| Call me back | CallbackButton | Fix | Touches the form |
| Pictures | ProfilePictures | Fix | One height, cropped; alt text that names the view |
| Video | ProjectVideo | Fix | Desktop: side by side |
| From above | ProjectFromAbove | Fix | Over 1,000 px before Location, with vague lines. Moving it needs the owner's yes (he approved it open) |
| Location map | LocationMapSwitch | Fix | Riverdale: an empty grey box; the label covers the pin; alt text |
| Road distances | `research/ResearchBlocks` | Fix | A2; the evening column is off the screen on a phone |
| Nearby places | RPP | Good | |
| Around folds | `research/AroundProject` | Good | The best pattern on the page; label rent by area (A9) |
| Facts, amenities | ProjectProfile | Merge | One section; drop lines that say nothing ("Open parking.") |
| Check before you book | RPP | Good | A link to it from In short |
| How it compares | RPP | Fix | A7, A8, A9 |
| MahaRERA record | RPP | Fix | A1; two columns of short facts on a phone |
| Projects nearby | NearbyProjects, ProjectRow | Good | BUILT 2026-12-22 |
| Other projects | RPP | Fix | Dates still to come and priced ones first; a past date is "completion was filed for"; the ten links as chips |
| Same builder | RPP | Fix | The same, in `ProjectRow`; the builder's known name in the heading |
| Sources | RPP | Fix | A fold, not a card for one word |
| FAQ | RPP | Fix | 13 boxes, about 1,300 px: five open to view, the rest in "More questions", all still in the HTML |
| Side ask (desktop) | AskPrompt | Fix | Its top slides under the section bar |
| Bottom bar | `marketing/StickyJoinBar` | Good | |
| Chat button | ChatWidget | Fix | Covers a hero tile on load: show it after the hero |
| Footer | `marketing/SiteFooter` | Fix | Narrower than the page |

One look, repeated across them: section headings `text-xl font-semibold`; a section card `rounded-2xl`, anything inside it `rounded-xl`,
no box in a box; every fold is `Fold`; pale amber only for warnings and solid gold only for actions.

## C. Suggested order

1. ~~**Wrong facts:** A1 to A9.~~ BUILT 2026-12-22, but the read dates and season counts in A9. Riverdale Grand's plan file is still missing on the server.
2. ~~**Lost enquiries:** the form's sample number, empty frames, the hero's buttons, phone copies of hero photos.~~ BUILT 2026-12-22.
3. **Shorter page:** FAQ, price notes and sources as folds, one card and heading style, other projects sorted.
4. ~~**Owner's yes first:** A5, and From above after Location.~~ BUILT 2026-12-22 (owner: yes to both).

Not seen by any review: finished and flagged projects, similar options, visitors' Google Maps photos, an agent's own copy, a real
phone and a screen reader.
