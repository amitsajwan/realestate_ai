# Reading a brochure, once (2026-11-07, BUILT)

Owner, 2026-11-07: "we need brochure reading and getting floor plans etc, but a brochure understanding is one time activity."
Built 2026-11-07 in `propertyfacts/brochure_once.py`, on top of the existing kit. "Where we are" below is how it stood before.

## Where we are (read from code and production, 2026-11-07)

- **Studio stores the PDF and reads nothing.** New listing and the run's file question both post to `/uploads/brochures`, which
  only opens the file and counts its pages. Owner, 2026-10-14: reading PDFs inside a marketing run was slow for little gain.
- **The reader exists and nothing feeds it (BUILT, unused).** `propertyfacts/brochure.py` (`POST /listings/{id}/brochure`) makes
  a kit of facts and images to confirm, and `profile.brochure_pictures` already puts a verified kit's plans on the project page.
  Production has no `brochures` collection: it has never run on a live PDF.
- **It can't read what agents actually bring.** KP Supernova's brochure is 25 pages with no text layer (17 characters in all).
  The rules read text, so they find nothing there; only the vision labelling (`brochure_triage.py`) can name its pages. UBC's is
  one page with 3,218 characters of text.
- **It is tied to one listing.** The same PDF from a second agent would be read again.
- **It reads inside the upload request**, with a 30-second budget, on the VM. Too small a budget for a 25-page picture brochure,
  and the wrong place for the work on an e2-medium.
- **Why this matters for search:** a project page needs written text and a fact of its own (`pages.ready_for_search`). A plan
  from a brochure counts as that fact (`pages.own_facts`, source is neither "web" nor "ai"). KP Supernova has neither today.

## Pilot on Kausar's two PDFs (2026-11-07, done by script, nothing stored)

Model `gemini-3-flash-preview`, temperature 0, `thinkingLevel: low`. Every result below was compared with the page by eye.

| Check | Result |
|---|---|
| KP Supernova, 25 picture pages | all labelled and every useful page read in 60 s, ₹2.63 |
| Page sorting | right: cover, map, master plan, plans, specs, legal; lifestyle pages out, page 24 marked as other projects |
| Room sizes | right on the 2 BHK plan; two reads agreed on every plan page |
| Area table (page 18) | every row right, and sq m × 10.764 matches the sq ft, so code can check it |
| Carpet range (page 16) | right: 2 BHK 800-835, 3 BHK 1,100-1,130 sq ft. The listing's 810 is one of these |
| Location, master plan, specs pages | read, amenities and travel claims listed |
| MahaRERA number, whole page | **wrong**: printed PM1260002501030, read P51260002501030 and P5210002501030 |
| MahaRERA number, cropped at 3000 px | right 3 times of 3 |
| UBC, 1 page with a text layer | number right; 4 s at low thinking |

Default thinking took 74 s a page and ₹12.74 on UBC's one page, with no better reading. Low thinking is the setting. Expect about
₹3-4 for a 25-page brochure, measured on this one PDF only; re-check on the first ten.

Fixes the pilot showed:
1. Gemini wraps JSON in a list. `brochure_triage.clean` dropped all 25 labels and `platform.gemini.read` refused the reply. FIXED.
2. A slow page must count as a failed try, not crash the read (a 120 s timeout killed the first run).
3. Page sorting moves to Gemini (it uses the general vision chain today).
4. The number is read in two steps: find it, then read a 3000 px crop twice; the reads must agree. From a text layer, code reads
   it and no model does. It must be exactly this listing's number or one MahaRERA returns for the project. Otherwise the read
   is held. One wrong character can put another project's plans on a page, so this is never "close enough".
5. Check by number, never by name. UBC's page says "VNT INFRA", the register says UBC.
6. Use the plan as a picture. `plans3d.check` is for 3D drawing and refuses a page holding two plans; a buyer only needs the page.
7. Add an area-table read, and a heading read for each plan's title, carpet area and flat label.
8. A plan with no printed carpet area and a joined label ("4 BHK, F-08+09") is shown only as a picture, and is never added as
   a home type the project sells unless the agent confirms it.
