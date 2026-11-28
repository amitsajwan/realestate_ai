import React from 'react'
import Link from 'next/link'
import type { Metadata } from 'next'
import PolicyPage, { policyStyle as s } from '@/components/news/PolicyPage'
import { getMarketingConfig } from '@/lib/marketing/config'
import { pageMetadata } from '@/lib/marketing/seo'
import { BRAND_NAME } from '@/lib/brand'
import { fetchCorrections } from '@/lib/news/corrections'
import { formatNewsDate, newsPath } from '@/lib/news/data'
import { POLICY_PATHS } from '@/lib/news/policies'
import { siteTeam } from '@/lib/site/team'

// How to tell us we got something wrong, what we do then, and every correction we have made (owner 2026-11-28). The log is the
// backend's (GET /api/v1/public/news/corrections), read again every minute; an outage says so and never shows an empty log.

export const revalidate = 60

const PATH = POLICY_PATHS.corrections
const TITLE = `Corrections: how ${BRAND_NAME} fixes a mistake, and every fix we made`
const DESCRIPTION = `How to report a mistake in ${BRAND_NAME}'s news, how fast we correct it, and the log of every correction with its date.`

export const metadata: Metadata = pageMetadata(getMarketingConfig(), { title: TITLE, description: DESCRIPTION, path: PATH })

export default async function CorrectionsPage() {
  const team = siteTeam()
  const log = await fetchCorrections()
  return (
    <PolicyPage cfg={getMarketingConfig()} path={PATH} title="Corrections" crumb="Corrections" testId="corrections"
      lead={<p>When we get a fact wrong we correct it, say so on the story with the date, and list it here. We never change a fact quietly.</p>}>

      <section aria-labelledby="report-title" className="mt-10">
        <h2 id="report-title" className={s.h2}>How to tell us about a mistake</h2>
        <ul className={s.ul} data-testid="corrections-contact">
          {team.whatsappUrl && <li>WhatsApp <a href={team.whatsappUrl} className={s.a}>{team.whatsappDisplay}</a></li>}
          {team.email && <li>Email <a href={`mailto:${team.email}`} className={s.a}>{team.email}</a></li>}
          <li>Or the <a href="/enquire?src=news_correction" className={s.a}>enquiry form</a>. All the ways to reach us are on the <Link href="/contact" className={s.a}>contact page</Link>.</li>
        </ul>
        <p className={s.p}>Tell us the story&apos;s headline or link and what is wrong. A link to the record that shows it helps us check faster.</p>
      </section>

      <section aria-labelledby="what-title" className="mt-10">
        <h2 id="what-title" className={s.h2}>What we do</h2>
        <ul className={s.ul}>
          <li>We check what you sent against the source: the MahaRERA record, the official document or the report we named.</li>
          <li>If we were wrong, we correct the story within one working day.</li>
          <li>The story then ends with a note: &ldquo;Corrected &lt;date&gt;: what changed&rdquo;. The same note is listed below.</li>
          <li>A spelling or layout fix that changes no fact is not noted.</li>
          <li>If we were right, we tell you which record shows it.</li>
        </ul>
        <p className={s.p}><Link href={POLICY_PATHS.howWeCheck} className={s.a}>How we check facts</Link>.</p>
      </section>

      <section aria-labelledby="log-title" className="mt-10" data-testid="corrections-log">
        <h2 id="log-title" className={s.h2}>Corrections we have made</h2>
        {!log.ok ? (
          <p className={s.p}>The corrections log is not loading right now. Please try again in a minute.</p>
        ) : log.items.length === 0 ? (
          <p className={s.p}>No corrections yet.</p>
        ) : (
          <ul className="mt-4 list-none space-y-4 p-0">
            {log.items.map((c, i) => (
              <li key={`${c.id}-${i}`} className="rounded-xl border border-slate-200 p-4">
                <p className="text-sm text-slate-600">{formatNewsDate(c.date) || c.date}</p>
                <Link href={newsPath(c.slug)} className="mt-1 block font-bold text-[#0f2340] underline-offset-2 hover:underline">{c.headline || 'The story'}</Link>
                <p className="mt-1 text-slate-800">{c.text}</p>
              </li>
            ))}
          </ul>
        )}
      </section>
    </PolicyPage>
  )
}
