# Studio: how it is laid out and why

Studio (`/studio`) is the phone app for agents and the owner. This page records its shape after the 2026-10-27 pass, so later
changes keep to it. Studio is its own Next.js app since 2026-11-03 (`studio/`, ARCHITECTURE §9). Code: `studio/app/studio/`,
`studio/components/app/`, rules in `studio/lib/app/`; its copy is in `shared/strings.ts`.

## Principles

- **One thing, one place.** Each person or task appears once on a screen. Home used to name the same buyer in "Needs you now",
  in an "AI recommends" card and under "Hot buyers".
- **Act from the row.** Call and WhatsApp sit on the row of a person to call; a listing's publish, marketing, share and
  sold/pause buttons sit on its first screen.
- **Open on what needs you.** Lists open on their "Needs you" tab while anything waits there (Inbox, Leads, Listings, Content).
- **Navy and gold.** Primary buttons, selected chips, tab bars and the spinner use navy `#0f2340`; counts that need you are gold
  `#f0b440`. WhatsApp actions stay green. Links stay blue.
- **A failing source is left out, never an error on the screen**, except the server's day summary on Home, which shows a retry.
- **Tab rows are one line** that scrolls sideways (`TabBar`); a wrapped second row read as another set of tabs (2026-11-19).
- **Save stays in reach.** A long form keeps its Save in a sticky bar right on the tab bar (`ABOVE_TAB_BAR` in `ui.tsx`), with
  its answer (saved, or the error) in the same bar: listing Edit, My brand.
- **Full width on a phone.** An old modal rule in `styles/mobile.css` padded every `fixed inset-0` element by 16 px, the whole
  Studio frame and its bottom sheets included, until 2026-11-19; Studio's frame (`data-surface="v2"`) is left out of it now.

## Tab bar

