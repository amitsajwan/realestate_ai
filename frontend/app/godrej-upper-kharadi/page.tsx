import React from 'react'
import type { Metadata } from 'next'
import { redirect } from 'next/navigation'
import LaunchInfoPage from '@/components/site/LaunchInfoPage'
import { godrejUk2, isLive } from '@/lib/site/launch'
import { getLaunchLists } from '@/lib/site/launchLists'
import { getPlaceResearch } from '@/lib/site/research'

// whether the project is registered is a setting the build does not have, and the lists move with the register
export const dynamic = 'force-dynamic'

export function generateMetadata(): Metadata {
  const launch = godrejUk2()
  return {
    title: launch.info.title,
    description: 'Godrej UK2 in Upper Kharadi, Pune: not yet registered on MahaRERA. 3 and 4.5 BHK homes, early details, satellite pictures, map and drive times.',
    // in search (owner, 2026-12-30), unlike the /upcoming/<slug> pages: it says the project is not registered and asks for
    // nothing. Search is given the launch's own domain, not this address, so the two do not compete (owner, same day)
    alternates: { canonical: `https://${launch.hosts[0]}/` },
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
