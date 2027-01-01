# Avasetu: target architecture

Status: **agreed target**, October 2026. The plan for getting here, step by step, is `docs/MODERNIZATION.md`.
Product decisions (governance, India requirements, business model, Facebook Marketplace limits) from the earlier proposal still
stand: `docs/archive/ARCHITECTURE_v2_proposal.md`. Product direction: `docs/PRODUCT_PLAN.md` and `docs/TASKS.md`.
How content is made, published, measured and learned from, and the work items for the team: `docs/CONTENT_PLATFORM.md`.

## 1. Shape

**One backend app, one database, clear internal modules (a modular monolith).** FastAPI + MongoDB + Next.js. Splitting the code
into networked services is premature for a 3-10 agent pilot and a small team; deployment roles still get separate failure and
scaling boundaries.

Production roles:
- **web**: Next.js, stateless and suitable for CDN-backed public routes. Two apps on one address: the public site (`frontend/`)
  and Studio (`studio/`: `/studio` and its sign-in `/join`), routed by Caddy. They ship separately (§9).
- **api**: FastAPI HTTP only; `RUN_BACKGROUND_LOOPS=false` in production.
- **conversations**: `engage`, `answer_gaps`, `inbound_messages` (Meta webhooks saved by the api, handled here), `lead_followups`, `lead_clock` (inbox/clockloop.py: every lead's response clock once a minute, reminders, owner alerts and reassignment; `LEAD_CLOCK=shadow` by default, docs/plan/lead-response.md), `whatsapp_alerts` (whatsapp/alerts.py: the week's newly registered projects to buyers who sent ALERT <place>; sends only with `WHATSAPP_ALERTS=true`), `system_watch` (admin/watch.py: tells the owner when a loop of any role stops, Serper runs low or project reading comes back empty; kept apart from the newsroom loops it watches)
  (alert on leads waiting 2 h+; WhatsApp follow-up template to fresh form leads when `LEAD_AUTO_FOLLOWUP=true`).
