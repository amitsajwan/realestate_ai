import React from 'react'
import type { Metadata } from 'next'
import Link from 'next/link'
import MarketingShell from '@/components/marketing/MarketingShell'
import StampDutyCalculator from '@/components/site/StampDutyCalculator'
import { getMarketingConfig } from '@/lib/marketing/config'
import { LOCALITIES } from '@/lib/marketing/localities'
import { breadcrumbJsonLd, jsonLdString, pageMetadata } from '@/lib/marketing/seo'
import { getPlacePrices } from '@/lib/site/facets'
import { longDay, placePath } from '@/lib/site/register'
import { areaCostRow, rupees, STAMP_DUTY_PATH, STAMP_PARTS, stampCost, stampFaq, type AreaCostRow } from '@/lib/site/stampDuty'

/** Stamp duty and registration in Pune: a page buyers search for all year ("stamp duty in pune", "registration charges pune"),
 *  even when they are not yet looking at a project (owner 2026-12-04: "add pages that get more clicks, even if they don't sell
 *  property"). What no other guide has: what a usual 2 BHK costs in all in each of our areas, from our own price readings. */
// kept a day and remade by the rebuild loop (lib/site/api KEEP_S); the copy the build makes has no area table (no API there), so a
// deploy has it remade before visitors see it (app/internal/remake-built-pages)
export const revalidate = 86400

const TITLE = 'Stamp Duty and Registration Charges in Pune (2026): Calculator'
const DESCRIPTION = 'Stamp duty in Pune is 7% inside PMC and PCMC (6% for women), plus 1% registration up to ₹30,000. Work out your flat\'s cost, and see a usual 2 BHK\'s all-in cost in eight Pune areas.'
const EXAMPLE_LAKH = 80

export const metadata: Metadata = pageMetadata(getMarketingConfig(), { title: TITLE, description: DESCRIPTION, path: STAMP_DUTY_PATH })

async function areaRows(): Promise<{ rows: AreaCostRow[]; asOf: string | null }> {
  const got = await Promise.all(LOCALITIES.map((l) => getPlacePrices(l.slug).catch(() => null)))
  const rows = LOCALITIES.map((l, i) => areaCostRow({ key: l.key, slug: l.slug, name: l.name }, got[i]?.usual))
  const asOf = got.map((g) => g?.as_of).filter((d): d is string => !!d).sort().pop() ?? null
  return { rows, asOf }
}

const H2 = 'text-2xl font-bold tracking-tight text-slate-900'
const P = 'mt-3 leading-relaxed text-slate-700'

