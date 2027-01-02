import React from 'react'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import type { Metadata } from 'next'
import MarketingShell from '@/components/marketing/MarketingShell'
import { longDate } from '@/components/localities/areaStats'
import { getMarketingConfig } from '@/lib/marketing/config'
import { breadcrumbJsonLd, jsonLdString, pageMetadata } from '@/lib/marketing/seo'
import { areaGuidePath } from '@/lib/site/areaGuide'
import { REPORT_BASE, type MonthlyReport, getMonthlyReport, reportPath } from '@/lib/site/monthlyReport'

/** One month's report from the tracker's readings (docs/plan/seo-system.md 8b, H4): the figures a journalist can quote, with
 *  the CSV behind them. A month with too little to compare has no page. */
export const dynamic = 'force-dynamic'

const SHOWN = 10
const fmt = (n: number) => n.toLocaleString('en-IN')
const count = (n: number, word: string) => `${fmt(n)} ${word}${n === 1 ? '' : 's'}`

const title = (r: MonthlyReport) => `Pune home bookings and possession dates, ${r.label}`
const summary = (r: MonthlyReport) =>
  `In ${r.label}, MahaRERA booking counts rose by ${count(r.totals.booked, 'home')} across ${count(r.totals.with_bookings, 'project')} in the Pune areas we cover, and ${count(r.totals.moved, 'project')} moved a possession date 3 months or more later.`

type Props = { params: Promise<{ month: string }> }

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { month } = await params
  const report = await getMonthlyReport(month)
  if (!report) return { robots: { index: false, follow: true } }
  return pageMetadata(getMarketingConfig(), { title: title(report), description: summary(report), path: reportPath(month) })
}

const Name = ({ p }: { p: { name: string; page?: string | null } }) => (
  p.page ? <Link href={p.page} className="font-semibold text-[#0f2340] underline underline-offset-2">{p.name}</Link> : <span className="font-semibold">{p.name}</span>
)

export default async function MonthlyReportPage({ params }: Props) {
  const { month } = await params
  const r = await getMonthlyReport(month)
  if (!r) notFound()
  const cfg = getMarketingConfig()
  const url = cfg.siteUrl + reportPath(month)
  const dataset = {
    '@context': 'https://schema.org',
    '@type': 'Dataset',
    name: title(r),
    description: summary(r),
    url,
    creator: { '@type': 'Organization', name: cfg.businessName, url: cfg.siteUrl },
    isBasedOn: 'https://maharera.maharashtra.gov.in/',
    spatialCoverage: { '@type': 'Place', name: 'Pune, Maharashtra, India' },
    temporalCoverage: r.month,
    isAccessibleForFree: true,
    variableMeasured: ['Homes newly booked by area', 'Projects with new bookings', 'Projects whose possession date moved later'],
    distribution: [{ '@type': 'DataDownload', encodingFormat: 'text/csv', contentUrl: url + '/csv' }],
  }
  return (
    <MarketingShell>
      <article className="mx-auto max-w-4xl px-4 py-10 sm:py-14">
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(dataset) }} />
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(breadcrumbJsonLd(cfg.siteUrl, [
          { name: 'Home', path: '/' }, { name: 'Pune MahaRERA tracker', path: REPORT_BASE }, { name: r.label, path: reportPath(month) },
        ])) }} />
        <p className="text-sm"><Link href={REPORT_BASE} className="text-[#0f2340] underline underline-offset-2">Pune MahaRERA tracker</Link></p>
        <h1 className="mt-3 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">{title(r)}</h1>
        <p className="mt-3 text-lg leading-relaxed text-slate-700" data-testid="report-answer">{summary(r)}</p>
        <p className="mt-2 text-sm text-slate-600">
          Compared: {count(r.totals.compared, 'project')} whose booking count we had read before {r.label} began. Builders file counts
          every quarter, so a rise can include homes booked before the month. Source: {r.source}.
        </p>
        <p className="mt-3"><a href={reportPath(month) + '/csv'} className="font-semibold text-[#0f2340] underline underline-offset-2">Download these figures (CSV)</a></p>

        <h2 className="mt-10 text-2xl font-semibold text-slate-900">By area</h2>
        <div className="mt-4 overflow-x-auto rounded-2xl border border-slate-200">
          <table className="w-full min-w-[480px] border-collapse text-left text-sm">
            <caption className="sr-only">Homes newly booked and possession dates moved by Pune area, {r.label}</caption>
            <thead className="bg-[#fbf6ea] text-slate-900">
              <tr>
                <th scope="col" className="p-3 font-semibold">Area</th>
                <th scope="col" className="p-3 text-right font-semibold">Homes newly booked</th>
                <th scope="col" className="p-3 text-right font-semibold">Projects with new bookings</th>
                <th scope="col" className="p-3 text-right font-semibold">Dates moved later</th>
              </tr>
            </thead>
            <tbody>
              {r.areas.map((a) => (
                <tr key={a.key} className="border-t border-slate-200">
                  <th scope="row" className="p-3 font-medium"><Link href={areaGuidePath(a.slug)} className="text-[#0f2340] underline underline-offset-2">{a.name}</Link></th>
                  <td className="p-3 text-right">{fmt(a.booked)}</td>
                  <td className="p-3 text-right">{fmt(a.with_bookings)} of {fmt(a.compared)}</td>
                  <td className="p-3 text-right">{fmt(a.moved)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {r.booked.length > 0 && (
          <section className="mt-10" aria-labelledby="booked">
            <h2 id="booked" className="text-2xl font-semibold text-slate-900">Most homes newly booked</h2>
            <ul className="mt-3 list-none space-y-2 p-0" data-testid="report-booked">
              {r.booked.slice(0, SHOWN).map((p) => (
                <li key={p.regno} className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-800">
                  <Name p={p} /> ({p.area}): {count(p.homes, 'home')}
                  <span className="block text-xs text-slate-500">{p.registrations > 1 ? `${p.registrations} MahaRERA registrations together` : `MahaRERA ${p.regno}`}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {r.moved.length > 0 && (
          <section className="mt-10" aria-labelledby="moved">
            <h2 id="moved" className="text-2xl font-semibold text-slate-900">Possession dates that moved</h2>
            <p className="mt-2 text-sm text-slate-600">Not counting the 4 months MahaRERA added to most projects in August 2026 (Order 66/2026).</p>
            <ul className="mt-3 list-none space-y-2 p-0" data-testid="report-moved">
              {r.moved.slice(0, SHOWN).map((p) => (
                <li key={p.regno} className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-800">
                  <Name p={p} /> ({p.area}): {longDate(p.from)} to {longDate(p.to)}, {count(p.months, 'month')} later
                  <span className="block text-xs text-slate-500">{p.builder ? `${p.builder}, ` : ''}MahaRERA {p.regno}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        <section className="mt-10 rounded-2xl border border-slate-200 bg-slate-50 p-5" aria-labelledby="cite">
          <h2 id="cite" className="text-xl font-semibold text-slate-900">Use these figures</h2>
          <p className="mt-2 text-slate-700">Quote them with this credit and link:</p>
          <p className="mt-3 rounded-lg bg-white p-3 text-sm text-slate-800">Source: {cfg.businessName} Pune MahaRERA tracker, {r.label} ({url}), from MahaRERA public records.</p>
        </section>
      </article>
    </MarketingShell>
  )
}
