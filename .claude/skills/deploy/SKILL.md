---
name: deploy
description: How code reaches avasetu.in - the automatic deploy after green checks on main, a deploy or rollback by hand, checking a release, and turning the automatic deploy off. Use when deploying, when a change is not live yet, when a Deploy run says skipped or failed, or when rolling back.
---

# Deploy

Production is one VM (`pune-property`, project `trader-502012`, zone `asia-south1-a`, folder `~/app`) running the containers in
`deploy/gcp/docker-compose.yml`, plus the Cloud Run Job `renderer` that draws reels. The VM never builds: GitHub builds the
images and the VM only pulls them, tagged with the full commit sha.

## 1. The normal way: push to main

A push to `main` goes live by itself (ON since 2026-10-25):

```
push to main
  ├─ Build app images             (images.yml)        always: backend + frontend + studio images tagged <sha>; only an app
  │                                                    whose code changed is built, the others reuse their image (src-<key>)
  ├─ Site tests and build         (site.yml)          only if frontend/, shared/ (or branding.py) changed: jest + next build
  ├─ Studio tests and build       (studio.yml)        only if studio/ or shared/ changed: jest + next build
  └─ Architecture and backend tests (architecture.yml) only if backend/, tools/studio-mcp/, shared/, frontend/{lib,app,components}/,
                                                       docs/brand/ or deploy/gcp/ changed: lint-imports + pytest
        each one, when it finishes, starts  Deploy (deploy.yml)
           gate:   judges main's newest commit. Per app it takes that commit's own run, or else the newest run whose
                   commit has the same files under the workflow's paths. Waits until each of those has finished;
                   images + backend green? site red -> the site stays on what it runs; Studio red -> Studio stays
           deploy: ssh to the VM -> deploy/gcp/vm_update.sh <sha> <apps> (pull, restart only apps whose code changed;
                   Caddy only if its routes changed) -> checks: API health, site home, Studio /join
                   one app fails -> that app alone goes back to its previous images; API fails -> all go back; run fails
           then:   the renderer job is pointed at the same image (when the backend shipped)
```

- One Deploy run per workflow that ran is normal: all but the last say "Waiting for <workflow>", the last one deploys. A
  docs-only push runs only images.yml (three reused images, under a minute) and one Deploy, which restarts nothing.
- Path filters (owner, 2026-12-21): the `paths:` in architecture.yml, site.yml and studio.yml and the lists in deploy.yml's gate
  must stay the same. A test that starts reading a file outside its app's paths needs that path added to both, or a change to
  that file will not run the test.
- The three apps ship apart (owner, 2026-12-21): backend (api + workers, `IMAGE_TAG`), site (`FRONTEND_TAG`), Studio
  (`STUDIO_TAG`) in the VM's `deploy/gcp/images.tags` (never `.env`: the backend's services load all of it), plus
  `DEPLOYED_SHA`, the commit last deployed; `vm_update.sh` writes them into `docker-compose.override.yml`. A commit that leaves an app's folder and
  `shared/` as they were keeps that app's running container (image label `avasetu.source`), so a Studio-only push restarts
  Studio alone.
- A red images or backend check: the gate logs `::warning::<workflow> ended 'failure'` and nothing deploys. A red site or Studio
  check holds back only that app (the warning says so). Fix it and push again (the `fix-failing-test` skill). Never deploy a
  red commit by hand to get around it.
- A newer push before the checks finish: the older commit never deploys on its own; its runs still count for the newer one when
  the newer one left that app's files as they were (the gate logs "<sha> left its files as <older> had them").
- Takes about 10 minutes from push (the backend suite is the slowest check).
- A deploy that changes `backend/` (or `shared/`) restarts every worker: a marketing run in progress is cut off. Tell the
  other sessions on this machine before pushing something risky (ListAgents / SendMessage). A push that leaves `backend/` and
  `shared/` as they were keeps the api and the workers running.

Watch it: `gh run list --workflow Deploy --limit 5`, then `gh run view <id> --log`.

## 2. By hand

Redeploy main, or roll back to an older commit (its images must have been built):

```
gh workflow run deploy.yml                          # the newest commit on main
gh workflow run deploy.yml -f sha=<40-char sha>     # a rollback
gh workflow run deploy.yml -f sha=<sha> -f apps=studio   # one app only (backend, frontend, studio); the rest stay
gh run watch
```

A run by hand skips the gate (commits before 2026-10-24 never had green tests). Code is rolled back, data is not.

From this PC instead of GitHub (works whether the automatic deploy is on or off), from a CLEAN checkout of the commit:

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/gcp/deploy.ps1          # waits for the image build, ~2 min
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/gcp/deploy.ps1 -Tag <sha>   # roll back
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/gcp/deploy.ps1 -Tag <sha> -Apps studio   # one app only
```

The main checkout (C:\Users\code\realestate_ai) is shared with other sessions and often has their uncommitted edits: deploy
from a worktree (`git worktree add --detach C:\Users\code\rem-<name> origin/main`), and remove it afterwards. `NativeCommandError`
in PowerShell output is gcloud writing progress to stderr; read the output, not the exit code.

## 3. Check a release

| Check | How | Pass |
|---|---|---|
| Health | the Deploy run's notice, or `curl https://avasetu.in/api/v1/health` | `"status": "healthy"` |
| Images | `gcloud compute ssh pune-property --zone asia-south1-a --command "sudo docker ps --format '{{.Names}} {{.Image}}'"` | every app container on `:<sha>` |
| Workers | same ssh, `sudo docker exec gcp-media-1 python -m app.worker --check --role dispatch` | OK lines (calendar_reels etc. STALE is normal: Cloud Run renders them) |
| The change | open the page it changed, `curl` it and grep for the new text | it is there |

## 4. When the Deploy run says skipped

- Every run skipped (the gate job never started): `gh variable list` has no `AUTO_DEPLOY=true`. Someone turned it off.
- `Cannot reach ... over ssh: nothing was changed`: the VM's address changed, port 22 was closed, or the key was removed.
  Run the setup again (below): it makes a new key and stores the new address.

## 5. Turn it on or off

```
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/gcp/ci_deploy_setup.ps1 -DryRun   # checks, changes nothing
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/gcp/ci_deploy_setup.ps1           # on (a new key each time)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File deploy/gcp/ci_deploy_setup.ps1 -Off      # off, key removed
```

On means: an ssh key made on the VM for user `amits` (comment `github-deploy` in the VM's ssh-keys metadata), its private
half in the GitHub secret `DEPLOY_SSH_KEY`, and the variables `DEPLOY_SSH_USER`, `DEPLOY_SSH_HOST`, `DEPLOY_KNOWN_HOSTS`
(the VM's host key, pinned) and `AUTO_DEPLOY=true`. GitHub connects on port 22 from changing addresses, so ssh stays open to
0.0.0.0/0 (the key is the lock). Turning it on or off is the owner's call.

Files: `.github/workflows/deploy.yml` (gate + deploy), `deploy/gcp/ci_deploy.sh` (ssh, health, rollback),
`deploy/gcp/vm_update.sh` (on the VM), `deploy/gcp/deploy.ps1` (by hand), `deploy/gcp/ci_deploy_setup.ps1` (on/off).
