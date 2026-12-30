# Avasetu operator guide

**Set up, release and run the Avasetu platform: architecture, a fresh install, every setting, the connect scripts, the release
process, daily operations, a domain switch, security and common fixes.**

This is the one document to bring the system up from nothing and to ship each new version. Start with **section 0**.

This guide is for operators: the technical people who host Avasetu. Partners and agents have their own guides and never need anything
here. It contains **no secrets**. Every secret lives only in the server's private `deploy/gcp/.env`, and every connect script asks for
secrets with hidden input and never prints them.

Placeholders: `<PROJECT>` (GCP project id), `<ZONE>` (for example `asia-south1-a`), `<VM>` (instance name), `<DOMAIN>` (the public
host name, without `https://`), `<IP>` (the VM's external address). Commands for your PC are PowerShell, run from the repo root.
Commands for the VM are bash, run in `~/app/deploy/gcp` unless noted.

Marks: ✅ in use on the pilot server today. ⚠️ not run as written (derived from the code and the pilot setup); check as you go.

---

## 0. Quick start

### From nothing to live (first install)
Do these in order; each links to its section. Tick them off.

| # | Step | Where | Done when |
|---|---|---|---|
| 1 | Tools on your PC: `gcloud` (logged in), Git, PowerShell; the repo cloned and on branch `main` | 2.0 | `git status` is clean on `main` |
| 2 | Create the VM, a fixed address, the firewall and a daily disk snapshot | 2.1 | `gcloud compute instances list` shows the VM |
| 3 | Point the domain (or use the free `sslip.io` name) | 2.2 | the name resolves to the VM's address |
| 4 | Install Docker on the VM | 2.3 | `sudo docker compose version` prints a version |
| 5 | Write the private `.env` on the VM (minimum settings) | 2.4 | `.env` exists, mode 600 |
| 6 | First deploy | 2.5 | `deploy.ps1` ends with "Healthy" |
| 7 | The first owner account and the owner ids | 2.6 | the owner sees Studio → Admin |
| 8 | Connect Meta, the AI keys and (later) WhatsApp; add the other keys | 2.7 | `keys.ps1 -Verify` shows OK for every key you set |
| 9 | Backups and health checks on cron; a restore test | 2.8 | `restore_test.sh` says "restores cleanly" |
| 10 | Switch on the background loops you want | 2.9 | `python -m app.worker --check` shows them running |
| 11 | Final checks | 2.10 | every line of the checklist passes |

### Every release after that
1. The change is in a pull request against `main`, and its checks are green (section 5.1).
2. Merge it. On your PC: `git checkout main`, `git pull`.
3. `.\deploy\gcp\deploy.ps1 -DryRun`, then `.\deploy\gcp\deploy.ps1` (section 5.2).
4. Run the after-release checks (section 5.3). If something is wrong, roll back (section 5.4).
5. If the release needs a new key or setting (the pull request says so), add it with `keys.ps1` or in `.env` (sections 3 and 4).

---

## 1. Architecture

One Google Cloud VM runs five Docker containers with Docker Compose (`deploy/gcp/docker-compose.yml`):

| Container | Image | Role |
|---|---|---|
| `caddy` | `caddy:2` | The only public service (ports 80 and 443). Automatic HTTPS for `SITE_HOST`. Sends `/api/*`, `/docs`, `/openapi.json` and `/uploads/*` to the backend, `/studio`, `/join` and `/studio-static` to studio, and everything else to the frontend (`deploy/gcp/Caddyfile`). A deploy recreates Caddy only when the Caddyfile changed. |
| `frontend` | built from `frontend/` | Next.js (App Router, standalone output, `next build --webpack`). The public site (agent pages, listings, chat, `/go`, `/news`, `/for-agents`, legal pages). Server-side calls go to `http://backend:8000` (`SITE_API_URL`). |
| `studio` | built from `studio/` | **Studio**, the agents' and owner's phone app (`/studio`, its sign-in `/join`): its own Next.js app since 2026-11-03, so it is built and shipped apart from the site. Runs in the browser and calls `/api` through Caddy; about 40 MB of memory (limit `STUDIO_MEMORY_LIMIT`, default 256m). |
| `backend` | built from `backend/` | FastAPI (Python 3.11, uvicorn) on port 8000. All APIs under `/api/v1`, uploaded and generated media under `/uploads` (Docker volume `uploads`). Serves requests only: the background loops run in `worker`. |
| `worker` | same image as `backend` | `python -m app.worker`: every background loop (table below), in its own process, so restarting the API never interrupts posting or reels. Same `.env` and the same `uploads` volume. |
| `mongo` | `mongo:7` | MongoDB, private to the compose network (no published port). Database `propertyai` by default. Volume `mongo_data`. |

CPU: the site, the API, Mongo and Caddy keep Docker's default weight (1024); the background roles get less (`cpu_shares`: media 128,
newsroom 256, conversations and embedder 512; `<ROLE>_CPU_SHARES` in `.env`), so a reel render never slows the pages Google reads.
After a deploy (2026-12-23): the new site container answers with the pages the last one made (`kept_pages`) while `page_rebuild` makes each
again slowly, so a change to how pages look reaches the main pages at once and the rest over some hours; the workers' heavy loops begin 30
seconds apart (`worker.START_IN_TURN`), what buyers wait on at once; and the register is read again only when something wrote to it.
A weight only matters when the CPU is busy: an idle machine still renders at full speed (docs/plan/seo-system.md, 2026-11-17).

Volumes: `mongo_data` (database), `uploads` (photos, cards, reels, the depth model), `kept_pages` (copies of the site's kept pages; safe to
empty: the pages are made again), `caddy_data` and `caddy_config` (certificates).

### Component diagram

```mermaid
flowchart LR
  buyer["Buyers and agents (phone browser)"] -->|HTTPS| caddy["Caddy: auto-HTTPS, ports 80/443"]
  caddy -->|"/ (public site)"| fe["Next.js frontend"]
  caddy -->|"/studio, /join"| st["Next.js studio"]
  caddy -->|"/api, /uploads"| be["FastAPI backend"]
  fe -->|"server-side API calls"| be
  be --> db[("MongoDB")]
  be --> up[("uploads volume")]
  subgraph loops["worker: background loops"]
    eng["Engage: comment replies"]
    cal["Calendar: scheduled posts"]
    news["Newsroom: news and the MahaRERA register"]
    enr["Project pages and hot projects"]
  end
  loops --> db
  be -->|"Graph API: posts, reels, comments"| meta["Meta: Facebook Page and Instagram"]
  wa["WhatsApp Cloud API"] -->|"signed webhook"| caddy
  be -->|"replies within 24 h"| wa
  be -->|"text and voice AI"| llm["Groq, then OpenRouter fallback"]
  be -->|"reel voiceover"| tts["Google Text-to-Speech"]
  loops -->|"public records, search results"| ext["MahaRERA, Search Console, Serper (Google results), YouTube"]
  meta -->|"fetches images and videos"| caddy
```

### Background loops (in the `worker` container, `backend/app/worker.py`)
Each loop runs under a lease (one copy at a time, even if the API also runs loops with `RUN_BACKGROUND_LOOPS=true`) and writes a
heartbeat; `python -m app.worker --check` and the health check read them. Each loop is idle unless its switch is on, and the posting
loops check the owner's pause switch (Admin → Controls, stored in the `admin_settings` collection) at the start of every cycle.

| Loop | Module | Switch | Interval | Pause switch |
|---|---|---|---|---|
| Comment assistant: reads comments on the Page's and Instagram's recent posts, answers simple ones, queues questions for a person, ignores spam | `modules/engage` | `ENGAGE_ENABLED` | 60 s | Pause comment replies |
| Content calendar: publishes **approved** posts, carousels, sample-home showcases and reels when due (at most 1 per channel per pass, 3 attempts, skips anything more than 48 h late) | `modules/calendar` | `CALENDAR_ENABLED` | 300 s | Pause posting |
| Newsroom: collects property news (publishers, Google News, MahaRERA), drafts and checks posts for owner review, publishes approved items (cap 2 a day), builds a weekly digest on Sunday evening. Each cycle also takes one gentle step of the **MahaRERA register** (`modules/areastats/refresh.py`): sweeps our areas' pincodes, adds projects first seen by number in Google results (`discover.py`, one lookup per step), refreshes completion dates and homes booked, gives every project its `/projects/<slug>` page | `modules/newsroom` | `NEWSROOM_ENABLED` | 3 h | Pause news |
| Project pages and **hot projects**: once a day scores every project (new launch, homes booked lately, news, Search Console, Google results, YouTube; `modules/areastats/hot.py`, `websearch.py`), then a facts round (MahaRERA, place, pictures; no model) for one project every 5 minutes, hot projects first, and the model's reading (web facts, highlights, prices, page text) within a daily budget (`modules/areastats/budget.py`: Gemini at most Rs 50 a day) | `modules/areastats/enrich.py` | `PROJECT_ENRICH_ENABLED` | 1 min poll | none |
| Pictures from above: each area's earliest (from 2017) and latest completed dry-season Sentinel-2 picture, the code checks then Gemini vision judging it strictly-JSON usable/not, kept append-only in `area_pictures`; the owner approves only the first area's first pair in Studio > Admin, after which a picture that passes both goes live by itself (`docs/plan/area-pictures.md` step 3) | `modules/areastats/pictures.py`, `picturesloop.py` | `AREA_FROM_ABOVE` (also needs `COPERNICUS_CLIENT_ID`/`COPERNICUS_CLIENT_SECRET`) | 24 h poll | none |
| Price sheets: two property sites' Pune project pages (housiey.com ~900 first, beyondwalls.com ~1,900 filling the rest) read by code (no model), 2 s apart and only as robots.txt allows; each page's MahaRERA numbers give its price sheet, marked all-inclusive, to the records they name; kept in `price_sheets` | `modules/areastats/sheets.py` | `PRICE_SHEETS` | 10 min (40 pages), each page every 14 days | none |
| Photo sizes: a 640 px `-small.webp` beside each agent listing photo and builder picture on a live page, made when the photo is saved and backfilled by this loop (files only, no network, no model) | `modules/projectphotos/sizes.py` | none (always on) | 6 h (400 copies a cycle, 1 min later while more are left) | none |
| Site from space on project pages: once a day inside enrichment, for pages with their own Google pin, 300+ homes and not finished (our areas first): a median picture a dry month from Sentinel-2, season lines written by Gemini from the pictures and every MahaRERA registration (checked), a month-by-month video, all kept under `uploads/from_above/<regno>/`. Pictures from AWS open data by default (no account; 400 months a day), Copernicus with `SENTINEL_SOURCE=copernicus`. Stops without Gemini, when AWS does not answer, or when every Copernicus account's month is spent; Studio > Admin > Health "Site from above" says why (docs/plan/satellite-view.md, "From AWS open data") | `modules/areastats/fromabove.py`, `earthsearch.py` | on with `PROJECT_ENRICH_ENABLED` (AWS needs no key); with `SENTINEL_SOURCE=copernicus`, only when `COPERNICUS_CLIENT_ID`/`COPERNICUS_CLIENT_SECRET` are set (a second account `COPERNICUS_CLIENT_ID_2`/`_SECRET_2` takes over when the first is spent) | daily, in enrichment | none |
| Each area from space (the 8 areas we cover): the same pass for a square of 4 to 6 km around the area's middle, a median picture a dry month since 2019, Gemini's checked line a season from the area's MahaRERA counts, a video with no ring; two areas a day until all have one, then each season; kept under `uploads/area_space/<slug>/` and the collection `area_from_space`; the last run's summary is the `area_from_space` document in `newsroom_status` (docs/plan/area-pictures.md step 5) | `modules/areastats/areaspace.py` | on with the same source as the project pages (`SENTINEL_SOURCE`) and `PROJECT_ENRICH_ENABLED` | daily, in enrichment | none |
| Esri's sharp past pictures: for every project page with a checked pin and every area showing its ground from space, Esri's public metadata says which Wayback releases hold a different capture at the pin; about one a year over three years is kept as release numbers and dates (no picture stored), and the page draws them from Esri's tiles. Up to 30,000 metadata questions a day (about 500 pages, four at a time), redone monthly; the last run's summary is the `esri_past` document in `newsroom_status` (docs/plan/satellite-view.md) | `modules/areastats/esripast.py` | on with `PROJECT_ENRICH_ENABLED`; no key | daily, in enrichment | none |
| Listing reels: renders walkthrough reels in the background | `modules/reels/listing_reel.py` | on (needs a request) | continuous | none |
| Marketing runs: an agent's campaign from the facts sheet to scheduled posts | `modules/propertyfacts/jobs.py` | on (needs a request) | continuous | none |
| Insights: reads Meta's numbers for every published post at 1 h, 24 h, 72 h and 7 days | `modules/insights/collector.py` | `INSIGHTS_ENABLED` (on) | 15 min | off in dry run |
| Photo scout: once a week per area, finds free-licensed photos on Wikimedia Commons, judges each with Gemini vision (same daily Gemini budget as project pages), and keeps up to 8 per area as suggestions the owner publishes or refuses in Studio → Area photos; also flags agents' own uploads with the same check (never rejects them); nudges agents once a month when an area has under 4 live+suggested photos | `modules/areaphotos/scout.py` | `AREA_PHOTO_SCOUT` | 24 h poll | none |
| Answer gaps: questions the chat could not answer, grouped for the knowledge base | `modules/knowledge/gaps.py` | on | 1 h | none |

