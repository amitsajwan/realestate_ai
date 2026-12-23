# Modernization plan

How we get from today's code to the target in `docs/ARCHITECTURE.md`. Work happens on the `modernization` branch and lands in
small pull requests, one step (or part of a step) at a time. Each step has a "done when"; a step is not done until it is met.

## Rules while this runs

1. **Product work continues.** New features (TASKS.md) go straight into their target domain (ARCHITECTURE §4). In particular:
   the partner importer goes in inventory, alert sign-up in buyers, the publish queue in distribution.
2. **Behaviour does not change during a move.** Moves and renames are separate commits from fixes. Before code moves, tests pin
   its current output.
3. **Old import paths keep working while a move is in progress.** A shim at the old path re-exports from the new one and is
   deleted once nothing uses it.
4. **The full backend suite and the import rules stay green on every commit.** From `backend/`:
   `python -m pytest tests/` and `PYTHONPATH=. lint-imports` (rules in `backend/.importlinter`). Both run on every pull
   request (`.github/workflows/architecture.yml`).
5. **Login is not rewritten.** `core/auth_backend.py` moves into the platform as is.

## Baseline (3 October 2026)

| Measure | Today | Target |
|---|---|---|
| Modules caught in one import cycle | 16 of 22; 10 after step 2; **0 after step 3** | 0 |
| Imports between modules / of them hidden inside functions | 165 / 100; 109 / 68 after step 2; 98 / 58 after step 3 | only from public APIs / 0 (except heavy optional libraries) |
| Modules touching `listings` / `agent_public_profiles` / `contacts` | 16 / 12 (+4 old services) / 7 | 1 writer each |
| Old code (`services`, `api/v1`, `routers`, `schemas`, `repositories`, `models`, `utils`, `core`) | about 38,500 lines (26,000 after step 1) | platform keepers only |
| … of which never imported | about 11,400 lines (40 files); 0 after step 1 | 0 |
| Import-rule exceptions in `backend/.importlinter` | 8 (step 1); 4 after step 2; 1 after step 3; **0 after step 5** | 0 |
| Background loops guarded against running twice | 0 of 4 | 4 of 4 (step 0) |
| Background loops in their own process, with heartbeats | 0 of 4 | 4 of 4 (step 4, once deployed) |
| Publishing paths that post each item at most once | 0 of 5 | 5 of 5 (step 5) |

## Steps

### Step 0: Safety (in progress)
- One runner per background loop: `app/platform/leases.py`; engage, newsroom, calendar and listing reels start through it.
  The reel worker's startup clean-up no longer fails renders another process is running.
- Production refuses to start without its database (it used to carry on with "mock database").
- `deploy-production.sh` starts one process, like the Docker image (it started 4, which ran every loop 4 times).
- **Done when:** lease tests pass (two runners, one loop; step-down before expiry; hand-over on shutdown); the startup test
  passes; after deploy, `worker_leases` shows one holder per loop and no post ID appears twice in a week.

### Step 1: Delete dead code, turn on the import check (done)
- Delete the 40 never-imported files (list in the review, regenerate before deleting), `backend/modules/auth/`, the
  `*.fragment` file, the one-off scripts in `backend/` root, the mock Facebook and demo endpoints.
- Add `import-linter` to CI with the three layers and the domain order; record today's violations as the baseline.
- **Done when:** the app starts and the suite is green; CI fails on any new violation.
- **Result:** 14,568 lines deleted, every route except the 17 demo and mock ones unchanged. Three rules in
  `backend/.importlinter`: the platform imports no business code; new modules never import the old layer; domains import only
  downward. 8 baseline exceptions, each labelled with the step that removes it. A baseline line that no longer matches fails the
  check, so the list can only shrink. Content and conversations share one layer for now; making them independent siblings
  is part of step 3.

### Step 2: Extract the platform (done)
- Pin first: tests that record today's output of the copy guards, INR/sq ft/BHK formatting, phone normalising and grounding.
- Move into `app/platform/`: `llm`, `meta_graph`, `text`, `media`, `controls`, `config`, `db`, `auth` (ARCHITECTURE §3), with
  shims at the old paths.
