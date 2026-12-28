import React from 'react'
import type { Metadata } from 'next'
import { redirect } from 'next/navigation'
import LaunchInfoPage from '@/components/site/LaunchInfoPage'
import { getMarketingConfig } from '@/lib/marketing/config'
import { godrejUk2, isLive } from '@/lib/site/launch'
import { getLaunchLists } from '@/lib/site/launchLists'
import { getPlaceResearch } from '@/lib/site/research'

// whether the project is registered is a setting the build does not have, and the lists move with the register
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
  if (isLive(launch)) redirect(`https://${launch.hosts[0]}/`)   // registered: the launch page takes over
  const [lists, research] = await Promise.all([getLaunchLists(launch), getPlaceResearch(launch.info.place, true)])
  const blocks = research.ok && research.data ? research.data.blocks : {}
  return (
    <LaunchInfoPage launch={launch} projects={lists.builder.filter((p) => launch.near.includes(p.place || p.area || ''))} logo={lists.logo}
      schools={blocks.schools ?? null} commute={blocks.commute ?? null} />
  )
}
