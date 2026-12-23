# One place that says what works, what does not, and why

Status: **proposed 2026-12-23, waiting for the owner.** Owner: "how can we easily manage them and find any issue, something not
working: Gemini down, website down". Nothing here is built. Readings are from production and `main` at `baa39fd` that day.

## 1. The answer in short

We already have most of the monitoring: a Health screen, a system watch that rings the owner, a check from GitHub, a check on the
VM. Three things stop it from being trusted, and they come before anything new:

1. **The outside alarm is always red**, so a real outage looks like any other day.
2. **It names the wrong cause**, or says "fine" from settings instead of from work done.
3. **A loop that runs but achieves nothing counts as healthy.**

So: repair the alarm, then give every component one small record of the same shape, then judge each component by it.

## 2. What was found

| # | Finding | Evidence |
|---|---|---|
| 1 | The GitHub watchdog has failed on 40 runs in a row, since 6 December | In the runs opened, the home page answered (once with 429, "too many requests"). The failing rows were `leads_overdue`, later with `from_above`. `/public/alive` answers 503 for any red row, so late follow-ups and a dead server raise the same alarm |
| 2 | "Gemini is not answering" (Site from above, 13 days) is probably wrong | The same day the project reading and page check were getting model answers. In a local test, one Gemini answer without `seasons` is kept in `enrich_answers` and returned every day after: 0 new Gemini calls, same error. `fromabove.describe` never calls `forget`, and `refresh` stops at the first such project, so it holds up the rest. Not yet confirmed on production's data; a spent day's budget gives the same message |
| 3 | The AI row cannot see one provider fail | `default_ai_ping` asks all providers in turn and is green if any answers. The per-call log `llm_calls` (built 18 December) is read by nothing, and calls through `platform/gemini.py`, the reel voice and reel pictures are not in it |
| 4 | "On and sending replies" (WhatsApp, Messenger) is read from settings | `health.build_health` checks the switch and the token's presence. No reply needs to have gone out |
| 5 | Loops can be green and useless | A heartbeat records that a round ran. Of about 30 loops, 5 also report failures they handled themselves (`hb.failed`). YouTube uploads failed for a month this way |
| 6 | The VM's own check may reach nobody | `health_check.sh` covers containers and backups, which no Health row does. Its alert address was unset on 2026-11-19; not checked since |
| 7 | The site is slow under a crawler | The 21 December audit failed: 41 of 300 pages took over 8 s or answered 5xx on first read, 4 at a time |
| 8 | Real work is waiting, whatever the alarms say | 15 overdue leads, 4 of them hot, the longest hot one 6 d 16 h; YouTube sign-in cancelled; 23 Serper searches left |

## 3. Target: every component answers four questions

Each module declares its components in its own `health.py`. The admin module only collects them (passed in by `wiring.py`), so the
rows stop living in one 529-line file that has to know everything.

| Question | Field | Example: Site from above |
|---|---|---|
| Is it meant to be on? | `on`, and the switch that says so | on, `SENTINEL_SOURCE` |
| What does it need? | `needs`: other components' keys | `gemini`, `satellite`, `mongo` |
| When did it last do something useful? | `last_output_at`, `quiet_after` | last page finished; quiet after 3 days with pages waiting |
| Who fixes it, and how? | `fix`, `level` | Claude; level `degraded` |

**Levels decide who hears.** `down`: buyers cannot use us (site, API, database, WhatsApp replies, the watch itself). `degraded`:
something stopped, the site is fine. `todo`: a person's work is waiting (leads, trackers, balances).

| Level | GitHub watchdog | Owner's phone | Morning report |
|---|---|---|---|
| down | fails | at once, repeated | yes |
| degraded | passes, listed | once, then daily | yes |
| todo | passes, not listed | by its own reminders | yes |

**Causes come before symptoms.** When something in `needs` is failing, the component reads "waiting for Gemini" and only Gemini
rings. One failure, one message, with the affected components listed under it.

## 4. The components

| Group | Components | Proof of work to record |
|---|---|---|
| Foundations | site, Studio, API, MongoDB, disk, memory, backups, certificate | page answers and how fast; age of the newest backup and restore test |
| Outside services | Gemini, free AI providers, Serper, Meta, WhatsApp, YouTube, Search Console, MahaRERA, satellite, maps, Cloud Run | last good call, share failing in the last hour, credit or quota left |
| Buyers | website chat, WhatsApp and DM replies, lead clock, follow-ups, alerts to phones | messages waiting without a reply; last delivered |
| Search | sitemap, IndexNow, index checks, page doctor, page check, page rebuild | pages sent, checked, fixed |
| Content | newsroom, trackers, neighbourhood articles, calendar, reels, press | last item published per channel |
| Project facts | enrichment, prices, photos, Site from above, MahaRERA desk | projects finished against projects waiting |

## 5. Steps, in order

Each step ships alone and is useful alone.

**Step 1. Make the alarm true.**
- Add `level` to the rows; `/public/alive` answers 503 only for `down` or a stopped watch. The other red rows stay in its answer.
- Site from above: forget an unusable answer, skip that project and go on, and say which it was: no budget, no answer, or a bad one.
- *Done when:* the watchdog is green with today's overdue leads, a test shows it fails for each `down` row, and Site from above moves
  or names its true cause.

**Step 2. See each outside service.**
- One row per AI provider from `llm_calls`; `platform/gemini.py` and the reel calls join the log.
- WhatsApp and Messenger rows read the last delivered reply and any message still waiting.
- Backup age and the VM check's result reach the Health screen.
- *Done when:* a test with Gemini refusing and the others answering shows Gemini red and names what depends on it.

**Step 3. One record per component** (section 3). Move the present rows module by module, behaviour pinned by tests first. A test
fails when a loop in `worker.py` has no component, so a new one cannot be forgotten.
- *Done when:* every enabled loop has a proof of work, and the loops that swallow errors report them.

**Step 4. One screen.** Studio, Admin, Health: "Is anything down?" at the top, then the six groups, each component with its last
output, its cause and its fix. The Studio assistant reads the same answer.

**Step 5. Judge the components.** With 30 days of output beside cost and leads: keep, improve or retire. First candidates, from the
18 December review: radar, press, the pace of posts and reels. Page speed under a crawler (finding 7) is the first to improve.

## 6. What this does not do

- No new monitoring product, no microservices: one VM and Mongo hold this.
- No automatic repair beyond what exists (restarts, retries, provider failover) until the causes read true.
- It does not replace the quarter's goal (every lead reaches a person in time). Step 1 serves it: leads get their own reminders
  instead of hiding inside a server alarm.

## 7. The owner's part, today

1. Call the 4 overdue hot leads (Studio, Leads, Act now).
2. Top up Serper: 23 searches left.
3. YouTube: publish the Google sign-in app ("In production"), then run `backend/scripts/youtube_token.py`.
4. Say whether `ALERT_WEBHOOK_URL` or `ALERT_EMAIL` is set in the VM's `.env`.
