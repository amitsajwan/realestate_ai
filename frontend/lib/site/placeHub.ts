/**
 * Place hubs (docs/plan/seo-system.md section 4, "Place hub"; owner's "Upper Kharadi hub merge plan", 2026-12-16): a place whose
 * `/pune/<place>` page is the one page for the bare search ("upper kharadi"), with its live list, facts and area summary.
 *
 * Google spread "upper kharadi" over ten of our pages (Search Console, 2026-12-16: 264 impressions, no clicks), and the place
 * page was not among them. A hub takes in the pages that only repeat part of it: its New launches list (3 projects, 60% the same as the
 * place's other lists) becomes the hub's New launches section, its /commute page the Connectivity section, and the old
 * /localities/<place> address points at the hub. Each folded address answers a permanent redirect straight to the hub (proxy.ts),
 * leaves the sitemap, and every link the site makes to it names the hub instead, so no page sends Google through a redirect.
 *
 * Stage 1 of the plan: the written guide (/guides/<place>, lib/site/areaGuide.ts) stays live and unchanged beside the hub, each
 * linking to the other, until the hub shows for the search; folding the guide in is stage 2.
 *
 * No imports: lib/site/paths.ts reads this, and proxy.ts runs it on every request.
 */

/** The places whose /pune/<place> page is a hub (components/area/PlaceHub). */
export const PLACE_HUBS: ReadonlySet<string> = new Set(['upper-kharadi'])

export const isPlaceHub = (slug: string): boolean => PLACE_HUBS.has(slug)

/** A hub's sub-page that is now a section of the hub: segment -> the section's id on the hub. */
export const FOLDED_SECTIONS: Readonly<Record<string, string>> = { 'new-launches': 'new-launches', commute: 'connectivity' }

/** Where a folded address now answers: `/pune/<hub>/new-launches` -> `/pune/<hub>#new-launches`, `/pune/<hub>/commute` ->
 *  `/pune/<hub>#connectivity`, `/localities/<hub>` -> `/pune/<hub>`; null for every other address (including the hub's other lists,
 *  such as /pune/upper-kharadi/2-bhk, which stay pages of their own). The query and any trailing slash are ignored. */
export function foldedInto(path: string): string | null {
  const p = path.split(/[?#]/)[0].replace(/\/+$/, '')
  let m = /^\/pune\/([a-z0-9-]+)\/([a-z0-9-]+)$/.exec(p)
  if (m && PLACE_HUBS.has(m[1]) && FOLDED_SECTIONS[m[2]]) return `/pune/${m[1]}#${FOLDED_SECTIONS[m[2]]}`
  m = /^\/localities\/([a-z0-9-]+)$/.exec(p)
  if (m && PLACE_HUBS.has(m[1])) return `/pune/${m[1]}`
  return null
}