export default async function StampDutyPage() {
  const cfg = getMarketingConfig()
  const example = stampCost(EXAMPLE_LAKH * 1e5)
  const faq = stampFaq(example)
  const { rows, asOf } = await areaRows()
  const shown = rows.filter((r) => r.low && r.high)
  return (
    <MarketingShell>
      <article className="mx-auto max-w-3xl px-4 py-10 sm:py-14" data-testid="stamp-duty-page">
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString({
          '@context': 'https://schema.org', '@type': 'FAQPage',
          mainEntity: faq.map((f) => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })),
        }) }} />
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLdString(breadcrumbJsonLd(cfg.siteUrl, [
          { name: 'Home', path: '/' }, { name: 'Stamp duty in Pune', path: STAMP_DUTY_PATH },
        ])) }} />
        <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">Stamp duty and registration charges in Pune</h1>
        <p className="mt-5 text-lg leading-relaxed text-slate-800" data-testid="stamp-answer">
          Inside PMC and PCMC limits, stamp duty is <strong>7%</strong> of the flat&apos;s agreement value (<strong>6%</strong> when it is
          bought in a woman&apos;s name), and registration is <strong>1%, at most ₹30,000</strong>. On a {rupees(example.price)} flat
          that is {rupees(example.stamp)} stamp duty and {rupees(example.registration)} registration; with 5% GST on a flat being
          built, {rupees(example.total)} in all.
        </p>

        <section aria-labelledby="calc-title" className="mt-8">
          <h2 id="calc-title" className={H2}>Work out your flat&apos;s cost</h2>
          <div className="mt-4"><StampDutyCalculator initialLakh={EXAMPLE_LAKH} /></div>
        </section>

        <section aria-labelledby="rates-title" className="mt-10">
          <h2 id="rates-title" className={H2}>What the 7% is made of</h2>
          <table className="mt-4 w-full text-left text-sm">
            <thead><tr className="border-b border-slate-300 text-slate-600"><th className="py-2 pr-3 font-medium">Part</th><th className="py-2 font-medium">Rate</th></tr></thead>
            <tbody>
              {STAMP_PARTS.map((s) => <tr key={s.label} className="border-b border-slate-100"><td className="py-2 pr-3 text-slate-800">{s.label}</td><td className="py-2 text-slate-900">{Math.round(s.rate * 100)}%</td></tr>)}
              <tr className="border-b border-slate-100"><td className="py-2 pr-3 font-semibold text-slate-900">In all (6% in a woman&apos;s name)</td><td className="py-2 font-semibold text-slate-900">7%</td></tr>
              <tr><td className="py-2 pr-3 text-slate-800">Registration fee</td><td className="py-2 text-slate-900">1%, at most ₹30,000</td></tr>
            </tbody>
          </table>
          <p className={P}>
            Stamp duty is charged on the agreement value or the ready reckoner value of the flat, whichever is higher. The woman&apos;s
            concession is for a home in her name; for joint names with a man, ask the sub-registrar which rate applies. GST is not
            part of stamp duty: 5% on a flat being built (1% on an affordable one, up to ₹45 L and 90 sq m carpet), none once the
            builder has the occupancy certificate.
          </p>
        </section>

        {shown.length > 0 && (
          <section aria-labelledby="areas-title" className="mt-10" data-testid="stamp-areas">
            <h2 id="areas-title" className={H2}>A usual 2 BHK&apos;s cost in all, by area</h2>
            <p className={P}>
              The usual 2 BHK price band in each area, all inclusive and rounded, from the builders&apos; and property sites&apos;
              prices we read{asOf ? ` (${longDay(asOf)})` : ''}, with the agreement value and the 7% stamp duty inside it (5% GST and
              registration make up the rest).
            </p>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[520px] text-left text-sm">
                <thead><tr className="border-b border-slate-300 text-slate-600">
                  <th className="py-2 pr-3 font-medium">Area</th><th className="py-2 pr-3 font-medium">Agreement value</th>
                  <th className="py-2 pr-3 font-medium">Stamp duty</th><th className="py-2 font-medium">2 BHK price, all in</th>
                </tr></thead>
                <tbody>
                  {shown.map((r) => (
                    <tr key={r.key} className="border-b border-slate-100">
                      <td className="py-2 pr-3"><Link href={placePath(r.slug)} className="text-[#0f2340] underline underline-offset-2">{r.name}</Link> <span className="text-xs text-slate-500">{r.body}</span></td>
                      <td className="py-2 pr-3 text-slate-800">{rupees(r.low!.price)} to {rupees(r.high!.price)}</td>
                      <td className="py-2 pr-3 text-slate-800">{rupees(r.low!.stamp)} to {rupees(r.high!.stamp)}</td>
                      <td className="py-2 font-medium text-slate-900">{rupees(r.low!.total)} to {rupees(r.high!.total)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.some((r) => r.band && !r.body) && (
              <p className="mt-3 text-sm text-slate-600">
                {rows.filter((r) => r.band && !r.body).map((r) => r.name).join(', ')}: outside PMC and PCMC limits, so its stamp duty
                rate differs; ask the sub-registrar for the property&apos;s survey number.
              </p>
            )}
          </section>
        )}

        <section aria-labelledby="pay-title" className="mt-10">
          <h2 id="pay-title" className={H2}>When and how it is paid</h2>
          <ol className="mt-3 list-decimal space-y-2 pl-5 text-slate-700">
            <li>Stamp duty and registration are paid when the agreement for sale is registered, usually soon after you book, not at possession.</li>
            <li>Pay online through the state&apos;s GRAS system (gras.mahakosh.gov.in) and keep the challan; the builder&apos;s team often fills it in for you.</li>
            <li>Register at the sub-registrar&apos;s office for the property, with both sides and two witnesses present, or by e-registration where the builder offers it.</li>
            <li>Banks do not lend stamp duty or registration: they come from your own cash, on top of the down payment.</li>
          </ol>
        </section>

        <section aria-labelledby="faq-title" className="mt-10">
          <h2 id="faq-title" className={H2}>Questions buyers ask</h2>
          <dl className="mt-4 space-y-5">
            {faq.map((f) => (
              <div key={f.q}><dt className="font-semibold text-slate-900">{f.q}</dt><dd className="mt-1 leading-relaxed text-slate-700">{f.a}</dd></div>
            ))}
          </dl>
        </section>

        <p className="mt-10 text-sm text-slate-600">
          Rates as set by Maharashtra&apos;s Department of Registration and Stamps for homes inside PMC and PCMC limits; the
          department&apos;s site (igrmaharashtra.gov.in) has the official figures. Before you book, see{' '}
          <Link href="/check" className="text-[#0f2340] underline underline-offset-2">what the project&apos;s possession date did on MahaRERA</Link>.
        </p>
      </article>
    </MarketingShell>
  )
}
