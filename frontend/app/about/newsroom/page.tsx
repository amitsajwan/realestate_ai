import React from 'react'
import Link from 'next/link'
import type { Metadata } from 'next'
import PolicyPage, { policyStyle as s } from '@/components/news/PolicyPage'
import { getMarketingConfig } from '@/lib/marketing/config'
import { pageMetadata } from '@/lib/marketing/seo'
import { BRAND_NAME, TEAM } from '@/lib/brand'
import { POLICY_LINKS, POLICY_PATHS } from '@/lib/news/policies'
import { siteTeam } from '@/lib/site/team'

// The newsroom's masthead (owner 2026-11-28): who stands behind the news, what it is, how to reach it and the rules it keeps.
// The owner chose "Avasetu team" as the byline over any named editor: no person is named here or anywhere on the site.

const PATH = POLICY_PATHS.masthead
const TITLE = `Our newsroom: the ${TEAM} behind ${BRAND_NAME}'s Pune news`
const DESCRIPTION = `Who writes ${BRAND_NAME}'s news, what the newsroom covers, how to reach it and the policies it follows.`

export const metadata: Metadata = pageMetadata(getMarketingConfig(), { title: TITLE, description: DESCRIPTION, path: PATH })

export default function NewsroomPage() {
  const team = siteTeam()
  return (
    <PolicyPage cfg={getMarketingConfig()} path={PATH} title={`The ${TEAM}`} crumb="Our newsroom" testId="newsroom"
      lead={<p>{BRAND_NAME}&apos;s news is written and checked by the {TEAM} in Pune, the same team that runs the site. Every story is
        signed by the team, which answers for it as a whole.</p>}>

      <section aria-labelledby="what-title" className="mt-10">
        <h2 id="what-title" className={s.h2}>What the newsroom is</h2>
        <p className={s.p}>
          A small news desk for people buying a home in Pune. It follows what changes a buyer&apos;s decision (projects registered with
          MahaRERA, roads, metro, water, hospitals, the airport, loan rates and rules) and says where each thing really stands today,
          with its sources and date.
        </p>
        <ul className={s.ul}>
          <li><Link href="/news" className={s.a}>Pune property news</Link>: reports, analysis, stories from our own records and a weekly digest.</li>
          <li><Link href="/news/track" className={s.a}>Trackers</Link>: where each road, metro line and project that keeps changing stands today.</li>
        </ul>
      </section>

      <section aria-labelledby="owner-title" className="mt-10">
        <h2 id="owner-title" className={s.h2}>Who owns it</h2>
        <p className={s.p}>
          {BRAND_NAME} is run by the {TEAM}. It is not an agent&apos;s or a builder&apos;s site, and no agent, builder or listing partner has a
          say in what we publish. <Link href={POLICY_PATHS.funding} className={s.a}>How we make money</Link>. <Link href="/about" className={s.a}>About {BRAND_NAME}</Link>.
        </p>
      </section>

      <section aria-labelledby="contact-title" className="mt-10" data-testid="newsroom-contact">
        <h2 id="contact-title" className={s.h2}>How to reach the newsroom</h2>
        <ul className={s.ul}>
          {team.whatsappUrl && <li>WhatsApp <a href={team.whatsappUrl} className={s.a}>{team.whatsappDisplay}</a></li>}
          {team.email && <li>Email <a href={`mailto:${team.email}`} className={s.a}>{team.email}</a></li>}
          <li>A story tip or a mistake: the <a href="/enquire?src=newsroom" className={s.a}>enquiry form</a> or the <Link href="/contact" className={s.a}>contact page</Link>.</li>
        </ul>
      </section>

      <section aria-labelledby="rules-title" className="mt-10">
        <h2 id="rules-title" className={s.h2}>The rules we keep</h2>
        <ul className={s.ul}>
          {POLICY_LINKS.filter((l) => l.href !== PATH).map((l) => (
            <li key={l.href}><Link href={l.href} className={s.a}>{l.label}</Link></li>
          ))}
        </ul>
      </section>
    </PolicyPage>
  )
}
