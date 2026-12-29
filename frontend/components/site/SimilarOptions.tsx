import React from 'react'
import Link from 'next/link'
import TrackedLink from '@/components/site/TrackedLink'
import { PROJECT_CTA } from '@/lib/site/strings'
import { formatPrice } from '@/lib/site/format'
import { monthYear, type Alternatives } from '@/lib/site/register'

/** Under the hero of a project 90% or more booked: similar projects nearby that still have homes, and one WhatsApp ask for more
 *  of them. Buyers who search a sold-out project want a home in its area, not that project (VJ IndiLife Wakad, 470 of 475
 *  booked, was the most-searched project page on 2026-12-05). With no card to show, the ask stays on its own. */
export default function SimilarOptions({ alt, whatsappUrl, agentSlug = 'avasetu', projectId, what = 'homes' }: {
  alt: Alternatives; whatsappUrl: string | null
  /** what the similar projects still have: "units" for shops and offices */
  what?: string
  /** who the ask goes to and the page's project, so the tap is reported and joins the WhatsApp lead it starts */
  agentSlug?: string; projectId?: string
}) {
  const { cards } = alt
  const near = cards.some((c) => c.near)
  const where = alt.area ? `${near ? 'in and near ' : 'in '}${alt.area}` : 'nearby'
  return (
    <section aria-labelledby="similar-title" data-testid="similar-options" className="mt-6 rounded-2xl border border-emerald-200 bg-emerald-50 p-4 sm:p-5">
      <h2 id="similar-title" className="text-lg font-bold text-slate-900 sm:text-xl">
        {alt.booked_pct}% booked.{' '}
        {cards.length ? `${cards.length} similar project${cards.length === 1 ? '' : 's'} ${where} still ${cards.length === 1 ? 'has' : 'have'} ${what}` : `Ask us for similar projects ${where}`}
      </h2>
      {cards.length > 0 && (
        <ul className="mt-3 grid list-none gap-2 p-0 md:grid-cols-3">
          {cards.map((c) => {
            const line = [c.bhk, c.price_from ? `from ${formatPrice(c.price_from)}${c.price_all_in ? ' all in' : ''}` : null,
              c.completion_now ? `possession ${monthYear(c.completion_now)}` : null].filter(Boolean).join(' · ')
            return (
              <li key={c.slug}>
                <Link href={c.path} className="block min-h-[44px] rounded-xl border border-emerald-200 bg-white px-3 py-2 no-underline hover:border-[#0f2340]" data-testid="similar-card">
                  <span className="block font-semibold text-[#0f2340]">{c.name}</span>
                  {line && <span className="block text-sm text-slate-700">{line}</span>}
                  <span className="block text-xs text-slate-600">
                    {c.booked_pct != null ? `${c.booked_pct}% booked` : 'Bookings not reported'}{c.near && c.area ? ` · ${c.area}` : ''}
                  </span>
                </Link>
              </li>
            )
          })}
        </ul>
      )}
      {whatsappUrl && (
        <TrackedLink href={whatsappUrl} target="_blank" rel="noopener noreferrer" data-testid="similar-whatsapp"
          event="whatsapp_click" agentSlug={agentSlug} listingId={projectId}
          className="mt-4 inline-flex min-h-[48px] items-center rounded-full bg-[#25D366] px-6 font-bold text-[#053b1a] no-underline">
          {PROJECT_CTA.similarIn(alt.area)}<span className="sr-only"> (opens WhatsApp)</span>
        </TrackedLink>
      )}
    </section>
  )
}
