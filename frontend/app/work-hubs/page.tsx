import React from 'react'
import type { Metadata } from 'next'
import MarketingShell from '@/components/marketing/MarketingShell'
import { HubList } from '@/components/site/research/HubView'
import { getMarketingConfig } from '@/lib/marketing/config'
import { pageMetadata } from '@/lib/marketing/seo'
import { getRegisterPlaces } from '@/lib/site/register'
import { getHubsOrThrow, HUBS_PATH } from '@/lib/site/research'

// /work-hubs: the IT parks and job centres with pages of their own (docs/plan/pune-intelligence.md C). Rendered per request (the
// API answer itself is kept for an hour, lib/site/research.ts), as /builders and the tracker are: built statically, the image
// build (which cannot reach the API) baked in a noindex page, and the sitemap listed it while it said noindex (2026-12-01).
export const dynamic = 'force-dynamic'

export async function generateMetadata(): Promise<Metadata> {
  const hubs = await getHubsOrThrow()
  const meta = pageMetadata(getMarketingConfig(), {
    title: 'Work Hubs in Pune: IT Parks, Companies and Drive Times',
    description: 'IT parks and job centres in Pune: the companies at each, drive times from each area at 9 am and 6 pm, and the projects being built nearby.',
    path: HUBS_PATH,
  })
  // an empty list is not a page for search
  return hubs.length ? meta : { ...meta, robots: { index: false, follow: true } }
}

export default async function WorkHubsPage() {
  const [hubs, places] = await Promise.all([getHubsOrThrow(), getRegisterPlaces()])
  return (
    <MarketingShell>
      <HubList hubs={hubs} placeNames={new Map(places.map((p) => [p.slug, p.name]))} siteUrl={getMarketingConfig().siteUrl} />
    </MarketingShell>
  )
}
