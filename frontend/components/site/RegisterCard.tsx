import React from 'react'
import Link from 'next/link'
import CheckBadge from '@/components/site/CheckBadge'
import { formatPrice, readableName, shortCompanyName } from '@/lib/site/format'
import { pageWhatsApp } from '@/lib/site/links'
import { projectPath } from '@/lib/site/paths'
import { cardPossession, displayName, type RegisterListItem } from '@/lib/site/register'
import { MOVED_MIN_MONTHS } from '@shared/site/definitions'

// The project card (owner's card redesign, 2026-12-16: "Avasetu project cards redesign" canvas). A picture first, one price
// line, then the same three facts in the same place on every card: possession and whether the builder moved it, homes booked
// with a bar, the MahaRERA number. A fact we do not have is said as a fact ("Builder hasn't filed it"), never left as a blank
// or a bare "Not filed". The whole card opens the project; one quiet WhatsApp button, the loud one is the page's.

/** Under this share booked, the card says most homes are still open. */
export const MOSTLY_OPEN = 0.3

/** "Gera" for "GERA DEVELOPMENTS PRIVATE LIMITED"; "Gera and partners" for a registration filed by several companies: the
 *  legal names belong on the project page. */
export function builderShort(promoter: string | null | undefined): string | null {
  if (!promoter) return null
  const parts = promoter.split(/,|\band\b/i).map((x) => x.trim()).filter(Boolean)
  const first = shortCompanyName(readableName(parts[0] ?? promoter)).replace(/\s+(Developments?|Developers?|Real Estate|Realty|Realtors|Builders?|Constructions?|Properties|Infra(?:structure)?|Projects?|Group)$/i, '').trim()
  return parts.length > 1 ? `${first} and partners` : first
}

/** What the card says of homes booked: the share and a bar when the builder files both numbers, else why not. */
export function bookedFact(r: Pick<RegisterListItem, 'units_total' | 'units_booked'>): { value: string; note: string; share: number | null } {
  if (!r.units_total) return { value: '—', note: "Builder hasn't filed it", share: null }
  if (r.units_booked == null) return { value: '—', note: `${r.units_total.toLocaleString('en-IN')} homes; bookings not reported`, share: null }
  const share = Math.min(1, r.units_booked / r.units_total)
  return { value: `${Math.round(share * 100)}%`, note: `${r.units_booked.toLocaleString('en-IN')} of ${r.units_total.toLocaleString('en-IN')}`, share }
}

/** Whether the builder moved the filed date: null when we have not read the history. */
export function movedFact(r: Pick<RegisterListItem, 'months_later'>): { text: string; moved: boolean } | null {
  if (r.months_later == null) return null
  return r.months_later >= MOVED_MIN_MONTHS ? { text: `Moved ${r.months_later} months`, moved: true } : { text: 'Not moved', moved: false }
}

function Placeholder() {
  return (
    <div className="relative flex aspect-[16/10] flex-col justify-end overflow-hidden bg-[#0f2340] p-4" aria-hidden="true">
      <svg viewBox="0 0 390 160" className="absolute right-[-20px] top-3 h-[55%] w-[80%] opacity-35" fill="none">
        <path d="M20 160 V70 H70 V160 M90 160 V30 H150 V160 M170 160 V55 H220 V160 M240 160 V90 H300 V160 M320 160 V45 H370 V160" stroke="#f0b440" strokeWidth="2" />
        <path d="M100 50 H140 M100 70 H140 M100 90 H140 M180 75 H210 M180 95 H210 M330 65 H360 M330 85 H360" stroke="#f0b440" strokeWidth="1.5" />
      </svg>
      <span className="relative text-xs font-semibold uppercase tracking-wider text-[#f0b440]">Photos coming soon</span>
    </div>
  )
}

const WhatsAppIcon = ({ className = '' }: { className?: string }) => (
  <svg viewBox="0 0 16 16" className={className} aria-hidden="true" fill="none">
    <path d="M8 1.5a6.5 6.5 0 0 0-5.6 9.8L1.5 14.5l3.3-.9A6.5 6.5 0 1 0 8 1.5z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
  </svg>
)