| Who | Bar | More |
|---|---|---|
| Agent | Home, Inbox, Leads, Listings | Lead board, Results, Content, Buyer radar, Area photos, My brand and website |
| Owner | Home, Inbox, Leads, Content | Lead board, Newsroom, SEO, Listings, Results, Buyer radar, Agents, Site, Admin, Press, My brand and website |
| Pre-sales | Home, Act now, Inbox, Leads | Coverage, Lead board, My brand and website |
| Sales (ours, or in an agent's team) | Home, Act now, Inbox, Leads | My profile |

An agent who runs a team has My team first under More. Someone with two or more chairs has the switch above the page (sidebar on a
computer); see "Teams and chairs" below. The rows above changed with Act now (6 Dec) and roles (15 Dec): `tabsFor` is the truth.

Leads took Newsroom's place on the owner's bar on 2026-12-05: following up buyers is the daily work (the 5 Dec review), and the
newsroom runs by itself, its count shown on More. A tab row that does not fit fades at the edge it scrolls to, and the open tab is
scrolled into view (`TabBar`, `useEdges`).

## On a computer (2026-12-05)

From 1024 px wide (`lg`) the bar gives way to a sidebar with every place and its count (`Sidebar` in `AppShell.tsx`), and each
screen gets a width (`pageWidth`): lists that are read beside the open item at up to 1440 px (Inbox, Leads, the lead board),
dashboards at up to 1024 px in columns (Home: who to call and the to-do on the left, setup and the week beside them; Admin's tiles
in four, Health in two), every other screen still a narrow column until it is laid out for a computer. Inbox and Leads show the
list on the left and the open conversation or lead beside it (`SplitView`, `inbox/layout.tsx`, `leads/layout.tsx`); a phone still
shows one at a time.

Counts: Inbox (conversations waiting for an answer), Leads (not contacted, or their reply unanswered), Content (posts to approve,
owner), Newsroom (drafts to review, owner). More shows the sum of the counts inside it, and each row in the sheet shows its own.
Whether the user is the owner is remembered for the browser session (`useIsOwner`), so the bar does not redraw on load.

## Home (`components/app/home/TodayScreen.tsx`, rules in `lib/app/home.ts`)

Top to bottom:
1. Greeting with first name and date; the photo or logo opens My brand.
2. The MahaRERA reminder while the number is owed and dated (agents).
3. **Add listing** and **Share my website** (WhatsApp).
4. **Call today**: each person once, most urgent first: overdue follow-ups, the server's "call now" picks, leads nobody answered
   (longest waiting first), follow-ups due today, hot buyers. Five shown, the rest behind "Show all". Won and lost leads never show.
5. After Call on a row, **Called X? Answered / No answer** logs the call on the lead (the same log as on the lead screen).
6. **To do**: buyers passed to you, messages waiting, listings to confirm (and how many buyers no longer see), live listings
   without photos, listings without marketing (one row however many), posts to approve, join requests, trials, the SEO week.
7. **Get set up** while any step is open: logo or photo, RERA number (agents; left out while the dated reminder shows), first
   listing, first share of the website (remembered on the phone). Below the lists: a new agent has nobody to call, so it is at the top for them.
8. **All caught up** when both lists are empty; then **This week**.

Home reads everything once, and again when the app comes back to the front (after a call or WhatsApp).

A logged call: answered moves a New lead to Contacted with a follow-up in 2 days, and moves an overdue follow-up 2 days on; no
answer sets the follow-up to tomorrow; a date sent with the call wins (`tracking/service.py`, `tests/modules/test_call_log.py`).

## Admin and Site (owner, 2026-11-19)

**Admin** (`components/app/admin/AdminScreen.tsx`): Add agent, **Today** (the day's counts, each tile opening its screen), Agents
in one line ("3 agents · 2 still setting up · 1 asked to join", opening Agents), Site in one line, **Health**, **Controls**. What
waits for the owner is on Home's To do and the Newsroom tab's count, not repeated here. It used to be eight sections, five
screens on a phone.

**Site** (`/studio/site`, `SiteScreen.tsx`): what the owner edits on the public site, a tab each: Hot banner, Map pins, From
above (pictures from above), Photos (the area photos screen; agents still reach it from their own More as Area photos).

## SEO (owner)

Tabs: To do, Rankings, Rivals, Audit, Hot projects, Pages, Found on Google, System. **Rankings** opens on This week; every other
section (project pages in Google, indexed by area, page check, AI search, what works, target searches, latest fixes, searches
with no page) is closed to its title and one number until tapped, and long lists show 10 at a time. **Rivals** holds the
weekly scoreboard: where we stand, the sites above us, MagicBricks head to head (2026-11-19; it used to open Rankings).

## Listing (`app/studio/listings/[id]/page.tsx`)

Tabs: **Overview** (first), Edit, Photos, Facts, Ask AI (short labels from 2026-11-19, so all five fit a 360 px phone). `?tab=status` from older links opens Overview.
Overview: "still available?" card when due; cover photo (or a nudge to add photos); price and facts; views, enquiries and site
visits; for a draft, a publish box that names what is missing and opens the tab to fix it; Start marketing and share for a live
listing; the status buttons (Under offer, Mark sold or rented, Pause, Make live), each that hides the listing asking first; Delete.
Edit keeps Save in reach above the tab bar.

Activity (`/studio/listings/[id]/activity`): totals, the 14-day chart, sources, interested people (each opens the lead), then
recent activity with views by anonymous visitors folded into one line ("7 views by visitors (WhatsApp 2, ...)", Show each view);
what people did (enquiries, taps, shares, a named lead's views) stays in the list (`quietFeed`, 2026-11-19).

## Add listing (`components/app/NewListingFlow.tsx`)

Describe, Check, Live along the top. A six-line box with an example; chips tick as the agent types the BHK or type, area, price,
size and possession (`lib/app/listingHints.ts`; hints, never a block). Voice is a one-row Premium teaser.

## Inbox

Opens on Needs you while anyone waits. A WhatsApp reply has quick replies that fill the box (sent by hand). A website visitor
who left without a number is not in Needs you; their chat sits under All as "Left, no number". Demo mode
(`app_fixtures`) has three conversations.

## On your phone (2026-11-03)

Studio installs from the browser, with no app store: its own manifest (`/studio/manifest.webmanifest`, scope `/studio`, opens on
Studio home; long press: Add listing, Leads) and a service worker (`/studio/sw.js`) that shows alerts and a short offline note.
Nothing is cached, so Studio never shows old leads.

- **Studio on your phone** card (`components/app/PhoneApp.tsx`, rules in `lib/app/phone.ts`): on Home after Get set up, while
  installing or lead alerts are still to do, until Not now; always on My brand, where alerts can be turned off. Chrome gets an
  Install button; iPhone gets Share > Add to Home Screen, and alerts only once Studio is on the home screen (iOS 16.4+).
- **Lead alerts** ring for what has a person waiting: a new lead (website form, chat, WhatsApp, messages), a buyer waiting for an
  answer, a WhatsApp reply, a comment to answer, a buyer passed to you, the 2-hour waiting alert, and for the owner trials, invite
  requests and agents asking for a lead (`push.TITLES` in the backend). A tap opens that lead or screen. The SEO week and similar
  wait on the badge.
- A lock screen never shows a buyer's number. Signing out turns that phone's alerts off; opening Studio links them to whoever is
  signed in.

## Demo mode

`localStorage.app_fixtures = 1` runs Studio on fake data (as the owner). Add `localStorage.app_fixture_agent = 1` to see it as an
agent sees it (agent tab bar, no posts or join requests). Since 2026-11-19 every owner screen has demo data too: SEO (all tabs),
project pages, buyer radar, press and the lead board (`lib/app/fixtures-owner.ts`, made-up projects and numbers in the server's
shapes; `__tests__/app/fixtures-owner.test.ts` checks none of them calls the network).

`localStorage.app_fixture_role` (admin, presales, sales, agent) shows each role, and `localStorage.app_fixture_seat` the teams:
`team_agent` (an agent with sales people), `new_agent` (nobody added yet), `team_sales` (an agent's sales person), `two_chairs`
(our pre-sales who is also sales in an agent's team). `lib/app/fixtures-team.ts`.

## Teams and chairs (2026-12-22, docs/plan/agent-teams.md)

- **The chair in use** (`lib/app/chair.ts`) is kept per browser tab, the last pick remembered for a new tab, and goes out as
  `X-Studio-Team` from every API client: they all take their login from `authHeaders`, and a test fails on a client that does not.
  Nothing is sent until someone picks a chair. A link with `?team=<id>` picks it before the first request, then loses the `?team=`.
- **Who am I**: `useChair()` (`useIsOwner.ts`). What is remembered is stored with its account and chair, never used for another.
- **A chair taken away**: after a 403 Studio asks `/team/me`. Refused there too, it drops the choice, opens Home in the person's
  usual chair and says why once. With no chair left it says so instead of showing an empty agent's Studio.
- **My team** (`/studio/my-team`), and on the lead page `AssignBox` and `TeamNumberBox` (`components/app/team/`).
- **Sales** see leads only: Home asks for nothing about listings, the website or MahaRERA, and the Lead board and Import are shut.

## Owner-only screens (2026-11-19)

Admin, SEO, Newsroom, Press, Site and Agents (`lib/app/owner.ts`) are the owner's: the server refuses their data to anyone else.
An agent who opens one by a link or an old bookmark gets "This screen is for the owner" and Back to Home from the Studio frame
(`AppShell`), not a server error. While Studio does not yet know who is signed in, it shows a spinner, so the owner never sees
the note flash. Buyer radar and the lead board are open to agents (the server scopes them).

## Lead: one page (`components/app/LeadDetailView.tsx`, `components/app/lead/`, 2026-12-22)

Everything about a lead is on one page; nothing sends the person to the Inbox and back (docs/plan/agent-teams.md). It used to be one
long scroll, and our WhatsApp or "Open this chat" left it.

- **Always on top** (`LeadHeader`): name, heat, project and price, stage, who has it, next follow-up; Call, WhatsApp, Follow-up, Not
  interested. A hidden number turns Call into Ask number; a won or lost lead has Reopen instead of the last two.
- **Tabs** (`?view=`): **Chat** (chats and notes on one timeline, the reply box, our approved WhatsApp),
  **Details** (who is waiting, number, call log, stage, follow-up, team, pass, what they want, the assistant, where they came from),
  **Projects** (2 or 5 km around the project they asked about, then matching listings), **Activity** (notes, site visits, timeline).
  It opens on Chat while the buyer waits for an answer, else on Details.
- **From 1280 px** the chat has its own column beside the other three (`useWide`), and the leads list narrows to 300 px (`SplitView
  slim`) so each column is about a phone wide. Below that, one tab at a time.
- **Scrolling.** A phone has one scroll for the whole page (30 Dec 2026, owner: "Chat needs to take more screen ... let's have a
  page level scroll only"). From 1280 px the header stays put and the chat column and the Details side each scroll by themselves
  (2 Jan 2027: "Scroll bar for both chat and details, desktops"). The timeline has no scroll of its own: it shows its latest 8
  entries ("Show N earlier"), and the reply box, a note and the brochure stay at the foot of the chat.
- **Notes** on the timeline are two lines at most, with "More" for the rest (2 Jan 2027: "Notes take lot of space. Shrink").
- **AI.** On a phone the suggestion is one line under the chat until asked for, and the summary and buyer brief are on Details. On a
  computer all of it is one line over the tabs with the next step (`lead/AiLine`); "Summary" opens the summary and the brief over
  the page (2 Jan 2027: "Ai summary can be links popup").
- Every tab stays mounted and the page holds the reply texts, so typed words survive a tab switch, a reload and the chat closing.
  The chats are read again each minute and when the person comes back from a call or WhatsApp.
- After Call, "How did the call go?" shows under the actions on whichever tab they return to.
- An Inbox chat with a lead opens here on Chat (`?view=chat&back=inbox`) when the lead opens for this person and lists that chat.
  Agents' chats, comments and chats passed to someone else keep the Inbox page.
- "Send to buyer" on a project fills the reply box; with no chat to answer it waits there until they write (30 Dec 2026). It never sends.
- A lead passed to an agent opens the same page with the same four tabs (owner, 25 Dec 2026: "all the tabs should be shown every
  time" and "all tabs and functionality needs to be there, chat etc"; before, it opened a short page with no tabs). A note under the
  top says who has it. The desk that passed it (assign_leads) has every action: call and its log, WhatsApp from Avasetu, follow-up,
  Edit, notes, stage and take back; the server allows each with `passed` (tracking.update_stage, edit_lead, followup_draft,
  inbox.opening/start). A follow-up the desk sets after the pass rings for the person who set it, not the agent
  (inbox/reminders.who). A WhatsApp the desk starts stays the agent's chat, passed from the desk, so the buyer's reply reaches both.
  Anyone else on the desk only looks. Left out for everyone: the team's assign and number boxes, which are about this account's own
  sales people.

## Leads

A search box (shown once there are more than five leads) finds by name, phone digits (three or more), area, BHK or words they
wrote; every word must match (`matchesSearch` in `lib/app/leads.ts`).

A row says the stage, who has it, the next follow-up and the last note. An agent with sales people has a "Not assigned" filter
(2026-12-22).

## Owner review, 18 Dec 2026

- Admin's Health lists problems first, red before amber; the checks that are fine fold into one line ("4 more checks are OK:
  Facebook, AI, Posting, Comments"), open when nothing is wrong.
- The owner's Home no longer asks them to "Add your first listing": the owner runs the project pages, not listings.
- Before Studio knows who is signed in (the first page load of a session), the menu shows only Home, Act now, Inbox and Leads,
  not an agent's More for a moment.
- Results' "Right now" leaves out visits from Facebook's own network (Meta's link checkers), which it was counting as people
  (`platform/geoip.DATA_CENTRES`, docs/plan/site-live-presence.md).
- Left for later: one count of "what needs me" across Home, Act now, Inbox, Leads and the Lead board; the owner's "Call today"
  holding 52-day-old items; tab bars that run off the edge in narrow columns (they scroll on purpose on a phone).
