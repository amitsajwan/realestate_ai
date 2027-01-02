import React from 'react'
import type { Metadata } from 'next'
import Link from 'next/link'
import MarketingShell from '@/components/marketing/MarketingShell'
import EnquiryForm from '@/components/site/EnquiryForm'
import { RailCard } from '@/components/site/ListCard'
import { BRAND_NAME, HOUSE_AGENT_SLUG } from '@/lib/brand'
import { getMarketingConfig } from '@/lib/marketing/config'
import { LOCALITIES } from '@/lib/marketing/localities'
import { breadcrumbJsonLd, jsonLdString, pageMetadata } from '@/lib/marketing/seo'
import { AVASETU_SITE_VARS } from '@/lib/marketing/siteTheme'
import { getFacetQuiet, getFacets } from '@/lib/site/facets'
import { whatsappLink } from '@/lib/site/links'
import { NRI_FAQ, NRI_PATH, NRI_SOURCES, NRI_TOPIC, NRI_WHATSAPP_MESSAGE, RULES_READ, STAMP_DUTY_PATH, pickLaunches } from '@/lib/site/nri'
import { longDay } from '@/lib/site/register'
import { PARTNER, siteTeam } from '@/lib/site/team'

// the launches come from the areas' own lists, so the page is kept a day and remade like them (lib/site/api KEEP_S)
export const revalidate = 86400

const TITLE = 'NRI Home Buying in Pune: New Launches and Checks'
const DESCRIPTION = 'Buying a Pune home from abroad: new MahaRERA-registered launches, what to check before you book, and who helps.'

export const metadata: Metadata = pageMetadata(getMarketingConfig(), { title: TITLE, description: DESCRIPTION, path: NRI_PATH })

const H2 = 'text-2xl font-bold tracking-tight text-slate-900'
const P = 'mt-3 leading-relaxed text-slate-700'
const A = 'font-semibold text-[#0f2340] underline underline-offset-2'

