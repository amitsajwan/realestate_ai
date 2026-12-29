# Studio assistant: Claude Desktop as the owner's second pair of hands (2026-12-04; P0-P3 BUILT for the PC, P1b and P4 TARGET)

## Status (2026-12-04)

| Phase | State | Where |
|---|---|---|
| P0 server: keys, gate, allowlist, log, limits, NEW read routes | LIVE once deployed | `backend/app/modules/assistant/` (gate.py, allowlist.py, log.py, router.py); `seo/router.py` `/insights/demand`, `/insights/gaps`, `/insights/index` |
| P1 PC tools + install | BUILT | `tools/studio-mcp/server.py` (stdlib Python, stdio), `install.ps1` |
| P2 acts (trackers with the verification check, corrections, SEO acts) | BUILT | the same; `test_server.py` replays the 12-04 Line 3 round |
| P3 ops (`server_load`, `crawler_load`, `restart_service` + `restart_finish`) | BUILT | gcloud from the PC; guards in the tool and on the server (`POST /assistant/ops` refuses a second restart of a service within the hour or a fourth a day) |
| P5 the assistant's own list (2026-12-05): safe reads of chats, follow-ups, the owner board, one lead, lead stats, agents, the bot; deploys, disk, cleanup, page speed | BUILT | `assistant/reads.py` (names, numbers, emails masked; leads by ref), `server.py`; who did each step is now kept on calls, notes and status changes (`tracking/service.update_stage`, `inbox/service`) |
| P6 the lead desk (2026-12-06, docs/plan/lead-response.md section 7): `leads_overdue`, `agent_stats`, `whatsapp_status`, `daily_brief`; acts `lead_assign`, `lead_note`, `index_ask_done` (the owner says yes in the chat first); `oom_events`; paging on big answers | BUILT | `assistant/desk.py`, `allowlist.py`, `server.py`. A move to an agent sends them the usual pass card: the one message the assistant can cause. Buyers' numbers stay masked |
| P7 WhatsApp messages (owner, 2026-12-14: "an MCP tool that can send messages to agents and buyers, our Claude Desktop will do it"): `message_preview` (read) then `message_send` (act, needs the preview's confirm code and the owner's yes in the chat); `partners_list`, `partners_add` (inbox/partners.py). Buyers by ref, `{name}` filled on the server; outside 24 hours only approved templates; STOP, 40 a day, 3 to one person | BUILT | `assistant/messages.py`, `allowlist.py`, `server.py` |
| P1b phone (remote MCP + OAuth) | LIVE 2026-12-14 | `https://avasetu.in/mcp` as a custom connector (`assistant/remote.py`): the allowlist's routes as tools, each call back through the gate with device `phone` (`ASSISTANT_REMOTE_KEY`); OAuth with PKCE, sign-in page asks for `ASSISTANT_CONNECTOR_CODE` (VM `.env`; the owner's copy in `%USERPROFILE%\.avasetu\connector-code.txt`). Revoke: change the code and remove `phone:` from `ASSISTANT_KEYS`. PC-only ops tools are not there |
| P8 MahaRERA land sheets (2026-12-16, docs/plan/maharera-sheets.md): `maharera_sheet_next` (read) says what to read next and why (areas nearest to stars first, re-certified sheets before all) with each MahaRERA page and every area's progress; `maharera_sheet_get` (read) shows a sheet and what its page now says; `maharera_sheet_save` (act) sends one page's text after its captcha was passed. The owner types it, or (since 2026-12-19, owner: "we are avasetu") the assistant completes it in its browser only after the owner allows that check on its captcha card; never by code | BUILT | `areastats/landsheet.py`, `seo/router.py`, `allowlist.py`, `remote.py`, `server.py` |
| P9 Results reads (2026-12-16, the owner: "it can't read results, so doesn't know site visits"): `site_traffic` (`/assistant/visits`, Studio's Right now and today's visits step by step with a lead named only by its ref), `business_today` (counts only), `post_link_results`, `posts_upcoming`/`posts_recent`/`posts_status`, `newsroom_status`, `questions_to_answer`, `found_on_google`. `site_visits` is the team's notes from in-person project visits, and its description now says it is not website traffic | BUILT | `assistant/reads.py`, `allowlist.py`, `remote.py`, `server.py` |
| P10 Project photos (2026-12-17; plan kinds and `plans_missing` 2026-12-25): `plans_missing`, `photos_list`, `photo_upload`, `photo_set_main`, `photo_order`, `photo_label`, `photo_replace`, `photo_remove`, `photo_revert`; owner-only, source and credit required, uploads optimized with EXIF removed, immutable files and before/after snapshots | BUILT IN CODE, verification pending | `modules/projectphotos/service.py`, `assistant/photos.py`, `allowlist.py`, `remote.py`, `areastats/pages.py` |
| P11 Brochure trial (2026-12-25, FLOOR_PLANS.md 7c; owner: "we said we will do using exposed mcp tools"): `brochure_find` (the PDFs the builder's page links, the trial reads so far), `brochure_read` (act: queue one PDF as a `trial:` job, read like a builder's brochure and stored by its sha256 but never adopted into a kit, so nothing reaches a page), `brochure_result` (what the reader took from each page, with the verdicts), `brochure_verdict` (act: the assistant's eye check of one page, with the PDF's url), `brochure_plan` (act, 2026-12-25, owner: "Build the page cutter": one checked floor plan page, cut from the very file that was read, added as a floor plan through the photo change ledger, undone with `photo_revert`) | BUILT | `propertyfacts/brochure_once.py` (`queue_trial`, `trial_results`, `plan_page`), `assistant/brochures.py`, `allowlist.py`, `remote.py`, `server.py` |
| P12 Project names (2026-12-25, owner: "Fix those too", of Codename Crown carrying its old name and Lodha Massimo its MahaRERA tower name): `names_accept` and `names_undo` (acts) call the owner's own Studio, SEO, Names routes, so a name is kept as an answer row, honoured by every page name first, and undoable; the address follows at the next rename pass with the old one answering 308. Only a name the builder's own page or MahaRERA shows. The photo fetch now asks as a bot with a browser's Accept line and the builder's page as Referer, and once more as a browser on a 403 or 406 (K Raheja Corp's site refused every plan with 406); refusals reach the phone with their reason (`remote._why`) | BUILT | `allowlist.py`, `remote.py`, `server.py`, `projectphotos/service.py` |
| P13 Brochure checks (2026-12-25; owner: "what if agent don't tick. Agent will not see all the listings", then "Ok so you also take the power"): `brochure_checks` (every plan, render, carpet area, amenity list and specification a verified brochure would put on a project page, still waiting for a tick, with a builder-site PDF's address), `brochure_check` (act: tick, drop or reopen one, after looking at the page against the PDF; a tick needs a note of what the page prints), `brochure_check_undo` (act: puts it back). Every call is a row in `brochure_check_changes`. `brochure_checks_auto` (2026-12-29: what the reader's automatic check, `propertyfacts/brochure_autocheck.py`, ticked and kept off lately, with page, reason and change_id, for a spot check and undo). The owner has the same list in Studio > Site > Brochures | BUILT | `propertyfacts/brochure.py` (`Brochures.waiting`, `check`, `undo_check`), `assistant/brochure_checks.py`, `allowlist.py`, `remote.py`, `server.py`, `studio/components/app/admin/BrochureChecksReview.tsx` |
| P4 Studio > Admin > Assistant screen, Health row, morning line | TARGET | the log is readable now at `GET /api/v1/assistant/actions` (owner login) or the `assistant_log` tool |

Differences from the plan below, decided while building:
- The key runs as the owner: the gate swaps it for a two-minute owner token, so records with a `by` show the owner's id; the
  log says it was the assistant. No route was changed.
- `/admin/overview` reaches the key cut down to `health`, `counts`, `generated_at` (no agents or invite requests).
- Leads: `leads_by_source` (`/inbox/origins`, counts) and the agents' anonymised board (`/lead-board?as_agent=true`) only.
- A restart runs detached on the VM and is read back by `restart_finish`, since a swap takes longer than a tool call may wait.
- `resubmit_sitemaps` is not built: our Search Console service account reads only.
- Acts log the request and the route's answer (trimmed), which for tracker acts is the tracker after; `tracker_set_status` also
  returns the line before.

Revoke a device: remove its entry from `ASSISTANT_KEYS` in the VM's `deploy/gcp/.env` and swap the backend
(`cd ~/app/deploy/gcp && . ./rolling.sh && swap backend`). Install or replace a key: `tools/studio-mcp/install.ps1 -SetOnVm`.

---


Owner, 2026-12-04: "Can we make our Claude Desktop Studio owner who can do all the admin stuff ... reading Google search, asking
for index, tracking trackers, approving after verifying, checking CPU, if required restarting. Just create a plan and we will get
another team working on it."

What this is: Claude Desktop on the owner's PC gets a set of tools (an MCP server) that read everything Studio shows and do the
routine owner work, inside hard limits, with every action logged as the assistant's. What it is not: the owner's login handed to
an AI. Read with [ARCHITECTURE.md](../ARCHITECTURE.md), [seo-system.md](seo-system.md) (the SEO page; it wins on any SEO
question) and [search-trends-2026-12.md](search-trends-2026-12.md) (the tracker work this builds on).

## 1. What it must never do

These come from CLAUDE.md's rules and are enforced on the server, not by the assistant's good sense:

| Never | Why |
|---|---|
| Publish anything: posts, reels, stories, news to social, YouTube | Rule 6: publishing goes through `social.distribution.send`, no AI agent ever publishes |
| Send anything to a person, except WhatsApp through `message_preview` + `message_send` (owner, 2026-12-14): a preview shown to the owner, a send of exactly that on their yes, 40 a day. No DMs or e-mail | a wrong message to a buyer cannot be taken back, so the owner sees each one first |
| Delete anything (projects, posts, leads, reports, users) | not reversible; project photo removal is a reversible hide that keeps the file |
| Change settings, keys, controls (`/admin/controls`), the spotlight, money (budgets, Gemini caps) | the owner's decisions |
| Deploy, roll back, edit `.env`, change the firewall or Caddy | the deploy skill's job, done by a person |
| Touch login (`core/auth_backend.py`) | Rule 9 |
| Show phone numbers, names or messages of buyers | privacy; lead tools return counts and anonymised rows (the lead board's shape) |
| Use Google's Indexing API, or ask "Request indexing" in bulk | the Indexing API is for job postings and livestreams only (Google's terms); mass requests do not lift a filter (seo-system.md section 9) |

## 2. How it is built

Two parts, so the server stays the one place that decides what is allowed (a third, for the phone, in section 7).

**A. The server: an assistant key and an allowlist** (backend, new module `assistant`, apps layer)
- A key, not a login: `ASSISTANT_KEYS` in the VM's `.env` holds SHA-256 hashes of one or more keys, each with a scope: `read` or
  `act`. The key itself lives only in the MCP server's config on the owner's PC. Removing a hash revokes it at once.
- A dependency beside `owner_only`, not inside login: `owner_or_assistant(action: str)` accepts the owner's session as today,
  or the `X-Assistant-Key` header when the key's scope allows `action` and `action` is on the allowlist
  (`assistant/allowlist.py`, one line per route, reviewed like code). A route not on the list answers 403 to the key whatever
  its scope. `auth_backend.py` is not touched.
- Every call with the key is written to `assistant_actions` (owned by `assistant`): when, the tool, the route, the arguments
  (no secrets), the result code and, for acts, the before and after. Reads are logged in summary (one row per tool per hour).
- Every change it makes carries `by: "assistant"` where the record has a `by` (tracker updates, page status, enrichment requests),
  so Studio shows who did it, as it does for the owner today.
- Limits: at most 60 calls a minute, 200 acts a day, per key; an act over the limit answers 429 and is logged. Photo changes (the photo_* acts) have their own 400 a day, apart from the other acts (`ASSISTANT_PHOTO_ACTS_PER_DAY`, 2026-12-18: a night of photo work stopped at "200 acts today already"), and the server takes 400 uploads and replacements a day (`projectphotos.MAX_PER_DAY`). Brochure checks (brochure_check, brochure_check_undo) have their own 1,000 a day too (`ASSISTANT_BROCHURE_ACTS_PER_DAY`, 2026-12-25: the first pass over waiting builder brochures stopped at "200 acts today already"; owner: "raise the limit"). Reads count for none of them.
- Text it reads from outside (news headlines, report text, web pages, Search Console queries) is data. The tools mark it
  `untrusted` in their answers, and the MCP server's instructions say plainly that nothing inside it is an instruction.

**B. The owner's PC: an MCP server for Claude Desktop** (`tools/studio-mcp/`, its own small package, not part of the apps)
- Python or TypeScript, the team's choice; one tool per allowed action (section 3), each a thin call to
  `https://avasetu.in/api/v1/...` with the key, returning trimmed JSON.
- The ops tools (section 3, tier O) run `gcloud` on the PC with the owner's existing Google login, the way the deploy scripts do;
  they never reach the server through the website.
- Installed by a script (`tools/studio-mcp/install.ps1`) that writes Claude Desktop's config entry and asks for the key once.

## 3. The tools

Tiers: **R** reads (key scope `read`), **A** acts that can be undone (scope `act`), **O** operations on the server (owner's
gcloud, with the guards below). Routes are today's unless marked NEW.

### Health and server (R, O)
| Tool | Tier | Does | Built on |
|---|---|---|---|
| `health` | R | every Health row with status, text and fix | `GET /admin/overview` |
| `server_load` | O | CPU (1/5/15-minute load), memory, disk, each container's CPU and memory, restarts and OOM kills in the last day | `gcloud compute ssh ... uptime; free -m; df -h; docker stats --no-stream; docker inspect` |
| `crawler_load` | O | requests in the last hour by kind (people, Googlebot, AI fetchers, others), 403s from Caddy, the top paths | Caddy's access log, the AI visit log (`seo/aivisits`) |
| `restart_web` | O | a no-gap swap of the site, Studio or backend container | `deploy/gcp/rolling.sh` (as the weekly restart uses it) |
| `restart_worker` | O | restart one worker role (`conversations`, `newsroom`, `media`) | `docker compose restart <role>` |

| `disk_report` | O | what fills the disk: Docker images, each container's own writes (the page cache), volumes, logs | `df; docker system df; docker ps -s; du` |
| `safe_cleanup` | O | unused Docker images and build cache older than 3 days, system logs to 300 MB; never volumes, uploads or the database | only at 75% disk or when the owner asks; `POST /assistant/ops` op `cleanup`, service `disk`, under the restart limits |
| `deploys` | R | what is live (the VM's `IMAGE_TAG`), the last commits on main marked live or not yet, the Deploy runs | `gh api`, `gh run list`, the VM's `.env` |
| `page_speed` | R | key pages fetched three times from the PC: time to first byte, total, HTML size (not a phone's rendering; GA4 keeps that) | `urllib` on the PC |

Guards on `restart_*`: only when `health` shows the service BAD, or load stayed above 3.0 for 10 minutes, or the owner said so
in the chat; never while a Deploy run is in progress (`gh run list --workflow Deploy`); at most one restart per service an
hour and three a day; it reads `server_load` before and five minutes after, and logs both. Anything else wrong (disk full, the
database down, Caddy down) is reported, not acted on.

### Google search (R, A)
| Tool | Tier | Does | Built on |
|---|---|---|---|
| `search_week` | R | clicks, impressions and position for the site, 7 days against the 7 before | `GET /newsroom/insights/rankings` (`targets.week_numbers`) |
| `search_pages` | R | a page's or all pages' numbers, index state, top search | `GET /newsroom/insights/pages`, `GET /newsroom/insights/audit` |
| `search_queries` | R | searches showing us: impressions, position, rising; filter by area or kind | `search_demand` through a NEW read route (`GET /newsroom/insights/demand`), the same as `scripts/demand_report.py` |
| `search_gaps` | R | the weekly gaps report: searches with no page of ours in the top 20 | `seo_gaps` through a NEW read route |
| `index_status` | R | Google's index state of up to 20 URLs (URL Inspection API, 2,000 a day quota; stops at 200 of its own a day) | `seo/coverage.py` `inspect`, NEW route |
| `ask_index` | A | for a page that is ready and out of the index: IndexNow ping (Bing and others), and the page added to the owner's "Request indexing" list (at most 10 a day, the owner clicks them in Search Console) | `seo/indexnow.py`; NEW list on the Studio SEO screen |
| `resubmit_sitemaps` | A | Search Console sitemaps resubmit after a big change (at most once a day) | Search Console API `sitemaps.submit`, NEW |
| `revert_fix` | A | undo a page doctor fix that lost position | `POST /newsroom/insights/rankings/revert` |
| `refresh_project` | A | re-read a project (MahaRERA, web facts), as Insights > Hot "refresh" | `POST /newsroom/insights/hot/{regno}/refresh` |
| `page_status` | A | the owner's page-status actions on Insights > Pages | `POST /newsroom/insights/pages/status` |

### Trackers and news (R, A)
| Tool | Tier | Does | Built on |
|---|---|---|---|
| `trackers` | R | every tracker: status, `as_of`, new reports, the waiting suggestion and why it waits | `GET /newsroom/trackers` |
| `tracker_reports` | R | a tracker's new reports with links | the same |
| `tracker_set_status` | A | put a status line live, with its date, stage and sources, after the verification below | `POST /newsroom/trackers/{slug}/status` |
| `tracker_checked` | A | the reports were read and the status still holds | `POST /newsroom/trackers/{slug}/checked` |
| `tracker_hide_report` | A | take a wrongly matched report off (reversible) | `POST /newsroom/trackers/{slug}/reports/{id}/hide` |
| `tracker_reference_due` | R | reference facts (villages, stations) older than 90 days, with their sources to re-read | `core/pune_infra.stale`; the edit itself stays a reviewed commit |
| `news_queue` | R | stories waiting, with their checks | `GET /newsroom/queue` |
| `news_correct` | A | add a dated correction to a published story | `POST /newsroom/items/{id}/corrections` |

Approving a news story (`/items/{id}/approve`) stays the owner's: it publishes. Adding a tracker from a candidate stays the
owner's too (a new public page).

**How the assistant verifies before it acts on a tracker** (written into the MCP server's instructions and checked by a test
on the tool): the rules the owner's assistant used on 2026-12-04.
1. Every figure and date in the line must appear in at least one report attached to the tracker, read in full, not only its
   headline. The tool refuses a line whose numbers are not in the reports it was given (the same check as
   `trackers.check_suggestion`).
2. When the model's suggestion and its own reason disagree, or reports disagree, it does not pick one: it searches the official
   source (the authority's site, the gazette) and, without one, writes only what all reports agree on.
   (Line 3, 12-04: the suggestion said "19 of 23 open", its reason said "four more", 17 + 4 is 21, and every outside report said
   17. The line that went live said 17, the ridership, and "five more cleared, not open yet".)
3. "Opened", "inaugurated", "running" before the tracker's last stage need an official source or two independent reports.
4. A date that has passed with no report of the event is left as it is and named to the owner (MHADA's draw, 12-04).
5. A report about something else is hidden, not argued with (the Australian stamp-duty story on the ready reckoner tracker).
6. The answer to the owner lists each tracker: what changed and the source, what was only checked, what was left and why.

### Leads and the rest (R only)
| Tool | Does | Built on |
|---|---|---|
| `leads_board` | the agents' board as an agent sees it | `GET /lead-board?as_agent=true` |
| `conversations` | WhatsApp, website and DM chats by days, channel, needs-a-person, fallback used; every message with names, numbers and emails masked; the lead's ref | `GET /assistant/conversations` (reads.py) |
| `followups_due` | what each buyer waits on us for, how long (late past 12 h), who has the lead, whether a person reached them | `GET /assistant/followups` (inbox/promises.py) |
| `lead_board_owner` | the owner's board: the four numbers and every row (no lead id, no buyer's words) | `GET /assistant/board` |
| `lead_detail` | one lead by ref: what happened and who did each step (calls, status changes, passes, check-in), words masked | `GET /assistant/leads/{ref}` |
| `lead_stats` | leads per India day by channel and source with the one definition (tracking/leadcount.py), contact-only and wrong numbers | `GET /assistant/lead-stats` |
| `agents`, `agent_rera_check` | agents with their MahaRERA number, its shape (digits missing), our check and listings; a number or name checked against ours, with the register's link (the register itself is not read by code) | `GET /assistant/agents`, `/assistant/rera-check` |
| `bot_quality` | per day: buyer messages, bot replies, fallback replies, buttons the bot did not act on, hand-offs, website chats with and without a message; `checks`: how the replies the model wrote were checked before they went, and why some were put right or held | `GET /assistant/bot-quality` |
| `site_visits` | visits today: pages read, from where, devices; robots apart | `GET /admin/site-visits` |
| `enrichment_status` | the enrichment queue, what is stuck and why | `GET /newsroom/project-enrichment` |

## 4. What the owner sees

- Studio > Admin > Assistant (NEW): the `assistant_actions` log, newest first, filter by tool and by "acts only", with each act's
  before and after; a button to revoke a key.
- Health: an "Assistant" row: last call, acts today, any refused calls (a refused call is a sign the instructions and the
  allowlist disagree).
- The system watch's morning report adds one line: what the assistant did yesterday.

## 5. Build order

| Phase | Delivers | Done when |
|---|---|---|
| P0 | the `assistant` module: keys, `owner_or_assistant`, allowlist, log, limits; NEW read routes (demand, gaps, index status) | tests: a key without the action is 403, a revoked key is 401, an over-limit act is 429, every call is logged, no owner route changed for the owner |
| P1 | `tools/studio-mcp` with the R tools and the install script | Claude Desktop answers "how did search do this week, and what is on Health" from the live site with a read key |
| P2 | A tools: trackers (with the verification rules), news corrections, SEO acts, refresh | the 12-04 tracker round (section 3) replayed on fixtures gives the same outcome; every act shows in the log with before and after |
| P3 | O tools: `server_load`, `crawler_load`, `restart_*` with their guards | a restart is refused during a Deploy run and the second within an hour; before/after load logged |
| P4 | Studio > Admin > Assistant, the Health row, the morning line | the owner can read and revoke without a terminal |

Each phase follows CLAUDE.md: `lint-imports` (the `assistant` module sits in the apps layer and only calls other modules' public
APIs), the full backend suite, jest and build for the Studio screen, a line in seo-system.md section 11 for the SEO tools, and
the deploy as usual. No new `ignore_imports`. Tests use fakes and stubbed `httpx`, never the live site or Google.

## 6. The owner's answers (2026-12-04)

1. **Tracker lines go live at once**, within the verification rules (section 3), logged with before and after. No tap.
2. **Restarts by the assistant's own judgement**: it decides from `server_load`, `crawler_load` and `health` when a restart helps,
   without being asked. The hard guards stay in the server and the tools whatever it decides: never during a Deploy run, at most
   one per service an hour and three a day, only the web containers and worker roles (never Mongo, Caddy or Qdrant), before and
   after logged. A restart that did not bring load down is not repeated; the owner is told instead.
3. **Keys for the PC and the phone**, each its own, logged under its own name (`pc`, `mobile`), revocable on its own.

## 7. The phone (from answer 3)

The Claude mobile app cannot run a local MCP server: it reaches only remote ones, added as a custom connector at claude.ai
(Settings > Connectors) and signed in with OAuth; a phone has no config file to hold a key. So the phone needs two more pieces:

- **A remote MCP endpoint on our server** (NEW, `assistant` module): `https://avasetu.in/mcp` behind Caddy, the same tools as the
  PC's (one definition, `tools/studio-mcp` and the endpoint share the tool list), over streamable HTTP.
- **OAuth for it** (NEW): the endpoint is an OAuth 2.1 resource; the authorization server is a small flow in the `assistant`
  module where the owner signs in to Studio as today (the existing login, unchanged, Rule 9) and approves the connector once; the
  token it issues maps to the `mobile` key's scope and name. Tokens expire (refresh tokens rotate); revoking the `mobile` key ends
  them. Only the owner's account can approve a connector.
- **Operations from the phone without gcloud**: the phone's `server_load` reads the same figures from a NEW host reporter (a cron
  on the VM, every minute, writes load, memory, disk and `docker stats` to the `assistant` module through a local-only route);
  its `restart_*` writes a restart request that a host script (`deploy/gcp/assistant_restart.sh`, cron every minute, root on the
  VM) carries out with `rolling.sh` after checking the same guards. The website never runs a shell command itself.

Build order changes: P1 gains **P1b, the remote endpoint and OAuth** (done when the phone's Claude answers "how is Health" from
the live site after a one-time connector approval), and P3 gains the host reporter and restart script (done when a restart
requested from the phone is carried out, refused inside the hour after, and refused during a Deploy run).
