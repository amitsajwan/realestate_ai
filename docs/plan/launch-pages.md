# A coming launch, before MahaRERA registers it

RERA bars advertising a project, or collecting interest in it, before MahaRERA has registered it, agents included. So a
coming launch gets one plain information page and nothing that takes an enquiry.

The first is Godrej's in Upper Kharadi ("UK2", domains `godrejuk2.in` and `godrejuk2kharadi.in`). No registration for it was
listed on 2026-12-28.

## The page

`/godrej-upper-kharadi` on the main site (owner, 2026-12-28: "Put it live"): the announced land purchases with their sources,
"For information only. Not launched yet. We will keep you updated.", dated satellite pictures and a map of the area, schools and drive
times. From 2026-12-30 it has the launch page's design. Later that day it
stopped selling (owner: "lets not sell it yet", "as per guidelines"): the homes, sizes, towers and amenities read off sellers' sites came
off, because describing them is advertising. It now gives the announced land, what is not known yet, a warning not to pay anyone, and the
area as our research measured it (what is being built, offices, hospitals, the airport, drives, schools). It has no form, chat, call
or WhatsApp button, pin, address or directions to the sales office, price or builder's logo (owner, 2026-12-30: it should give MahaRERA and the builder
nothing to object to), and says in its footer "Not the
developer's own website"; keep that line, or a page on a domain with the builder's name passes as the builder's. It says it is by Avasetu, and lists the builder's
other projects in Pune and those being built in Upper Kharadi as cards with their MahaRERA numbers, linked to their pages on avasetu.in
(owner, 2026-12-30: "link godrej other launches and link with avasetu", replacing "don't show avasetu or maharera" of that morning).
Those pages take enquiries for their own, registered projects; the line above the cards says this project is not one of them. In search from 2026-12-30 (owner: "we need it index"), named "Godrej UK2" as people search for it, under its own domain.

`lib/site/launch.ts` holds what it says, `lib/site/launchLists.ts` picks the listed projects from our register (not from any
other property site; none under a MahaRERA warning, finished or sold out), `components/site/LaunchInfoPage.tsx` draws it.

The two domains (and `www.`) show this page themselves, answering 200 (owner, 2026-12-30: "I want it 200 not 302"): the
Caddyfile has a block for them and `proxy.ts` puts the page at their front; any other address on them goes to the front. The
canonical is `https://godrejuk2kharadi.in/` (the first of `UK2_HOSTS`), from every address that shows the page, and the
page is out of avasetu.in's sitemap (owner, same day: "We will index actual domain and not avasetu one so they don't
fight"). Each domain needs, at the registrar, forwarding removed, an A record to the server and `www` as a CNAME to the
domain. Ask Google to index the domain (its own Search Console property), never the avasetu.in address.

## The launch page: built, and closed until registration

Owner, 2026-12-30: a separate page in the style of a builder's launch site, with express interest and WhatsApp; Godrej's sales
team is said to have agreed. That agreement does not replace the registration, so the page is in the code and answers 404.
On 2026-12-30 our register, a web search and the listing sites showed no registration under this name (MahaRERA's own search
refuses our server, so a person should look there too).

`components/site/LaunchPage.tsx`, routed by `app/launch/godrej-upper-kharadi/page.tsx`. It takes the name, number, dates, home
sizes and pictures from the registered project's own record, the drive times and schools from the place's research, and has an
enquiry form (express interest, price sheet, site visit), WhatsApp and call. The first line and the footer name the registered
agent with their number and say it is not Godrej Properties' website. Keep both: on a domain with the builder's name in it,
the page would otherwise pass as the builder's own.

It was redrawn the same day against the sellers' pages the owner sent (godrejshomes.net, HomeBazaar; "I want better"): the form at the
top without a pop-up, homes with a cost-with-taxes and monthly-payment calculator (`LaunchCost.tsx`), the ground
itself (`LaunchSite.tsx`), measured drive times and plain answers. Until there is a builder's picture the top shows a credited photograph of Kharadi, never
another project's render.

What those sites say of the project (sizes, prices, towers, forest) is `brief` in `lib/site/launch.ts`. The information page leaves
it out; the launch page shows it in the preview, and to the public only once `brief.confirmed` names who at Godrej confirmed it and when. godrejshomes.net
itself said "Project RERA: Coming Soon" on 2026-12-30.

The place is the owner's Google Maps link, "Godrej UK2 Kharadi - The Experience Center" (plus code HX77+39X). It is the sales office,
so the page calls it that and draws no boundary. The dated pictures are Esri's, the releases Lodha Camelot's record lists (110 m
away). Google's map and satellite load on a tap and need `NEXT_PUBLIC_MAPS_EMBED_KEY`; without it the map is OpenStreetMap's.

To open it once MahaRERA registers the project:

1. Get Godrej's permission in writing: it should name the agent (House Deal or whoever markets it), the two domains and the use of
   the pictures. The page prints House Deal's number; change `agent` in `lib/site/launch.ts` if it is someone else.
2. Read the registration into the register, and put its slug in `UK2_PROJECT` in `lib/site/launch.ts`. `/godrej-upper-kharadi` then
   redirects to the launch domain.
3. Nothing to do for the domains: they already reach the site, and `/` on them turns into the launch page.
4. Correct `brief` from Godrej's own sheet and fill `brief.confirmed`.
5. Add the domains to the websites allowed on the Maps Embed key in Google Cloud, or Google's map stays blank there.
6. Check the page's figures against the MahaRERA record, add the project's MahaRERA QR code (the page has no place for it yet),
   send one test enquiry and find it on the agent's lead board.

Preview: `LAUNCH_UK2_PREVIEW=1` with `npx next dev --webpack`, then `/launch/godrej-upper-kharadi`. It is marked unpublished and a
production server ignores the setting. (On 2026-12-30 `next dev` failed on `instrumentation.ts`'s `node:http` import; the
preview was drawn from a copy without that file.)