- **Done when:** pinned tests unchanged; the cycle count is re-measured and recorded here; no module imports another module only
  for one of these helpers.
- **Result:** `controls`, `text`, `media`, `llm` and `meta_graph` are in `app/platform/`, pinned by 72 new tests plus the existing
  suites. `config`, `db`, `auth`, `region`, `brand` stay in `app/core/` for now: moving them touches about 150 files (half of
  them old-layer files deleted in step 8) and would collide with product work in progress, for no change in behaviour. A
  fourth import rule holds them to the platform rule where they are; the move itself is part of step 8.

### Step 3: Fix the wrong-way dependencies (done)
- `social → concierge.attribution`, `photoquality router → newsroom/calendar/concierge`, `admin → concierge.router` internals,
  `knowledge → calendar.library`, `interest → showcase.samples`. Replace each with a callback passed in at wiring time or a
  query function on the owner.
- Add a test that imports every module and calls every route once.
- **Done when:** the import check shows no upward edge; no function-level import is left to dodge a cycle.
- **Result:** no import cycle is left. `app/wiring.py` is the composition root: at startup it passes callbacks and data into
  lower modules (concierge's attribution into social, an operator check and per-kind review lookups into the quality route,
  showcase's sample catalogue into the interest hub, sample homes and evergreen posts into knowledge grounding, the listing
  facts builder into the comment assistant). The API wires when its route list loads, the worker at start, and the tests
  through a session fixture. Two new import rules keep content and conversations independent. `tests/test_imports.py`
  imports every module and resolves every import written inside a function; it found two broken imports in an old router
  that was never mounted, now deleted. The 58 imports left inside functions no longer dodge a cycle; moving them to the top
  of their files is cleanup for whoever next edits each file. `admin` still uses `concierge`'s route helpers: both are the
  operator console, the same layer, so this is allowed.

### Step 4: Worker process (done; verify after deploy)
- `python -m app.worker` from the same image runs the loops; the api process stops starting them.
- Heartbeat per loop; `deploy/gcp/health_check.sh` alerts when one is older than twice its interval.
- **Done when:** restarting the api does not interrupt a loop; stopping the worker raises an alert.
- **Result:** `python -m app.worker` runs all 14 loops, each under its runner lease; on SIGTERM it cancels them (releasing the
  leases), then closes the database. It applies the startup wiring before the loops start. Production refuses to start without
  its database. `RUN_BACKGROUND_LOOPS` (default true) decides whether the API also starts them. The GCP compose deployment
  uses the same image for `conversations`, `newsroom` and `media`, with `--role` selecting each loop set and configurable CPU
  and memory limits. `--loops` selects an operational subset. `--check --role` checks only that role's heartbeats.
  Rollback: `RUN_BACKGROUND_LOOPS=true` in `.env`, then `docker compose up -d backend`; leases make overlap safe.

### Step 5: One publishing path (done in code; verify after deploy)
- Distribution owns the queue and the publication log; newsroom, calendar, showcase and reels hand it posts instead of calling
  the Graph API.
- Idempotency key per (item, channel); approval, daily caps and pause switches enforced in the queue; dry run outside production.
- **Done when:** a dry-run replay of a week of calendar and newsroom data makes the same decisions as today; rollback is a flag;
  no module other than distribution imports `platform.meta_graph` for publishing.
