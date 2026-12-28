# Launch pages on their own domains

A new launch can have a one-page site on its own domain. It runs inside the public site, so its enquiries reach Studio like
any other. Owner, 2026-12-28: a site for Godrej's new launch in Upper Kharadi ("UK2").

**State, 2026-12-28: built, not published.** MahaRERA listed no registration for the project that day, and RERA bars
advertising an unregistered project or collecting interest in it, agents included. The page answers 404 and no domain serves it.

## Publishing, once MahaRERA registers the project

1. Read the registration into the register, and note the project's slug.
2. In `frontend/lib/site/launch.ts`, fill `UK2_PROJECT` (the slug). `UK2_HOSTS` already names the domains,
   `godrejuk2.in` (canonical) and `godrejuk2kharadi.in`.
3. In `deploy/gcp/Caddyfile`, add the domains as a `{ import site }` block (and `www.`).
4. Point each domain's DNS at the VM, then push. `vm_update.sh` recreates Caddy when the Caddyfile changes.
5. Open the domain, send one test enquiry and find it on House Deal's Lead board.

Before step 4, check: the figures on the page against the MahaRERA record; that House Deal may market this project (its
MahaRERA number is printed on the page); and the project's MahaRERA QR code from the builder, which the page has no slot for yet.

## Preview

`LAUNCH_UK2_PREVIEW=1 npm run dev` in `frontend/`, then `/launch/godrej-upper-kharadi`. It is marked unpublished, kept out of
search, and shows no figure for the project.
