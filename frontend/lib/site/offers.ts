import { getAgent, getListings, getSitemapEntries } from './api'
import type { AgentOffer } from './finderItems'
import { isSampleListing } from './format'
import { enquiryName } from './theme'
import type { PublicListing } from './types'

/** Priced home types, then photos: which of several agents' listings a project shows, as on its page (backend listings.projectlive). */
function richness(l: PublicListing): number {
  return (l.configurations ?? []).filter((c) => c.price_inr).length * 100 + (l.media ?? []).length
}

/** The live listings of every agent in the sitemap, by MahaRERA number: on this list an agent-listed project shows their sheet.
 *  `keep`: a kept page (the place pages, /projects/details-coming) passes KEEP_S. Next keeps a page only as long as its shortest
 *  read, so with these reads' own 30 s every place page was rendered again on nearly every crawler visit (2026-12-23). A changed
 *  listing still reaches the page in minutes: it dates its project, and the rebuild loop remakes the place's page (backend
 *  areastats/listingshown.py). */
export async function agentOffers(keep?: number): Promise<Map<string, AgentOffer>> {
  const entries = (await getSitemapEntries(keep)).listings
  const slugs = Array.from(new Set(entries.filter((e) => e.rera_no).map((e) => e.agent_slug)))
  const out = new Map<string, AgentOffer>()
  for (const slug of slugs) {
    const [agent, { items }] = await Promise.all([getAgent(slug, keep).catch(() => null), getListings(slug, keep).catch(() => ({ items: [] as PublicListing[] }))])
    if (!agent) continue
    for (const l of items) {
      const regno = (l.rera_no || '').trim().toUpperCase()
      const have = out.get(regno)
      if (regno && !isSampleListing(l.title) && (!have || richness(l) > richness(have.listing))) out.set(regno, { agentName: enquiryName(agent), listing: l })
    }
  }
  return out
}