No post, carousel or reel goes to Facebook or Instagram without a person's approval (Studio → Content, Newsroom, or Post to Avasetu on
a listing), and no post leaves the server at all while `SOCIAL_DRY_RUN` is true. Comment replies are the one automatic action; they
have their own practice switch (`ENGAGE_DRY_RUN`) and hourly caps.

### The content pipeline
- **Creative** (`modules/creative`): strategist → copywriter → art director → critic. An LLM proposes, rules decide: every field is
  checked (length, hype, phone numbers, prices, predictions, personal names, URLs, any number not in the facts) and replaced by the
  rule-based draft when it fails. Eight card layouts, Instagram 1080x1350, Facebook 1080x1080. Text on cards is Latin script only.
- **Showcase** (`modules/showcase`): nine labelled **sample** homes (Kharadi, Upper Kharadi, Wagholi) rendered as carousels and cards.
  Captions are validated (sample label, disclaimer, no phone, no URL on Instagram) before any send.
- **Reels** (`modules/reels`): 1080x1920 H.264 + AAC, 12 to 17 s, ffmpeg from the `imageio-ffmpeg` wheel (no system package).
  The **AI director** (`director.py`) asks the LLM for 4 beats (short on-screen text plus a spoken line) from the supplied facts only;
  **Google Text-to-Speech** (Chirp 3 HD Indian voices, English, Hindi, Marathi) voices each beat; a **depth model** (Depth Anything V2
  small, ONNX on CPU) gives photos a 2.5D parallax. Without the TTS key or the depth model, reels still render (silent, plain zoom).
  A 16 s reel takes about a minute of CPU, so reels are pre-rendered in the background up to 2 hours before they are due.
- **Calendar** (`modules/calendar`) is the one place that ties these together (`calendar/adapters.py`), plans a weekly rhythm and
  publishes approved rows.
- **Listings** (`modules/ai_listing`, `listings`, `marketing`): the agent types or speaks a listing; the LLM extracts facts (with rule
  checks and a price sanity check); the marketing pack makes cards and captions in English, Hindi and Marathi.
- **Chat and knowledge** (`modules/chat`, `knowledge`): the website chat and the WhatsApp assistant share one engine. Answers come only
  from the listing's facts and a vetted knowledge base; samples are called samples; unknowns are handed to the agent.

### Integrations
| Service | Used for | Configured by |
|---|---|---|
| Meta Graph API (Facebook Page, Instagram Professional account linked to it) | Posts, carousels, reels, reading and answering comments | `meta_connect.ps1` |
| WhatsApp Cloud API | Buyer chats: free replies within 24 h of the buyer's last message, no paid templates | `whatsapp_connect.ps1` |
| Groq (OpenAI-compatible) | Primary text AI (listing extraction, translations, chat, director) and voice notes (Whisper) | `ai_connect.ps1` |
| OpenRouter (free models) | Text AI fallback when Groq fails | `ai_connect.ps1` |
| Google Gemini | Optional extra fallback and optional voice transcription (off on the pilot) | `GEMINI_API_KEY` with `keys.ps1` |
| Google Cloud Text-to-Speech | Reel voiceover | `GOOGLE_TTS_API_KEY` with `keys.ps1` |
| Hugging Face | One-time download of the depth model into the uploads volume | automatic on first reel |
| MahaRERA (public search and project pages) | The project register, project pages, area stats, new-project news | nothing: public, read gently |
| Google Search Console | Which project pages Google shows (hot projects, enrichment order) | `GSC_SA_KEY_B64` with `keys.ps1` |
| Serper.dev (Google results) | Top projects per area, who markets each project, project numbers we lack (hot projects) | `SERPER_API_KEY` with `keys.ps1` |
| YouTube Data API | Videos about hot projects | `YOUTUBE_API_KEY` with `keys.ps1` |
| OpenStreetMap | What is near a project (project pages) | nothing |

---

## 2. Set up from scratch on a fresh GCP VM ⚠️

These steps rebuild what the pilot runs. They were written from the deploy scripts and the pilot's setup, not re-run end to end on a new
project.

### 2.0 Your PC
- **Google Cloud SDK** (`gcloud`), logged in: `gcloud auth login`. Your account needs Compute Admin on the project.
- **Git**, and this repository cloned: `git clone https://github.com/amitsajwan/realestate_ai.git`, then `git checkout main`.
  `main` is the branch that is released; work happens in pull requests against it (section 5).
- **PowerShell** (Windows PowerShell 5.1 or PowerShell 7). Every script in `deploy/gcp/*.ps1` runs from the repo root.
- Nothing else: Docker, Node and Python are needed only on the VM (installed in 2.3) or for local development.

### 2.1 Create the VM, a fixed address and the firewall
```
gcloud config set project <PROJECT>
gcloud compute addresses create <VM>-ip --region <REGION>
gcloud compute instances create <VM> --zone <ZONE> --machine-type e2-medium --image-family debian-12 --image-project debian-cloud --boot-disk-size 30GB --address <VM>-ip --tags web
gcloud compute firewall-rules create allow-web --allow tcp:80,tcp:443 --target-tags web
```
`<REGION>` is the zone without its last letter part (for `asia-south1-a` it is `asia-south1`). Size: at least 4 GB of RAM (the frontend
build needs it; e2-medium has 4 GB) and 30 GB of disk (Docker images, the uploads volume and 14 nightly backups). Reels are CPU-bound, so
more vCPUs make them faster. Add a daily disk snapshot schedule in Compute Engine → Snapshots (the pilot keeps 7 days).

### 2.2 Point the domain
Create a DNS **A record** for `<DOMAIN>` pointing at the reserved `<IP>`. Without a domain, use the free `sslip.io` name
`<IP with dots replaced by dashes>.sslip.io` (the pilot does this). Caddy gets the HTTPS certificate by itself on first start, so ports 80
and 443 must be open and the name must already resolve.

### 2.3 Install Docker on the VM
```
gcloud compute ssh <VM> --zone <ZONE> --project <PROJECT>
curl -fsSL https://get.docker.com | sudo sh
sudo docker compose version
mkdir -p ~/app/deploy/gcp
```

### 2.4 Write the private `.env` on the VM
Create `~/app/deploy/gcp/.env` with an editor on the VM (never on your PC, never in git), then `chmod 600 .env`. Minimum to start:
```
SITE_HOST=<DOMAIN>
MONGO_PASSWORD=<random, for example the output of: openssl rand -hex 24>
JWT_SECRET_KEY=<random, for example the output of: openssl rand -hex 32>
JOIN_MODE=invite
PUBLIC_MEDIA_BASE_URL=https://<DOMAIN>
SOCIAL_DRY_RUN=true
```
`MONGO_PASSWORD` only takes effect the first time the `mongo_data` volume is created (see section 6.5 to change it later). Set
`JWT_SECRET_KEY` before the first agent signs in: changing it later signs everyone out. Section 3 lists every other setting.

### 2.5 First deploy (from your PC)
```
.\deploy\gcp\deploy.ps1 -Project <PROJECT> -Zone <ZONE> -Instance <VM> -HealthUrl https://<DOMAIN>/api/v1/health -DryRun
.\deploy\gcp\deploy.ps1 -Project <PROJECT> -Zone <ZONE> -Instance <VM> -HealthUrl https://<DOMAIN>/api/v1/health -ContactEmail <contact address>
```
The first build takes a long time (no Docker cache). `-ContactEmail` sets the address shown on `/privacy`, `/terms` and `/data-deletion`.

### 2.6 The first owner account
1. Issue an invite for the owner's mobile: `.\deploy\gcp\invite.ps1 -Phone <10-digit mobile> -Label "Owner" -Project <PROJECT> -Zone <ZONE> -Instance <VM>`.
2. The owner opens `https://<DOMAIN>/join`, enters the mobile number and the code, and creates his page ("Tell us about you").
3. Find his user id and his agent id on the VM (replace the number; the phone is stored as `+91` plus 10 digits):
   ```
   sudo docker compose exec -T mongo sh -c 'mongosh --quiet -u "$MONGO_INITDB_ROOT_USERNAME" -p "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin propertyai --eval "printjson(db.users.findOne({phone: \"+91XXXXXXXXXX\"}, {_id: 1}))"'
   ```
   The id is the hex string inside `ObjectId("...")`. His page's `agent_id` is in `agent_public_profiles` (`findOne({slug: "<his slug>"}, {agent_id: 1, slug: 1})`).
4. Add to `.env`: `CONCIERGE_OWNER_IDS=<user id>` (Admin and Agents tabs), `NEWSROOM_OWNER_IDS=<user id>` (approve news),
   `CALENDAR_OWNER_IDS=<user id>` (approve scheduled posts), `INTEREST_OWNER_AGENT_ID=<agent id>` (receives interest in samples,
   guides and Page-level posts) and `ENGAGE_OWNER_AGENT_ID=<agent id>`. Then `sudo docker compose up -d backend worker`.
5. The platform's own public page is the profile with slug `avasetu` (`INTEREST_OWNER_SLUG`). The pilot renamed the owner's page with
   `backend/scripts/make_official_page.py`; that script has the pilot owner's old slug written in, so adapt it before using it elsewhere.

**Partners** get the same treatment: add their user ids (comma separated) to `CONCIERGE_OWNER_IDS`, and to `NEWSROOM_OWNER_IDS` and
`CALENDAR_OWNER_IDS` if they approve content. Superusers (`is_superuser` on the user) are always owners; prefer the id lists, which are
visible and easy to undo.

