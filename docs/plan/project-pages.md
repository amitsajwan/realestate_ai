# Project pages: our own page for every MahaRERA project, before any link to MahaRERA (2026-10-06)

## Why
- Buyers search project names ("Rohan Abhilasha 4 possession"). A page per project on avasetu.in, with the facts and an "Ask about
  this project" form, wins that search and turns it into a lead an agent can call. MahaRERA stays the cited source, linked at the end.
- Marketing (e.g. Gulmohar City, Ranjangaon) must never point at nothing: the page exists first and shows every fact the posts use,
  from the same stored facts, so a corrected fact fixes page and posts together.

## Who owns what (owner, 2026-10-06)
- The project page and its content are Avasetu's: avasetu.in/projects/<slug>. The MahaRERA facts behind it (register, details,
  read dates) are ours and live in one place, the register.
- An agent's listing (House Deal's flat in that project) goes on the agent's own page (/agent/<agent>/...). It uses our RERA facts
  from the register (never its own copy) and links to our project page; our project page lists the agents with homes there.
- Today the shared catalog pages (agentprojects) read MahaRERA themselves; they move to reading the register (follow-up).

## Rules
- Facts only, each with source and read date. The paragraph is written by code from the facts (no model, no adjectives, no prices
  unless a labelled source gives one). MahaRERA dates are "filed", "listed or updated"; never "newly registered".
- A page is listed for Google (sitemap, index) only when it has enough real facts: filed completion date AND homes booked/total.
  Thinner pages exist (links work) but carry `noindex` until their details arrive. No thin template pages in the index.
- The slug never changes once given (stored on the register record as `page_slug`); collisions get a short registration-number suffix.
- Projects outside our 8 areas (watched ones) get pages too, listed under no area.

## Streams
| Owner | Part |
|---|---|
| realestate-ai-f6 | Register project pages: slug, public API, `/projects/<slug>` page for register projects, area pages / news / replies link to our page first, sitemap. |
| property-facts owner (realestate-ai-0a / -37) | Page first for campaigns: a campaign for a property needs its page; the page shows the property's usable facts (prices, sizes...) labelled with their source. |

## Contract
Python (any module, read-only):
- `app.modules.areastats.pages.page_for(db, regno) -> Optional[dict]`: `{"slug", "path": "/projects/<slug>", "url", "indexable": bool}`
  for a project in the register (in our areas or watched); None when the register does not have it. To get a page for a project the
  register does not have yet, add it to the watch list first (`areastats.watch`, needs its MahaRERA id); the page exists at once.

HTTP (public, no auth):
- `GET /api/v1/public/register/projects/{slug}` -> the page data: name, regno, promoter, area {key, slug, name} | null, pincode,
  completion_now, completion_at_registration, units_total, units_booked, details_read_at, listed_or_updated, maharera_url,
  paragraph, indexable, same_area (up to 6 other projects in the area: name, slug, completion_now). 404 when unknown.
- `GET /api/v1/public/register/by-regno/{regno}` -> `{"slug", "path", "indexable"}` or 404.
- `GET /api/v1/public/register/projects?area=<key>&limit=` -> list for area pages and the sitemap (indexable ones by default).

Frontend:
- `/projects/<slug>`: today it serves the shared agent project pages (agentprojects catalog). It keeps doing that when the slug is a
  catalog project; otherwise it renders the register page. A catalog project that is also in the register keeps its catalog page.
- Property facts block (property-facts owner): the page asks `GET /api/v1/public/property-facts/by-regno/{regno}` (to be provided by
  the property-facts owner) and, when it returns usable facts, shows them as "From the agent's sheet" with each fact's source.

## Marketed projects sold under several registrations (2026-10-13)
Builders register a big project tower by tower under working names: Lodha Camelot (Upper Kharadi) is "Kharadi New Project -
Tower 1", "- Tower 2"... on MahaRERA, and nothing there says they are one project. The register keeps one record per number.

BUILT (branch work/project-groups, not deployed):
- The link lives on the project record (`agent_projects`, `ProjectIn`): `rera_no` stays the primary registration;
  `registrations: [{regno, tower, holds, maharera_id, completion, checked_at, source}]` lists every number the project is sold
  under (rera_no must be one of them); `candidates: [{regno, tower, maharera_id, why, source}]` are look-alikes (same promoter,
  pincode, naming) no trusted source puts in the project. Records without `registrations` are unchanged.
- Public reads show `registrations`; `candidates` are owner-only (OwnerProject): they never match, never feed chat, are never watched.
- `agentprojects.groups.Groups(db).resolve(regno, name)`: a member number, or the marketed name ("Lodha Camelot", "Camelot
  Kharadi", "Lodha Camelot Tower 11"; the distinctive word alone is not enough) -> {name, builder, promoter, locality, regno, tower,
  registrations, siblings}. Two different groups answering one name -> none. Reads drafts too (matching only, nothing published).
- Wired: propertyfacts `registration.lookup` for campaign runs and brochure kits (the marketed name with no number -> the tower
  it names, else its towers offered to pick; a member number is searched on MahaRERA under its working name); ai_listing brochure
  drafts (member number -> project name and locality from the group; name only -> the towers as one-tap picks); the register
  watch list (every member); chat grounding (all member numbers, brochure travel times); `pune_places.VERIFIED` places Camelot's
  5 numbers in Upper Kharadi (not towers 5, 6, 9).
- Seed: `backend/scripts/lodha_camelot.py` (draft; `--dry-run` prints it).

