import React from 'react'
import type { Metadata } from 'next'
import { notFound } from 'next/navigation'
import LaunchPage from '@/components/site/LaunchPage'
import { getMarketingConfig } from '@/lib/marketing/config'
import { godrejUk2, isLive, type Launch } from '@/lib/site/launch'
import { getLaunchLists } from '@/lib/site/launchLists'
import { chatWhatsAppUrl, projectCallUrl } from '@/lib/site/links'
import { getPlaceResearch } from '@/lib/site/research'
import { getRegisterProject, type RegisterProject } from '@/lib/site/register'

// read on each visit: whether it may be shown depends on the register and on settings the build does not have
export const dynamic = 'force-dynamic'

/** What to draw, or null for a 404: not registered, not in our register, or under a MahaRERA warning. */
async function shown(launch: Launch): Promise<{ project: RegisterProject | null } | null> {
  if (isLive(launch)) {
    const project = await getRegisterProject(launch.projectSlug)
    return project && !project.maharera_status && !project.finished ? { project } : null
  }
  return launch.preview ? { project: null } : null
}

export async function generateMetadata(): Promise<Metadata> {
  const launch = godrejUk2()
  const page = await shown(launch)
  if (!page) return { robots: { index: false, follow: false } }
  const name = page.project ? page.project.marketed_name || page.project.name : launch.name
  return {
    title: `${name}: price sheet and site visit`,
    description: page.project
      ? `${name} in Upper Kharadi, MahaRERA ${page.project.regno}. Ask ${launch.agent.name}, a registered agent, for the price sheet or a site visit.`
      : undefined,
    ...(page.project && launch.hosts[0] ? { alternates: { canonical: `https://${launch.hosts[0]}/` } } : { robots: { index: false, follow: false } }),
  }
}

export default async function GodrejUpperKharadiLaunch() {
  const launch = godrejUk2()
  const page = await shown(launch)
  if (!page) notFound()
  const cfg = getMarketingConfig()
  const [lists, research] = await Promise.all([getLaunchLists(launch), getPlaceResearch(launch.info.place, true)])
  const blocks = research.ok && research.data ? research.data.blocks : {}
  return <LaunchPage launch={launch} project={page.project} lists={lists} whatsappDigits={cfg.whatsappDigits} siteUrl={cfg.siteUrl}
    whatsappUrl={chatWhatsAppUrl()} callUrl={projectCallUrl()} schools={blocks.schools ?? null} commute={blocks.commute ?? null} />
}
