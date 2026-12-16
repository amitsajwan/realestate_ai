import { isPlaceHub } from './placeHub'

/**
 * Where a link to an area's guide goes. An area with a full guide of its own (`/guides/<slug>`, a topic page) has one page for
 * search: its locality page names the guide as canonical and leaves the sitemap (265ed70f). A canonical is only a hint, and
 * Google kept showing /localities/upper-kharadi beside the guide for "upper kharadi" because every link on the site still
 * pointed at the locality page (Search Console, 2026-11-23: 118 impressions on it, the guide linked from nowhere). So the
 * site's own links name the same page as the canonical. That was not enough either (Google kept the locality page as its own
 * canonical), so from 2026-11-23 /localities/<slug> redirects to the guide, which is the whole area page (components/area/AreaPage).
 *
 * From 2026-12-16 Upper Kharadi's /pune/upper-kharadi is a place hub (lib/site/placeHub.ts) and /localities/upper-kharadi goes
 * there; the same day the guide was folded into the hub too (stage 2), so links to the area's page name the hub.
 *
 * Kept here rather than read from the topics API because the links sit in pages that render without it; an area joins this
 * list when its topic page goes live.
 */
export const AREA_GUIDES: ReadonlySet<string> = new Set(['upper-kharadi'])

/** The area's one page: a place hub (lib/site/placeHub.ts) took in its guide and locality page, else the guide, else the locality. */
export const areaGuidePath = (slug: string): string =>
  isPlaceHub(slug) ? `/pune/${slug}` : AREA_GUIDES.has(slug) ? `/guides/${slug}` : `/localities/${slug}`
