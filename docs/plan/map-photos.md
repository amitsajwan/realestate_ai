# Photos from Google Maps on project pages

LIVE once merged (2026-12-14). Code: `backend/app/modules/mapphotos/`, `frontend/components/site/GoogleMapsPhotos.tsx`,
Studio > Site > Google photos (`studio/components/app/admin/MapPhotosReview.tsx`).

## What it does

A project page whose project has a found Google Maps pin shows a box "Photos from Google Maps" under our own pictures, with a button.
Only a tap asks Google: 3 photos a tap, "More photos" for the next 3. Each photo names its authors (linked), links to the photo
on Google Maps and says "Google Maps"; the box is dashed and apart from our own photos, as Google's terms want.

## Google's terms, as built

- Nothing of a photo is kept: not the file, not the photo's name, not the googleusercontent address. Only the place id
  (`map_photo_switches`), which may be kept for good.
- The key stays on the server, in a header (never in a URL or log). Pictures are asked with `skipHttpRedirect=true`, so the
  browser only gets Google's plain picture address.
- No cache of photos: each tap asks Google again.

## What it costs (India pricing, checked 2026-12-14)

- Place Details asked for `photos` only: the free IDs-only SKU. (`googleMapsUri` would make it Pro, so it is not asked.)
- Each photo: Place Details Photos, $2.10 per 1,000 after 7,000 free a month ($7 and 1,000 free without India pricing).
- At 100 visitors a day, most of whom never tap, it stays inside the free 7,000.

## Caps

| Cap | Value | Where |
|---|---|---|
| A tap | 3 photos | `service.BATCH` |
| A visit (all pages, a browser tab's session) | 10 photos | `service.SESSION_PHOTOS` (owner 2026-12-14) |
| One address | 30 photos an hour | `service.IP_PHOTOS` |
| The whole site | 230 photos a day (~7,000 a month) | `service.DAY_PHOTOS`, counted in `map_photo_days` |
| Robots | none | `tracking.is_bot` + `device.is_headless` on the server; the page hides the button too |

Owner upkeep: set a daily request quota on the Places API in the Google Cloud console (APIs & Services > Places API (New) >
Quotas) as the last net under the code's caps.

## Which projects show them

On by itself (owner 2026-12-15, "switch on where we have a correct pin"): every project with a pin propertyfacts found under its
strict name, pincode and distance rules (`project_pins` with a place id; a tower page uses its own pin, else its towers'). No pin,
no box.

- The first tap on a project asks Google once what the place is (`types`, one Place Details Essentials call). A real estate
  agency or corporate office turns itself off (`map_photo_switches`, `by: "auto"`, with the reason); anything else stays on. A
  pin that later moves to another place is checked again.
- The owner's own decision always wins: Studio > Site > Google photos, find the project (name or MahaRERA number), "Look at
  the photos", then "Turn off" (or "Show anyway" for a place Google called an office). It then stays as the owner said.
- More projects on does not raise the bill past the caps: the site-wide 230 photos a day holds whatever the number of pages.
