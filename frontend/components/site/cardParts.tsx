import React from 'react'
import { formatPrice, readableName, shortCompanyName } from '@/lib/site/format'
import { booked as bookedOf, type BookedInput } from '@/lib/site/booked'
import { dateStatus, type DateStatusInput } from '@/lib/site/dateStatus'

// The parts every project card is made of (owner's card redesign, 2026-12-16: "Avasetu project cards redesign" canvas, then
// "whatever is correct and better" for the rest of the site): a picture first, one price line, size tags, then the same two
// facts in the same place on every card (possession with its one status, homes booked with a bar) and the MahaRERA number.
// The words come from the site's one rule for each (lib/site/dateStatus, lib/site/booked), so a hub card, a finder card and
// a Top-list card can never say a date differently. A fact we do not have is said as a fact, never left blank.

/** "Gera" for "GERA DEVELOPMENTS PRIVATE LIMITED"; "Gera and partners" for a registration filed by several companies: the
 *  legal names belong on the project page. */
export function builderShort(promoter: string | null | undefined): string | null {
  if (!promoter) return null
  const parts = promoter.split(/,|\band\b/i).map((x) => x.trim()).filter(Boolean)
  const first = shortCompanyName(readableName(parts[0] ?? promoter)).replace(/\s+(Developments?|Developers?|Real Estate|Realty|Realtors|Builders?|Constructions?|Properties|Infra(?:structure)?|Projects?|Group)$/i, '').trim()
  return parts.length > 1 ? `${first} and partners` : first
}

/** The card's frame: one radius, border and shadow everywhere. */
export const CARD_SHELL = 'relative flex h-full flex-col overflow-hidden rounded-[18px] border border-[#ece7db] bg-white ' +
  'shadow-[0_1px_2px_rgba(15,35,64,0.06),0_8px_24px_rgba(15,35,64,0.06)] transition-shadow ' +
  'hover:shadow-[0_2px_4px_rgba(15,35,64,0.08),0_12px_32px_rgba(15,35,64,0.12)]'

/** Under this share booked (in %), the card says most homes are still open. */
export const MOSTLY_OPEN_PCT = 30

/** A project with no picture yet: the navy panel with the skyline drawing, never a blank box. */
export function CardPlaceholder({ className = 'aspect-[16/10]' }: { className?: string }) {
  return (
    <div className={`relative flex flex-col justify-end overflow-hidden bg-[#0f2340] p-4 ${className}`} aria-hidden="true">
      <svg viewBox="0 0 390 160" className="absolute right-[-20px] top-3 h-[55%] w-[80%] opacity-35" fill="none">
        <path d="M20 160 V70 H70 V160 M90 160 V30 H150 V160 M170 160 V55 H220 V160 M240 160 V90 H300 V160 M320 160 V45 H370 V160" stroke="#f0b440" strokeWidth="2" />
        <path d="M100 50 H140 M100 70 H140 M100 90 H140 M180 75 H210 M180 95 H210 M330 65 H360 M330 85 H360" stroke="#f0b440" strokeWidth="1.5" />
      </svg>
      <span className="relative text-xs font-semibold uppercase tracking-wider text-[#f0b440]">Photos coming soon</span>
    </div>
  )
}

/** The gold chip on the picture: most homes are still open. */
export function OpenChip({ pct }: { pct: number | null | undefined }) {
  if (pct == null || pct >= MOSTLY_OPEN_PCT) return null
  return <span className="absolute left-3 top-3 z-[1] rounded-full bg-[#f0b440] px-2.5 py-1 text-xs font-semibold text-[#0f2340]">Most homes still open</span>
}

/** What the price includes, as the price was published: true all in, false before taxes, null not known (then it says nothing). */
const HOLDS = (allIn: boolean | null | undefined) => (allIn == null ? null : allIn ? 'all in' : '+ taxes')

/** "From ₹1.37 Cr all in", or "Price on request" when there is no price we trust. */
export function PriceBlock({ from, allIn }: { from: number | null | undefined; allIn?: boolean | null }) {
  const holds = HOLDS(allIn)
  return (
    <div className="mt-3 flex flex-wrap items-baseline gap-x-1.5" data-testid="card-price">
      {from
        ? <><span className="text-xs text-slate-600">From</span><span className="text-2xl font-bold tracking-tight text-[#0f2340]">{formatPrice(from)}</span>{holds && <span className="text-xs text-slate-600">{holds}</span>}</>
        : <><span className="text-lg font-semibold text-[#0f2340]">Price on request</span><span className="text-xs text-slate-600">no published price we trust yet</span></>}
    </div>
  )
}

/** Each size's lowest published price, smallest size first ("2 BHK ₹79 L"): a label like "2", "2 BHK" or a number. */
export function sizeTags(rows: { bhk: string | number | null | undefined; price: number | null | undefined }[] | null | undefined): { bhk: number; price: number }[] {
  const best = new Map<number, number>()
  for (const r of rows ?? []) {
    const m = typeof r.bhk === 'number' ? [String(r.bhk), String(r.bhk)] : /^\s*(\d+(?:\.\d+)?)(?:\s*BHK)?\s*$/i.exec(String(r.bhk ?? ''))
    if (!m || !r.price || !(r.price > 0)) continue
    const n = Number(m[1])
    if (!best.has(n) || r.price < best.get(n)!) best.set(n, r.price)
  }
  return [...best.entries()].sort((a, b) => a[0] - b[0]).map(([bhk, price]) => ({ bhk, price }))
}

