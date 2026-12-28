# A coming launch, before MahaRERA registers it

RERA bars advertising a project, or collecting interest in it, before MahaRERA has registered it, agents included. So a
coming launch gets one plain information page and nothing that takes an enquiry.

The first is Godrej's in Upper Kharadi ("UK2", domains `godrejuk2.in` and `godrejuk2kharadi.in`). No registration for it was
listed on 2026-12-28.

## The page

`/godrej-upper-kharadi` on the main site (owner, 2026-12-28: "Put it live"): the announced land purchases with their sources,
"not yet registered on MahaRERA", the builder's registered projects nearby with their numbers, under the builder's logo as its
builder page has it (never in the header), schools and drive times. It has no form, chat, call or WhatsApp button, price or
size, links to no page that takes an enquiry, is kept out of search, and says it is not the builder's site.

`lib/site/launch.ts` holds what it says, `lib/site/launchLists.ts` picks the listed projects from our register (not from any
other property site; none under a MahaRERA warning, finished or sold out), `components/site/LaunchInfoPage.tsx` draws it.

The two domains forward to the page at the registrar. Nothing in this repository points them anywhere.

## Once the project is registered

A lead-form launch page served on the domains themselves was built and then left out of the merge, so it cannot be reached
(owner approved the plain page only). It is in pull request 244 at commit `95f254c`: `components/site/LaunchPage.tsx`,
`app/launch/godrej-upper-kharadi/page.tsx`, the host rewrite in `proxy.ts`, and the registration gate in `lib/site/launch.ts`.
Bring it back only with the registration number on the page and the owner's yes, and ask whether the named agent is the
builder's channel partner for the project.