### 2.7 Connect the services
Run the connect scripts (section 4) for Meta, the AI keys and, when ready, WhatsApp.
Then add the other service keys (Google voice, Search Console, Serper, YouTube) with `keys.ps1` (section 4) and check them all:
```
.\deploy\gcp\keys.ps1            # shows every key as set (last 4 characters) or EMPTY; add or replace one, typed hidden
.\deploy\gcp\keys.ps1 -Verify    # checks every key that is set against its service, on the VM
```

### 2.8 Backups and health checks
```
.\deploy\gcp\install_backup_cron.ps1 -Project <PROJECT> -Zone <ZONE> -Instance <VM>
.\deploy\gcp\install_health_cron.ps1 -Project <PROJECT> -Zone <ZONE> -Instance <VM>
```
Then the weekly restart, `.\deploy\gcp\install_restart_cron.ps1`: on Sunday night (04:00 IST Monday) every process starts
fresh with no gap for visitors (`nightly_restart.sh`, the same swap a deploy does; what each restart did is in `~/restart.log` on
the VM). It was daily until 2026-12-04; the site also restarts by itself at its memory limit.
On the VM, prove a backup restores: `bash restore_test.sh` ("restores cleanly" is a pass).

### 2.9 Switch on the background loops
Add the switches you want to `.env` (section 3; the pilot's values are in "Example" below), then `sudo docker compose up -d backend worker`.
A safe order: `NEWSROOM_ENABLED=true` (fills the MahaRERA register over about 10 days) and `PROJECT_ENRICH_ENABLED=true` first, both
of which publish nothing; then `CALENDAR_ENABLED` and `ENGAGE_ENABLED` with their dry-run switches still true; real posting
(`SOCIAL_DRY_RUN=false`) only after a first test post works (`docs/META_SETUP.md` G).

### 2.10 Final checks
| Check | How | Pass |
|---|---|---|
| Site | open `https://<DOMAIN>/` and `https://<DOMAIN>/projects` on a phone | pages load over https |
| API | `https://<DOMAIN>/api/v1/health` | says "healthy" |
| Containers | on the VM: `sudo docker compose ps` | mongo, backend, worker, frontend, studio, caddy all running |
| Loops | on the VM: `sudo docker compose exec -T backend python -m app.worker --check` (add `--register` for the MahaRERA register and enrichment lines: it reads the whole register, ~280 MB, so the 15-minute health check never asks for them) | every enabled loop is fresh, exit 0 |
| Keys | `.\deploy\gcp\keys.ps1 -Verify` | OK for every key you set |
| Health | on the VM: `bash health_check.sh --verbose` | no FAIL line |
| Backups | on the VM: `bash restore_test.sh` | "restores cleanly" |
| Owner | sign in as the owner on `/join` | Studio shows Admin and Agents |
| Admin → Health | in Studio | every service you connected is green |

### Example: the current pilot values
For reference only; use your own values for any other install. Project `trader-502012`, zone `asia-south1-a`, instance `pune-property`,
app folder `~/app`, public address `https://34-180-39-243.sslip.io` (an sslip.io name, no domain bought yet). These are the defaults
written into the scripts in `deploy/gcp/`, which is why the pilot's operator can run them without parameters. The scripts also carry the
pilot's Meta App ID and Page ID as defaults (`-AppId`, `-PageId`); pass your own for another Meta app.

The pilot's switches (7 Oct 2026, from `docs/MARKETING.md` §7): `SOCIAL_DRY_RUN=false` (real posts), `CALENDAR_ENABLED=true`,
`ENGAGE_ENABLED=true` with `ENGAGE_DRY_RUN=false`, `NEWSROOM_ENABLED=true`, `PROJECT_ENRICH_ENABLED=on`; `META_*`,
`PUBLIC_MEDIA_BASE_URL` and `GOOGLE_TTS_API_KEY` set. Check the live state with `keys.ps1 -List` and Studio → Admin → Health.

---

## 3. Settings (environment variables)

All backend settings go in `~/app/deploy/gcp/.env` on the VM; Compose passes the whole file to the backend and the worker
(`env_file`). After a change: `sudo docker compose up -d backend worker`. Settings marked **build** are baked into the frontend at build time: change them, then redeploy.
"Switch" values count as on for `1`, `true`, `yes` or `on`. The three **dry-run** settings are safe by default: only an explicit
`false` (or `0`, `no`, `off`) turns real sending on.

### Core
| Variable | Default | What it does |
|---|---|---|
| `SITE_HOST` | none (required) | The public host name. Caddy serves and certifies it; `PUBLIC_SITE_URL` and the frontend's `NEXT_PUBLIC_SITE_URL` follow it. |
| `NEXT_PUBLIC_GOOGLE_SITE_VERIFICATION` | empty | Google Search Console's "HTML tag" code (only the `content="..."` value). Read at build time, so redeploy after setting it. Not needed if the domain is verified with a DNS TXT record. |
| `SEO_PAGE_REVIEW` | on | The daily page check (`seo/review.py`): up to 20 live project pages against their sources, reports only. `off` stops it. It needs `PUBLIC_SITE_URL` to be an https address, and its model calls come out of the enrichment budget. |
| `INDEXNOW_KEY` | empty (off) | Turns on IndexNow: the worker's `seo` loop tells Bing and other engines about new and changed pages within 30 minutes (docs/plan/seo.md). Any 8 to 128 letters, digits or dashes, e.g. `openssl rand -hex 16`; served at `/indexnow-key.txt`. Restart the backend and worker after setting it. |
| `PAGE_REBUILD` | on (with an https `PUBLIC_SITE_URL`) | The newsroom worker's `page_rebuild` loop (`seo/rebuild.py`): the site keeps every page a day, and this remakes a page when its sitemap date moves, it enters or leaves the sitemap, a new site container starts, and nightly. `off` stops it; pages then change only when their day runs out. |
| `SITE_INTERNAL_TOKEN` | empty | A shared secret for the site's `/internal/*` endpoints (remake pages), read by the frontend and the newsroom worker from `.env`. Caddy already answers those 404 from outside; set it (e.g. `openssl rand -hex 24`) for a second gate. Restart frontend and newsroom after setting it. |
| `FRONTEND_MEMORY_LIMIT`, `FRONTEND_HEAP_MB` | `1536m`, `1024` | The site container's memory limit and Node's heap inside it. Kept pages live in its memory, so it is no longer restarted nightly. **Not yet measured**: after a week, run `sudo docker stats --no-stream` and `free -m` on the VM and set the limit about 1.5x the site's steady use. `health_check.sh` alerts when the site restarted (and says if it was killed for memory). |
| `CONVERSATIONS_MEMORY_LIMIT` | `768m` | The conversations role's memory limit (was 512m: killed twice for memory on 2026-12-05). The chat's tools read the shared register (~280 MB) on top of ~130 MB of code; a new read now lets the old one go first, so only one copy is alive. |
| `FRONTEND_PAGE_CACHE_MB` | `6144` | A ceiling on the disk the site's kept pages take (`.next/server/app` and the data cache, in the container's own layer). Every 10 minutes the site measures them and, past the ceiling, removes the oldest down to 85% of it; a removed page is made again on its next visit. Added 2026-12-05 after they took 6.3 GB in 12 hours and the disk to 92%. The server disk is also a Health row: 80% rings the owner's phones, 90% is red; `health_check.sh` logs from 80%. |
| `FRONTEND_KEPT_PAGES_DIR`, `FRONTEND_KEPT_PAGES_MB` | `/kept`, `1024` | A copy of every kept page (about 150 KB each) on the `kept_pages` volume, and the scripts of the last 30 days' releases, so a release of the site does not start with no pages (`frontend/cache-handler.js`, `start.js`). Past the MB the oldest copies go. To have every page made by the new release at once (a fault every page shows): set `FRONTEND_KEPT_PAGES_DIR=` (empty) and deploy the site again; the CPU then works for hours, as it did before 2026-12-23. |
| (image tags) | | Not in `.env` since 2026-12-21: which commit each app runs is `deploy/gcp/images.tags` (`IMAGE_TAG` the backend and worker roles, `FRONTEND_TAG` the site, `STUDIO_TAG` Studio, `DEPLOYED_SHA` the commit last deployed), which `vm_update.sh` writes into `docker-compose.override.yml`. Kept out of `.env` because the backend's services load all of `.env`: a tag there would restart them on every site or Studio deploy. Each app is kept when its code is unchanged (label `avasetu.source`) and rolled back on its own. Written by the deploy; don't edit them by hand. |
| `COMMUNITY_ARTICLES_ENABLED`, `COMMUNITY_ARTICLES_PER_DAY` | off, `3` | The neighbourhood article bot: finds the named neighbourhoods in each area weekly and writes facts-only pages at `/localities/<area>/<neighbourhood>`, a few a day (docs/plan/seo.md). Needs an AI provider. Restart the worker after changing. |
| `MONGO_PASSWORD` | none (required) | Password of the `app` root user, used by Compose to build `MONGODB_URL`. Applies only when the database volume is first created. |
| `MONGODB_URL` | set by Compose | Do not set by hand on the VM. |
| `DATABASE_NAME` | `propertyai` | Database name (also used by `backup.sh` and `restore_test.sh`). |
| `ENVIRONMENT`, `DEBUG` | set by Compose: `production`, `false` | Production hides `/docs` and uses strict CORS. |
| `JWT_SECRET_KEY` | a placeholder | **Set a long random value.** Signs every login. The placeholder is not rejected at start-up, so check it is set. Changing it signs everyone out. |
| `JOIN_MODE` | `otp` | `invite` for the pilot: only invited numbers can sign in, with a one-time code sent on WhatsApp (template `login_code_v1`) or their personal 6-digit invite code. `otp` is for development (code printed in the log). |
| `JOIN_TOKEN_DAYS` | `30` | How long an agent stays signed in. |
| `CORS_ORIGINS` | built-in list | Extra allowed origins, comma separated. Not needed when the site and API share one host (the normal setup). |
| `UPLOAD_DIRECTORY` | `uploads` | Where media is stored inside the container (the `uploads` volume). `UPLOADS_DIR` is the same for the showcase module; leave both unset. |
| `LOG_LEVEL`, `ENABLE_JSON_LOGGING` | `INFO`, `false` | Backend logging. |

### Site and brand
| Variable | Default | What it does |
|---|---|---|
| `PUBLIC_SITE_URL` | `https://${SITE_HOST}` (Compose) | The site in captions, footers, invite messages and links. Set only to override `SITE_HOST`. |
| `PUBLIC_MEDIA_BASE_URL` | empty | Public **https** base for images and videos Meta must fetch (`<base>/uploads/...`). Normally `https://<DOMAIN>`. Instagram posting fails without it. |
| `NEXT_PUBLIC_BUSINESS_NAME` (build) | `Avasetu` | Brand name in the frontend. |
| `NEXT_PUBLIC_CONTACT_EMAIL` (build) | empty | Contact on the legal pages, shown to anyone. Use `hello@avasetu.in`, never a personal address. The automatic deploy takes it from the GitHub repository variable of the same name (images.yml); `deploy.ps1 -ContactEmail` writes it for a deploy by hand. |
| `NEXT_PUBLIC_CONTACT_WHATSAPP` (build) | empty | Contact WhatsApp on the legal pages. |
| `NEXT_PUBLIC_WHATSAPP_NUMBER` (build) | empty | Digits of the public WhatsApp number. Shows the "Chat on WhatsApp" button when set; the backend chat also uses it (see `WHATSAPP_PUBLIC_NUMBER`). Keep empty while on Meta's test number. |
| `NEXT_PUBLIC_PROJECT_CALL_NUMBER` (build) | empty | The Indian mobile the project pages' Call button rings (hero and phone bar). Empty = no Call button. Set it as a GitHub repository variable; the next image build bakes it in. |
| `NEXT_PUBLIC_FACEBOOK_URL`, `NEXT_PUBLIC_INSTAGRAM_URL` | empty | Profile links used by the backend. The frontend reads the same names, but Compose does not pass them to the frontend build today. |
| `HUB_FACEBOOK_URL`, `HUB_INSTAGRAM_URL` | empty | Profile links on the `/go` link-in-bio page. |
| `INTEREST_OWNER_SLUG` | `avasetu` | Slug of the platform's own page; its agent receives interest in samples and guides when `INTEREST_OWNER_AGENT_ID` is unset. |
| `INTEREST_OWNER_AGENT_ID` | empty | Agent id of the platform owner's page (see 2.6). Also the default owner for news hub items, calendar and WhatsApp. |
| `ALLOWED_CITIES` | `pune,pimpri,chinchwad,pcmc` | Region: comma-separated words a listing's city must contain. `*` allows anywhere. |