9. Pages with no project content stay out: lifestyle pages (the child and family stock photos) never reach a page or post.
10. Run questions said "The brochure shows 810 sq ft" when nothing had read it. Now "We found". FIXED.

## The rule

**One PDF file is understood once, ever.** The file's sha256 is the key. Whoever uploads it, on whichever listing, the answer is
the stored one and no model is called.

| Event | What happens |
|---|---|
| New file | queued, read once in the background, stored for good |
| Same file again, any agent | stored answer at once, no cost |
| Newer brochure of the same project | it is a new file: read once, and it replaces the older one on the page |
| A read fails | 3 tries at most (a rate limit or empty credit is not a try), then "could not read", and nothing retries by itself |
| We improve the reader | nothing re-reads by itself; a re-read is the owner's decision, by hand |
| Marketing run, chat, page writer | never read the PDF; they use the stored answer (the 2026-10-14 decision stands) |

## How a read works (TARGET)

1. **Upload stays instant.** Both Studio paths save the file and queue it. The agent is never kept waiting.
2. **Runs in the renderer, not on the VM.** A fourth queue in `reels.render_job.drain`, which already starts on demand, reaches
   the uploads and stops when idle.
3. **Page images and text** with pdfium, as today, without the 30-second budget. Limits stay at 40 pages and 30 MB.
4. **Name every page** with Gemini from contact sheets (`brochure_triage`): plans, location, amenities, RERA, or the builder's
   other projects and stock photos, which are left out.
5. **Read only the useful pages**, Gemini only: free vision models made up sizes (2026-11-01). Each page gives BHK, carpet area,
   tower, amenities, location claims, MahaRERA number, possession. Every value is checked against the page; room sizes need
   two reads that agree, as in `plans3d`.
6. **Check the project.** The brochure's number must be one MahaRERA returns, and it must be this listing's project or its
   group's. A mismatch holds the whole read back from the public page and asks the agent.
7. **Store it** in `brochure_reads` (key sha256), owned by propertyfacts, with the reader version, cost and date, beside the
   page images. The listing's kit points to it. A read is never overwritten: the history is kept (seo-system 8b).

## What the result feeds

- **Project page:** floor plans behind the existing form, master plan, location. Goes to the project, so every agent's listing
  of it gains, and it asks for a round at once (`enrich_now`).
- **Search:** with a plan on record the page writer can take the project, and a page with text can go into search by the
  existing rule. No rule changes, no noindex changes, and the search hold still applies.
- **Marketing:** kit images the agent kept, and confirmed facts labelled "as per the builder's brochure".
- **Listing:** a one-screen check for the agent ("We read your brochure"): keep or drop each plan, confirm each fact.
- **MahaRERA always wins.** A brochure saying December 2027 never replaces a filed April 2030. The gap goes to the agent as a
  question, not onto the page.

## Order

1. ~~**Pilot by hand**~~ DONE 2026-11-07 (above). Plans read well, so the build goes on. UBC is offices and shops, so it stays out
   of search whatever the brochure says.
2. **One-time store and queue:** `brochure_reads`, the renderer queue, both upload paths, a failed-read state, tests.
3. **Agent's check screen:** reuse `useBrochure` and the kit UI, and change the Studio text that says brochures are never read.
4. **Project page:** the kit's plans through `profile.brochure_pictures`, then Rankings shows pages that gained a plan.

## Owner's calls (2026-11-07: yes to all three)

1. **Verified floor plans show without the agent's tick.** The page already did this for a verified kit, and an agent can drop any
   page. Facts always need the tick.
2. **Cost limit:** ₹10 a brochure; a read past it stops and is marked failed. The day's cap stays shared with
   `ENRICH_GEMINI_INR_PER_DAY` at ₹5,000. The renderer needs that setting too. Gemini credit has run out before (402, 2026-10-14
   and 2026-11-01): a read then waits 6 hours and is not counted as a try.

## Not in this plan

Drawing 3D plans (`plans3d`), asking builders for brochures, reading PDFs from other sites, and reading videos.

## After the first real runs (2026-11-07)