export default async function NriPage() {
  const cfg = getMarketingConfig()
  const [lists, facets] = await Promise.all([
    Promise.all(LOCALITIES.map((l) => getFacetQuiet(l.slug, ['new-launches']))),
    getFacets().catch(() => []),
  ])
  const launches = pickLaunches(lists.map((l) => l?.rows))
  const areas = new Set(LOCALITIES.map((l) => l.slug))
  const areaName = new Map(LOCALITIES.map((l) => [l.slug, l.name]))
  // each area's whole new-launch list, where it is a page of its own
  const allLaunches = facets.filter((f) => f.intent === 'new-launches' && f.indexable && areas.has(f.place_slug) && !f.builder && !f.possession && !f.bhk && !f.budget)
  const team = siteTeam()
  const wa = whatsappLink(cfg.whatsappDigits, NRI_WHATSAPP_MESSAGE)
  return (
    <MarketingShell hot={false}>
      <article className="mx-auto max-w-3xl px-4 py-10 sm:py-14" data-testid="nri-page">
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString({
          '@context': 'https://schema.org', '@type': 'FAQPage',
          mainEntity: NRI_FAQ.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })),
        }) }} />
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(breadcrumbJsonLd(cfg.siteUrl, [
          { name: 'Home', path: '/' }, { name: 'Buying from abroad', path: NRI_PATH },
        ])) }} />
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">Buying a home in Pune from abroad</h1>
        <p className="mt-5 text-lg leading-relaxed text-slate-800">
          NRIs and OCI cardholders can buy a home in India; agricultural land, farmhouses and plantation property are the
          exceptions. See new launches in Pune and check each project&apos;s public record from wherever you are.
        </p>
        <p className="mt-5 flex flex-wrap gap-3">
          <a href="#enquire" className="inline-flex min-h-[48px] items-center rounded-full bg-amber-400 px-6 font-bold text-slate-900 no-underline">Tell us what you need</a>
          {wa && (
            <a href={wa} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[48px] items-center rounded-full border border-slate-300 px-6 font-bold text-[#0f2340] no-underline">
              WhatsApp us<span className="sr-only"> (opens WhatsApp)</span>
            </a>
          )}
        </p>

        {launches.length > 0 && (
          <section aria-labelledby="launches-title" className="mt-10" data-testid="nri-launches">
            <h2 id="launches-title" className={H2}>New launches in Pune, to live in or to invest</h2>
            <p className={P}>
              Newly registered with MahaRERA, one from each area, with the price where it is published. We do not promise returns
              or rent: compare the price, the possession date and the builder&apos;s record.
            </p>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              {launches.map((r) => <RailCard key={r.slug} r={r} />)}
            </div>
            {allLaunches.length > 0 && (
              <p className={P}>
                All new launches in{' '}
                {allLaunches.map((f, i) => (
                  <React.Fragment key={f.path}>{i > 0 && ', '}<Link href={f.path} className={A}>{areaName.get(f.place_slug)}</Link></React.Fragment>
                ))}.
              </p>
            )}
          </section>
        )}

        <section aria-labelledby="check-title" className="mt-10">
          <h2 id="check-title" className={H2}>What you can check from anywhere</h2>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-slate-700">
            <li>The project&apos;s MahaRERA registration number, with a link to the state&apos;s own register.</li>
            <li>The possession date the builder filed, and every change to it.</li>
            <li>How many homes are booked, as the builder filed, and the builder&apos;s other Pune projects.</li>
            <li>Court cases listed on MahaRERA, where we have read the project&apos;s page there.</li>
            <li>Prices, each with where it came from and when we read it. Where we have no price, we say so.</li>
          </ul>
          <p className={P}>
            <Link href="/check" className={A}>Check a project</Link> or <Link href="/projects" className={A}>look through projects</Link>.
            {' '}<Link href="/how-we-check" className={A}>How we check facts</Link>.
          </p>
        </section>

        <section aria-labelledby="who-title" className="mt-10" data-testid="nri-who">
          <h2 id="who-title" className={H2}>Who you deal with</h2>
          <p className={P}>
            {BRAND_NAME} is run by the {team.name} in Pune, which {team.what}.
          </p>
          <p className={P}>
            Our partner is <a href={PARTNER.path} className={A}>{PARTNER.name}</a>, a property agent at {PARTNER.office}, MahaRERA
            agent registration {PARTNER.rera}. It {PARTNER.what}.
          </p>
          <p className={P}>
            You pay {BRAND_NAME} no brokerage. An agent who sells you a home is usually paid by the builder when you book; ask how
            they are paid.
          </p>
        </section>

        <section aria-labelledby="not-title" className="mt-10">
          <h2 id="not-title" className={H2}>What we do not do</h2>
          <ul className="mt-3 list-disc space-y-2 pl-5 text-slate-700">
            <li>We do not give legal or tax advice. Use a property lawyer and a tax adviser.</li>
            <li>We do not manage or rent out homes.</li>
            <li>We do not promise returns, rent, or a possession date of our own.</li>
          </ul>
          <p className={P}>See <Link href={STAMP_DUTY_PATH} className={A}>stamp duty and registration in Pune</Link> for what is paid on top of the price.</p>
        </section>

        <section aria-labelledby="faq-title" className="mt-10">
          <h2 id="faq-title" className={H2}>Questions NRIs ask</h2>
          <dl className="mt-4 space-y-5">
            {NRI_FAQ.map((f) => (
              <div key={f.q}><dt className="font-semibold text-slate-900">{f.q}</dt><dd className="mt-1 leading-relaxed text-slate-700">{f.a}</dd></div>
            ))}
          </dl>
        </section>

        {/* the form takes its button's colour from these variables */}
        <div className="mt-10 max-w-xl" style={AVASETU_SITE_VARS}>
          <EnquiryForm agentSlug={HOUSE_AGENT_SLUG} agentName={BRAND_NAME} agentPhone={cfg.whatsappDigits} topic={NRI_TOPIC}
            waMessage={NRI_WHATSAPP_MESSAGE} title="Tell us what you are looking for"
            note="From outside India, type your number with + and your country code." submitLabel="Send" />
        </div>

        <p className="mt-10 text-sm text-slate-600">
          General information, not legal or tax advice. Rules read on {longDay(RULES_READ)}:{' '}
          {NRI_SOURCES.map((s, i) => (
            <React.Fragment key={s.href}>{i > 0 && '; '}<a href={s.href} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">{s.label}</a></React.Fragment>
          ))}.
        </p>
      </article>
    </MarketingShell>
  )
}