### Meta (Facebook Page and Instagram)
| Variable | Default | What it does |
|---|---|---|
| `META_PAGE_ID` | empty | The Facebook Page id. |
| `META_PAGE_ACCESS_TOKEN` | empty | **Secret.** Page token (does not expire when made from a long-lived user token). Written by `meta_connect.ps1`. |
| `META_IG_BUSINESS_ID` | empty | The Instagram Professional account linked to the Page. Turns Instagram posting and Instagram comment replies on. |
| `META_GRAPH_VERSION` | `v23.0` | Graph API version (any `vNN.N`). |
| `SOCIAL_DRY_RUN` | `true` | **Global** practice switch for every Facebook and Instagram publish (agents' listings, calendar, showcase, reels, news). True = fake `dryrun_...` ids, no network. |

### WhatsApp
| Variable | Default | What it does |
|---|---|---|
| `WHATSAPP_ENABLED` | off | Until on, the webhook answers 200 and does nothing. |
| `WHATSAPP_DRY_RUN` | `true` | Replies are worked out and stored (Studio shows "Test mode, not sent") but not sent. |
| `WHATSAPP_PHONE_NUMBER_ID` | empty | Phone number ID of the platform number (a long id, not the phone number). |
| `WHATSAPP_ACCESS_TOKEN` | empty | **Secret.** System User token with `whatsapp_business_messaging` (and `whatsapp_business_management`). |
| `WHATSAPP_APP_SECRET` | empty | **Secret.** Meta app secret; every webhook POST is checked against `X-Hub-Signature-256`. Missing = every POST gets 403. |
| `WHATSAPP_VERIFY_TOKEN` | empty | **Secret.** Random value pasted into Meta's webhook settings. |
| `WHATSAPP_OWNER_AGENT_ID` | falls back to `INTEREST_OWNER_AGENT_ID`, then `ENGAGE_OWNER_AGENT_ID` | Receives chats that name no agent. |
| `LEAD_CLOCK` | `shadow` | The lead response clock (`lead_clock` loop, docs/plan/lead-response.md). `shadow` = every lead is timed and each reminder, owner alert and reassignment is written on its timeline as "would have", nobody is told and nothing moves; `on` = they happen; `off` = no clock. The follow-up times people set on a lead ring in every mode (the loop always runs). Agree the rules with the agents before `on`. |
| `LEAD_CLOCK_WHATSAPP` | `true` | With `LEAD_CLOCK=on`, hot and warm leads also reach their agent, and every escalation the owner, on WhatsApp from our number (free inside 24 h, else the `lead_passed_v2` card: a few paise each from the Meta prepaid balance). `false` = push and Studio only. |
| `LEAD_CLOCK_ROUND_ROBIN` | `false` | `true` = a lead taken back from an agent goes on to the next available verified agent covering its area. Off: it comes back to the owner. |
| `LEAD_CLOCK_MOVE_OWNER_LEADS` | `false` | `true` = a lead the owner holds is passed to the next agent covering its area when its time runs out. Off: the owner is told again. |
| `LEAD_AUTO_FOLLOWUP` | `false` | `true` = website form and website chat leads of `WHATSAPP_OWNER_AGENT_ID` nobody contacted get the approved follow-up template 2 minutes after they come in (once per lead, paid utility message; `lead_followups` loop). The 2-hour waiting alerts run either way. |
| `WHATSAPP_ALERTS` | `false` | `true` = buyers who sent `ALERT <place> [n BHK]` on WhatsApp get that place's newly registered projects once a week, 10:00-20:00 IST, only when there is something new (`whatsapp_alerts` loop). Inside the 24 h window a plain message; outside it the MARKETING template `new_launch_alert_v1`, which must be approved first. Signing up (and `ALERT OFF`) works either way. |
| `LISTING_DAILY_PICKS` | `0` | 1-5 = each day (09:00-18:00 IST) the best live listing not marketed in 60 days gets a marketing run, and its posts go into the calendar **approved** ("approved by daily listing pick"), one listing at a time, up to this many a day, only while fewer than 3 days of Instagram campaign slots are waiting (`listing_daily` loop, newsroom role). A run that stops to ask the agent questions is cancelled after 12 h. `0` = off. |
| `BUYER_MIND` | `false` | `true` = the buyer mind (docs/plan/buyer-mind.md) writes a Lead Brief for every open lead that came in or whose buyer wrote since its last brief, up to 6 per `lead_followups` cycle (several model calls each). Off, the lead page's "Think about this lead" button still works, once per 2 minutes a lead. `BUYER_MIND_EFFORT` (low/medium/high, default medium) and `BUYER_MIND_ROUNDS` (default 6) tune it. Nothing is ever sent by it. |
| `GEOIP_REFRESH` | `false` (`true` in deploy/gcp/docker-compose.yml) | `true` = the `geoip` loop (newsroom role) downloads DB-IP's free city and network files into `uploads/geoip` when missing or over 35 days old. Studio > Results then shows each visitor's approximate area and network, and visits from cloud networks count as robots. Off = no area or network, nothing else changes. `GEOIP_DIR` moves the folder. |
| `AREA_PHOTO_SCOUT` | `false` | `true` = the photo scout loop (newsroom role, `modules/areaphotos/scout.py`) looks for free-licensed Commons photos of each area, judges them with Gemini vision and suggests up to 8 per area in Studio → Area photos; off = no Commons calls, no extra Gemini spend, Studio shows only what agents upload by hand. Spends from the same daily Gemini rupee cap as project pages (`ENRICH_GEMINI_INR_PER_DAY`); never publishes anything itself. |
| `WHATSAPP_NUMBER_AGENTS` | `{}` | JSON map `{"<phone number id>": "<agent id>"}` for agents' own numbers (coexistence, later). |
| `WHATSAPP_GRAPH_VERSION` | `v23.0` | Graph API version. |
| `WHATSAPP_REPLY_WAIT_S` | `30` (0 to 300) | How long a buyer must be quiet before we reply; their messages are answered together (90 seconds from the first at most). `0` answers each at once. |
| `WHATSAPP_PUBLIC_NUMBER` | falls back to `NEXT_PUBLIC_WHATSAPP_NUMBER` | Number the website chat offers for "Continue on WhatsApp". Empty = never offered. |

### AI (text and voice notes)
| Variable | Default | What it does |
|---|---|---|
| `AI_LLM_BASE_URL` | `https://api.groq.com/openai/v1` | Primary OpenAI-compatible provider. |
| `AI_LLM_API_KEY` | empty (falls back to `GROQ_API_KEY`) | **Secret.** Primary key. With no key at all the app runs rule-only and Health shows AI red. |
| `AI_LISTING_LLM_MODEL` | `openai/gpt-oss-120b` | Model id, or several comma separated (tried in order). |
| `AI_LLM_FALLBACK_BASE_URL`, `AI_LLM_FALLBACK_API_KEY` | empty | Second text provider. Used only when both are set. Not set in production since 2026-11-02 (it pointed at OpenRouter; `AI_OPENROUTER_TEXT` is off too). `OPENROUTER_API_KEYS` stays: photo and brochure reading uses it. The key is a **secret**. |
| `AI_LLM_PROVIDER_FALLBACK_MODEL` | `openai/gpt-oss-120b` | Model list for the second provider. |
| `AI_LLM_FALLBACK` | `on` | `off` disables the Gemini backup. |
| `GEMINI_API_KEY` | empty | **Secret.** Optional Gemini backup (used only when set and `AI_LLM_FALLBACK` is not off). |
| `AI_LLM_FALLBACK_MODEL` | `gemini-2.5-flash,gemini-2.5-flash-lite` | Gemini backup models. |
| `AI_STT_PROVIDER` | Groq Whisper | `gemini` switches voice-note transcription to Gemini. |
| `AI_STT_BASE_URL`, `AI_STT_API_KEY` | Groq URL; the primary key | Voice-note provider and key (**secret**). |
| `AI_LISTING_STT_MODEL`, `AI_GEMINI_STT_MODEL` | `whisper-large-v3`, `gemini-3.5-flash` | Transcription models. |
| `VOICE_LISTINGS_ENABLED` | off | Allows voice listings on the API. The Studio button also needs a frontend flag, so it stays hidden. |
| `MARKETING_POLISH` | off | LLM polish of marketing captions (spends AI calls; guarded against new facts). |

### Voice and reels
| Variable | Default | What it does |
|---|---|---|
| `GOOGLE_TTS_API_KEY` | empty | **Secret.** Google Cloud Text-to-Speech key (restrict it to that API). Without it, reels have no voice. |
| `REEL_VOICE_EN`, `REEL_VOICE_HI`, `REEL_VOICE_MR` | `en-IN-`, `hi-IN-`, `mr-IN-Chirp3-HD-Aoede` | Voice per language. |
| `REEL_DEPTH_MODEL` | `<uploads>/models/depth-anything-v2-small.onnx` | Depth model path; downloaded once from Hugging Face if missing. |
| `REEL_PARALLAX` | `on` | `off` uses a plain zoom instead of the depth effect. |

### Newsroom
| Variable | Default | What it does |
|---|---|---|
| `NEWSROOM_ENABLED` | off | Starts the news loop. |
| `NEWSROOM_INTERVAL_SECONDS` | `10800` (minimum 60) | Time between cycles. |
| `NEWSROOM_DAILY_CAP` | `2` | Most news items published per day. |
| `NEWSROOM_SOURCES` | `publishers,google_news,maharera` | Sources to collect from. |
| `NEWSROOM_READ_ARTICLES` | off | Fetch the article page when a source gives only a headline. |
| `NEWSROOM_OWNER_IDS` | empty (superusers only) | User ids allowed to review and approve news. |

### Content calendar
| Variable | Default | What it does |
|---|---|---|
| `CALENDAR_ENABLED` | off | Starts the publishing loop. |
| `CALENDAR_INTERVAL_SECONDS` | `300` (minimum 30) | Time between passes. |
| `CALENDAR_STALE_HOURS` | `48` | A post this late is skipped, never burst out after an outage. |
| `CALENDAR_OWNER_IDS` | empty (superusers only) | User ids allowed to approve and skip scheduled posts. |
| `CALENDAR_PACE_MINUTES` | `0` | Testing pace: an approved post goes out this many minutes after the channel's previous post instead of on its planned day. `0` = the plan's days. |
| `CALENDAR_POST_NOW_GAP_MINUTES` | `10` | A "post now" goes out at least this many minutes after the channel's previous post. |
| `CALENDAR_DAILY_REELS`, `CALENDAR_DAILY_REELS_PER_DAY` | off, `2` (1 to 3) | Plans daily reels on their own. |
| `CALENDAR_FB_CAROUSEL_AS_REEL` | on | On Facebook a carousel goes out as a reel. |
| `CALENDAR_REEL_LINK_COMMENT` | on | Adds the link as the first comment under a reel. |
| `PUBLISH_LEDGER` | on | Records every publish once, so a retry never posts twice. Leave on. |

### Comment assistant (engage)
| Variable | Default | What it does |
|---|---|---|
| `ENGAGE_ENABLED` | off | Starts the comment loop (needs `META_PAGE_ID` and the Page token). |
| `ENGAGE_DRY_RUN` | `true` | Replies are recorded, not posted. |
| `ENGAGE_INTERVAL_SECONDS` | `60` (minimum 20) | Time between passes. |
| `ENGAGE_OWNER_AGENT_ID` | empty | Who sees comments on Page-level posts that belong to no listing. |
| `ENGAGE_LANDING_URL` | `PUBLIC_SITE_URL` | Where general "interested" comments are sent. |
| `ENGAGE_INSTAGRAM_ENABLED` | on when `META_IG_BUSINESS_ID` is set | `false` keeps Instagram replies off while Facebook stays on. |
| `ENGAGE_PRIVATE_REPLY` | off | Also sends the commenter a private reply (Meta's one private message per comment). |

### Messenger and Instagram direct messages
Steps: `docs/MESSENGER_SETUP.md`. Same Meta app and Page token as posting.

| Variable | Default | What it does |
|---|---|---|
| `MESSENGER_ENABLED` | off | Until on, the webhook answers 200 and does nothing. |
| `MESSENGER_DRY_RUN` | `true` | Replies are worked out and stored, not sent. |
| `MESSENGER_VERIFY_TOKEN` | empty | **Secret.** Pasted into Meta's webhook settings. |
| `MESSENGER_APP_SECRET` | falls back to `WHATSAPP_APP_SECRET` | **Secret.** Every webhook POST is signature-checked. |
| `MESSENGER_OWNER_AGENT_ID` | falls back to the WhatsApp, interest, engage owner | Receives chats that name no agent. |
| `MESSENGER_HUMAN_PAUSE_HOURS` | `12` (0 to 168) | After a person answers from the Page inbox, the assistant stays quiet in that chat this long. |
| `MESSENGER_REPLY_WAIT_S` | falls back to `WHATSAPP_REPLY_WAIT_S`, `30` (0 to 300) | How long a buyer must be quiet before we reply; their messages are answered together. `0` answers each at once. |
| `MESSENGER_GRAPH_VERSION` | `v23.0` | Graph API version. |

### Project pages and hot projects
| Variable | Default | What it does |
|---|---|---|
| `PROJECT_ENRICH_ENABLED` | off | Starts the project-page loop: the daily hot-projects score and page text for one project every interval. Publishes nothing to social media. |
| `PROJECT_ENRICH_EVERY_MINUTES` | `5` (minimum 1) | One project's facts round per interval: MahaRERA (the register's own read when under 30 days old), place, pictures; its reading too when the budget has room (campaign requests go at once). |
| `PROJECT_READ_EVERY_MINUTES` | `10` | One project whose reading was put off (no model, or the day's budget spent), premium first, when the budget has room. |
| `PROJECT_WIDER_PER_DAY` | `60` | First reads a day of pages outside our areas; they stop by themselves at 500 Serper searches left |
| `ENRICH_GEMINI_INR_PER_DAY` | `50` | Rupees a day the enrichment may spend on Gemini (needs `GEMINI_API_KEY`), metered from each answer's tokens; half is kept for campaigns, hot projects, pages Google shows and Upper Kharadi / Kharadi / Wagholi. Chat uses the same key and is not counted here: keep a budget alert on the key in Google Cloud. |
| `ENRICH_FREE_CALLS_PER_DAY` | `400` | Calls a day the enrichment may make to the free tiers (Groq, GitHub Models, SambaNova, Cloudflare). |
| `AREA_FROM_ABOVE` | off | Starts the pictures-from-above loop (`modules/areastats/picturesloop.py`): each area's earliest and latest Sentinel-2 picture, judged by the code checks and Gemini vision. Also off without both `COPERNICUS_CLIENT_ID` and `COPERNICUS_CLIENT_SECRET` set. Shares the enrichment's Gemini budget above (a handful of calls a year; see docs/plan/area-pictures.md). |
| `SENTINEL_SOURCE` | `aws` | Where the site-from-above and area-from-space passes get their Sentinel-2 months: `aws` (AWS open data, no account, `areastats/earthsearch.py`) or `copernicus` (the `COPERNICUS_CLIENT_ID` accounts). Changing it remakes every timeline once from the new source (docs/plan/satellite-view.md, "From AWS open data"). |
| `PRICE_SHEETS` | on | The price-sheets loop (`modules/areastats/sheets.py`). `false` stops it; prices already read stay until they lapse (45 days). |
| `USD_INR` | `88` | The rate the Gemini meter prices tokens at. |
| `GSC_SA_KEY_B64` | empty | **Secret.** Search Console service-account key file, base64 (set it with `keys.ps1`, which reads the file). Add the account's e-mail in Search Console as a Restricted user. |
| `GSC_SITE` | `sc-domain:avasetu.in` | The Search Console property. |
| `SERPER_API_KEY` | empty | **Secret.** Google results through Serper.dev (about 20 searches a day; 2,500 free, then about $50 per 50,000). Off without it. Google's own search API is closed to new customers. |
| `YOUTUBE_API_KEY` | empty | **Secret.** YouTube Data API key: videos about the hottest projects (20 searches a day of the free 10,000-unit quota). Off without it. |

### Neighbourhood research (`modules/neighbourhood`, newsroom worker role)
| Variable | Default | What it does |
|---|---|---|
| `NEIGHBOURHOOD_ENABLED` | on | Runs the research loop once an hour: each researcher (commute, schools, rent, profile, being built, jobs) for the places whose data is due, at most `NEIGHBOURHOOD_PLACES_PER_CYCLE` places each. Reads only; publishes nothing. |
| `NEIGHBOURHOOD_PLACES_PER_CYCLE` | `10` | Places one researcher handles per cycle, so a cycle stays short. |
| `NEIGHBOURHOOD_ROUTES` | on when `GOOGLE_MAPS_API_KEY` is set | Drive times with Google's Routes API (computeRouteMatrix, typical traffic). **The key must have the Routes API allowed**: on 2026-11-28 it answered 403 PERMISSION_DENIED, so no drive times are measured until it is enabled for the key in Google Cloud. |
| `NEIGHBOURHOOD_ROUTE_ELEMENTS_PER_MONTH` | `2000` | Route reads a month at most (counted in `area_research` under `commute_budget|YYYY-MM`). A place costs 20 (5 hubs x 9 am and 6 pm x Google's low and high), so about 100 places a month; at the traffic-aware price (about $15 per 1,000 after the free 1,000) this is about Rs 1,000-1,300 a month. Over the cap, places wait for next month and pages keep the last times. |
| `NEIGHBOURHOOD_SCHOOLS`, `NEIGHBOURHOOD_RENT` | on | The schools and rent researchers (see docs/plan/pune-intelligence.md). |
### Neighbourhood research: schools and rent (docs/plan/pune-intelligence.md B)
| Variable | Default | What it does |
|---|---|---|
| `NEIGHBOURHOOD_SCHOOLS` | on | The schools researcher: CBSE (SARAS) and CISCE lists for Pune district every 90 days, each school placed on Google Maps (needs `GOOGLE_MAPS_API_KEY`; without it only CISCE's own positions are shown). Runs every 6 hours until every school is placed, then makes no outside call until a list or a position is due. |
| `NEIGHBOURHOOD_SCHOOL_GEOCODES_PER_RUN` | `300` | Google Places calls a schools run (Text Search to place a school, Place Details to re-read a position after 30 days as Google's terms ask). About 500 schools: the first fill is about $16 once, re-reads about $3 a month. |
| `NEIGHBOURHOOD_SCHOOL_DETAILS_PER_RUN` | `100` | CBSE details pages read a run, one per school, for its pincode (read once per school). |
| `NEIGHBOURHOOD_RENT` | on | The rent researcher: asked rent per place from MagicBricks, NoBroker and Square Yards (and our agents' rent listings) every 30 days, at most `NEIGHBOURHOOD_PLACES_PER_CYCLE` places an hour. |
| `NEIGHBOURHOOD_RENT_SEARCHES_PER_RUN` | `10` | Serper searches an hour the rent researcher may spend finding a portal's page for a place whose address it cannot guess (uses `SERPER_API_KEY`; each found address is kept, so a place costs one search at most once). |

### Photo quality
| Variable | Default | What it does |
|---|---|---|
| `PHOTO_QUALITY` | on | Scores each uploaded photo and writes an enhanced copy beside it (the original is never changed). `off` skips it. |
| `AI_VISION_REVIEW` | on | Asks a vision model to review and tag photos (room order for walkthroughs). `off` keeps the rule checks only. |
| `AI_VISION_BASE_URL`, `AI_VISION_API_KEY`, `AI_VISION_MODEL` | the text AI's URL and key; `qwen/qwen3.8-27b` | Vision provider (**the key is a secret**). |
| `AI_VISION_FALLBACK_BASE_URL`, `AI_VISION_FALLBACK_API_KEY`, `AI_VISION_FALLBACK_MODEL` | the text AI fallback's | Second vision provider. Used only when a model is set. |
| `QUALITY_CACHE_DIR` | `<uploads>/quality_reviews` | Where photo reviews are cached. |

### Sign-up and other switches
| Variable | Default | What it does |
|---|---|---|
| `TRIAL_CLAIMS` | on | An agent who sends TRIAL to our WhatsApp number gets his sign-up code at once. |
| `TRIAL_DAILY_CAP` | `20` | New trials a day (IST); over it, the claim waits as an invite request for the owner. |
| `INSIGHTS_ENABLED` | on | Reads Meta's numbers for published posts (off in dry run anyway). |
| `REEL_BRAND_MUSIC` | on | Brand music under reels. |
| `RUN_BACKGROUND_LOOPS` | `false` for `backend` (Compose) | `true` makes the API run the loops too (rollback if the worker misbehaves; leases keep one copy of each loop). |
| `SSL_VERIFY`, `DISABLE_SSL_WARNINGS` | `true`, `true` | Outgoing HTTPS certificate checks for the old HTTP client. Leave as they are. |

### Phone alerts (Studio on the agent's phone)
Agents install Studio from the browser (Chrome: **Install Studio** on Home; iPhone: Share > Add to Home Screen) and tap **Turn on
lead alerts**. Their phone then rings for a new lead, a buyer waiting on WhatsApp, chat or messages, a buyer passed to them and the
2-hour waiting alert (`backend/app/modules/notifications/push.py`). Alerts stay off until the two keys are set.

| Variable | Default | What it does |
|---|---|---|
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY` | empty (alerts off) | The key pair that signs our alerts (set on the VM 2026-11-19; `keys.ps1` sets them). Make it once (below); keep the private key secret. Changing it turns alerts off on every phone until Studio is opened there again. |
| `MEDIA_ROLE` | `media` | The media container's role: `dispatch` once reels are drawn by the Cloud Run renderer. The system watch and `health_check.sh` expect that role's loops. |
| `VAPID_SUBJECT` | `mailto:hello@avasetu.in` | Who the push services (Google, Apple, Mozilla) write to about our alerts. |

Turn them on once:
```bash
sudo docker compose exec -T -e PYTHONPATH=. backend python scripts/vapid_keys.py   # prints the two lines
# add both lines to deploy/gcp/.env, then:
sudo docker compose up -d backend conversations newsroom media
```
Check: an agent's Studio > My brand shows **Turn on lead alerts**; after they turn it on, a test enquiry on their website rings their
phone within seconds. A phone that turned alerts off or removed Studio is dropped by itself the next time an alert goes out.

### Owners (Admin, Agents, approvals)
| Variable | Default | What it does |
|---|---|---|
| `CONCIERGE_OWNER_IDS` | empty | User ids that may open **Admin** and **Agents** (add agents, post on their behalf). Closed by default: with no ids, only superusers get in (everyone else gets 403). |
| `NEWSROOM_OWNER_IDS`, `CALENDAR_OWNER_IDS` | empty | See above. |

### Health check and backups (read from `.env` by the VM scripts, not by the app)
| Variable | Default | What it does |
|---|---|---|
| `ALERT_WEBHOOK_URL` | empty | Optional. JSON POST `{"text": ..., "content": ...}` on failures and recovery (Slack, Discord or an ntfy-style relay). **Treat as a secret.** |
| `ALERT_EMAIL` | empty | Optional. Needs `mail`, `mailx` or `sendmail` on the VM (none by default; prefer the webhook). |

Script-only overrides (set in the shell, not in `.env`): `APP_DIR`, `BACKUP_DIR` (`~/backups`), `KEEP` (14), `DISK_FAIL_PCT` (90),
`BACKUP_MAX_AGE_H` (36), `REALERT_S` (21600).

Legacy settings in `backend/app/core/config.py` and old services (SMTP and `EMAIL_ENABLED`, `FRONTEND_URL`, `BASE_URL`, Redis,
OpenAI, LinkedIn, Twitter, `FACEBOOK_*`, `INSTAGRAM_*`) are not used by the pilot features: leave them unset.

---

## 4. The connect scripts (run on your PC)

All of them live in `deploy/gcp/` and take `-Project`, `-Zone`, `-Instance` and `-RemoteDir` (the connect scripts and `keys.ps1` also take
`-Iap` for IAP tunnelling). The connect scripts and `keys.ps1` work the same way: secrets are typed into a **hidden** prompt; the script checks them with the provider; it copies the values to the VM in a short-lived
file, backs up `.env` (`.env.bak-meta`, `.env.bak-ai`, `.env.bak-whatsapp`, `.env.bak-keys`, mode 600), replaces only its own keys, restarts the
backend and the worker and prints a status line. They never print a secret, and nothing secret stays on your PC.

| Script | Asks for | Writes | Notes |
|---|---|---|---|
| `meta_connect.ps1` | A short-lived **User token** from Graph API Explorer and the **App Secret** | `META_PAGE_ID`, `META_PAGE_ACCESS_TOKEN`, `META_IG_BUSINESS_ID` (if linked), `PUBLIC_MEDIA_BASE_URL`; adds `SOCIAL_DRY_RUN=true` only if absent | Exchanges for a long-lived token, reads the Page token, checks it with `debug_token` (validity, expiry, permissions) and warns if `pages_manage_posts` or `pages_read_engagement` is missing. Pass `-MediaBase https://<DOMAIN>`, `-PageId`, `-AppId`. Steps to get the token: `docs/META_SETUP.md` (H1 to H4). |
| `ai_connect.ps1` | A **Groq** key and an **OpenRouter** key | `AI_LLM_*` (Groq primary, OpenRouter fallback), `AI_LLM_FALLBACK=off`, `AI_STT_*` (Groq Whisper) | Tests each model with a small JSON extraction call and keeps only models that pass; nothing changes on the server if none pass. |
| `whatsapp_connect.ps1` | The **System User token** and the **App Secret** (plus `-PhoneNumberId`) | `WHATSAPP_ENABLED=true`, phone number id, token, app secret, a new random verify token, graph version, `WHATSAPP_DRY_RUN` (`true`, or `false` with `-Live`); optional `WHATSAPP_OWNER_AGENT_ID`, `NEXT_PUBLIC_WHATSAPP_NUMBER` | Checks the token's permissions (`whatsapp_business_messaging` required) and warns if it expires. `-WabaId` subscribes the app to the WhatsApp Business Account. Prints the webhook Callback URL and the verify token to paste into Meta (pass `-SiteHost <DOMAIN>`). Steps: `docs/WHATSAPP_SETUP.md`. |
| `keys.ps1` | Any of the plain service keys: `SERPER_API_KEY`, `YOUTUBE_API_KEY`, `GOOGLE_TTS_API_KEY`, `GEMINI_API_KEY`, `GSC_SA_KEY_B64` (it reads the key file) | Only the keys you pick; backup `.env.bak-keys`; restarts the backend **and** worker | Shows every key as set (last 4 characters) or EMPTY, including the ones the other scripts own (changed there). Checks a new key with its service before saving. `-Verify` checks every set key against its service from inside the backend container (`backend/scripts/keys_check.py`; the keys never leave the VM): OK, FAILED with the reason, EMPTY or SKIP. `-List` only shows; `-Set "NAME=value;..."` needs no prompts. To add a new kind of key, add one line to its list. |
| `invite.ps1` | nothing secret | nothing; runs `scripts/invite.py` in the backend container | `-Phone <mobile> -Label "Name, Area"` prints a 6-digit code and a ready WhatsApp message (re-issuing replaces the code and clears a lockout); `-Revoke` removes access; `-List` shows website invite requests. Partners use Admin → Add agent or Invite instead. |

`openrouter_connect.ps1` is an older script that points the primary text AI at OpenRouter's free models only; `ai_connect.ps1` replaces it.

---

## 5. Releasing a new version

### 5.1 Before: the change and its checks
- Every change goes in through a **pull request against `main`**. `main` is what gets deployed; never deploy a feature branch.
- GitHub runs three checks on pull requests and pushes to `main`: the backend, the site and Studio, each only when the change
  touches its files (since 2026-12-21; the `paths:` in each workflow). All that ran must be green before merging.
- **Automatic deploy** (`deploy.yml`): once switched on with `deploy/gcp/ci_deploy_setup.ps1`, a push to `main` goes live by
  itself when its images are built **and both checks are green**, and only if it is still the newest commit on `main`. A red
  commit is never deployed (the run shows a warning naming the failed check). While it is off (`AUTO_DEPLOY` not `true`),
  every Deploy run shows "skipped" and `deploy.ps1`, below, is the deploy.

| Check | Workflow | Runs |
|---|---|---|
| `backend` | `.github/workflows/architecture.yml` | the import rules (`lint-imports`) and every backend test (`pytest tests/`) |
| `frontend` | `.github/workflows/site.yml` | the public site's unit tests (Jest) and the production build (`npm run build`) |
| `studio` | `.github/workflows/studio.yml` | Studio's unit tests (Jest) and the production build (`npm run build`) |

- Run the same checks on your PC when you change code: `cd backend; python -m pytest tests/ -q` and `PYTHONPATH=. lint-imports`;
  `cd frontend; npx jest; npm run build` and the same in `studio`.
- Read the pull request for **new settings or keys** (for example `SERPER_API_KEY` for hot projects). Add them on the VM before or
  right after the deploy (sections 3 and 4); a missing optional key only leaves its feature off.

### 5.2 Deploy
**Automatic (ON since 2026-10-25).** Merge or push to `main`: GitHub builds the images of the apps whose code changed
(`images.yml`; an unchanged app's image is reused under the new commit's tag) and runs the checks whose files changed; for an
app with no check of its own the deploy takes the newest check that tested the same code. When they have all finished, the images and the backend check are green and the commit is still the newest on `main`,
`deploy.yml` puts it live over ssh. The backend, the site and Studio ship apart (2026-12-21): a red site or Studio check holds
back only that app, an app whose code the commit did not change keeps its running container, and each app that moved is
checked (`/api/v1/health`, the home page, `/join`). One that fails goes back to its previous images alone; when the API
fails, every app goes back. About 10 minutes from push, with **no gap** for visitors: the backend, the site and Studio each start a new container beside
the old one, which stops only once the new one answers (`deploy/gcp/rolling.sh`; a new one that never answers is removed and
the old one keeps serving). The worker roles restart in place, only when the backend's code changed. Each commit shows one Deploy
run per workflow that ran: all but the last say "Waiting for ...", the last deploys. A red images or backend check means nothing deploys (fix and push again).

**By hand** (a redeploy, a rollback, or while the automatic deploy is off):
```
gh workflow run deploy.yml                          # the newest commit on main, on GitHub's machine
gh workflow run deploy.yml -f sha=<40-char sha>     # roll back to an older commit (its images must be built)
gh workflow run deploy.yml -f sha=<sha> -f apps=studio   # only Studio (or frontend, backend); the other apps stay
.\deploy\gcp\deploy.ps1                            # from this PC, from a clean checkout of the commit (~2 min)
.\deploy\gcp\deploy.ps1 -Tag <sha>                 # roll back from this PC
.\deploy\gcp\deploy.ps1 -Tag <sha> -Apps studio    # one app from this PC
```
The VM never builds: it pulls the images tagged with the commit and restarts (`deploy/gcp/vm_update.sh`); the Cloud Run Job
`renderer` is pointed at the same image. The VM's `.env` is kept. Turn the automatic deploy on or off with
`.\deploy\gcp\ci_deploy_setup.ps1` (`-DryRun` checks only, `-Off` turns it off and removes GitHub's key from the VM).

Notes:
- **Exit code 1 with `NativeCommandError` is noise** when the output still ends with "Healthy: ..." and "Done.": `gcloud` writes its
  progress to stderr, which PowerShell reports as an error. Read the output, not the exit code.
- **Confirm the new images run**: on the VM, `sudo docker ps --format '{{.Names}} {{.Image}}'` shows each app on `:<sha>` unless
  the commit left that app's code as it was (or held it back), when it stays on the commit it runs: `cat deploy/gcp/images.tags`.
- `NEXT_PUBLIC_*` values are baked into the frontend image when GitHub builds it (repository variables).
- To change only a backend setting, edit `.env` on the VM and restart that container (no deploy needed).

### 5.3 After: check the release
| Check | How | Pass |
|---|---|---|
| Health | `deploy.ps1` printed "Healthy"; on the VM `bash health_check.sh --verbose` | no FAIL line |
| New images | on the VM `sudo docker ps --format '{{.Names}} {{.Image}}'` | each app on its tag in `images.tags`; `DEPLOYED_SHA` is `<sha>` |
| Loops | on the VM `sudo docker compose exec -T backend python -m app.worker --check` | exit 0 |
| Keys | `.\deploy\gcp\keys.ps1 -Verify` (when keys changed) | OK for every key set |
| The change itself | open the page or feature the pull request changed | it works on a phone |
| Logs | `sudo docker compose logs --tail 100 backend worker` | no new tracebacks |

### 5.4 Roll back ⚠️
A deploy ships one commit, so rolling back is deploying the previous good commit's images:
```
git log --oneline -5 main                           # find the last good commit (the one before the release)
gh workflow run deploy.yml -f sha=<full sha>        # or: .\deploy\gcp\deploy.ps1 -Tag <full sha>
```
The automatic deploy also rolls back by itself when a new commit fails the health check. Then fix forward: the next green push
to `main` deploys. Code is rolled back; data is not. A release that changed stored data (a new field, a migration script) may
need its own undo: read its pull request first. A setting added to `.env` is harmless to keep.

---

## 6. Operations

### 6.1 Health check (every 15 minutes) ✅
`health_check.sh` runs from cron on the VM. It writes `~/health.log` only when something fails (one `FAIL name: detail` line each) and
one `OK recovered` line when it clears. Run it by hand: `bash health_check.sh --verbose` (`--dry-run` prints the alert instead of
sending it; `--test-alert` sends one test alert).

| Log line starts with | Meaning | What to do |
|---|---|---|
| `FAIL config` | `SITE_HOST` missing, or the script cannot find `.env` | Check `~/app/deploy/gcp/.env` |
| `FAIL site` | `https://<DOMAIN>/` does not answer | `sudo docker compose ps`; Caddy logs; is the VM up? |
| `FAIL api` | `/api/v1/health` is not "healthy" | `sudo docker compose logs --tail 100 backend`; is mongo up? |
| `FAIL disk` | Root disk at or above 90% | `sudo docker image prune -a`, check the uploads volume, resize the disk |
| `FAIL container X` | Service X (mongo, backend, worker, frontend, studio, caddy) is stopped, missing or unhealthy | `sudo docker compose up -d X` and read its logs |
| `FAIL facebook-token` | Meta rejected the Page token (error 190 or 102) | Re-run `meta_connect.ps1` (section 6.6) |
| `FAIL loops` | An enabled background loop has not run for twice its interval (`python -m app.worker --check`) | `sudo docker compose logs --tail 80 worker`; `sudo docker compose up -d worker` |
| `FAIL backup` | No backup, or the newest is older than 36 hours | `tail ~/backup.log`; `bash backup.sh`; `crontab -l` |

Not failures: Meta unreachable for a moment, and no Page token configured. Alerts go out when the set of failures changes, every 6 hours
while it lasts, and once on recovery. In the app, **Admin → Health** shows the same picture for Facebook, Instagram, WhatsApp, AI
(pinged at most every 10 minutes), Posting, Comments and News, with the fix in plain words.

**The system watch (LIVE 2026-11-19)** tells the owner without anyone opening a screen (`backend/app/modules/admin/watch.py`, a
loop in the conversations worker). Every 15 minutes it reads the same rows as **Admin → Health**. A red row, or an amber one that
soon becomes a stop (low Serper credits, reads coming back empty, nothing published for days), is told once on the Studio
badge and the owner's phones ("Avasetu needs a fix"), again once a day while it lasts, and "working again" when it clears. When
one thing stops others (Gemini, a worker container), only the cause rings and it names the rest. Every
morning after 09:30 IST comes "Avasetu daily check", problems or not: **no morning check means something is down.**
Phone alerts need `VAPID_PUBLIC_KEY`/`VAPID_PRIVATE_KEY` (set 2026-11-19 with `keys.ps1`) and the owner turning on alerts once in
Studio on the phone. From outside, `.github/workflows/watchdog.yml` reads `/api/v1/public/alive` every 3 hours (503 when the watch
stopped, or the site or WhatsApp replies are red) and the home page; a failure is a failed GitHub run, which GitHub emails to the repo owner, so a dead
server or a dead conversations worker is still heard. Everything else that has stopped is in the run's summary (`degraded`) and does
not fail it; overdue leads are not in it at all (the lead clock reminds of those). `health_check.sh` also hands its result to Studio
after every run (**Server check** and **Backups** on Admin → Health; amber "Has not reported yet" means its cron line is missing),
so it is heard even with no `ALERT_WEBHOOK_URL` or `ALERT_EMAIL` set.

**Reading the Health screen.** The first box answers "is anything down for buyers?". Below it, what needs somebody: red before
amber, and "Waiting for Gemini" means fix Gemini, not that row. The six folded groups hold what is fine, each with when it last
did its work. **Gemini** and each free AI provider have their own row, from the calls of the last 6 hours: a free one out of quota is
normal and rings nobody.

### 6.2 Backups and the restore test ✅
- `backup.sh` (cron, nightly 21:30 UTC = 03:00 IST) dumps the database with `mongodump --archive --gzip` into
  `~/backups/YYYY-MM-DD.archive.gz`, keeps the newest 14 and logs to `~/backup.log`. The password is read inside the mongo container.
- **Uploaded photos are not in the dump.** They are on the `uploads` volume, covered by the daily disk snapshot.
- **Drawn reel videos are not kept.** The `video_cleanup` loop (newsroom role) deletes mp4s under `reels/`, `campaigns/` and
  `calendar/{reels,slidereels,guides,trend}` 2 days after they were drawn; Instagram and Facebook keep the posted copy. Agents'
  walkthrough uploads (`videos/`), covers and pictures stay. Container logs are capped at 3 x 20 MB per service in compose.
- `bash restore_test.sh` restores the newest archive into a throwaway database, compares collection counts with live, then drops it.
  "OK ... restores cleanly" is a pass. Run it after installing and then monthly.
- Copy a backup off the VM regularly (it holds leads' personal data; store it privately):
  `gcloud compute scp --project <PROJECT> --zone <ZONE> <VM>:backups/<FILE>.archive.gz .`
- Real restore (disaster only; `--drop` replaces the collections in the dump, so copy the current state off first):
  ```
  sudo docker compose exec -T mongo sh -c 'mongorestore --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" --authenticationDatabase admin --archive --gzip --drop' < ~/backups/<FILE>.archive.gz
  ```

### 6.3 Logs
```
sudo docker compose logs --tail 100 backend        # also: frontend, studio, caddy, mongo
sudo docker compose logs -f backend | grep -i -E "calendar|engage|newsroom|whatsapp"
tail -n 30 ~/health.log; tail -n 30 ~/backup.log
```
A paused loop logs that its cycle was skipped (for posting: "paused by owner, cycle skipped").

### 6.4 Pausing
Owners and partners pause posting, comment replies and news from **Studio → Admin → Controls**, without server access. The switches
live in the database (`admin_settings`, document `controls`, with a history of who changed what) and the loops read them every cycle.
To stop something completely, set its `*_ENABLED` to off (or a dry-run switch back to `true`) and run
`sudo docker compose up -d backend worker`.

### 6.5 Rotating tokens and keys
| What | How |
|---|---|
| Meta Page token | Re-run `meta_connect.ps1` with a fresh User token. |
| WhatsApp token or app secret | Re-run `whatsapp_connect.ps1` (add `-Live` if replies were live). It makes a new verify token; the existing webhook keeps working. |
| Groq and OpenRouter keys | Make new keys, re-run `ai_connect.ps1`, then revoke the old keys at the provider. |
| Google TTS, Gemini, Search Console, Serper, YouTube keys | `keys.ps1`, pick the key, paste the new one (it is checked, saved, and the backend and worker restart); then revoke the old key at the provider. |
| `JWT_SECRET_KEY` | Edit `.env`, `sudo docker compose up -d backend worker`. Everyone is signed out and signs in again with their code. |
| `MONGO_PASSWORD` ⚠️ | Changing `.env` alone does **not** change the database user. First change it in MongoDB (`db.getSiblingDB("admin").changeUserPassword("app", "<new>")` in mongosh), then update `.env` and run `sudo docker compose up -d`. |
| Agent invite codes | Admin → Add agent → Make a new code, or `invite.ps1 -Phone ...` again. |

After a rotation, run `keys.ps1 -Verify`, then delete the `.env.bak-*` files on the VM once everything works: they still hold the old
secrets.

### 6.6 Meta token error 190
Error 190 means Meta no longer accepts the Page token. Causes: the app was removed under Facebook Settings → Business integrations, the
Facebook password changed, "log out of all sessions", or the person lost Page admin. Symptoms: `FAIL facebook-token` in `health.log`, a
red Facebook or Instagram row in Admin → Health ("Meta rejected our token"), a red banner in Studio → Interest, failed posts. Fix: generate
a new User token in Graph API Explorer with the permissions in `docs/META_SETUP.md` (H1) and run `meta_connect.ps1`; then check with
`sudo docker compose exec -T -e PYTHONPATH=. backend python scripts/verify_engage_live.py` (must end with ALL PASSED; it posts test
comments on one of the Page's own posts through the API, runs one real cycle on them and deletes them again; add `--channel instagram` for
Instagram).

### 6.7 The WhatsApp 24-hour window
We only reply to a buyer within 24 hours of **his** last message (measured from that message's own timestamp, so a late Meta retry cannot
reopen it). Those replies are free. Outside the window nothing is sent: we have no paid templates and no payment card. Each buyer can get
at most 30 replies an hour. STOP (or UNSUBSCRIBE) stops all messages and START turns them back on. While on Meta's test number, only
the (up to 5) phones registered in the Meta dashboard get answers.

---

## 7. Switching to a real domain ⚠️

The site address is one setting, but several places cache or copy it.
1. Point an **A record** for `<DOMAIN>` at the VM's address and wait until it resolves.
2. On the VM, in `.env`: set `SITE_HOST=<DOMAIN>` and `PUBLIC_MEDIA_BASE_URL=https://<DOMAIN>`. Remove `PUBLIC_SITE_URL` if it was set
   (it then follows `SITE_HOST`).
3. Redeploy with `deploy.ps1 -HealthUrl https://<DOMAIN>/api/v1/health` so the frontend is rebuilt with the new `NEXT_PUBLIC_SITE_URL`.
   Caddy requests the new certificate by itself on start.
4. In the Meta app (App settings → Basic): App domains, Privacy Policy URL (`/privacy`), Terms URL (`/terms`), Data deletion URL
   (`/data-deletion`) and the Website site URL. In WhatsApp → Configuration, change the webhook Callback URL to
   `https://<DOMAIN>/api/v1/whatsapp/webhook`.
5. Update the Instagram bio link to `https://<DOMAIN>/go` and the Facebook Page website.
6. The scripts' defaults still hold the old address: pass `-HealthUrl`, `-MediaBase` (meta) and `-SiteHost` (WhatsApp), or change the
   defaults in `deploy/gcp/*.ps1`. `invite.ps1` prints a fixed sign-in line at the end; the message printed by the server above it uses
   the new `PUBLIC_SITE_URL` and is the one to send.
7. Old posts keep their old links. Keep the old name pointing at the server (Caddy can serve both) until those posts age out.

**Other names we own.** `avasetu.com` (and `www`) point an A record at the same VM, and the Caddyfile moves every address on
them to the same page on `SITE_HOST`. Don't use the registrar's forwarding for them: GoDaddy's sent only the home address.
Don't list them in `REDIRECT_HOSTS` too, because Caddy refuses a name given twice (the release checks this and keeps the old
Caddyfile).

`godrejuk2.in` and `godrejuk2kharadi.in` (and `www`) also point at the VM. The site answers them itself and shows one page on
them (`docs/plan/launch-pages.md`).

---

## 8. Security notes

- **Secrets only in the VM's `.env`** (mode 600). Never in git, chat, e-mail or screenshots. `deploy.ps1` ships tracked files only and
  never overwrites the VM's `.env`. Delete `.env.bak-*` files after rotations.
- **Set `JWT_SECRET_KEY`.** The start-up check does not catch the placeholder value.
- **Owner gating is closed by default.** Admin, Agents, Content approval and Newsroom approval need a superuser or an id in
  `CONCIERGE_OWNER_IDS`, `CALENDAR_OWNER_IDS` or `NEWSROOM_OWNER_IDS`. Remove a partner's id when he leaves, and restart the backend and worker.
- **Network.** Only Caddy publishes ports (80, 443). MongoDB, backend, frontend and studio are internal. SSH is open on the pilot: restrict it
  to Google's Identity-Aware Proxy and use `-Iap` on every script. Consider a GCP project used only for Avasetu.
- **Webhooks.** WhatsApp POSTs are rejected (403) without a valid `X-Hub-Signature-256`. Note that the request log records the URL of
  Meta's one-time GET verification, which contains the verify token; rotate it by re-running the script if that matters.
- **Invite codes** are stored hashed and shown once. 5 wrong codes lock a number for 30 minutes, 15 until a new code. At most 10 new
  agents per hour per owner through Add agent.
- **Consent.** Posting an agent's listings returns 409 until his consent is recorded (exact wording, time, who recorded it). Every owner
  action on an agent is written to `concierge_audit` (who, when, which fields; no values, codes or phone numbers).
- **Phone numbers** are masked in lists (`98******10`); captions and public pages never carry them; text fields reject them.
- **Data deletion** ⚠️. `/data-deletion` promises deletion within 30 days of a request. There is no automatic endpoint: take a backup,
  then delete the person's records by phone number from `users`, `agent_public_profiles`, `listings`, `contacts`, `chat_sessions`,
  `whatsapp_conversations`, `whatsapp_messages`, `invites`, `invite_requests`, `concierge_agents` and the interest collections, and
  remove their uploaded photos. Backups expire after 14 days. Record what you did.

---

## 9. Common fixes

| Symptom | Cause and fix |
|---|---|
| Site down, `FAIL site` | `sudo docker compose ps`; restart what is stopped: `sudo docker compose up -d`. If Caddy cannot get a certificate, check DNS and that ports 80 and 443 are open. |
| `/api/v1/health` not healthy | Backend crashed or mongo is down: read `sudo docker compose logs --tail 100 backend`. A bad `.env` line (for example a typo in a JSON value) is a common cause after a manual edit. |
| Deploy says "You have uncommitted changes" | Commit first: the bundle is built from git HEAD. |
| Deploy ends with exit 1 and `NativeCommandError` | Noise if the output says "Healthy" (section 5). |
| Disk full | `sudo docker image prune -a` and `sudo docker builder prune`; check the uploads volume and old backups; resize the disk. |
| Facebook or Instagram red in Health, `FAIL facebook-token` | Token rejected (error 190): section 6.6. |
| Posts say "dry run" and nothing appears on Facebook | `SOCIAL_DRY_RUN` is still true. Set it to `false` only after a first test post works (`docs/META_SETUP.md` G). It is global. |
| Instagram posts fail, Facebook works | `PUBLIC_MEDIA_BASE_URL` missing or not https, or `/uploads/...` not publicly reachable (Instagram fetches the image itself and rejects redirects); or `META_IG_BUSINESS_ID` not set. Instagram allows 100 API posts per 24 h. |
| `meta_connect.ps1` says "No Instagram account linked to the Page yet" | The Instagram account must be Professional (Business) and linked to the Page (`docs/META_SETUP.md` B); then re-run. Facebook posting works meanwhile. |
| `meta_connect.ps1` says "Page ... is not in the list" | Regenerate the User token in Graph API Explorer and tick the Avasetu Page when Meta asks which Pages to allow. |
| WhatsApp webhook "Verify and save" fails | Backend not running, or the verify token not pasted exactly. Re-run `whatsapp_connect.ps1` and paste the new token. |
| WhatsApp messages arrive but no reply | Health says practice mode: `WHATSAPP_DRY_RUN=true` (re-run the script with `-Live`); or the buyer is outside the 24 h window; or the sender is not one of the test number's registered phones; or the webhook field `messages` is not subscribed. |
| Health shows AI red | Key revoked or the daily free limit reached. Re-run `ai_connect.ps1`. The app keeps working rule-only meanwhile. |
| Agent sees "Signup is by invitation" | No invite for that number: `invite.ps1 -Phone ...` or Admin → Add agent. Check `JOIN_MODE=invite`. |
| Agent locked out | Re-issue his code (re-issuing clears the lockout). |
| A partner does not see Admin | His user id is not in `CONCIERGE_OWNER_IDS` (or the backend was not restarted after adding it: `sudo docker compose up -d backend worker`). |
| Content or Newsroom approval gives 403 | Add the user id to `CALENDAR_OWNER_IDS` or `NEWSROOM_OWNER_IDS`. |
| Listing rejected "lists homes in Pune for now" | Region rule: widen `ALLOWED_CITIES` only when the business decides to. |
| Nothing scheduled goes out | `CALENDAR_ENABLED` off, Posting paused in Admin → Controls, rows only `planned` (they need approval in Studio → Content), or rows more than 48 h late were skipped. |
| Reels have no voice | `GOOGLE_TTS_API_KEY` missing or not allowed for the Text-to-Speech API. |
| Reels render slowly or time out | CPU-bound (about a minute per reel); they pre-render up to 2 h before they are due. A bigger VM helps. |
| A page change does not show | Pages are cached for about 30 seconds; the first visit after a change can show the old page. Reload after a minute. |
| Health check never alerts | No `ALERT_WEBHOOK_URL` or `ALERT_EMAIL` set; test with `bash health_check.sh --test-alert`. |
| A key does not seem to work | `keys.ps1 -Verify` shows each key's state and the service's own reason for a FAILED one. |
| No hot projects, or no Google / YouTube reasons on them | `PROJECT_ENRICH_ENABLED` off, or `SERPER_API_KEY` / `YOUTUBE_API_KEY` EMPTY or FAILED in `keys.ps1 -Verify`. "Homes booked lately" needs two MahaRERA reads of a project, about a month apart. |
| What are people searching for, and where do we rank? | On the VM: `sudo docker compose exec -T -e PYTHONPATH=. backend python scripts/demand_report.py` (`--rising`, `--area kharadi`, `--kind project`). Filled daily from Search Console (`GSC_SA_KEY_B64`) and our Google searches (`SERPER_API_KEY`), inside the project-page loop. `--missing` lists project numbers MahaRERA search could not find. |
| A project is missing from `/projects` | The register is still filling (the newsroom loop sweeps our areas' pincodes over about 10 days, `NEWSROOM_ENABLED`), or the project's pincode is outside our areas. A project whose number appears in Google results is looked up by name and added by itself (`discover.py`, with `SERPER_API_KEY`); one whose registered name differs from every title stays in the `discovered_projects` collection (status `open`, `tried_names`): add it with `areastats.watch` and its MahaRERA id. |
| A pull request's checks are red | Open the failing check's log on GitHub; run the same command on your PC (section 5.1). Do not merge until both are green. |

Background reading in the repo: `docs/PILOT_RUNBOOK.md`, `docs/META_SETUP.md`, `docs/WHATSAPP_SETUP.md` and the module handoff notes in
`docs/handoff/` (for example C2 for the content engine, WA1 for WhatsApp, P1 for operations, A2 for the concierge).

---

## 10. Where the code lives

| Path | What it holds |
|---|---|
| `deploy/gcp/` | Compose file, Caddyfile, `deploy.ps1`, connect scripts, `keys.ps1`, `invite.ps1`, `backup.sh`, `restore_test.sh`, `health_check.sh` and their cron installers |
| `.github/workflows/` | The pull-request checks (`architecture.yml`: backend; `site.yml`: the site; `studio.yml`: Studio) and the by-hand workflows |
| `backend/app/worker.py` | The worker process: the background loops, their leases and `--check` |
| `backend/app/core/` | Settings (`config.py`), brand (`brand.py`), region (`region.py`), app start-up and background loops (`application.py`), auth, middleware |
| `backend/app/api/v1/router.py` | Every API route prefix |
| `backend/app/modules/onboarding` | `/join`: invite codes, OTP, site creation, branding |
| `backend/app/modules/concierge` | Owner sets up agents, consent, on-behalf listings, "Listed by" attribution, audit |
| `backend/app/modules/admin` | Admin home: Today counts, Needs you, Health rows, Controls (pause switches) |
| `backend/app/modules/ai_listing`, `listings` | Typed or spoken listing to facts (LLM plus rules), About the project, freshness; `llm.py` holds the provider chain |
| `backend/app/modules/marketing` | Marketing pack: cards and captions in EN, HI, MR; fonts and brand assets |
| `backend/app/modules/social` | Facebook and Instagram publishing (Graph API), `SOCIAL_DRY_RUN` |
| `backend/app/modules/creative`, `showcase`, `reels` | Content pipeline (section 1) |
| `backend/app/modules/calendar` | Weekly content plan, approvals, the posting loop |
| `backend/app/modules/newsroom` | News sources, drafting, checks, cards, digest, `/news` API, the news loop |
| `backend/app/modules/engage` | Facebook and Instagram comment assistant and its loop |
| `backend/app/modules/chat`, `knowledge` | Website chat engine and the vetted knowledge base |
| `backend/app/modules/whatsapp`, `notifications` | WhatsApp webhook and assistant; in-app lead badges |
| `backend/app/modules/interest`, `tracking`, `report` | Interest links, `/go` hub, leads, matching, weekly summary |
| `backend/app/modules/waitlist` | Website invite requests (`/request-invite`) |
| `backend/app/modules/areastats` | The MahaRERA register sweep, area stats, `/projects/<slug>` pages, page enrichment, hot projects (`hot.py`), Google results (`websearch.py`), Search Console (`searchconsole.py`), missing projects (`discover.py`), search phrases and our rank (`demand.py`) |
| `backend/app/modules/propertyfacts` | Fact sheets with sources: MahaRERA records, brochures, places nearby; campaigns from them |
| `backend/app/modules/insights` | Meta's numbers for published posts |
| `backend/scripts/` | Server-side admin scripts, run with `sudo docker compose exec -T -e PYTHONPATH=. backend python scripts/<name>.py` (for example `invite.py`, `invite_requests.py`, `calendar_admin.py`, `showcase_admin.py`, `reels_admin.py`, `verify_engage_live.py`, `keys_check.py`, `demand_report.py`) |
| `backend/tests/` | Backend tests (pytest) |
| `frontend/app/` | Next.js pages of the public site |
| `frontend/lib/` | API clients and site helpers |
| `studio/app/studio/`, `studio/app/join/` | Studio, its own Next.js app: `/studio/*` (home, inbox, leads, listings, results, content, newsroom, radar, admin, agents) and sign-in |
| `studio/components/app/`, `studio/lib/app/` | Studio components (Admin, Agents, listing flow, brand editor) and its API client and rules |
| `shared/` | Plain TypeScript both apps use: brand, site types, localities, Studio's strings, the login token |
| `docs/` | Guides (agent, partner, operator), setup notes, runbook, handoff notes, brand assets |

## Crawler swarm: API times out, backend at 100% CPU

On 2026-11-04 about 25 minutes of timeouts, 500s and false 404s came from Alibaba Cloud machines walking the project pages: one backend
process, about 3 s a cold page, and no rate limit. Caddy keeps no access log, so count clients on the VM:

```bash
sudo nsenter -t $(sudo docker inspect -f '{{.State.Pid}}' gcp-caddy-1) -n ss -Htn state established '( sport = :443 )'
```

GCP firewall rule `block-alibaba-crawler` denies tcp 80 and 443 from 47.79.0.0/16 and 47.82.0.0/16. Add a range there for a new swarm;
`gcloud compute firewall-rules delete block-alibaba-crawler` undoes it. Never block Google (`192.178.*`, `66.249.*`).