- **Result:** `app/modules/social/distribution.py` is the one way out. `send(db, key, publish)` posts each key at most once,
  recorded in `publish_ledger`: the claim is a unique document, a key already `sent` returns its post without posting, a
  `failed` key is retried, and a key still `sending` (an earlier attempt never finished) is refused with "may already be
  live". All five paths use it: listing packs (`social:<publication>`), calendar slots incl. reels and showcase posts
  (`calendar:<slot>`, with the posting pause), news (`news:<item>:<channel>`) and concierge reels (`reel:<job>:<channel>`).
  The reel publisher moved into social; newsroom, showcase and the calendar get their publisher from distribution; a 7th
  import rule forbids any other module from importing the Graph client. Social takes marketing's link line by wiring, which
  cleared the last import-rule exception. A calendar test shows the case this closes: the post went out, saving
  'published' failed, and the retry posted it again; with the ledger it does not.
  - **Rollback:** `PUBLISH_LEDGER=off` in `.env` (send posts directly, as before).
  - **When a post is refused with "may already be live":** check the Page / Instagram. If the post is there, nothing to
    do: mark the item done in its screen. If not, delete its document from `publish_ledger` (the key is in the error)
    and retry.
  - **Not moved, on purpose:** each caller keeps its own decision rules (approval, consent, the newsroom's daily cap, the
    calendar's one-post-per-channel-per-run). They already work and are tested; distribution guarantees at-most-once,
    dry-run and the pause on top. Newsroom does not pass its pause to `send`, because a failed news item is final (its
    runner checks the pause every cycle). The dry-run replay is not needed for this change: no decision rule moved.
  - **Still outside the ledger:** the operator scripts in `backend/scripts/` (`post_samples.py`, `brand_posts.py`,
    `schedule_text_posts.py`, `post_voiced_reels.py`), run by hand.

### Deployment phase 0: role workers on one VM (done in code; deploy and verify)
- The same backend image runs three independently restartable roles: conversations, newsroom and media.
- Each role has configurable CPU and memory limits; the media role can consume resources without killing comment replies.
- Work that lived only in a process's memory became loops with heartbeats, so a restart loses nothing: Meta webhooks
  (WhatsApp, Messenger, Instagram) are saved to `conversation_webhook_jobs` before the quick 200 and handled by
  `inbound_messages` (3 attempts; handled jobs expire after 30 days); calendar reel pre-rendering is `calendar_reels`; token
  clean-up is `token_cleanup`. With `RUN_BACKGROUND_LOOPS=true` the API starts the worker's whole table, so development and
  rollback run the same 14 loops.
- **Done when:** the VM runs all three role containers, each role's health check is green, and stopping media does not interrupt
  engage or answer gaps. Rollback is the API running all loops or one worker with no role selection.

### Deployment phase 1: move shared state off the VM
- Put upload reads, writes and public URLs behind `platform.media`; use Cloud Storage in production and keep local storage for
  development. Preserve old `/uploads/...` URLs with a redirect or proxy.
- Move MongoDB to a managed replica set and secrets from the VM `.env` to Secret Manager.
- Replace HTTP-process `BackgroundTasks`, fire-and-forget tasks and standalone cleanup loops with Mongo-backed queued items
  (done in phase 0 for Meta webhooks, calendar reel pre-render and token clean-up).
- Count AI and Meta quotas in Mongo rather than per-process memory.
- **Done when:** api and each worker role can run on different machines with no shared filesystem, process-local work queue or
  duplicated quota allowance, and a restart loses no accepted work.
- **Status (2026-10-16): TARGET, deferred by the owner.** Start it when a second machine is actually needed. Exception: start
  the Cloud Storage move earlier if the VM disk fills up.

#### Phase 1 costs (checked 2026-10-16)
Sizes measured on the VM that day: uploads 2 GB (2,929 files); Mongo data volume 496 MB; a compressed nightly backup 17 MB.
VM `e2-medium` (4 GB RAM) at the time (resized to e2-standard-4 later that day: phase 1b), 30 GB disk at 79% used, mostly uploads.

| Item | Monthly cost | Notes |
|---|---|---|
| Cloud Storage (uploads) | ~$0.05 (₹5) now; ~$1 (₹90) at 50 GB | Standard class, asia-south1, $0.023/GB-month. Read and write charges are negligible. Bandwidth for reels and images is already paid from the VM today, so it moves rather than grows. Frees the VM disk. |
| Secret Manager | ~$1 (₹90) | About 20 keys. |
| MongoDB Atlas Flex | $8-30 (₹700-2,600) | 5 GB storage and 100 ops/s included, usage-based, capped at $30. Fits today's data. |
| MongoDB Atlas M10 | ~$57 (₹5,000) plus backups | Dedicated replica set; needed only once traffic grows. |
| MongoDB Atlas M0 (free) | $0 | 512 MB limit and no backups. Not usable: we are already at that size. |

Plan when phase 1 starts:
1. Move uploads to Cloud Storage first (cheap, frees the disk).
2. Keep Mongo on the VM, with the nightly backups, until a container actually runs on a second machine.
3. Then move Mongo to Atlas Flex in GCP Mumbai (asia-south1), in the same region as the VM. Watch the ops/s for the first
   week: the worker roles poll often (`inbound_messages` every second, lease renewals). Move to M10 only if Flex keeps
   reaching its $30 cap.

Phase 1 adds no servers. Phase 2 does: each extra machine the size of today's VM costs roughly ₹2,000-2,500 a month.
Recheck prices before buying: the Atlas figures come from third-party summaries
([OneUptime](https://oneuptime.com/blog/post/2026-03-31-mongodb-atlas-flex-cluster-pricing-model/markdown),
[CloudZero](https://www.cloudzero.com/blog/mongodb-pricing), [MongoDB pricing](https://www.mongodb.com/pricing.md)), and the
storage figure comes from [Google's pricing page](https://cloud.google.com/storage/pricing).

### Deployment phase 1b: three machines by job (owner, 2026-10-16)
Why: on the e2-medium (2 shared vCPUs, 4 GB) a voiced reel took 15-20 minutes to draw (about 1 frame a second, the box
swapping), and a deploy that touched the frontend took ~20 minutes building Next.js on the same box. The owner chose:
1. **Main VM resized to e2-standard-4 (4 vCPUs, 16 GB). LIVE 2026-10-16.** Same disk, same reserved IP (`pune-property-ip`,
   34.180.39.243), ~2.5 minutes down. Runs api, the three worker roles, Mongo and (until step 3) the renders.
2. **Decided later the same day: main and frontend stay on ONE always-on machine; only rendering moves out.** The owner
   weighed a separate frontend VM and chose not to (it saves little once the website image is built off the server).
   Steps, in order:
   1. **Images built on GitHub, not on the VM. LIVE 2026-10-16 (fdd45fd4, 78a82912).** `.github/workflows/images.yml` builds
      the backend and website images on every push to main into Artifact Registry (`asia-south1-docker.pkg.dev/trader-502012/
      avasetu`, keeps the latest 10 versions); GitHub signs in without a key (Workload Identity Federation, this repository
      only). `deploy.ps1` waits for that build, then the VM only pulls and restarts: 127 s end to end on the first run.
      `-Tag <sha>` rolls back; `-Build` is the old build-on-the-VM fallback.
      **Automatic deploy: BUILT 2026-10-22, ON since 2026-10-25 (`deploy/gcp/ci_deploy_setup.ps1` run; how it works: the `deploy` skill).** After each
      successful image build on main, `.github/workflows/deploy.yml` runs `deploy/gcp/ci_deploy.sh` on GitHub's machine: the
      same VM steps as `deploy.ps1` (`deploy/gcp/vm_update.sh`), then the public health check; if it does not pass, the
      previous commit is put back and the run fails (GitHub's failure email). One deploy at a time. SSH with a key made on
      the VM for the deploy user (secret `DEPLOY_SSH_KEY`, host key pinned in `DEPLOY_KNOWN_HOSTS`); needs port 22 open to
      GitHub (not IAP-only). Actions > Deploy > Run workflow redeploys main or rolls back to a given commit;
      `ci_deploy_setup.ps1 -Off` turns it off. **Gated on the tests since 2026-10-25** (main green from f52edce0): each of
      the three runs (images, frontend, backend) wakes the workflow, and a `gate` job deploys only when all three are green
      for the commit and it is still main's newest, so a red commit never goes live and a late older commit never replaces a
      newer one; a commit already live is not restarted. A run by hand passes the gate (rollbacks to pre-green commits).
   2. **Uploads to Cloud Storage: dropped for now (owner).** Uploads stay on the VM; a cleanup removes replaced voice versions
      and finished reels 60 days after posting (originals are kept).
   3. **Renderer on Cloud Run Jobs. TARGET.** Chosen over a spot VM (same cost at ~5 reels a day, ~$5 a month for ~1 hour of
      4 vCPU / 8 GB after the free allowance): no preemption, no machine to start, stop or patch, ~30 s start, several reels
      in parallel. The main VM's media worker queues reels and runs the job; the job downloads its pictures by URL
      (avasetu.in/uploads/...), uploads the finished reel to a protected API endpoint, and reaches Mongo through Cloud Run's
      Direct VPC egress (private network only, no public Mongo port). No Cloud Storage for now (owner).
   4. **Main VM back to e2-standard-2 (8 GB): LIVE 2026-10-16** (owner chose to shrink before the renderer moves: reels draw
      on it meanwhile, ~8-10 min each). Then e2-medium (4 GB) once the renderer is on Cloud Run, if memory allows: on the
      idle e2-standard-4 everything used ~1.7 GB, and 1.8 GB on the e2-standard-2.
   5. **Main VM back up to e2-standard-2 (8 GB): LIVE 2026-11-19.** On the e2-medium CPU was fine (12-14% a day, 82-85%
      idle), but memory was ~70% used with ~680 MB in swap, and the newsroom role was killed at its 1 GB limit about once a
      day (8 times Nov 15-19). The VM's `.env` now has `NEWSROOM_MEMORY_LIMIT=2g`. The resize took ~2 min of downtime and
      the reserved IP stayed. After it, 12 pages at once answered 200 in ~0.85 s on average (1.6 s at most).
   6. **Main VM down to e2-custom-medium-6144 (shared core, 6 GB): LIVE 2026-12-01.** On the e2-standard-2 CPU was ~18% a
      day (72-75% on Nov 24-28 was the compare-URL crawl, now refused by Caddy) and memory ~4.6 GB used + ~1 GB swap, so
      4 GB was too small again and 6 GB keeps ~1 GB spare. Stop, `set-machine-type`, start: the site was down 2 min 20 s
      (08:54-08:57 IST), most of it the VM's own shutdown. Back up: the same three commands with `e2-standard-2`.
- **Done when:** the main VM never builds an image or draws a reel.
- **Cost a month (Mumbai, third-party rates, recheck before buying),** each with ~$8 of fixed items (30 GB pd-balanced disk
  $3.3, the reserved IP in use $3.7, snapshots ~$1): e2-medium until 2026-10-16 ~$37; e2-standard-4 (midday) ~$126;
  e2-standard-2 ~$67 (~₹5,800) 2026-11-19 to 12-01; **e2-custom-medium-6144 ~$42 (~₹3,600) from 2026-12-01**; target e2-medium + Cloud Run Jobs (~$5 for 5 reels a day) + registry (~$0.4)
  **~$43 (~₹3,700)**. GitHub builds are free (public repository). Uploads stay on the VM disk (no Cloud Storage: the renderer
  fetches inputs by URL and posts reels back); the disk had 7.3 GB of old build cache cleared the same day.

### Deployment phase 2: orchestration
- Run web and api on Cloud Run. Run one always-on instance of each worker role, with a second lease-protected replica only where
  failover is needed; use a small compose VM or GKE Autopilot when literal pods justify the operational cost.
- CI builds one image per commit and deploys each role independently. Centralize logs and add OpenTelemetry across process
  boundaries; worker heartbeats remain the loop alert.

### Deployment phases 3-4: boundaries, then optional extraction
- Finish steps 6-8 below. Keep the modular monolith while domains share release pace and ownership.
- Extract only after a concrete trigger: media first for compute scaling, then conversations for webhook latency, then newsroom.
  Start with the existing Mongo status machines; add a broker only if they become the bottleneck.
- Do not add Kafka, Temporal, a database per service or rewrite login for this move. Next.js was split once, by the owner's
  decision (2026-11-03): Studio has its own team and release pace, which is the trigger above. See ARCHITECTURE §9; split no
  further without a trigger like it.

### Step 6: One writer per collection
- One collection at a time, starting with `listings` (inventory) and `agent_public_profiles` (identity). The owner gets query
  functions; other modules switch to them.
- **Done when:** a CI check finds no insert/update/delete on that collection outside its owner.

### Step 7: Frontend on the new API only
- Route inventory: list every old endpoint the frontend calls and decide per page: move or delete. Check production access logs
  for the old routes first.
- Keep the public site's `agent/public` API until the site's server-rendering rewrite, so it is migrated once.
- Group frontend code by feature (`features/<domain>`).
- **Done when:** nothing in `frontend/` calls an old endpoint; 404/401 rates per route are unchanged after the switch.

### Step 8: Delete the old code
- Remove the old endpoints, services, schemas and repositories, and the three old API clients.
- Move the platform parts of `app/core/` (config, database, auth, region, brand, indexes) and `app/models/user.py` into
  `app/platform/`.
- **Done when:** `backend/app/{services,routers,repositories,schemas}` and `api/v1/endpoints` are gone or hold only shims with
  no users.

### Alongside (AI gateway, any time after step 2)
- Per-task model routing, schema-checked outputs, the `llm_calls` log, distinct outcomes for quota/timeout/bad output.
- CI AI test sets for engage, newsroom, knowledge and the creative critic.
- **Done when:** every AI call goes through `platform.llm` and appears in `llm_calls`.

## Progress log

| Date | Step | Change |
|---|---|---|
| 2026-12-23 | Deployment, performance | Less CPU when a release goes live. The site's kept pages are copied to the `kept_pages` volume and a new container answers with them (`frontend/cache-handler.js` extends Next's file cache, `start.js` brings earlier releases' scripts; empty `FRONTEND_KEPT_PAGES_DIR` turns it off). Worker loops begin in turn, 30 s apart (`worker.START_IN_TURN`; a new heavy loop goes in that list). `Store.shared_projects` asks MongoDB's write count (`$collStats`) and keeps an unchanged load up to 15 minutes. Mongo's health check is a TCP connect in bash instead of a `mongosh` program every 15 s; the first deploy with it recreates the mongo container once |
| 2026-12-23 | AI (§8), conversations | Buyers' WhatsApp, Messenger and Instagram messages wait for 30 quiet seconds in `conversation_turns` (owned by `whatsapp`, answered by the `inbound_messages` loop after the webhook queue is drained) and are answered together; replies the model writes in 1:1 chats are read by a second call against the facts and the question before they go (`knowledge/review.py`), and the verdicts are counted in `bot_quality`. docs/plan/chat-quality.md |
| 2026-12-23 | Deployment, AI (§8), platform | One record per component (docs/plan/system-health.md, steps 1 to 4; built, not yet deployed). The Health rows moved out of `admin/health.py` and `admin/watch.py` into each module's `health.py`, gathered through `wiring.health_sources()` (same rows on the same data, compared before and after). Then: levels, so the outside check fails only for what stops buyers; causes before symptoms; a row per AI provider read from `llm_calls`, which the native Gemini calls and the reel voice and pictures now join; WhatsApp and Messenger judged by the messages waiting; the VM's check and backup age in Studio; `heartbeats.note` for steps that fail inside a round; `component_days`. Site from above no longer keeps an unusable Gemini answer, nor stops at the first page without one |
| 2026-12-21 | Deployment | Only the apps a push changed are built and tested. `images.yml` still gives every commit all three images, but tags an image `src-<key>` (its folder and `shared/`, the build settings, the workflow) and an app whose key already has an image gets it under the new commit's tag instead of a build. `architecture.yml`, `site.yml` and `studio.yml` take `paths:` (the backend's include the site and shared files its tests read). The deploy gate now judges main's newest commit and, for an app with no run of its own, takes the newest run whose commit has the same files under that workflow's paths; none found, that app stays on what it runs. The registry keeps each app's newest 10 images whatever their age, so a reused image is never cleaned up while it runs |
| 2026-12-21 | Deployment, 7, 8 | The site and Studio ship apart, finishing what the 2026-11-03 split left: their own CI runs (`site.yml`, `studio.yml` in place of `ci.yml`), their own image tags on the VM (`STUDIO_TAG` beside `FRONTEND_TAG`), and `vm_update.sh <sha> [app[=sha] ...]` moves, keeps (code unchanged) or rolls back each app alone; the backend is kept too, so a Studio-only or site-only push no longer restarts the api and the worker roles (the tags and `DEPLOYED_SHA` live in `deploy/gcp/images.tags`, written into `docker-compose.override.yml`, never `.env`: the backend's services load all of `.env`, and the first deploy with tags there restarted them anyway). The deploy gate holds back only the app whose tests are red (images and backend red still stop everything); `ci_deploy.sh` checks the API, the site's home and Studio's `/join`, and puts back only the app that failed (all of them when the API fails). `deploy.yml -f apps=studio` and `deploy.ps1 -Apps studio` deploy one app by hand. Studio serves its own icons (`/studio/brand`). The rest of the old app left the site: `/dashboard`, `/login`, `/register`, `/onboarding`, `/profile`, `/properties`, `/analytics` pages, the old nav bar the root layout mounted on every page (it ran the old login check on every visit), `lib/auth`, the agent/properties clients, `centralized-client`, the mock `/api/search` and `/api/auth/login` routes and their tests; the old addresses redirect. The same day the three Playwright suites (`e2e/mcp-tests`, `e2e/tests`, `tests/e2e`), which only drove the old app, went too, with `playwright.config.ts` and the by-hand `e2e-tests.yml` (it ran spec files that no longer existed) |
| 2026-12-18 | AI (§8), platform | The AI call log and the decision log are built. Every gateway attempt leaves a row in `llm_calls` with one of six outcomes (ok, timeout, quota, http_error, bad_output, no_answer), never the prompt or answer; wiring installs it in the API and every worker. `platform/decisions.py` records a loop's automatic choice and its later outcomes; the SEO page doctor is the first to use it (each fix a `seo_fix` decision, its 14- and 28-day readings and any undo as outcomes). No loop decides differently and no AI call returns anything different. Still to do: callers naming their task, prompt versions, guard rejections, speech-to-text and the direct Gemini clients |
| 2026-11-03 | Deployment, frontend | Studio became its own Next.js app (`studio/`), image and container, so a team can work on it and ship it without the public site (owner's decision). Same addresses (`/studio`, `/join`) and login on one origin: Caddy routes Studio's paths and its `/studio-static` assets to the new container. Plain TypeScript both apps use moved to `shared/`, with shims at the site's old paths. A pure move: 1081 jest tests unchanged (440 Studio, 641 site), 22 Studio screens match the single-app build, the one visible change being two inbox chip rings that now get their written colour. Deploys pull the studio image, recreate Caddy only when the Caddyfile changed, and check Studio's `/join` as well as the API. Still to do: build and restart only the app a commit changed (one `IMAGE_TAG` deploys all images today) |
| 2026-10-22 | 1, 3 | Import rules green again (broken since 8 Oct, so CI had not run the backend tests for two weeks: 15 wrong-way imports, mostly lower modules reaching into `propertyfacts`). Pure helpers moved down with shims at the old paths: copy guards to `platform.guards`; `price_label`, `phone_label` to `platform.text`; our public WhatsApp number to `core.brand`; project-name matching to `core.rera`; a listing's selling points, home types and claim cleaning to `listings`. Cross-domain calls became callbacks in `app/wiring.py`: listing delete (marketing runs and calendar each write their own), Ask AI's fact sources, the draft's project register, the knowledge index's topic and post readers, newsroom research's area guide; the renderer's drain gets the marketing queue from the worker. 9 failing tests fixed (stale fakes, clock-dependent checks, one real regression: a 2 BHK's overview and price posts were dropped by the copy guard) |
| 2026-10-16 | Deployment 0 | One backend image split into conversations, newsroom and media roles; role-scoped heartbeat checks and per-role resource limits; Meta webhooks, calendar reel pre-render and token clean-up moved to durable loops; the API's rollback mode runs the worker's full loop table. Built, not yet deployed |
| 2026-10-07 | 7, 8 (marketing part) | Old posting stack deleted: 6 endpoint groups (`/social-publishing`, `/publishing`, `/publishing-logs`, `/content`, `/enhanced-posts` and `/enhanced-post-management`, `/enhanced-templates`), 13 services, 4 schemas, 3 quarantined tests; the old dashboard's Property Marketing Hub, AI posting hub and publish workflow with the old clients that only they used (27 frontend files). None of it used the ledger. Studio and the public site never called it. The rest of the old app (`/dashboard`, `/login`, old Facebook connect, analytics, branding, ai-unified) is still to do. `docs/MARKETING.md` describes what remains |
| 2026-10-03 | 5 | Publish ledger (`distribution.send`): every post at most once per key, across all 5 publishing paths; only distribution imports the Graph client (7th import rule); last import-rule exception cleared; rollback `PUBLISH_LEDGER=off` |
| 2026-10-03 | 3 | No import cycles left: wrong-way imports replaced by callbacks and data passed in by `app/wiring.py`; content and conversations independent (2 new import rules); every module and function-level import checked by a test, which found and removed an unmounted broken router. Exceptions 4 -> 1 |
| 2026-10-03 | 4 | Worker process (`python -m app.worker`), `RUN_BACKGROUND_LOOPS` flag (API default unchanged; false in deploy/gcp), per-loop heartbeats in `worker_heartbeats`, stale-heartbeat alert in `health_check.sh`; built in parallel with step 3, merged, and fixed so the worker applies the startup wiring |
| 2026-10-03 | 2 | Step 2 closed: core's platform parts held to the platform rule in place by a 4th import rule; their physical move is deferred to step 8 |
| 2026-10-03 | 2 | Meta Graph client moved to `platform.meta_graph` (`config`, `graph`, `publisher`, files moved unchanged with history); 35 files across modules, tests and scripts import it from there; `social` keeps only its publish service and routes |
| 2026-10-03 | 2 | AI gateway moved to `platform.llm` (providers, model failover, json/text, speech-to-text, `default_llm`); the listing prompts stay in `ai_listing` as `ListingLLM` on top of it. 9 modules and 6 scripts use the gateway from the platform. Every kept definition is identical to before (checked by comparing the code); one new test covers the about-suggest endpoint's use of the same client. The `social -> marketing.content` exception is re-labelled to step 5 (it is pack building, not a shared helper) |
| 2026-10-03 | 2 | Media URL helpers moved to `platform.media` (`upload_path`, `display_url`, `public_media`, enhanced-copy names), pinned first by 24 tests; listings and marketing use them from there; photo analysis stays in photoquality. 1 import-rule exception removed |
| 2026-10-03 | 2 | Text helpers moved to `platform.text` (copy guards, INR/sq ft/BHK formatting, Indian mobile numbers, LLM output clean-up), pinned first by 48 tests; 14 modules and 2 scripts import them from there; `onboarding/phone.py` deleted. Note: `money(9_999_999)` gives '₹100 Lakh', pinned as is, to fix separately |
| 2026-10-03 | 2 | Pause switches moved to `platform.controls` (the 3 runners and admin now import them from there): 3 import-rule exceptions removed |
| 2026-10-03 | 1 | Deleted 40 never-imported files, the demo and mock Facebook endpoints, `backend/modules/auth` and 12 debug scripts (14,568 lines); import rules in CI with 8 baseline exceptions |
| 2026-10-03 | 0 | Runner leases for the 4 background loops; production needs its database; one process in `deploy-production.sh`; target and plan written |