- **newsroom**: `newsroom`, `seo`, `page_rebuild` (seo/rebuild.py: the public site keeps each page a day; this remakes a page when its sitemap date moves, it enters or leaves the sitemap, a site container starts, and nightly; PAGE_REBUILD=off), `communities`, `project_enrich`, `price_sheets` (areastats.sheets: two property sites' Pune price sheets read by code and matched by MahaRERA number, each page every 14 days; PRICE_SHEETS), `photo_sizes` (projectphotos.sizes: gives the agent listing photos and the builder's pictures a 640 px `-small.webp` beside the file, so a phone is sent the small one; writes files only, always on), `radar`, `insights`, `calendar`, `token_cleanup`, `knowledge_index`, `video_cleanup` (deletes drawn reel mp4s 2 days old; videos an open calendar row will post are kept), `geoip` (DB-IP's free area/network files for the Live panel, refreshed monthly into uploads/geoip; GEOIP_REFRESH), `area_pictures` (areastats.picturesloop: each area's Sentinel-2 "then and now" pair, judged by Gemini vision; AREA_FROM_ABOVE, also off without Copernicus credentials), `area_photo_scout` (the photo scout: weekly per area, free-licensed Commons photos judged with Gemini vision, suggested for the owner's tap; AREA_PHOTO_SCOUT), `press` (monthly press pitches: picks the two top areas by MahaRERA change, drafts pitches for the owner to send; PRESS_AGENT), `listing_daily` (propertyfacts/daily.py: the best unmarketed live listing gets a marketing run, its posts go to the calendar approved, one at a time, up to LISTING_DAILY_PICKS a day while the next 3 days of Instagram slots have room).
- **media**: `calendar_reels`, `listing_reels`, `marketing_runs`; the highest CPU and memory allowance.

The three worker roles run the same backend image with different `python -m app.worker --role ...` commands. An explicit `--loops`
subset is available for operations. `RUN_BACKGROUND_LOOPS=true` makes the api run every loop (the worker's own table) as rollback; runner leases keep one
copy of each loop either way.

Today these roles share one VM, a local uploads volume and `mongo:7`. Before roles can run on different machines, uploads move
behind `platform.media` to Cloud Storage and Mongo moves to a managed replica set. The application does not depend on
multi-document transactions, change streams or Atlas Vector Search.

## 2. Layers

Three layers. Code may import from its own layer or a lower one, never a higher one.

```
apps / http   routers (one list, each module adds its own), operator console, public site API
domains       identity, inventory, buyers, distribution, content, conversations
platform      config, db, auth, runner leases, jobs, llm gateway, meta graph client, media, text, controls
```

Inside `domains` there is an order too (lower first). A domain may import the public API of a domain to its left, never to its right:

```
identity < inventory < buyers < distribution < content
                                             < conversations
```

`content` and `conversations` are siblings: neither imports the other.

When a lower module needs something from a higher one (for example, Distribution needs the "Listed by" attribution that the
operator console knows), the higher module **passes a callback in at wiring time**. There is no event bus.
`newsroom/pipeline.py` (`default_stages`) and `newsroom/adapters.py` already work this way, and they are the pattern to copy.
All such wiring lives in one place, `backend/app/wiring.py` (the composition root), called by the api's route list, by the
worker at start and by the tests.

## 3. Platform (`backend/app/platform/`)

Shared building blocks with no business knowledge. Nothing here imports from `app.modules`.

`config`, `db`, `auth`, `region` and `brand` are platform code that still lives in `app/core/` and `app/models/user.py`; CI already
holds them to the platform rule. They move into `app/platform/` in step 8, when the old layer that also imports them is gone.

| Package | What | Comes from |
|---|---|---|
| `config` | One settings object; no `os.environ` reads elsewhere | `core/config.py`, the env reads in `ai_listing/llm.py` and module `config.py` files |
| `db` | Connection, `get_database`, indexes | `core/database.py`, `core/indexes.py` |
| `auth` | `current_active_user`, `User`, roles | `core/auth_backend.py`, `models/user.py` (moved as is; never rewritten during the refactor) |
| `leases` | One runner per background loop | new, **done** (step 0) |
| `jobs` | Worker entry point, heartbeats per loop | `app/worker.py`, `platform/heartbeats.py`, **done** (step 4) |
| `llm` | AI model access: per-task model routing, schema-checked outputs, failover, call log | `ai_listing/llm.py` (gateway moved, **done** step 2; call log **done** 2026-12-18 in `platform/llm_calls.py`; routing and schemas still to come) |
| `decisions` | The decision log: which automatic choice a loop made, from what, and what came of it later (`decisions`, `decision_outcomes`, both expire after 400 days). It decides nothing | new, **done** (2026-12-18); the SEO page doctor is the first loop to write it |
| `meta_graph` | Facebook/Instagram Graph client and settings, `sanitize`, publish errors | `social/graph.py`, `social/publisher.py`, `social/config.py`, **done** (step 2) |
| `media` | Upload storage, public URLs | `photoquality/store.py` (URL helpers **done**, step 2), `endpoints/uploads.py` |
| `text` | Copy guards (hype words, phone numbers), INR/lakh/crore, sq ft, BHK, Indian mobile numbers, LLM output clean-up | `marketing/polish.py`, `marketing/facts.py`, `onboarding/phone.py`, **done** (step 2) |
| `guards` | Copy checks for generated text: numbers not in the facts, hype, invented names | `creative/guards.py`, **done** (2026-10-22) |
| `controls` | Owner pause switches | `admin/controls.py`, **done** (step 2) |
| `region`, `brand` | Where we operate; the brand name and site URL | `core/region.py`, `core/brand.py` |

## 4. Domains

Each domain is a package under `backend/app/modules/`. A domain is made of one or more of today's modules.

| Domain | What it does | Today's modules | Owns (only writer) |
|---|---|---|---|
| **identity** | Users, phone OTP, invites, agent profile and site settings, Studio roles (`users.studio_role`, onboarding/roles.py, docs/plan/studio-roles.md), agents' sales teams and which chair a request is made from (onboarding/seats.py) | onboarding, waitlist, old `agent_public` | `users`, `otp_codes`, `invites`, `invite_requests`, `agent_public_profiles`, `team_members` (seats.py: who is in which agent's sales team, _id = "<agent>:<person>") |
| **inventory** | Listings, freshness, the MahaRERA project register, partner imports (T3) | listings, newsroom's `register.py`, the importer | `listings`, `projects`, `upcoming_projects` |
| **buyers** | Contacts, requirements, events, scoring, matching, alerts (T2.4), agent reports | tracking, interest, report | `contacts`, `events`, `inquiry_log`, `interest_*`, `hub_items`, `lead_merges` (tracking/merging.py: a lead merged into another in Studio, _id = the removed lead's id, so its old links open the kept one, with a copy of both for Undo), `pipeline_columns` (tracking/columns.py: the names and order of the Pipeline's columns, one document for everyone) |
| **distribution** | One way out (`send` + publish ledger), one adapter per channel (Facebook, Instagram, WhatsApp, YouTube), publication log, tracked links | social (incl. the reel publisher; **only it** imports the Graph client) | `publications`, `publish_ledger` |
| **content** | Sources → drafts → review → ready to publish; the render kit (brand, layouts, cards, reels) | newsroom, calendar, showcase, marketing packs, creative, reels, photoquality, areaphotos, mapphotos | `newsroom_*`, `content_calendar`, `calendar_status`, `marketing_packs`, `reel_jobs`, `area_photos` (areaphotos: real, credited photos of each area for its guide; agents upload in Studio, the owner publishes), `map_photo_switches` and `map_photo_days` (mapphotos: the owner's on/off per registration for "Photos from Google Maps", and the automatic office check of a found pin, with only the place id kept, and the photos asked of Google each day against the cap; docs/plan/map-photos.md), `area_pictures` (areastats.pictures: Sentinel-2 "then and now" pictures of each area, docs/plan/area-pictures.md step 3; the `area_pictures` background loop judges them with code checks and Gemini vision and keeps them, append-only; the owner approves only the first area's first pair in Studio, after which a picture that passes both goes live by itself), `area_from_space` (areastats.areaspace: each area's month-by-month timeline from space, one document an area, docs/plan/area-pictures.md step 5), `price_sheets` (areastats.sheets: one document per property-site project page read, its MahaRERA numbers and price sheet; the data source the project pages' all-inclusive prices come from), `identity_answers` (areastats.names: the owner's accepted name for a project page, one document per registration number, _id = the number; written when the owner accepts a name in Studio, SEO, Names), `project_merges` (areastats.clusters: append-only, every change of which MahaRERA registrations share one project page, its rule and any location doubt; docs/plan/project-merging.md), `maharera_sheets` (areastats.landsheet: one document per registration, _id = the number, its land, recreational open space, built-up area and boundary roads read from its MahaRERA page after a person passed the captcha; docs/plan/maharera-sheets.md), `maharera_reads` (areastats.reads: the reading desk's daily list, one document per registration queued or recently settled, with who claimed it and how it went; docs/plan/maharera-sheets.md section 8), `maharera_sheet_changes` (areastats.landsheet: append-only, what a re-read of a registration's page found different) |
| **conversations** | Comment replies, website chat, WhatsApp inbound, grounded answers, notifications, the Inbox and passing buyers to agents, the buyer mind (docs/plan/buyer-mind.md) | engage, chat, whatsapp, knowledge, notifications, inbox, buyermind | `lead_briefs` and `buyer_profiles` (buyermind: the deep mind's latest brief and the buyer's profile per lead, _id = the lead id), `engage_*`, `chat_sessions` (chat; chat/team.py adds our team's replies from Studio and when the visitor's page last asked for them), `whatsapp_*` (with the owner's `whatsapp_ai_on` switch in `admin_settings` the AI writes the buyer's reply, whatsapp/writer.py, docs/plan/buyer-asks.md), `conversation_webhook_jobs` and `conversation_turns` (whatsapp: Meta's webhooks as they came, and a buyer's messages waiting for 30 quiet seconds to be answered together, docs/plan/chat-quality.md), `notifications`, `push_subscriptions` (notifications: phones with Studio's lead alerts on), `lead_routes` (inbox: the owner's pass-by-area/project rules), `lead_asks` (inbox: agents asking for a lead on the lead board), `lead_board_off` (inbox: leads the owner took off the board), `lead_board_done` (inbox: "Mark done" on what a buyer waited for, with its note and who, promises.py; the owner's on the board and the holder's on Act now, both through `board.mark_done`), `lead_waits` (inbox/waiting.py: each WhatsApp chat waiting for a person, its alert, 10-minute reminder and 30-minute escalation, and the owner's morning list), `lead_appointments` (inbox/appointments.py: each booked call back, site visit and promise to send, and which of its reminder, missed-call, visit-day, feedback and late steps ran), `lead_clocks` (inbox/desk.py: each lead's response clock and its timeline, _id = the lead id), `lead_desk` (inbox/desk.py: each agent's Available / Away and last assignment), `whatsapp_balance` (whatsapp/health.py: the prepaid balance as the owner typed it in), `coverage_zones`, `coverage_areas` and `coverage_log` (inbox/coverage.py: which agents get the leads of which place, admin-edited zones, areas and rules, and the append-only log of every change; docs/plan/studio-coverage.md), `agent_recommendation_events` (inbox: minimal candidate evidence and selected agent on a lead pass; no phone or message text) |

`agent_recommendation_events` is an internal evaluation trail for the operator-reviewed pilot. It links to the lead by id and records the fit-rule version, eligible candidates and reasons, the selected agent, and any area/project routing rule. It does not copy contact details or message text. Set a retention period and define how pilot outcomes are attached before expanding recommendations beyond the owner/operator.

**Knowledge search** (LIVE 2026-10-18): `knowledge/index.py` (newsroom role, every 15 min) cuts what we publish into short passages
(site answers, area facts, topic pages, published posts, served MahaRERA project pages) and stores them in **Qdrant** (compose
service `qdrant`) with two vectors each: meaning (`embedder` service, multilingual MiniLM, ONNX) and BM25 words (`knowledge/sparse.py`).
`knowledge/vectors.search` fuses both (RRF); the website/WhatsApp chat (`chat/agent.py`) gives the top passages to the reply model,
and the reply checks still refuse any number not in them. Unset `QDRANT_URL`/`EMBEDDER_URL` = off; any failure = answer without it.

**Apps** (top layer, may use any domain): operator console (concierge, admin), public site API, HTTP routers.
The operator console owns `concierge_agents`, `concierge_audit`, `system_watch` and `component_days`; the platform owns `admin_settings` (controls) and
`worker_leases`.
The owner's assistant (`assistant`, the top layer, docs/plan/studio-assistant.md) owns `assistant_actions` (every call its key
made), `assistant_ops` (its restarts, for the guards), `assistant_index_asks` (the owner's "Request indexing" list) and
`assistant_brochure_verdicts` (its eye checks of the brochure reader's trial reads); its brochure checks (`assistant/brochure_checks.py`) write through `propertyfacts.Brochures.check`, and `propertyfacts.brochure` owns `brochures` and its ledger `brochure_check_changes`. Its gate
(`assistant/gate.py`, ASGI middleware) is the only way a key reaches a route: allowlisted routes run as the owner with a
two-minute token; login itself is untouched.

## 5. Module rules

1. **Public API.** A module's `__init__.py` lists what other modules may use (functions and data types). Everything else in the
   folder is private. Other modules import only from the package, never from its files.
2. **One writer per collection.** Only the owning module inserts, updates or deletes. Others read through the owner's query
   functions. We do not rename collections or reshape documents during the pilot.
3. **No upward imports.** Use a callback passed in at wiring time.
4. **No function-level imports to dodge a cycle.** They are allowed only for heavy optional libraries (ffmpeg, vision models).
5. **Routes come from the module.** Each module exports its routers; `api/v1/router.py` is a short list.
6. **Tests live with the module** under `backend/tests/modules/<module>/`, and every module has a test that imports it.

Enforcement: `import-linter` in CI with today's violations recorded as a baseline that may only shrink (step 1).

## 6. Background work

- Every loop is started through `app.platform.leases.run_as_leader(name, loop, get_database)`: whichever process holds the lease
  document `worker_leases/<name>` runs the loop; the others wait. A leader that cannot renew steps down before the lease can
  expire, so two copies never run at once.
- The loops are already status machines stored in Mongo (newsroom items, calendar slots, reel jobs). That is our durable workflow.
  We do not add Temporal, Inngest or a general job framework.
- Each loop records a heartbeat (last cycle start, last success, last error) in `worker_heartbeats`. `deploy/gcp/health_check.sh`
  checks each role's owned loops and alerts when a heartbeat is older than twice its interval
  (`python -m app.worker --check --role <role>`). A step that fails inside a round that goes on calls `heartbeats.note(step, error)`,
  so a loop that runs and gets nothing done does not read as healthy.

### Components and Health

Every thing we run is a **component** (`platform/components.py`): a key, a group, a level, what it needs, the worker loops that do its
work and how long it may go without putting anything out. Each module declares its own in its `health.py` (`COMPONENTS`, and
`rows(Round)` when it has more to say than its loops' heartbeats); `wiring.health_sources()` passes them to `admin/watch.py`, which
serves Studio's Health screen and rings the owner from the same rows.

- **Level** says who hears of a red row. `down` (site, robots.txt, WhatsApp replies, the watch itself): `/public/alive` answers 503
  and the GitHub watchdog fails. `degraded`: the owner is told, the watchdog passes and names it. `todo`: a person's work is waiting.
- **Causes before symptoms.** A failing row whose `needs` (or its loops) are red says what it waits for and does not ring; the cause
  rings and names what it stops.
- Outside services are judged by the calls made to them (`llm_calls` for AI), not by their settings. The VM's own check reports
  through `admin/vmcheck.py`. `component_days` (admin) counts each component's fine rounds by day.
- `tests/modules/admin/test_watch.py` fails when a loop in `worker.py` belongs to no component.

## 7. Publishing

All posts go through Distribution (`app/modules/social/distribution.py`, `send(db, key, publish)`):
- one idempotency key per (item, channel), recorded in `publish_ledger`, so a retry never posts twice; a post whose
  outcome is unknown is refused, never repeated (built in step 5; `PUBLISH_LEDGER=off` is the rollback);
- pause switches are checked in `send` as well as by the runners; approval, consent and daily caps stay with each caller,
  which decides what to post;
- dry run is the default outside production;
- every post carries a tracked link back to a page on our site (TASKS T2.1);
- **no AI agent ever publishes.** Publishing is deterministic.

## 8. AI

Today's design is right and stays: fixed pipelines, rules before the model, a guard on every output, a deterministic fallback when
the model fails, and a human approving anything published.

**One agent, by exception:** the radar's discovery agent (`modules/radar/discovery.py`, docs/RADAR.md §6) is a tool-calling loop.
Its tools only read and search; its one write adds a watch that the bandit tests on a small budget. It cannot post or reply.

**Gateway (`platform/llm`):**
- `llm.json(task, system, user, schema)`: the reply is validated against a Pydantic model, with one repair retry.
- Model chosen per task in config: a small fast model for classifying comments and filtering news, a stronger one for drafts and
  the critic. Provider failover as today.
- Every call is logged to `llm_calls` (task, prompt version, model, provider, time, tokens, outcome, which guard rejected it and
  why), with old rows expiring automatically. This is our tracing.
- A quota outage, a timeout and a bad output are reported as different outcomes, never all as `None`.

  **Built (2026-12-18):** the gateway hands one event per HTTP attempt of `json`, `text` and `step` to an observer
  (`llm.observe`), and `platform/llm_calls.py` writes it to `llm_calls` (30 days) without waiting on the call: task (`llm.TASK`,
  which a caller sets), kind, host, model, ms, outcome (`ok`, `timeout`, `quota`, `http_error`, `bad_output`, `no_answer`), HTTP
  status, error type, tokens, and ids that group the attempts of one call and of one round-robin chain. Never the prompt or the
  answer. What callers get back is unchanged (still `None` on a failure); the outcome lives in the log. Still to do: callers
  setting `llm.TASK`, prompt versions, which guard rejected an output, speech-to-text calls and the Gemini clients outside the
  gateway (`platform/gemini.py`).

**Tests:** fixed-answer AI test sets run in CI for listing extraction (exists), engage replies (EN/HI/MR), the newsroom filter and
check (MahaRERA fixtures exist), knowledge refusing to answer beyond its facts, and the creative critic.

| Adopt now | Later, when the product needs it | Avoid |
|---|---|---|
| Schema-checked outputs, per-task models, `llm_calls` log, CI AI tests | Buyer advisor (Phase 3): a hand-written tool-calling loop with the grounding guard on its answer; LangGraph only if it branches more than about 3 ways | Agents or LangGraph in newsroom, calendar, creative, engage or chat |
| | AI extraction for the partner importer (T3) and WhatsApp qualification (Phase 5) | Any agent allowed to publish |
| | Langfuse cloud free tier; OpenTelemetry once there is a second service | Self-hosted Langfuse (needs ClickHouse, Redis, S3) |
| | Vector search once there are hundreds of guides and projects (in-process embeddings or self-hosted Mongo search) | Retrieval search (RAG) for comment replies: closed, verified facts stay the source |
| | An MCP server for the operator team (project register, review queue) | An AI model as the final judge: the rule-based critic blocks, the AI critique advises |
| | | Temporal or Inngest |

## 9. Frontend

- **Two Next.js apps, one address** (owner, 2026-11-03: separate teams and separate releases for Studio). The public site is
  `frontend/`. Studio, the agents' and owner's phone app, is `studio/`: its own package, tests, image and container, serving
  `/studio/*` and its sign-in `/join`. Caddy sends those paths and `/studio-static/*` (Studio's assets, its `assetPrefix`) to
  the studio container and everything else to the site (`deploy/gcp/Caddyfile`). One origin keeps one login: the token in
  localStorage. Next.js calls this multi-zones.
- **They test, ship and roll back apart** (owner, 2026-12-21). Each has its own CI run (`site.yml`, `studio.yml`), which runs and builds only when its code changed (an unchanged app's image is
  reused under the new commit's tag, and the deploy takes the newest run that tested the same code), its own image
  tag on the VM (`FRONTEND_TAG`, `STUDIO_TAG`; `IMAGE_TAG` is the backend; in `deploy/gcp/images.tags`, not `.env`), and the deploy gates, restarts, checks and rolls
  back each one alone (`deploy/gcp/vm_update.sh`, `ci_deploy.sh`); an app whose code a commit left as it was, the backend
  included, keeps running. Only the backend's tests can stop the others, since both
  stand on its API. Studio serves its own icons and service worker under `/studio`, so it needs nothing from the site's
  container at run time; the site carries no agent screens and no login code (the old app's pages left it the same day).
- **Links between the two apps are plain `<a>` tags**, never `<Link>`: Next's client-side navigation stays inside one app.
  A link to a page of the same app stays `<Link>`.
- **`shared/`** at the repo root holds the plain TypeScript both apps use (brand, API base, site types, format, presets, theme,
  localities, Studio's strings, the login token). No React and no Next in it, and its files import only each other, by
  relative path. Each app imports it as `@shared/*`; the site keeps shims at the old `lib/` paths. Anything bigger that one
  app needs from the other is either moved into `shared/` as plain TypeScript or copied with a note to keep them in step
  (Studio's register search and `VerifiedFacts` are such copies).
- **Page words have one definition across the stack.** What "new launch", "moved its date", "possession soon", "ready to move",
  "homes open" and "all inclusive" mean is `backend/app/core/definitions.py`, mirrored in `shared/site/definitions.ts`;
  `backend/tests/test_definitions.py` keeps the two equal. A page reads its threshold there, never a number of its own
  (docs/plan/page-facts.md).
- Studio (`studio/lib/app`, `studio/app/studio`) and the public site (`app/agent`, `app/localities`, `app/news`, `app/insights`)
  use the new API only.
- Code is grouped by feature, matching the backend domains: `features/<domain>/{api, hooks, components}`.
- The old pages (`/dashboard`, `/properties`, `/profile`, `/analytics`) and the three old API clients (`lib/api.ts`,
  `lib/api/centralized-client.ts`, `lib/api/unified-client.ts`) are retired (step 7).
- Fixtures move out of `lib/app` into test folders.

## 10. Not doing

- Microservices, an event bus, a second database.
- Rewriting login during the refactor.
- Moving data between collections or reshaping documents during the pilot.
