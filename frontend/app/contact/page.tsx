import React from 'react'
import Link from 'next/link'
import type { Metadata } from 'next'
import MarketingShell from '@/components/marketing/MarketingShell'
import { getMarketingConfig } from '@/lib/marketing/config'
import { breadcrumbJsonLd, jsonLdString, organizationJsonLd, pageMetadata } from '@/lib/marketing/seo'
import { brandProfiles } from '@/lib/marketing/social'
import { BRAND_NAME, BRAND_NAME_DEVANAGARI } from '@/lib/brand'
import { PARTNER, siteTeam, teamForOrganization } from '@/lib/site/team'

// Who answers for the site and how to reach them: the Avasetu team (lib/site/team), and our partner (owner 2026-12-29). /contact
// answered 404 before 2026-11-13, and a site about a money decision with no way to reach anyone is what Google's raters are told
// to distrust (rater guidelines 2.5.3).

const PATH = '/contact'
const TITLE = `Contact ${BRAND_NAME}: the Avasetu team, Pune`
const DESCRIPTION = `Reach the team behind ${BRAND_NAME} on WhatsApp, by email or through the enquiry form. We answer every enquiry and fix a page that is wrong.`

export const metadata: Metadata = pageMetadata(getMarketingConfig(), { title: TITLE, description: DESCRIPTION, path: PATH })

const h2 = 'text-2xl font-semibold tracking-tight text-slate-900'
const p = 'mt-3 leading-relaxed text-slate-800'
const a = 'font-semibold text-[#0f2340] underline underline-offset-2'

export default function ContactPage() {
  const cfg = getMarketingConfig()
  const team = siteTeam()
  const org = { ...organizationJsonLd(cfg, DESCRIPTION, brandProfiles()), alternateName: [BRAND_NAME_DEVANAGARI], ...teamForOrganization(cfg.siteUrl, team) }
  const ld = [
    { '@context': 'https://schema.org', '@type': 'ContactPage', name: TITLE, url: cfg.siteUrl + PATH, description: DESCRIPTION, mainEntity: org },
    breadcrumbJsonLd(cfg.siteUrl, [{ name: 'Home', path: '/' }, { name: 'Contact', path: PATH }]),
  ]
  return (
    <MarketingShell>
      {ld.map((x, i) => <script key={i} type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(x) }} />)}
      <article className="mx-auto max-w-3xl px-4 py-10 sm:py-14">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">Contact {BRAND_NAME}</h1>
        <p className="mt-4 text-lg leading-relaxed text-slate-800">
          {BRAND_NAME} is run by the {team.name} in Pune, which {team.what}.
        </p>

        <section aria-labelledby="reach-title" className="mt-10" data-testid="contact-team">
          <h2 id="reach-title" className={h2}>How to reach us</h2>
          <dl className="mt-4 grid gap-x-6 gap-y-3 sm:grid-cols-[10rem_1fr]">
            {team.whatsappUrl && <>
              <dt className="font-semibold text-slate-900">WhatsApp</dt>
              <dd><a href={team.whatsappUrl} className={a}>{team.whatsappDisplay}</a></dd>
            </>}
            {team.email && <>
              <dt className="font-semibold text-slate-900">Email</dt>
              <dd><a href={`mailto:${team.email}`} className={a}>{team.email}</a></dd>
            </>}
          </dl>
          <p className={p}>
            Or <a href="/enquire?src=contact" className={a}>tell us what you need</a> and we WhatsApp you back; we call only if you ask. We never share your
            number without your OK.
          </p>
        </section>

        <section aria-labelledby="partner-title" className="mt-10" data-testid="contact-partner">
          <h2 id="partner-title" className={h2}>Our partner</h2>
          <p className={p}>
            <a href={PARTNER.path} className={a}>{PARTNER.name}</a> is a property agent at {PARTNER.office}, MahaRERA agent registration{' '}
            {PARTNER.rera}. It {PARTNER.what}. <a href={PARTNER.teamPath} className={a}>Meet its team</a>.
          </p>
        </section>

        <section aria-labelledby="fix-title" className="mt-10">
          <h2 id="fix-title" className={h2}>Found a mistake on a page?</h2>
          <p className={p}>
            Write to us or use the <a href="/enquire?src=about_correction" className={a}>enquiry form</a> with the project&apos;s name. We check
            it against MahaRERA and the builder&apos;s documents and fix the page, which then shows the new date.{' '}
            <Link href="/about#how-we-check" className={a}>How we check every project</Link>.
          </p>
        </section>

        <p className="mt-10 rounded-lg bg-slate-50 px-4 py-3 text-sm text-slate-700">
          Agents list homes on this site, and each listing says whose it is. That never moves a project up {BRAND_NAME}&apos;s lists,
          which are worked out from MahaRERA records by the same rules for every project.
        </p>
      </article>
    </MarketingShell>
  )
}