- A post needs 2 pictures to be a carousel. When an agent's own fall short, a verified brochure's renders fill it, labelled
  "Artist's impression". The agent can drop any page; the owner approves every post.
- The word count could not tell clean renders with shop signs from adverts, so a model looks at each uploaded picture once
  (`listing_posts.judge_pictures`).
- One reel a listing: the agent's video if there is one, else the room's best; the walkthrough only stands in if neither is made.
- A finished run goes to the approval calendar by itself, and the agent hears when a post is out (`propertyfacts/run_news.py`,
  WhatsApp template `agent_post_live_v1`).
- Every message to an agent is kept in their Inbox thread. Two days after a listing's posts go out, once a listing, the agent gets
  the numbers with Boost, Keep and Remove buttons (template `agent_post_results_v1`). A tap only alerts the owner, says which listing,
  and opens WhatsApp's 24 hours so a person can reply. Studio's agent thread has "Ask: boost, keep or remove?" for any time.

## More brochures for the projects that sell (2026-12-11, BUILT)

Owner: brochures for hot projects completing in 2027 or later, with homes left and a home at 80 lakh or more, as fast as possible.
That was 161 projects; 155 had their builder's page read, 8 had a brochure found and 3 showed brochure plans.

- **Found on more of the builder's pages.** `profile.brochure_links` reads the project page and the gallery and plans pages under
  it, takes a link by its words as well as its address ("Download Brochure" on `/assets/pdf/x.pdf`), and finds PDF addresses in
  scripts. Windows slashes and spaces in an address are fixed. Up to 4 a project (`SITE_BROCHURES`, was 2).
- **One search for those projects only.** When the builder's pages link none, `profile.searched_brochures` asks Google once for
  `site:<builder domain> <project> brochure pdf`, at most every 30 days (`profile.brochure_searched_at`). Only a PDF on the
  builder's own site whose address or title names the project and a brochure or plans is taken. Many builders hand the file out
  after a form, but the file itself is public and Google has it; we never fill in a builder's form.
- **Longer brochures.** Read up to 64 pages (was 40: Livience Aleenta has 56). The ₹10 cap still stops a costly one.
- **Unchanged:** plans reach a page only when the brochure prints the project's MahaRERA number or its group's.
- **Seen in production before this:** of 59 builder brochure jobs, 39 were read, 24 printed the project's own number, 8 another
  number and 7 none. Most of the 16 failed downloads were dead links on the builder's own site (404 or a page in place of the PDF).

## The brochure on the page: download for a number, and what it says (2026-12-11, BUILT)

Owner: "download button should get us the number"; brochure facts on the page when they pass checks.

