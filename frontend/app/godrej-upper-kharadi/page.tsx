import React from 'react'
import type { Metadata } from 'next'
import LaunchInfoPage from '@/components/site/LaunchInfoPage'
import { getMarketingConfig } from '@/lib/marketing/config'
import { godrejUk2 } from '@/lib/site/launch'
import { getLaunchLists } from '@/lib/site/launchLists'
import { getPlaceResearch } from '@/lib/site/research'

// the listed projects move with the register, which the build cannot read
export const dynamic = 'force-dynamic'

export function generateMetadata(): Metadata {
  const launch = godrejUk2()
  return {
    title: launch.info.title,
    description: 'What Godrej has announced about land in Upper Kharadi, with registered projects, schools and drive times nearby.',
    alternates: { canonical: getMarketingConfig().siteUrl + launch.info.path },
    // out of search until the project registers, as the site's other unregistered-project pages are
    robots: { index: false, follow: true },
  }
}

export default async function GodrejUpperKharadiInfo() {
  const launch = godrejUk2()
  const [lists, research] = await Promise.all([getLaunchLists(launch), getPlaceResearch(launch.info.place, true)])
  const blocks = research.ok && research.data ? research.data.blocks : {}
  return (
    <LaunchInfoPage launch={launch} projects={lists.builder} logo={lists.logo}
      schools={blocks.schools ?? null} commute={blocks.commute ?? null} />
  )
}