export default function RegisterCard({ r, wa, place }: { r: RegisterListItem; wa: string | null; place?: string | null }) {
  const name = displayName(r)
  const href = projectPath(r)
  const ask = pageWhatsApp(wa, name, r.slug)
  const homes = [...(r.homes ?? [])].filter((h) => h.from_inr > 0)
  const from = homes.length ? Math.min(...homes.map((h) => h.from_inr)) : r.price_from ?? null
  const booked = bookedFact(r)
  const moved = movedFact(r)
  const builder = builderShort(r.promoter)
  const where = [builder, place ?? r.place_name].filter(Boolean).join(' · ')
  const open = booked.share != null && booked.share < MOSTLY_OPEN
  return (
    <article className="relative flex flex-col overflow-hidden rounded-[18px] border border-[#ece7db] bg-white shadow-[0_1px_2px_rgba(15,35,64,0.06),0_8px_24px_rgba(15,35,64,0.06)] transition-shadow hover:shadow-[0_2px_4px_rgba(15,35,64,0.08),0_12px_32px_rgba(15,35,64,0.12)]" data-testid="register-card">
      <div className="relative">
        {r.photo
          // eslint-disable-next-line @next/next/no-img-element
          ? <img src={r.photo} alt="" loading="lazy" className="aspect-[16/10] w-full bg-slate-200 object-cover" />
          : <Placeholder />}
        {open && <span className="absolute left-3 top-3 rounded-full bg-[#f0b440] px-2.5 py-1 text-xs font-semibold text-[#0f2340]">Most homes still open</span>}
      </div>
      <div className="flex flex-1 flex-col p-4 sm:p-[18px]">
        <h3 className="m-0 text-[19px] font-semibold leading-snug text-[#0f2340]">
          {/* the name's link covers the whole card (a bigger target than the name), the Ask button sits above it */}
          <Link href={href} className="text-inherit no-underline after:absolute after:inset-0 after:content-[''] hover:underline">{name}</Link>
        </h3>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-slate-600">
          {where && <span>{where}</span>}
          <CheckBadge checked={r.checked} total={r.checks_total} compact />
        </p>
        <div className="mt-3 flex flex-wrap items-baseline gap-x-1.5" data-testid="card-price">
          {from
            ? <><span className="text-xs text-slate-600">From</span><span className="text-2xl font-bold tracking-tight text-[#0f2340]">{formatPrice(from)}</span><span className="text-xs text-slate-600">all in</span></>
            : <><span className="text-lg font-semibold text-[#0f2340]">Price on request</span><span className="text-xs text-slate-600">no published price we trust yet</span></>}
        </div>
        {homes.length > 1 && (
          <ul className="mt-2 flex list-none flex-wrap gap-1.5 p-0">
            {homes.map((h) => <li key={h.bhk} className="rounded-lg bg-[#f3efe5] px-2 py-1 text-xs text-[#0f2340]">{h.bhk} {formatPrice(h.from_inr)}</li>)}
          </ul>
        )}
        <dl className="mt-3.5 grid grid-cols-2 gap-2.5 border-t border-[#efeae0] pt-3">
          <div className="flex flex-col">
            <dt className="text-[11px] text-slate-600">Possession</dt>
            <dd className="m-0 mt-0.5 text-sm font-semibold text-[#0f2340]">{cardPossession(r) || 'Not read yet'}</dd>
            {moved && (
              <dd className={`m-0 mt-0.5 flex items-center gap-1 text-[11px] ${moved.moved ? 'text-[#9a5b00]' : 'text-emerald-700'}`}>
                <span className={`h-1.5 w-1.5 flex-none rounded-full ${moved.moved ? 'bg-amber-600' : 'bg-emerald-600'}`} aria-hidden="true" />{moved.text}
              </dd>
            )}
          </div>
          <div className="flex flex-col">
            <dt className="text-[11px] text-slate-600">Booked</dt>
            <dd className={`m-0 mt-0.5 text-sm font-semibold ${booked.share == null ? 'text-slate-500' : 'text-[#0f2340]'}`}>{booked.value}</dd>
            {booked.share != null && (
              <dd className="m-0 mt-1 h-1 rounded bg-[#eee8dc]" aria-hidden="true"><span className="block h-1 rounded bg-[#0f2340]" style={{ width: `${Math.max(2, booked.share * 100)}%` }} /></dd>
            )}
            <dd className="m-0 mt-0.5 text-[11px] leading-snug text-slate-600">{booked.note}</dd>
          </div>
        </dl>
        <p className="mt-2.5 text-xs text-slate-600">
          MahaRERA <span className="font-semibold tracking-wide text-[#0f2340]">{r.regno}</span>
          {r.registrations && r.registrations > 1 ? ` and ${r.registrations - 1} more` : ''}
        </p>
        <div className="mt-auto flex gap-2.5 pt-3.5">
          <span className="flex h-11 flex-1 items-center justify-center rounded-xl bg-[#0f2340] text-sm font-semibold text-white" aria-hidden="true">View project</span>
          {ask && (
            <a href={ask} target="_blank" rel="noopener" aria-label={`Ask about ${name} on WhatsApp`}
              className="relative z-10 flex h-11 w-24 items-center justify-center gap-1.5 rounded-xl border-[1.5px] border-[#1fa855] text-sm font-semibold text-[#12803f] no-underline hover:bg-emerald-50">
              <WhatsAppIcon className="h-4 w-4" />Ask
            </a>
          )}
        </div>
      </div>
    </article>
  )
}