BUILT (branch work/group-pages, not deployed; LIVE once deployed is the owner's call):
- Public reads (`/public/agents/{agent}/projects[/{slug}]`, `/public/projects[/{slug}]`) carry `registrations` as
  `PublicRegistration` {regno, tower, holds, maharera_id, completion, checked_at, source, url}; `url` is the MahaRERA view link
  built from maharera_id like `rera.url` ('' without one). Never `candidates` or `issues`. One-registration records: `[]`, page as
  before. `nearby[].minutes` is public (it was already in the model).
- Agent project page and `/projects/<slug>` (shared `ProjectDetails`): a "MahaRERA registrations" block (`RegistrationsBox`, only
  with 2+ registrations): per tower, what it holds, the number linked to MahaRERA, "Completion filed with MahaRERA: Jul 2030";
  the MahaRERA box names its tower ("PR1260002501386 (Tower 1)") and "When could you move in?" says whose date it is. Nearby shows
  minutes ("Podar International School · 1 min") with "Travel times as per the builder; not measured by us".
  JSON-LD `ApartmentComplex.identifier`: one PropertyValue per registration (only with 2+).
- Register project pages: `GET /public/register/projects/{slug}` has `group` {name, tower, towers, path} from
  `agentprojects.groups.public_group(db, regno)` -- only when the group's record is `live` on a public agent page and has 2+
  registrations (drafts never show). `path` is `/projects/<slug>` when the shared catalog carries it (indexable agent and a MahaRERA
  reading), else `/agent/<agent>/projects/<slug>`. The page's hero says "Sold as Lodha Camelot (Tower 11) -- see all 5 towers";
  JSON-LD adds `containedInPlace` (the group). The primary registration's register page still redirects to the catalog page when
  an agent lists it.

TARGET (not built):
- Area pages say "part of Lodha Camelot" and link the group.
- propertyfacts sheets stay one per registration; a listing named only "Lodha Camelot" keeps its own name-keyed sheet.
- Owner review in Studio: confirm or drop a candidate (today: edit the record and re-run the seed).

## From the web (2026-10-14, LIVE)

Owner, 2026-10-14: Google's AI answer shows more about a project than our page, so pages also use the web, checked.
- `areastats/webfacts.py`, one step of the enrichment loop (`steps.web`, not in the score). Sources: the Google results stored
  for the project under the name buyers use (one Serper search when there are none); the builder's own site first
  (lodhagroup.com: domain = builder word + company suffix; microsites are not official), then sites naming the project, up to
  4 pages that answer out of 8 tried.
- One model call per page for a fixed list (towers, floors, land, open space, homes, clubhouse, architect, partners), each
  with its sentence. Kept only when the sentence is on the page and holds the value. Published when the builder's site says
  it, or two sites agree (numbers within 5%); text facts only from the builder's site. Disagreements stay owner-only.
  MahaRERA dates, bookings and numbers are never read from the web.
- Stored as `web_facts` on the tower group's primary record. Shown on register pages (`web_facts` in the page payload) and on
  agent-listed pages (`GET /public/register/web-facts/{regno}`), each fact linked to its sources with the read date.
- Agent-listed pages (/projects/<slug>) also got buyer questions (price, each tower's MahaRERA date, registration numbers,
  bookings, size) with FAQ data, and a title aimed at searches: "<name>, <area>: Price <from>, Possession <Mon YYYY>".
- First trial, Lodha Camelot: 10 acres (lodhagroup.com, nobroker.in, magicbricks.com) and 80% open space (lodhagroup.com)
  published; towers held back (nobroker 6, magicbricks 7). 99acres and housing.com refuse the reader.

## Project profile (2026-10-15, LIVE eb551855)

Owner, 2026-10-15: a new enrichment phase: a summary with bullet points, pictures from the builder (or real ones), floor plans;
read again and again, but only for projects whose completion date is still to come; hot projects first.
- `areastats/profile.py`, step `steps.profile` of the enrichment loop (not in the score), after the web facts and from the
  same pages (each page fetched once per round, `webfacts.memo`). Skipped once MahaRERA's filed completion date has passed
  (the page keeps what it had). Every enrichment round reads it again (60 days, hot 14).
- Hot first: a hot project (hot_score >= HOT_MIN) still being built with no `profile` is taken right after urgent requests,
  even when its last enrichment is recent (`enrich.needs_profile`).
- Highlights: one model call per page over a fixed topic list (homes, amenities, clubhouse, open space, towers, design,
  specifications, green, parking, security), each with its sentence. Kept when the sentence is on the page, every number of
  the bullet is in it and it has no sales words. Published from the builder's site, or when two sites state the topic. Shown
  with only the sources that hold the bullet (`profile.shown_highlights`); a bullet MahaRERA's buildings prove wrong is not shown.
  Never prices, possession dates or travel times. The highlights also go to the page-text model, so the summary names them.
- Pictures: only the builder's own site, only its page for this project (the path names the project) plus that page's own
  gallery / plans sub-pages (up to 3). Junk (logos, icons, maps, awards) left out by address; photos >= 800x450 landscape,
  plans >= 500 px; near-duplicates dropped (dHash, file named by it: plans under 10 of 64 bits apart, photos under 21, as
  one render recropped moved 17 bits on Godrej Ivara while different renders sit 25+ apart; the builder's, then the larger copy
  stays, and pages apply the photo rule again to profiles saved before it); up to 8 photos and 8 plans, saved as WebP <= 1600 px under
  uploads/project_media/<regno>/ (the new set replaces the old; a round that finds nothing keeps the last good set). Plan
  captions from the file name ("3 BHK with study floor plan", "master plan").
- A plan needs more than a home size (2026-12-29, Sun Emerald: six adverts, an icon and a yoga picture stood under "Floor
  plans" because the builder's alt text said "2 bhk flats in kharadi"). Plan words ("floor plan", "unit plan", "plan-2bhk") or
  the look of a drawing (not a one-colour line icon) file a picture as a plan; "2 bhk" alone waits for the picture judge,
  drawn or not, and is shown nowhere without its verdict. Stored builder plans that nothing vouches for are not shown (`profile.vouched_plans`), and their projects are read
  again (`enrich.plans_to_recheck`).
- Shown on register pages (`profile` in the page payload) and agent-listed pages (`GET /public/register/profile/{regno}`):
  "<name> at a glance" bullets with their sources, a picture grid, floor plans; credit "From the builder's website" with the
  page linked, "renders are artist's impressions; plans indicative, check the sanctioned plans".
- Not taken: portal pictures (watermarked, theirs). Google Places photos need the owner's OK: Google's terms forbid storing
  them, so each page view would call (and bill) Google.
- Trial, Lodha Camelot (lodhagroup.com/.../lodha-camelot-kharadi): 6 photos (gallery renders + banner) and 4 plans (3 BHK,
  3 BHK with study, 4 BHK with study, master plan).

### Hot first, pictures always, plans behind a form (2026-10-22, LIVE)

Owner, 2026-10-22: "first just hot projects, even outside Kharadi, all 4 stages done; if we don't find images add illustrative
ones; floor plans locked, ask for the form; else AI or the best unverified from the web". Before: 76 hot projects still being
built, all with model text, 40 with highlights, 2 with photos, 1 with plans.
- Queue: ~~a hot project comes before every non-hot one in any area~~ until 2026-10-27; now an east Pune hot project (with the
  east Top lists and the owner's banner picks) comes first, and a hot project elsewhere waits for its area's turn, first within
  it (owner 2026-10-27: "for now just concentrate on east Pune") (`enrich.priority`, first key). A hot page that is not
  `complete` (all 4 STEPS ok and photos, or read on its group's primary) is retried after RETRY_DAYS (1), not HOT_REFRESH_DAYS.
- Pictures, in order: the builder's site (source "builder") -> other sites' pages whose address names the project (source "web",
  badge "Not checked by us", credit names the sites) -> illustrations drawn once by Cloudflare FLUX-1-schnell from MahaRERA's
  facts (towers, floors, homes or offices; source "ai", badge "AI illustration", heading "What <name> could look like", saved
  under project_media/<regno>-ai). A real picture found later replaces them. Only "builder" pictures go into JSON-LD and og:image.
- Floor plans: always behind `FloorPlansLock` (name, mobile, consent -> a lead "Floor plans of <project>" to the page's agent).
  Our plans show after the form (once per browser); without any, the agent sends them on WhatsApp. Plans are never drawn by AI:
  a made-up layout of a registered project would mislead. The chat bot never describes layouts; it says the agent sends them.
- OTP brochure forms on builder sites: not automated. Checked 2026-10-22: the top hot projects are small builders with no site
  (Maitri Meadows, Prasun Elara), and Ekaanta's forms sit behind reCAPTCHA, which we do not get around.
- Floor plans from agents' brochures (2026-10-22, LIVE): `profile.brochure_pictures` reads the latest brochure kit
  (propertyfacts.brochure) whose MahaRERA number MahaRERA returned ("verified"; an agent's unchecked word never) and is this
  project or one of its group's registrations. Floor and master plans join the plans (first, they are the builder's own),
  renders are pictures after the builder's site and before other sites (badge "Artist's impression"). Pages the agent dropped are
  left out, and brochure pictures are read from the kit every round (never carried over), so a drop leaves the page. An upload,
  a registration answer or a dropped page asks the project for a round at once (`enrich_now`, by "brochure").

### Top Kharadi / Upper Kharadi projects by hand (2026-10-22)

Owner: "Kharadi and Upper Kharadi projects that launched recently or are very hot, top 10, extra care, on priority". Checked by hand:
Lodha Camelot, My Home Upper Kharadi, Venkatesh Vanaya, Ekaanta, Purple Park Eden (MahaRERA "Park Eden Phase I", I Estates Infra
LLP), August Towers Ph 2, Hemant, The Monarch, Prasun Adara, Ganga Avanta A2. Found and fixed:
- Pages from other things with the same name fed three pages: a Chakan hotel (The Monarch: photos + 5 highlights), a Kharadi
  dental clinic (Hemant: photos), a Haridwar retreat (Ekaanta). Now `webfacts.about_project` gates every source; bad pictures,
  highlights and web facts already stored were purged and the pages rewritten.
- Venkatesh Vanaya's page was its shops' wing (commercial). The group primary is now a homes registration.
- Lodha Camelot and Godrej Ivara pages said Wagholi: `locality` now follows the hand-placed list.
- Pictures from other sites: kept only when the picture's own address names the project (`profile.names_project`; squareyards'
  Sai Hemant page carried Godrej Aqua Vista, Raichandani One and Lodha Camelot pictures) and no unrelated project shows the same
  picture (`profile.generic`; magicbricks "created by AI" banners on 25 projects). Squareyards page furniture (map, compare box)
  is junk.
- Text: a section that only says nothing is known is left out; a kept text that misspells the project is dropped for the
  code-written paragraph when the rewrite fails ("Prusin Adara").
- Bramhacorp's site refuses crawlers; we identify ourselves and respect it (August Towers waits for a brochure).
- Register fields set by hand: `builder_pages` (URLs checked to be the builder's page of THIS project, read first, count as
  official) and `marketed_name_override`.

TARGET: the owner's status list shows the profile check but no picture review yet.

### Builder logos when there is no picture (2026-10-31)

Owner: "we don't have project images, but at least builders' logos we can find? Page looks empty without images." Measured that
day: 299 of 321 enriched projects had no builder or brochure picture; 37 of them had the builder's own site on record, 36 were
under a brand. So the logo is read per BUILDER (brand, else MahaRERA promoter), not per project (`areastats/logos.py`):
- once a day inside the enrichment loop, up to 60 builders, those whose pages have no picture first;
- the site: an `official` page already on any of the builder's records, else one web search (at most 15 a day), kept only when
  the domain is the builder's word and the result names the builder;
- the logo on the home page: structured-data logo, then `<img>` called a logo or named after the builder (file name and alt
  text, never the site's address), the touch icon last. A Next.js `/_next/image` link is read at its source. SVG logos are drawn
  to PNG with resvg after scripts and outside references are taken out; no SVG is ever served from our uploads;
- kept when it has a logo's size and shape and a plain edge or a few flat colours (a photo has neither), trimmed, saved as
  `uploads/builder_logos/<builder key>.png` with `tone` (light = white lettering for a dark header);
- stored as `builder_logo` on every record of the builder; "none" is retried after 30 days, a found logo is re-read after 90.

The page: with no picture of the project, the hero's picture slot shows the logo (white panel, or the navy band for a light
logo) with "The builder's logo, from <site>". With a picture, nothing changes. Tried on 20 Pune builders' home pages before
going live: 19 found (Goel Ganga's page is drawn by script).

The builders list (`/builders`) and each builder page show the same logo (owner, same day: "we could have put images there"):
`hubs.builders` and `hubs.builder_page` carry `logo` (pages.builder_logo); a card or list row with a logo shows it in a small
fixed box, the builder page above its heading (`components/site/BuilderLogoMark.tsx`). Builders with no logo stay text.

Seen in that trial: vilasjavdekar.com is a channel partner's site ("Authorized Channel Partner" in its logo), yet the web
facts count it as Vilas Javdekar's own (`webfacts.official` matches the domain word). OPEN: the official-site test cannot
tell a builder from a partner using its name.

**A builder's own site, not a namesake's (2026-12-18).** Owner, after a night's photo checks found other firms' logos on about
20 pages ("Yes, tighten it"): Anagh Tower (Baramati) showed Aark Developers of Dubai, Ranaware Icons a Morya Landmarks of
Pune that lists no such project, The City Scape a plot seller named Prathamesh, Paranjape a channel partner's
paranjapedeveloper.com. Each site's domain was the builder's word, so `webfacts.official` passed it. A home page now gives a
logo only when it also (`logos.find_logo`, with the builder's records):
- does not call itself a sales or channel partner's (`partner_site`: "official CP of", "authorised channel partner", "not the
  official website", and `webfacts.marketer_page`);
- names one of the builder's projects in our register, or prints one of their MahaRERA numbers (`names_its_projects`). A name
  is looked for without the builder's own words and without what ends a registration ("Paranjape Misty Greens Phase II & III"
  is "misty greens"); a one-word name under six letters ("Dream") is not looked for, as any page may say it.
The sites the owner's team named (`logos.BY_HAND`, which `scripts/builder_logos_by_hand.py` reads) are read first and trusted;
Paranjape's is pscl.in. A logo found before this check is read again: between the daily passes, each enrichment round reads
up to 40 such builders again with no web search, until none is left, so a namesake's logo leaves its pages within about an
hour of the deploy. A builder whose site names none of its projects shows no logo, and its pages fall back to the map.

### Where it is, when there is no picture (2026-10-31)

Logos reach about one page in five, so every page with a checked pin and no picture of its own also gets a street map
(`areastats/locmap.py`): drawn once around the pin (`pages.checked_pin`: the area maps' auto/approved `map_pin`, else the
Google position the places check passed) from OpenStreetMap tiles at zoom 15 (about 3 km across), 960x540, our amber pin
at the centre, "© OpenStreetMap contributors" in the corner. 40 projects a day, hottest first, at most 20 tiles each, read
one by one with our User-Agent (OSM's tile policy: light use, cached); a round stops after 3 failures with nothing drawn.
Stored as `location_map` on the record and drawn again only when the pin moves 50 m or more (`pages.location_picture` hides
a map drawn at the old place meanwhile).

The hero's picture slot, in order: the builder's (or listing agent's) photo; else the map, with the builder's logo on a
white card at its top-left; else the logo alone.

## Learning from Housiey (2026-10-20)

Owner, 2026-10-20: "learn from housiey.com". Housiey is a big channel partner (MahaRERA agent A51900001761, builders pay it). Its
project pages show per-unit all-in prices with a minimum down payment, one honest con, a litigation line, documents, builder
stats and related projects; area pages filter by construction stage, hide sold out, litigation-free. Its data is sloppy (Wagholi
landmarks on a Kharadi page, sizes that disagree, test.housiey.com indexed). Shortlist, in order:

1. LIVE once deployed: project page.
   - "Check before you book" (`areastats/cautions.py`, `cautions` in the register page payload): up to 4 weak points worked
     out by code, each a fact plus what to ask: date passed (ask for OC), date moved >= 3 months (net of the 2026 blanket
     extension), completion >= 4 years away (rent + pre-EMI), < 25% booked 2+ years after registration, >= 150 homes per acre
     (land from published web facts) else a 1,500+ home township, towers >= 30 floors, 20+ shops/offices. Never model-written.
   - "Your own cash" (`frontend/lib/site/upfront.ts`): price minus the most a home loan covers (RBI: 90% to a ₹30 L loan, 80%
     to ₹75 L, 75% above) + stamp duty 7% + registration up to ₹30,000. A column in the agent price table, a line in the
     register page's offer box.
   - NOT POSSIBLE: litigation, documents (CC, title report) and inventory. MahaRERA's endpoints for them answer 401 without
     its login and captcha (checked 2026-10-20 on Godrej Ivara, id 61337); we do not get around that. Pages keep linking the record.
2. LIVE once deployed: stage by dates (`pages.stage`: new = registered within 6 months, early < 40% of the time from
   registration to the filed completion date gone, mid < 75%, advanced, passed) and `sold_out` (booked = total), in the page
   payload and the register list. Project page header: "<Stage> (by dates)" chip and "Sold out on MahaRERA". Place pages
   (/projects/area/<place>): "Being built" grouped by stage with jump chips; sold-out projects in a closed section at the end.
   MahaRERA's quarterly progress (getBuildingWingsActivityDetails, getLastQPRFormDetails) answers 401 without its login, so
   the stage is labelled "by dates", never "construction progress".
3. LIVE once deployed: builder pages by brand with a date record.
   - Brands (`areastats/brands.py`): MahaRERA files projects under one company per project or land (Godrej Ivara: Manjari
     Housing Projects LLP), so 29 Pune brands group their companies: a record joins when the company name says the brand, or the
     project name starts with a brand word no other builder uses (and a promoter is on record). Per record: Manjari LLP's
     "Sarita Niketan" stays out. Checked on the register 2026-10-20: 854 of 12,835 records in a brand; Godrej 42 projects over
     15 companies. `pages.builder_key` = brand slug, else the promoter slug; /builders/<company> whose projects all moved to a
     brand answers 301 to the brand page.
   - Record (`pages.delivery`): moved = filed completion date 3+ months later than at registration, net of the 2026 blanket
     extension. COVID extensions are not in these dates (72% of 2,652 projects built through 2020 show no move, no 6/9-month
     spike), so nothing else is netted. Stated only with 5+ projects with both dates. MahaRERA's `projectStatusName` says "New"
     even for finished projects, so no "overdue/completed" figure; handover dates are not published.
   - SEO: brand page title "<Brand> Projects in Pune (N): Possession Dates and Delays", FAQPage (how many projects, on time?,
     which being built, which companies), breadcrumb Home > Builders; /builders index (brands first, then 200 others) linked from
     the header menu and footer, in the sitemap; brand pages at priority 0.8. `seo.gaps` sends brand searches ("godrej projects
     pune", "vj palladio") to the brand page; facet lists and project pages link the brand page.

## Prices from the web (2026-10-20, LIVE)

Owner: "enrichment by our agent/crawler, Upper Kharadi is priority". Reverses the earlier "never prices from the web" rule,
under the same checks as the highlights.
1. LIVE: `areastats/prices.py`, enrichment step 2d, on the same pages as the web facts and profile (each fetched once). Only
   the lines with ₹/lakh/crore go to the model; it says which size and which sentence, code reads every amount from that
   sentence (the model never supplies a number). Per-sq.ft rates, booking amounts, EMIs, offers and rents are refused.
   Published per size when the builder's site states it, or two sites within 15% (the lower). Read for finished projects
   too. Kept 45 days at most, then the price goes.
2. LIVE: project pages show "Prices of <name>" (per size, sources, read date, "ask for the all-in cost"); place pages show
   "from ₹X" per project.
3. LIVE: property sites are named, not linked (web facts, highlights, prices); only the builder's own site and MahaRERA are
   links. We do not send buyers to portals.
4. BUILT 2026-10-25 (branch work/project-page-price-hero, not deployed yet): one price per register page. When the property's
   fact sheet has an agent offer with a sale price (`offerPrice` in `frontend/lib/site/register.ts`), the hero's "Asking
   price", the FAQ price answer, the search title and description quote it, and the portals' "Prices of <name>" box is not
   shown; the all-in cost is the offer's. A rent offer, or none, keeps the portals' prices. Place pages' "from ₹X" still use the
   portals' price (TARGET).
   CHANGED 2026-12-22 (owner): "from" is the lowest price of any home size the page publishes (`pagePrice`). When a size the agent
   does not sell is published lower than the agent's price, compared all-inclusive, the title, description, hero, FAQ and JSON-LD
   say that one, dated and not as the agent's, and the agent's price stays against its own size in the price section (The Strand:
   "from ₹1.9 Cr", not the duplexes' ₹3.75 Cr). An agent's own copy of the page keeps the agent's price.
5. BUILT 2026-10-25 with 4 (design review of godrej-ivara-pune: the phone page was ~15,700 px with 20 H2s): the offer box is
   the main column's first block, right after the pictures, at every width (it was in the side column, ~11,200 px down on a
   phone); the hero opens with the builder's first picture (never an AI one; the gallery starts from the next), shows the
   registration once, the brand without the SPV, no "Registered" tile and the stage in plain words (how it is worked out is
   the badge's title); "The record" and "Project details" are one section; the tower and building tables fold into "Tower by
   tower". Cautions, location, FAQ and the internal links stay.

## Correct prices: size check and all-in cost (2026-10-24, LIVE)

Owner: "a way we get correct prices for our pages and projects ... maharera reports may be missing stamp duty etc.". No single
source has the price a buyer pays (it moves with floor, view, date and bargaining); what a page can give is a price that is
sourced, dated and complete. Where each part comes from:

| Part | Source | Exact? |
|---|---|---|
| Price (agreement value) | Agent's sheet (On offer box), else the web price (areastats/prices.py) | As quoted, on that date |
| GST, stamp duty, registration | Worked out by code from the price (`frontend/lib/site/allin.ts`) | Yes, once the price is known |
| Parking, club, deposits, legal | Only the builder's cost sheet | Never guessed: the page says "ask" |

MahaRERA publishes no prices at all (carpet areas, bookings and dates only), so it checks prices, it does not supply them.

1. LIVE, backend: a price must fit the size its own line states. When the line names the home's size in sq ft ("2 BHK 750 sq
   ft ₹96 L"), price / sq ft must be inside `RATE_PER_SQFT` (₹2,500 to ₹40,000: wide, since sites mix carpet and saleable
   area). A line with no size, and a plot, are not checked. `prices.public` runs the same check on the stored line, so a price
   read before the check left the pages, the area lists and "from ₹X" at once, without re-reading anything. Public rows carry
   `sqft`, the size the lowest price is for.
2. LIVE, frontend: every price on a register page (each size in "Prices of <name>", and the agent's offer) folds out "All-in
   cost of the 2 BHK at ₹96 L: about ₹1.08 Cr": price, GST, stamp duty, registration, total, then the builder charges left to
   the cost sheet. The rules, in `allin.ts`:
   - GST 5% while MahaRERA's completion date is ahead; 1% only when the price is up to ₹45 L AND the stated size is up to 90
     sq m (968 sq ft; Pune is outside the six metro cities, where the limit is 60 sq m). An unknown size never gets the 1% rate.
     Past the completion date, or before it is read, GST is left out of the total and marked "Ask": the occupancy certificate
     decides it.
   - Stamp duty 7% (PMC and PCMC limits; 6% if a woman buys; on the ready reckoner value when that is higher).
   - Registration 1%, at most ₹30,000.
   - Plots and rents get no breakdown.
   The agent's offer is worked out on the home whose price is the headline price; when none matches, no home is named and no
   size is assumed.
3. LIVE (2026-11-30), all-inclusive agent prices: House Deal said their prices are all inclusive, and they are. Against other
   sites their sheet sits at the "all in, taxes included" figure and 10-15% above the builders' base prices (Springshire 827 sq
   ft: House Deal ₹84 L, an all-in site ₹84.05 L, base sites ₹74-76 L; Mahindra IvyLush 769 sq ft: Mahindra's own all-incl.
   ₹95 L before stamp duty, House Deal ₹1.08 Cr). Adding the taxes on top overstated each flat by about ₹10-15 L. A listing
   now carries `price_all_in` (Studio: "All inclusive: GST, stamp duty and registration are in the amounts above"), the page offer `all_in`, and then:
   - the offer box says "These prices are all inclusive ... as <agent> quotes", the sheet's column is "Price, all in", and the
     fold-out shows what the price holds (`allin.insideAllIn`: agreement value, GST, stamp duty, registration, worked back at
     the rates above; none past the completion date or for a shop, where the GST is unknown);
   - own cash and the EMI, in the offer box and the hero, are on the agreement value inside the price, since banks lend on that;
   - the chat says the sheet is all-inclusive when it quotes it.
   All 50 House Deal listings were marked on 2026-11-30. The same day a property site's price sheets (areastats.sheets), all
   inclusive, priced 400+ records, and any site price whose line says "All in" is shown as all-inclusive (`all_in` on the row).
   Two sheet sites on one project (2026-12-06, `sheets.fill`): the first site's price for a size comes first; the second fills
   only the sizes the first lacks, and only when the two agree within 15% on every size both price and the filled size starts
   between the first site's smaller and bigger homes. Kera Tranquil showed a 3 BHK at ₹53.79 L under a ₹68.49 L 2 BHK: the
   second site priced the same 2 BHKs at ₹35.97 L (an old list) and called the 815 sq ft duplex a 3 BHK.
   One footing for comparing: an area's usual bands ("What new homes in <place> usually ask, all inclusive") and its average
   ₹/sq ft add GST and stamp duty (`prices.all_in`, x1.12 + registration) to a before-taxes price, so the two kinds sit side
   by side (Bibwewadi's band mixed them). The EMI on a page's lowest price, and the hero's, are on the agreement value inside an
   all-inclusive price. Not done: the compare list, Top lists and budget lists still order each project by its own quoted price.
   Plan (owner 2026-11-30, "work on it, with plan"; branch work/all-in-lists, not deployed):
   - Rule: anything that ranks, filters or compares two projects by price uses the all-inclusive footing (`prices.all_in`:
     the price as quoted when it is all-inclusive, else + GST 5%, stamp duty 7% and registration). What a row SHOWS stays the
     project's own quoted price, marked "all in" or "+ taxes", so a list never shows a figure the project's page does not.
   - L1 size lists ("2 BHK flats in <place>", cheapest first): sorted on the footing; each row says "all in" or "+ taxes".
   - L2 budget lists ("flats under 1 crore"): a size is in the band when its all-inclusive price is (what the buyer pays);
     the reason names the quoted price and its footing.
   - L3 the place page's "Flat prices" table: lowest, highest and cheapest project on the footing, labelled all inclusive.
   - L4 the project page's nearby list: each card's price says "all in" when it is; "starts ₹20 L lower than" compares both
     projects on the footing.
   - L5 the home finder (agent listings and project pages): its budget filter and price sort on the footing.
   - Not changed: JSON-LD offers and titles (the price as quoted), the Top list (ranked by bookings, not price).
   - Each project's price counts once in an area's bands, rate and lists (`pages.one_price_each`, key `price_family`: the
     price sheet's page, else the whole project's name and builder). Solitaire World's sheet prints four registrations' numbers
     and gave Bibwewadi "4.5 BHK about ₹9.25 - 10.5 Cr (4 projects)": one project counted four times.

   - Measured on production data, old code against new, read only (2026-11-30): of 156 budget lists 94 unchanged, 8 reordered,
     54 changed (entries 1,342 -> 1,286); of 191 size lists 124 unchanged, 17 reordered, 50 changed (1,843 -> 1,756). The
     drops are a second record of one price sheet (Bramha The Collection W1, Mahindra IvyLush Tower C and D, Rohan Abhilasha 4
     Phase 1, Lodha's "Kharadi Pune P2"); the moves are before-taxes prices just under a band's top going up a band (Amco Equa
     and Splendour County leave "under 50 lakh" for "50 lakh to 1 crore"). Of one priced project's records a list keeps the one
     Google shows most (`pages.keep_first`: Search Console impressions, then homes, then name).

### The price formulas (one place to look)

All in one direction or the other from a price P as a site or agent quotes it. Code: backend `areastats/pagefacts.add_taxes`
and `all_in`, frontend `lib/site/allin.ts` (`allInCost`, `insideAllIn`, `onAllIn`); the two must stay the same.

**Every published price is all inclusive (LIVE 2026-12-11, owner: "all pages prices all inclusive").** `prices.public` (and
`prices.ideas`) add the taxes to a before-taxes price once, with `pagefacts.add_taxes`: GST 1% when P ≤ ₹45 L and the stated size
≤ 968 sq ft, else 5% (counted past the completion date too, since no record says the OC is in: the figure never comes out under
what a buyer pays), stamp duty 7%, registration min(1%, ₹30,000); a plot no GST. The row keeps the site's figure as `quoted_inr`
/ `quoted_to_inr` (the page says "Quoted ₹96 L before taxes"), `all_in` is always true, and `area_kind` says carpet or saleable
(a price sheet's sizes are carpet). So the page, hero, lists, cards, compare, chat and search answers all say one figure, and the
fold-out works the same split back out (`insideAllIn`). On 2026-12-11, 364 of 4,294 price rows (~300 of 2,203 priced projects)
were quoted before taxes, mostly MagicBricks, Square Yards and NoBroker lines and builders' own sites. Agent listings are not
changed: their `price_all_in` box says which they are (52 live, 50 all in).

| Formula | When | Result |
|---|---|---|
| Add taxes (`allInCost`) | the page's fold-out under a before-taxes price | P + GST + stamp duty 7% of P + registration min(1% of P, ₹30,000). GST: 5% of P while MahaRERA's completion date is ahead; 1% if P ≤ ₹45 L and the carpet ≤ 968 sq ft; none (or "Ask") once the date has passed, since the occupancy certificate decides; a shop or office: "Ask" |
| Take taxes out (`insideAllIn`) | the fold-out under an all-inclusive price; the EMI and own cash on it | agreement value A = (P − ₹30,000) ÷ (1 + GST + 0.07), or P ÷ (1 + GST + 0.08) when 1% of A is under ₹30,000; GST as above (1% only if A ≤ ₹45 L and carpet ≤ 968 sq ft). No split past the completion date or for a shop |
| Comparison footing (`all_in` / `onAllIn`) | bands, area ₹/sq ft, list order, budget lists, "starts ₹20 L lower", the finder | all-inclusive P as quoted; before-taxes P × 1.12 + min(1% of P, ₹30,000). One rate (5% GST, 7% stamp) for every project, so it is a footing for comparing, not a quote |
| ₹/sq ft footing (`pagefacts.rate_of`) | the area average rate | all-inclusive rate as quoted; before-taxes rate × 1.12 |
| Loan and EMI (`emiFor`, `ownCashAllIn`) | EMI lines, own cash | loan on the agreement value (A for an all-inclusive price, P otherwise): 80% for the EMI example at 8.5% over 20 years; own cash = all-inclusive price − the most a bank lends on A (90% up to ₹30 L, 80% up to ₹75 L, 75% above) |

Worked examples: ₹84.05 L all in, 827 sq ft, being built → A = (84.05 L − 0.3 L) ÷ 1.12 = ₹74.78 L, GST ₹3.74 L, stamp ₹5.23 L,
registration ₹0.3 L. ₹95 L before taxes → footing ₹95 L × 1.12 + ₹0.3 L = ₹1.067 Cr (not "under 1 crore"). Which price is
all-inclusive: an agent listing marked `price_all_in`, a price-sheet row (`sheet`), a site line matching `prices.ALL_IN`
("All In", "All inc.", "all-inclusive", "incl. of taxes"), or any price from a site that always quotes all in
(`prices.ALL_IN_SITES`: housiey.com, beyondwalls.com, whose "Total Price" is agreement + stamp duty and registration + GST).
4. TARGET: registered sale prices (IGR Index-II) beside the asking price. The free e-Search is one search at a time behind a
   captcha and is not to be scraped; it needs a licensed Index-II data feed (owner to decide).

## The MahaRERA number first (2026-11-03)

Owner: "rera number from maha rera, then map with online data, then finalize builder, project name, once there price." On
2026-11-03 only 10 of 103 projects on the east Pune Top lists had text, highlights, prices and real photos, and the queue stood
empty. Builders' own pages loaded fine and were refused on the wording of the name.

- **Find:** Google is asked for the number itself once in 30 days (`webfacts.regno_results`); a result showing it is read whatever
  name it uses.
- **Prove:** a page printing the number is about the project (`webfacts.prints_regno`), checked before the name. A page printing
  more than 8 numbers is a list and proves nothing.
- **Builder:** the promoter's full name is kept unless it reads as a person (`newsroom.sources.maharera._ORG`), and the builder's
  domain may be its whole name run together (`webfacts.whole_name`, koltepatil.com, katemozzeassociates.com) or a site checked by
  hand (`brands.SITES`). A page calling itself a marketing partner gives no pictures, even on a domain with the builder's name.
- **Pictures:** the builder's page counts when its address names the project or it prints the number.
- **Done:** `enrich.complete` counts only pictures the page shows. A hot project without them comes back after 7 days, not the
  next day unless a service did not answer. `VERSIONS` went up, so every project is read again, hot and Top-list ones first and
  without waiting out `REST_DAYS`.
- `builder_pages` stays for what the rules cannot reach; 32 Top-list projects were set by hand on 2026-11-03.
- A picture almost all in one or two colours is not taken as a photo (`profile.flat`): logos, icons, blank tiles, route maps.
- Owner 2026-11-03: correct data first. No price, floor plan or image is fine, since a buyer can ask.
- **Blank promoters** (2026-11-04): 256 records in our areas had none. A sample of 40 cards read 21 firms, 18 people or a family, 1 with no
  card, so the firm list took Company, Capital, Space, Property, Tower, M/s and a run-together PVTLTD, and `scripts/fill_promoters.py`
  read the cards once: 119 filled, 128 people left blank (personal data), 3 with no card, 6 where MahaRERA did not answer, which the sweep will reach.

TARGET: project names are not changed from what was found (the page still says "Kharadi Pune" for Lodha Giardino until
`marketed_name_override` is set). A site named after the project (prasunadara.com) is read for highlights but gives no pictures
unless set by hand, since brokers buy such domains too. 99acres and housing.com have never been read from the VM.

## Enrichment that improves, fails forward and sells (2026-10-20, LIVE)
Owner, 2026-10-20: enrichment runs again when we improve it, get more info or a better model; a project that fails is noted
and the loop moves on (fixed offline later), with a cut-off; think SEO always; make the paragraph, lines and highlights better.
- **Runs again on improvement.** Each reading step has a version (`enrich.VERSIONS`: web, profile, prices) and the writer has
  `TEXT_VERSION`. Raising a number re-reads every project that step read with an older one: hot projects with the hot ones,
  the rest after all other work. A better model or a new rule = raise the number. Kept per project in `enrichment.versions`.
  Now: profile 2 (builder's site through the brand, on the domain's own name), text 3.
- **Fails forward.** Each reading step stops after `STEP_SECONDS` (240 s), a round after `ROUND_SECONDS` (15 min). A crashed or
  over-long round is noted (`enrich_error`, `enrich_fails`) and the next project goes; a project is never taken again within
  `MIN_GAP` (6 h, urgent requests aside); after `MAX_FAILS` (3) failed rounds in a row it is parked `PARK_DAYS` (14). Studio >
  Newsroom > Project pages has a Parked tab with the reason: that is the offline list. An urgent request is cleared even when
  its round fails, and is taken even outside our areas.
  Found 2026-10-20: Hollyhock City redone every minute all day (hot, no profile because no web results), Gera's Avive request
  never taken (no locality) and keeping the loop at full speed.
- **Builder's site through the brand.** MahaRERA files many projects under a company formed for them (Godrej Ivara: Manjari
  Housing Projects LLP; My Home Upper Kharadi: Godiva Promoters LLP). `webfacts.builder_words` adds the brand's word
  (`brands.py`, new brand Goyal Properties (My Home)); the domain's own name must match, not a sub-domain.
- **Page and search.** Names MahaRERA filed in capitals are shown as buyers write them (`pages.nice_case`; legal name stays an
  alias and on "Filed on MahaRERA as"). The brand is named with the filing company. When we publish asked prices: the title
  leads with "2, 3 BHK from ₹96 L, Possession Apr 2029", the description and the price FAQ use them (the FAQ said "no agent has
  quoted a price" under a price table), the header shows "from". The builder's pictures come right after the header, are the
  page's image in JSON-LD and the shared-link preview. Highlights sit under the text; the writer (v3) no longer repeats them
  and writes no amenities section when there are highlights. Floor plans sit after the prices.
- TARGET: builder sites that load pictures by script (godrejproperties.com gives none): read them in a browser; per-step model
  name on the record.

## Facts often, the model by budget (2026-10-25, BUILT)
The enrichment runs a facts round with no model every 5 minutes and a reading round that
calls the model only for changed pages and facts, within a daily budget (Gemini at most Rs 50): docs/plan/enrich-lanes.md.

## Asking without scrolling to the end (2026-10-24)

The enquiry form sat after every section (about 15 on a register page), and phones had no bar, so a buyer who read the
possession date and homes booked had to scroll the whole page to ask. Both kinds of project page now ask where the facts are read:
- `AskPrompt` ("Planning to buy here?", a button to `#enquire`, WhatsApp only when the page has a number) right after "The record"
  on a register page and after the project details on an agent-listed page; on desktop a compact copy tops the register page's
  sticky side column.
- On phones the `StickyJoinBar` ("Ask about this project", plus WhatsApp when there is a number) shows once the header has
  scrolled away and hides while the form is on screen. `MarketingShell stickyBar` lifts the chat bubble above it.
- WhatsApp: the site's public number (`whatsappUrl`, from `NEXT_PUBLIC_CONTACT_WHATSAPP`) on register pages; the main
  agent's number on agent-listed pages, only when direct contact is shown (`NEXT_PUBLIC_SHOW_AGENT_PHONE`).

## The photo tool holds every picture a page shows (2026-12-18)

- A project page's pictures come from three places, in this order: the owner's photo tool (`projectphotos`), the selling agent's
  live listing (`propertyfacts.with_sheet`; House Deal's are copied from house-deal.com by `scripts/house_deal_sync.py` as
  `hd-<slug>-NN.jpg`), then the builder's pictures from the enrichment profile. The tool listed only its own uploads and the
  builder's, so a listing picture could not be set, ordered or hidden: Birla EVAM opened on a pool deck and Gulmohar City on an
  advert banner.
- The tool now lists the listing's photos too (`source: agent_listing`, credited "<agent>'s listing"), before the builder's,
  and takes them in with the first change the owner makes. From then on the page and the cards show them from the tool, in
  the owner's order, and a hidden one nowhere (`projectphotos.taken_urls`, read by `with_sheet` and `areastats.cardphotos`). A
  project the owner has not touched shows what it showed before. The site's own agent site (`avasetu`) is never listed, as
  the page shows none of its photos.

## Floor plans are their own section (2026-12-25)

Owner, 2026-12-24: "I think we should have floor plan section. That this means we need to fix all existing pages and db". Phase 1 of
the approved build spec; the unit types table (phase 2) and brochures and videos in the photo tool (phase 3) are not built.

- **Kinds.** A `project_photos` row is `render` or `real` (photos), `floor_plan`, or `master_plan` / `site_plan`. The rules are in
  one file, `projectphotos/plans.py`. Only a photo can be the hero, in the gallery, on a list card, on the area map, a shared
  link's picture or the structured data's image; `photo_set_main` refuses a plan. The site's own last check is `isPlan`
  (`frontend/lib/site/floorPlans.ts`).
- **What a floor plan says:** `unit_type` ("2 BHK with study"), `bhk` (read by the server), `tower`, `size_sqft` (as the plan
  prints it, never called carpet), `plan_type` (`unit` or `typical_floor`), `regno_part` (the registration, when the page stands
  for several) and `rights`. What the owner leaves out is read from the caption. `unit_type_key` waits for phase 2.
- **"Floor plan:" captions.** An upload whose caption opens "Floor plan:" is shown as a floor plan whatever kind it was sent with:
  the night photo run of 2026-12-25 uploaded plans that way before the kind existed. This does not apply to the builder-site
  reader's own pictures, which it named wrongly before.
- **Limits a project:** 20 photos, 16 floor plans, 4 master or site plans. `photos_list` returns `groups` (the ids in each
  section); `photo_order` takes every photo or every plan. Plans are saved at WebP quality 92, so room sizes stay readable.
- **One list of plans for everybody.** `areastats.pages.with_owner_plans`: the owner's first, then the builder's and the approved
  library's, each address once, less the hidden ones, master and site plans last. The page, the WhatsApp bot
  (`areastats/materials.py`) and the project sheet all read it; the last two did not send the owner's plans before.
- **The section** (`FloorPlans.tsx`) stays before the pictures (owner, 2026-12-18): a chip a home type, one card a screen on a phone,
  two a row on a desktop, our 3D drawing after the plans of its home, full screen with zoom on a tap. With no plan there is no
  section, no item in the section bar, and no "plans" in the title or description. With one, Floor plans takes the FAQ's place in
  the bar, which stays short.
- **Existing rows:** `scripts/move_floor_plans.py`, after the deploy. It lists what each caption says (`--out plans.csv`); every
  picture is opened and given a verdict; `--reviewed plans.csv --apply` moves only the rows marked ok, one change a project that
  `photo_revert` undoes. `--report` lists the reader's photos that look like plans, for the owner to relabel; it changes nothing.
- **What is missing:** `seo/plansmissing.py`, the Studio tool `plans_missing` and a line in the weekly SEO note: projects with no
  floor plan or photo, each area page's top projects first in its own order, with the builder, its site and the last buyer's ask.
  The daily plan finder (`areastats/planfind.py`) takes projects in the same order.

## Homes and prices: one card a home type (2026-12-25)

Owner, 2026-12-25, on how plans, photos and sizes should sit ("think ux ... You decide. Also we may not get floor plans for all
projects"). The design write-up and its mockups compared Housiey and Housing.com: both show plans open and ask a number only for
the price sheet or the brochure. The live pages said the size range three times before a photo and asked for the same thing six ways.

- **Where:** on a page whose live offer has a price sheet of two or more homes (`Offer.homes`), the price table becomes the Homes
  block (`components/site/HomeCards.tsx`, grouping in `lib/site/homeCards.ts`). The section is "Homes and prices", the bar item
  "Homes" (same `#project-prices` anchor). A single-price offer, published prices and the price guide are unchanged.
- **A card a home type:** a chip a type ("All" first) when there are two or more; a phone swipes one card a screen, a desktop shows
  two a row. Each card: the type's floor plan (tap for the full-screen viewer), every size as one row with "<n> sq ft carpet", ₹ a sq
  ft, the price and "all in", the plan's credit, and one ask. Every card, size and price is in the HTML; chips and size buttons only
  choose what is in view.
- **Plans on cards:** a plan of the type whose printed size is within 3% of a size's carpet draws that size; else as many plans as
  sizes go one to each in order; else the first draws them all. Size buttons appear only when the sizes have different plans. A plan
  is never moved to another type.
- **No plan:** no picture and no empty box. The card asks "Get the <type> plan and price" (WhatsApp, the home and size filled in,
  `links.homeWhatsApp`); with a plan it asks "Get today's <type> price". An agent's copy has no WhatsApp ask: the button opens the
  enquiry form with the home in its note.
- **Said once:** the hero keeps the range ("827 to 1,028 sq ft carpet"); the offer box drops its "From" and range lines, the
  per-row "Request cost breakup" and the "Want this at today's price?" banner. The own cash, EMI and what-the-price-holds lines fold
  under the cards ("Loan, own cash and what the price holds"); "These prices are all inclusive" stays open.
- **The other plans:** master and site plans join Pictures under the photos when the page has photos; plans no card shows (typical
  floors, a type the sheet does not sell, a second plan of one size) and the 3D drawings stay in Floor plans, which the bar names only
  then, so FAQ keeps its place on most pages.
- **Waits for unit types (phase 2):** balcony and terrace lines, homes left a type, MahaRERA's carpet beside the builder's, and cards
  for pages with plans but no price sheet (they keep today's Floor plans section).

## "Can I afford this home?" (2027-01-02, idea 6 of the ranked plan)

A folded box under the prices (`components/site/CanIAfford`). It starts from the page's own lowest price, its example EMI and the
buyer's own cash, and sets the EMI, with any the buyer already pays, against the take-home they type. Banks' limit is said as
"about half"; nothing typed is sent or kept; no returns or rent are mentioned. Not on a plot, a shop or a page that takes no enquiry.

