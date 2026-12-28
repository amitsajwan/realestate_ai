# Launch pages on their own domains

A new launch can have a one-page site on its own domain. It runs inside the public site, so its enquiries reach Studio like
any other. Owner, 2026-12-28: a site for Godrej's new launch in Upper Kharadi ("UK2").

**State, 2026-12-28: built, not published.** MahaRERA listed no registration for the project that day, and RERA bars
advertising an unregistered project or collecting interest in it, agents included. The page answers 404 and no domain serves it.

## Before registration: a plain information page

`/godrej-upper-kharadi` on the main site (owner, 2026-12-28: "ok, and show me the page"): the announced land purchases with their
source, "not yet registered on MahaRERA", the builder's registered projects nearby with their numbers, under the builder's logo as its builder page has it (owner,
2026-12-28: "godrej builder logo"; never in the header), schools and drive times.
It asks for nothing and links to no page that takes an enquiry, is kept out of search, and says it is not the builder's site.
Pointing `godrejuk2.in` and `godrejuk2kharadi.in` at it is a redirect block in `deploy/gcp/Caddyfile` and their DNS, added once
the owner has seen the page. When `UK2_PROJECT` is filled, the address redirects to the launch domain.

## What it lists besides the launch

The builder's other Pune projects (from its builder page) and the projects being built in the launch's area, six of each, from
our register only (`frontend/lib/site/launchLists.ts`), each with its MahaRERA number. No builder logo, nothing copied from
another property site, and the line saying it is not the builder's website stays: without them the page would pass as the
builder's own.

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