- **Download behind the plans form.** `profile.brochure_file` copies the verified PDF beside the project's plans
  (`uploads/project_media/<regno>-brochure/<name>-brochure-<sha8>.pdf`; a newer file replaces the old). The page's floor plans form
  (`FloorPlansLock`: name, mobile, consent, an enquiry to the page's agent) now names "floor plans and brochure", and the download
  link shows only after it is sent. `robots.txt` keeps `/uploads/*.pdf` out of search. Like the plans, the gate is the form on
  the page: the file's address is not secret once someone has it.
- **What the brochure says** (`profile.brochure_facts`, shown as "From the builder's brochure" with page numbers): carpet areas
  per home type when the number is in the words the brochure prints (250 to 8,000 sq ft), and the model's amenity and
  specification lists. Never the builder's name, address, possession or tower and floor counts: MahaRERA's win, a code read gave
  The Strand's promoter as "MEET YOUR SOULMATE", and "22nd floor" was its clubhouse. Amenities from the code rules were sentence
  pieces, so only the model's lists are kept.
- **Held, not shown:** carpet areas whose home types share none with the page's, or a shared type more than 15% from the page's
  carpet size. The reason stays on the record (`profile.brochure_facts.held`). Studio does not list them yet.

## Buyers who ask come first (2026-12-11, BUILT)

Read from production on 2026-12-11: 35 buyers asked for floor plans or a brochure (website plans form, WhatsApp, chat) since
24 Oct, and one was sent anything (Adhya Radha Krishna's plans, from the builder's site). The rest were told a person would send
them or call, and none did. Estrella's buyer typed "Broucher" and the bot did not know the word.

- **Asked, nothing to send: the project goes first.** `areastats.materials.want` marks a project `brochure_wanted_at` when a buyer
  asks for its plans or brochure and its page shows neither, and queues it as urgent (`enrich_now`, by `buyer_asked`, once a
  day at most). Called from the WhatsApp bot (`whatsapp/materials.page_ask_reply`) and from the website plans form
  (`tracking` hook `on_materials_asked`, passed in by `wiring.py`). `profile.brochure_target` takes a project wanted in the last
  30 days whatever its price or date, so its builder's site is searched for a brochure.
- **The builder's brochure goes on WhatsApp.** `areastats.materials.for_page` offers our copy of the verified builder brochure
  when no agent uploaded one, so the bot sends it as a PDF in the chat. The buyer wrote to us, so we have their number.
- **Brochure as buyers type it.** `whatsapp/adapters.BROCHURE` (broucher, broached, brocher, brocure, broshure, ब्रोशर,
  catalogue, pdf) is used by the bot's three checks.
- **A page with only a brochure** (no pictures yet) still offers the download: `profile.public` kept nothing before.


## Our project sheet (LIVE with this commit)

Few builders put a brochure on the open web (4 verified out of 194 hot projects searched), so a buyer who asks for plans or a
brochure gets our own PDF instead, from `areastats/projectsheet.py`: the project's MahaRERA numbers and promoter, its homes,
bookings and filed dates (the whole project's for a page of several registrations, rule 11), the page's prices and how they were
read, official amenities and specs, and each builder floor plan with its source. It is drawn with Pillow and no model, labelled
"not the builder's brochure", and kept by content hash under `uploads/project_media/<regno>-sheet/`.

- Only with at least one of the builder's floor plans in it (owner 2026-12-11: "without floor plans sheet makes no sense"):
  without plans the address answers 404 and neither the page nor the bot offers it.
- On the page: after the floor plans form, when we hold no builder's brochure (`PlansLead.sheet`).
- On WhatsApp: sent as a document when the buyer asks for a brochure we do not keep; the plans also go as pictures. The team
  still owes the builder's brochure.
- Address: `/api/v1/public/register/sheet/<slug>.pdf` (noindex). It is drawn when first fetched.

## Kharadi trial fixes (2026-12-25)

The first five projects of the 7c trial (log: avasetu-build-spec/brochure-trial.md in the project files) found two small
faults, fixed with tests: a builder's PDF named "Platinum-Bro-for-Mobile-Version.pdf" was not taken as a brochure
(`BROCHURE_LINK` now takes "bro" as a whole word), and a plan caption copied alt text that named the builder's other project
("Lodha Magnus" under Lodha Camelot's plan); `profile._caption` now uses the project's own caption then
(`profile.names_another`). Round 2 (five more Pune brochures with plans) found and fixed three more: an area table's agreeing sq m / sq ft pair was
taken as the carpet area though on Godrej's tables it is the total (carpet plus exclusive balcony): `AREAS` now asks for the
carpet column and its heading and `checked_rows` drops a total, exclusive or balcony column and keeps a carpet column printed
in sq m only; `NOT_CARPET` also skips total, exclusive, balcony, terrace and deck lines; and only the first MahaRERA number
printed reached the check (Godrej 24's kit prints Godrej Prana's first): `numbers_of` passes them all, `Brochures.adopt` checks
the listing's own first, and another project's group no longer lets a brochure onto that project's page.
Round 3 (six more: Arvind Elan, Rohan Harita, Godrej Park Greens, VTP Earth One, Godrej Ivara, Majestique Towers) showed the
model should not pick the carpet column at all: Ivara prints "Carpet Area" and "AREA AS PER RERA" (the total) for one home,
and Park Greens puts its total under an "AREA AS PER RERA" heading. `AREAS` now asks for every area column with its heading,
and `carpet_column` picks in code: never a total, exclusive, balcony, terrace, built-up or saleable heading; carpet before
RERA alone. A headed carpet column in sq ft only (Rohan Harita) or sq m only keeps the other worked out, ranges ("50.65-50.91",
"733 to 755") are read as low and high, rows named "TYPE B-2" take the brochure's one home type (`only_config`), and
`_carpets` no longer reads "TOTAL CARPET" as carpet or a bare "2 BHK 650 sq ft" as carpet unless the page's heading says
carpet and it names no other area. `read_numbers` reads every number on a picture page (each twice), a specifications page
names no home types and the small print no land area, township acres are skipped, a `people` page kind (testimonials, staff
contacts) is never read, the sorting prompt calls stock pictures lifestyle and a township plan another project's, and
`profile.brochure_pictures` takes plans from the newest brochure that has plans, so a newer renders-only edition keeps them.
Open, needing a real server run: whether the model lists the columns and the numbers as asked; stock and township pages;
spreads cut in two; a project name taken from the text layer can be another project's (VTP's text names VTP Alpine first).

## First server run (2026-12-25)

Six brochures went through the assistant's trial tools (`brochure_read`, `brochure_result`, `brochure_verdict`): Godrej
Nurture, Green Cove and Park Greens (one-sheet unit plans), Majestique Towers (30 pages), Godrej 24 (54-page kit) and Arvind
Elan (34 pages). The model listed the area columns as asked, and the carpet area came out as printed, with its heading, on
every home type of five of them. It cost Rs 0.85 to 0.87 a plan sheet, Rs 1.97 for Godrej 24 and Rs 7.94 and 9.33 for the
two long brochures with many plan pages (36 and 43 calls), close to the Rs 10 cap. What it got wrong, now fixed with tests
(`tests/modules/propertyfacts/test_brochure_server_trial.py`):
- Godrej 24's only areas are on a "PRODUCT CONFIGURATION" page labelled specs, and the table read ran on plan pages only, so
  it gave none: `area_pages` also reads up to two pages whose text names a carpet area and a BHK.
- The MahaRERA number shown was the first printed, Godrej Prana's, from Godrej 24's other-projects page. `trust_rules` drops
  every text-rule finding from another project's, corporate, lifestyle or people page and shows the first number printed on
  this project's own pages (`own_number`); all numbers still go to the identity check.
- Text rules on pages the labels rule out: "UNIT TYPE: 2 BHK" as the project name, plan room sizes as specifications,
  render and lifestyle headlines and plan small print ("other website") as amenities, "52 buildings" from "76.52\nBUILDING".
  Each text-rule key now has the page kinds it may come from (`RULE_KINDS`), counts stay on one line, a room size or an empty
  detail is not a specification, a model list replaces the text layer's list of the same page (`vision_lists_first`), and a
  count from the model must be a number, never a list of building names.
- A plan with no heading read (Green Cove's 3 BHK, Majestique's "1ST FLOOR PLAN") had no home type: it takes its own table's.
- Smaller: "Towers" and "2 BHK" as project names, a builder starting "Pune.", a heading said twice, location claims as lists.
`VERSION` is 2, and a trial file read by an older reader is read again once when it is queued again, so these six can be
rerun on the same files. Open: real site photos ("Actual site image") are captioned Artist's impression; whole-floor plans
carry every home type of the floor; the two long brochures cost near the cap.

Second server run (reader version 2, same six files, Rs 22.67): Godrej 24 now gives all four carpet ranges from its
configuration page with its own number, Majestique is named Majestique Towers, and the text-layer junk is gone. Three new
slips, fixed in version 3: dropping a lifestyle page's text also dropped Arvind Elan's "offers 2 BHK apartments", so its TYPE
rows had no home type (a lifestyle or people page now still gives home types, an address and a number); Green Cove's 3 BHK
page gave neither heading nor table this time (a plan page that gives nothing is asked for its table once more); and plan
pictures whose headings name no home type ("1ST FLOOR PLAN", a heading with no area printed, "TYPE- 4") now take the page's
own table's types, or the brochure's one type. The model's answers vary from run to run: the same page can give a heading
one time and only a table the next.

Reading for less (owner, 2026-12-25: "Don't waste money. Get it economical"). The two long brochures cost Rs 8 to 10 each,
mostly because every plan page took two full-model calls (headings, then table) and the six fact pages used the full model.
Now: a plan page's table is read first and its headings only when the table does not say which home each plan is
(`needs_headings`: nothing read, a joined flat, or type rows in a brochure that sells more than one home type); a 3D view of a
flat is asked for its heading only; the fact pages go to the lite model (`models_for`, falling back to the full one); and
every non-empty answer is kept in `brochure_answers` (owned by propertyfacts, written only by `brochure_once.asker`) by page
picture and prompt, so a file read again after a fix pays only for the pages and prompts that changed. An empty answer is
never kept, so a page that gave nothing is asked again. Page sorting, tables and numbers stay on the full model, since they
decide what reaches a page.
## The page cutter (2026-12-25)

The owner's assistant read four brochures of area-page projects whose plans exist only in PDFs. Only Venkatesh Vanaya's
(wings H and J) had plans, two pages, checked by eye against the PDF. To put a checked page on the project page (owner: "Build
the page cutter"), `brochure_plan` (assistant act, `POST /assistant/brochures/{regno}/plan`) asks
`propertyfacts.plan_page` for the page: it must be a finished trial read's page labelled a floor plan of this project, the file
at the address is downloaded again and must have the sha256 that was read, and the page is drawn at 2400 px on its long side.
The assistant's own "right" verdict on the page is needed, none "wrong" on its kind, and the project's MahaRERA number must be
printed on it: found by the reader, or quoted in a "right" verdict's note. The picture goes through the ordinary
`projectphotos.service.upload` as a `floor_plan` with source `builder_site`, the PDF as its source and the builder's brochure as
its credit, so the 16-plan cap, the daily caps and `photo_revert` all hold. A verdict now takes the PDF's `url`, so a project
with several trial reads keeps its checks apart; an older verdict with none counts when the project has one trial read.

Two reader mistakes from these reads: Vanaya's version 1 read took the total with balconies as the carpet area (version 2
already picks "RERA CARPET", now pinned by a test), and its plan prints "PHASE 3 - PR1261012601229" over "PHASE 2 -
PR1261012601206" in one box: the number prompt asked for one number, the two reads each gave a different one and both were
dropped. The prompt now asks for every number in the crop and keeps those both reads give. Still open: Goel Ganga Platinum's
number in its legal page's small print is never boxed.

## The page waits for a tick (2026-12-25, BUILT)

Owner, 2026-12-25: what an uploaded brochure puts on a page had never been checked. Read from code that day: a brochure an agent
attaches to a listing in Studio is read in the background (`brochure_once`, so the reader fixes of PRs #215, #218 and #221 apply)
and adopted as the listing's kit. Once its MahaRERA number checked out, `profile.brochure_pictures` put every plan, master plan and
render on the project page unless the agent had removed it, and `profile.brochure_facts` said every carpet area, amenity list and
specification not marked wrong. Nobody had to look first, and the server trial that day had the reader wrong or short on 3 of 6
brochures. The same held for a brochure read off a builder's own site, which no agent sees in Studio at all.

Now both functions take only what a person ticked (`state == "confirmed"`). In Studio a plan or render says "Not on the project
page until you check it and tap Use", and a detail is used only once marked Right. A tick put on or taken off asks the project
page to read the kit again (`Brochures._refresh_page`), so a ticked plan shows within the page's next round. What is unchanged:
the MahaRERA number must still match; a dropped item still stays off; the verified brochure PDF itself is still offered behind the
plans form (`profile.brochure_file`), since it is the builder's own file; a post's floor plan or render was already confirmed-only (`usable_images`).

Readings already on pages: the brochure plans and renders come off at each page's next profile round (`kept` never carries a
brochure picture over), and its carpet areas, amenities and specifications with it, unless an agent ticked them. A builder-site
brochure has no agent at all.

So the tick is not only the agent's (owner, 2026-12-25: "what if agent don't tick. Agent will not see all the listings", then "Ok
so you also take the power"). Studio > Site > Brochures lists every item of a verified kit still waiting (`Brochures.waiting`:
the newest kit of each listing, agent uploads and builder-site brochures alike, with the builder-site PDF's address), and the
owner approves or keeps off each one. The assistant has the same list and tick (`brochure_checks`, `brochure_check`,
`brochure_check_undo`), to look at each page against the PDF and approve it. A tick needs a note of what the page prints. Every
owner or assistant tick is a row in `brochure_check_changes` (before, after, who, the note) and `undo_check` puts it back; an
older change is not undone over a newer one. Nothing goes on a page unticked, and a kit whose number is not this project's
cannot be ticked at all.

## What checking by eye found (2026-12-25, reader version 4)

Claude checked about 500 waiting items against their PDFs. Four reader faults came back often enough to fix:

| Fault | Seen on | Now |
|---|---|---|
| 1 BHK flats filed as 2 BHK | Rajmudra Nagari: "2 BHK - CARPET AREA STATEMENT" over rows of both, and "1 & 2 BHK" read as 2 BHK | a table's title is never a plan's heading; a row's type is its own; "1 & 2 BHK" names both; a figure too small for its home type is left out |
| Square metres with no unit | Godrej Woodsville, 62.77 | a heading's figure needs its unit; metres are turned into sq ft |
| Totals with balconies, or unnamed sizes, taken as carpet | 57 Elevate, Pratham Vihar, Rajmudra's "662 SQFT" | the heading must call the figure carpet and never total, saleable or balcony |
| Captions and footnotes as amenities | Livience, Nidita, Altura | such lines are dropped, and a list that is mostly not facilities goes altogether |

One fact is now made per home type from the plan headings, not one per plan, so there is less to tick.

Not fixed: an area table that prints no unit gives nothing (Rajmudra's 409 to 582 sq ft), and the model can still misread a
digit (662 as 862). Kits already read keep what they hold; only a new reading, or a trial read, uses version 4.

## The check a person makes, made by the reader (2026-12-29, BUILT)

Owner, 2026-12-29: "How can we automate it, like the human approval touch you did", then "Build it". The hand check that day
went through 205 waiting items against their whole brochure pages: 116 ticked, 89 kept off. What kept them off was nearly always
the same few things, so the reader now does that check on every new verified kit, right after `adopt`
(`propertyfacts/brochure_autocheck.py`, called from `BrochureReads._check_items`):

1. **Rules first, from what the reader already holds.** A picture is kept off when its page's label says stock, lifestyle,
   people or the developer's other projects, or its note says stock or representational. A carpet area is kept off with no unit
   (Godrej Woodsville's "62.77"), when not printed as carpet, with a balcony, terrace or total in it (Palladio's sizes), with no
   home type (Aros), or when no home of that type is that size. A list is kept off when a line is cut mid-sentence (Altura,
   Dosti), a heading or caption was read as an item (Livience Unione), a specification is paired with a room name (Magnus's
   "Windows: BALCONY"), or 40% of an amenities list is building services (Ketan Heights, Aparnali). A home type the brochure's
   own configuration line does not sell is left for a person (JAI: "1 & 2 BHK" on the cover, 3 BHK on page 22).
2. **A look at the whole page.** Gemini sees the full page, never the cut-out, and says whether it shows only this project's
   own picture or plan, or a stock photo, a page mixing stock with a render (Supreme Towers, Unity Towers), a marked
   representational picture, another project, or a sample fit-out (VJ IndiWorks). For a fact it says whether every line is
   printed as read, for this project. A carpet area must also match the brochure's own checked carpet table when it has one.
3. **Three outcomes.** Ticked only when the rules pass and the look says yes; kept off when a rule fails or the look sees
   stock; left for a person otherwise (no answer, an unsure one, no budget). The looks are on the day's Gemini budget and the
   stored answers (`brochure_answers`), so a reread costs nothing.

Every decision is written through `Brochures.check` as `auto`, with the page and the reason, so it is in
`brochure_check_changes` and `undo_check` puts it back. Only pending items are touched: what a person decided stays theirs.
Health's Brochure checks row says what the check ticked and kept off in the last day, and the assistant's
`brochure_checks_auto` lists those decisions for a spot check. `BROCHURE_AUTOCHECK=false` leaves every item for a person, as
before. Kits already adopted are not checked again by this; their waiting items stay in the hand list.