/** The size tags under the price, shown when there are two sizes or more (one size is the price line itself). */
export function SizeTags({ sizes }: { sizes: { bhk: number; price: number }[] }) {
  if (sizes.length < 2) return null
  return (
    <ul className="mt-2 flex list-none flex-wrap gap-1.5 p-0" data-testid="card-sizes">
      {sizes.map((s) => <li key={s.bhk} className="rounded-lg bg-[#f3efe5] px-2 py-1 text-xs text-[#0f2340]">{s.bhk} BHK {formatPrice(s.price)}</li>)}
    </ul>
  )
}

const TONE: Record<string, { text: string; dot: string }> = {
  unchanged: { text: 'text-emerald-700', dot: 'bg-emerald-600' },
  moved: { text: 'text-[#9a5b00]', dot: 'bg-amber-600' },
  passed: { text: 'text-[#9a5b00]', dot: 'bg-amber-600' },
  no_date: { text: 'text-slate-600', dot: 'bg-slate-400' },
}

/** What the card says of homes booked: the share and a bar when the builder files both numbers, else why not
 *  (the words are lib/site/booked's). */
export function bookedFact(r: BookedInput): { value: string; note: string; pct: number | null } {
  const b = bookedOf(r)
  if (!b) return { value: '—', note: "Builder hasn't filed it", pct: null }
  if (b.pct == null) return { value: '—', note: r.units_booked == null ? `${b.text}; bookings not reported` : b.text, pct: null }
  const total = r.units_total!
  const open = r.units_open ?? Math.max(0, total - r.units_booked!)
  return { value: `${b.pct}%`, note: `${open.toLocaleString('en-IN')} of ${total.toLocaleString('en-IN')} open`, pct: b.pct }
}

/** The two facts every card shows in the same place: possession (the date, then its one status) and homes booked (share,
 *  bar, homes open). `possession` is the date as the card words it (a several-registration card gives a range). */
export function CardFacts({ possession, date, booked }: { possession: string | null | undefined; date: DateStatusInput; booked: BookedInput }) {
  const s = possession ? dateStatus(date) : null
  const tone = s ? TONE[s.state] ?? TONE.no_date : null
  const b = bookedFact(booked)
  return (
    <dl className="mt-3.5 grid grid-cols-2 gap-2.5 border-t border-[#efeae0] pt-3" data-testid="card-facts-grid">
      <div className="flex min-w-0 flex-col">
        <dt className="text-[11px] text-slate-600">Possession</dt>
        <dd className="m-0 mt-0.5 text-sm font-semibold text-[#0f2340]">{possession || 'No date filed yet'}</dd>
        {s && tone && (
          <dd className={`m-0 mt-0.5 flex items-start gap-1 text-[11px] leading-snug ${tone.text}`} data-testid="date-status" data-state={s.state}>
            <span className={`mt-[5px] h-1.5 w-1.5 flex-none rounded-full ${tone.dot}`} aria-hidden="true" />{s.label}
          </dd>
        )}
      </div>
      <div className="flex min-w-0 flex-col">
        <dt className="text-[11px] text-slate-600">Booked</dt>
        <dd className={`m-0 mt-0.5 text-sm font-semibold ${b.pct == null ? 'text-slate-500' : 'text-[#0f2340]'}`}>{b.value}</dd>
        {b.pct != null && (
          <dd className="m-0 mt-1 h-1 rounded bg-[#eee8dc]" aria-hidden="true"><span className="block h-1 rounded bg-[#0f2340]" style={{ width: `${Math.max(2, b.pct)}%` }} /></dd>
        )}
        <dd className="m-0 mt-0.5 text-[11px] leading-snug text-slate-600">{b.note}</dd>
      </div>
    </dl>
  )
}

/** "MahaRERA P52100012345 and 2 more". */
export function RegLine({ regno, registrations }: { regno: string; registrations?: number | null }) {
  return (
    <p className="mt-2.5 text-xs text-slate-600">
      MahaRERA <span className="font-semibold tracking-wide text-[#0f2340]">{regno}</span>
      {registrations && registrations > 1 ? ` and ${registrations - 1} more` : ''}
    </p>
  )
}

/** The navy "View project" bar. On a card whose name link covers the card it is only a look (aria-hidden), else a link. */
export const VIEW_BUTTON = 'flex h-11 flex-1 items-center justify-center rounded-xl bg-[#0f2340] text-sm font-semibold text-white no-underline'

export const WhatsAppIcon = ({ className = '' }: { className?: string }) => (
  <svg viewBox="0 0 16 16" className={className} aria-hidden="true" fill="none">
    <path d="M8 1.5a6.5 6.5 0 0 0-5.6 9.8L1.5 14.5l3.3-.9A6.5 6.5 0 1 0 8 1.5z" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
  </svg>
)

/** The quiet WhatsApp button beside View project (the loud one is the page's). Sits above a card-wide link. */
export function AskButton({ href, name }: { href: string; name: string }) {
  return (
    <a href={href} target="_blank" rel="noopener" aria-label={`Ask about ${name} on WhatsApp`}
      className="relative z-10 flex h-11 w-24 flex-none items-center justify-center gap-1.5 rounded-xl border-[1.5px] border-[#1fa855] text-sm font-semibold text-[#12803f] no-underline hover:bg-emerald-50">
      <WhatsAppIcon className="h-4 w-4" />Ask
    </a>
  )
}
