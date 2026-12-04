import React from 'react'
import Link from 'next/link'
import type { Metadata } from 'next'
import PolicyPage, { policyStyle as s } from '@/components/news/PolicyPage'
import { getMarketingConfig } from '@/lib/marketing/config'
import { pageMetadata } from '@/lib/marketing/seo'
import { BRAND_NAME } from '@/lib/brand'
import { POLICY_PATHS } from '@/lib/news/policies'

// How each kind of fact is checked, one section per kind (owner 2026-11-28): the news, the project pages and the trackers follow
// the same rules (docs/plan/seo-system.md section 9, docs/plan/news-strategy.md). The structured data names this page as the
// publisher's verificationFactCheckingPolicy.

const PATH = POLICY_PATHS.howWeCheck
const TITLE = `How ${BRAND_NAME} checks facts: MahaRERA, prices, drive times, rent`
const DESCRIPTION = `How every kind of fact in ${BRAND_NAME}'s news and project pages is checked: MahaRERA records, prices, drive times, rent ranges, schools and tracker status.`

export const metadata: Metadata = pageMetadata(getMarketingConfig(), { title: TITLE, description: DESCRIPTION, path: PATH })

const CHECKS: { id: string; title: string; body: React.ReactNode }[] = [
  {
    id: 'projects', title: 'Project facts',
    body: <>Read from the MahaRERA register by the project&apos;s registration number: the possession date the builder filed and every
      change to it, the number of homes, and homes booked (the builder&apos;s own quarterly figure). Each fact shows the date we read it.
      A project with no MahaRERA number is never shown as for sale.</>,
  },
  {
    id: 'prices', title: 'Prices',
    body: <>From the builder&apos;s own site, from two property sites that agree, or from a local agent who quotes it, each with the
      date it was read. A price only one site gives is shown, if at all, as a rounded rough guide marked as one. Where we have no
      price, we say so.</>,
  },
  {
    id: 'drive-times', title: 'Drive times and distances',
    body: <>Measured on Google Maps from the project&apos;s own map pin, never from the middle of an area or from a brochure, with the
      route named. &ldquo;Within 2 km&rdquo; means 2 km from that pin.</>,
  },
  {
    id: 'rent', title: 'Rent',
    body: <>Asked rent from current listings on property portals and our agents' listings, given by flat size as a range with the
      number of listings it comes from and the month. A size is shown only with 10 listings or more. It is what owners ask, not what
      tenants pay, and we say so.</>,
  },
  {
    id: 'schools', title: 'Schools',
    body: <>Named only from the official lists of affiliated schools published by CBSE and CISCE (ICSE and ISC), each placed on the
      map only when its name and pincode match. State Board schools are not listed yet: the board publishes no open list. We give no
      fees and no ratings.</>,
  },
  {
    id: 'reports', title: 'Other outlets’ reports',
    body: <>A report becomes a story only when there is enough in it: two or more reports, or one with five or more facts. Each is named
      and linked. Every number, date and name in our story is checked by code against the reports&apos; own text, and a later report
      that changes the picture comes first.</>,
  },
  {
    id: 'trackers', title: 'Tracker status',
    body: <>A tracker&apos;s status line (approved, land acquisition, work started, open) moves only on a dated report that says so. A
      line can be suggested by a model and goes up once it passes the same checks, but a line saying a road, metro line or hospital is
      open or running, or a move to the last stage, waits for a person on our team: approved is not the same as running.</>,
  },
  {
    id: 'ai-text', title: 'Sentences written by AI',
    body: <>A model writes only from facts checked as above. Its draft is checked for figures, dates and names not in the sources,
      for copied wording, for predictions and for praise. A draft that fails is not published; fixed wording from the checked facts
      takes its place, or nothing does.</>,
  },
]

export default function HowWeCheckPage() {
  return (
    <PolicyPage cfg={getMarketingConfig()} path={PATH} title="How we check facts" crumb="How we check facts" testId="how-we-check"
      lead={<p>Every fact we publish says where it came from and the date it is true from. Here is how each kind is checked before it
        reaches a page or a story.</p>}>
      {CHECKS.map((c) => (
        <section key={c.id} aria-labelledby={`${c.id}-title`} className="mt-10">
          <h2 id={`${c.id}-title`} className={s.h2}>{c.title}</h2>
          <p className={s.p}>{c.body}</p>
        </section>
      ))}
      <section aria-labelledby="wrong-title" className="mt-10">
        <h2 id="wrong-title" className={s.h2}>When a check misses something</h2>
        <p className={s.p}>
          Tell us and we fix it within one working day, with a dated note on the story. <Link href={POLICY_PATHS.corrections} className={s.a}>How to report a mistake</Link>.
        </p>
      </section>
    </PolicyPage>
  )
}
