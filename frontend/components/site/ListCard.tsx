import React from 'react'
import Link from 'next/link'
import { builderLine, rankFacts } from '@/lib/site/facets'
import type { FacetRow } from '@/lib/site/facets'
import { formatPrice, readableName } from '@/lib/site/format'
import { cardPossession, monthYear, sizePriceLine } from '@/lib/site/register'
import CallbackButton from './CallbackButton'
import { BookedLine, DateStatusPill } from './CardStatus'
import { dateStatus, type DateStatusInput } from '@/lib/site/dateStatus'
import OpenChatButton from './OpenChatButton'
import CardPicture from './CardPicture'
import { CardRegisterFacts } from './ListFacts'
import { builderShort, CARD_SHELL, CardFacts, PriceBlock, RegLine, SizeTags, sizeTags, VIEW_BUTTON } from './cardParts'
import PickButtons from './PickButtons'
import { projectPath } from '@/lib/site/paths'

/** One project as a card, the same on the Top list, the area page's rows and the home page (docs/plan/area-intent-pages.md,
 *  "Top projects" redesign 2026-10-26): picture with where it came from, stage, price or "ask", possession filed, homes open.
 *  Facts only, from the list row the backend made (seo/facets.py _row); a missing fact is left out, never guessed. */

export const STAGE_TAG: Record<NonNullable<FacetRow['stage']>, string> = {
  'new-launch': 'New launch',
  'under-construction': 'Under construction',
  'possession-soon': 'Possession soon',
  // the filed date passed; MahaRERA does not show the occupancy certificate, so the card cannot say "ready" (owner review 2026-10-26)
  ready: 'Date passed',
}

/** The picture's tag: a passed date names the month and the check to make ("Due Dec 2025 · ask for OC"), in amber. */
function stageTag(r: FacetRow): string | null {
  if (!r.stage) return null
  if (r.stage === 'ready' && r.completion_now) return `Due ${monthYear(r.completion_now)} · ask for OC`
  return STAGE_TAG[r.stage]
}

/** A launch with nothing booked yet: "0 of 137 booked" reads as nobody wanting it, when booking has only just opened. */
export function justOpened(r: Pick<FacetRow, 'stage' | 'units_booked' | 'units_total'>): boolean {
  return r.stage === 'new-launch' && r.units_booked === 0 && !!r.units_total
}

export function cardPrice(r: FacetRow): string | null {
  // a size list's own price first: the cheapest of any size put a 1 BHK price on the 2 BHK row (96 Arrcade, 2026-10-26)
  // a list ranks on the all-inclusive footing, so each price says what it holds (2026-11-30)
  const holds = r.price_all_in == null ? '' : r.price_all_in ? ' all in' : ' + taxes'
  if (r.price_from != null) return `${formatPrice(r.price_from)}${r.price_to ? ` to ${formatPrice(r.price_to)}` : ''}${holds}`
  // every size's starting price when there are two or more: buyers compare by size (rival-housiey-ravet.md L5)
  const sizes = sizePriceLine(r.sizes)
  if (sizes) return sizes
  if (r.price) return `${r.price.bhk} BHK ${formatPrice(r.price.from_inr)}${r.price.to_inr ? ` to ${formatPrice(r.price.to_inr)}` : ''}`
  return null
}

/** The card's picture slot (CardPicture): its pictures as a slideshow, else the project page's map or logo, else the skyline. */
export function ListPicture({ r, rank, tall }: { r: FacetRow; rank?: number; tall?: boolean }) {
  return <CardPicture m={r} name={readableName(r.name)} href={projectPath(r)} rank={rank} tag={stageTag(r)}
    tagTone={r.stage === 'ready' ? 'warn' : 'plain'} height={tall ? 'h-44 sm:h-full sm:min-h-[200px]' : 'h-32'} />
}

/** A row's dates for its date status pill. A row whose page stands for several registrations has no date at registration (the
 *  backend leaves it out: one part's), so it shows a pill only once the whole project's latest date has passed. */
export function rowDates(r: FacetRow): DateStatusInput {
  return { now: r.completion_now, first: r.completion_at_registration, registeredOn: r.registered_on, latest: r.possession_to }
}

/** The Top list's ranked card: wide, with the reason it is here and two actions. */
/** What a call back from a card is about: the project as MahaRERA names it, with its number (as the project page's form says it). */
export function cardTopic(r: Pick<FacetRow, 'name' | 'legal_name' | 'regno'>): string {
  return `${r.legal_name || r.name} (MahaRERA ${r.regno})`
}

export function RankedCard({ r }: { r: FacetRow }) {
  const price = cardPrice(r)
  const builder = builderLine(r)
  const dates = rowDates(r)
  const why = rankFacts(r.reason, !!dateStatus(dates))
  return (
    <li className="overflow-hidden rounded-2xl border border-slate-200 bg-white sm:grid sm:grid-cols-[260px_1fr]" data-testid="ranked-card">
      <ListPicture r={r} rank={r.rank} tall />
      <div className="flex min-w-0 flex-col gap-2 p-4">
        <div>
          <Link href={projectPath(r)} className="text-xl font-bold text-[#0f2340] underline-offset-2 hover:underline">{readableName(r.name)}</Link>
          {builder.name && (
            <span className="text-slate-700"> by {r.builder_slug
              ? <Link href={`/builders/${r.builder_slug}`} className="text-[#0f2340] underline underline-offset-2">{readableName(builder.name)}</Link>
              : readableName(builder.name)}</span>
          )}
        </div>
        <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm sm:grid-cols-3">
          <div><dt className="text-xs text-slate-500">Price</dt><dd className="font-semibold text-slate-900">{price ?? 'Ask for price'}</dd></div>
          {r.completion_now && <div><dt className="text-xs text-slate-500">Possession filed</dt><dd className="font-mono tabular-nums">{cardPossession(r)}</dd></div>}
          {r.registered_on && <div><dt className="text-xs text-slate-500">Registered</dt><dd>{monthYear(r.registered_on)}</dd></div>}
        </dl>
        <DateStatusPill d={dates} />
        <BookedLine r={r} />
        <CardRegisterFacts r={r} />
        {/* why it is ranked here, on its own line (audit 2026-12-11); then the date and builder record */}
        {why.measure && <p className="text-sm text-slate-900" data-testid="card-measure"><span className="font-semibold">Why #{r.rank}:</span> {why.measure}</p>}
        {why.rest && <p className="text-sm text-slate-700" data-testid="card-facts">{why.rest}</p>}
        <p className="font-mono text-xs text-slate-500">MahaRERA {r.regno}{r.registrations && r.registrations > 1 ? ` + ${r.registrations - 1} more` : ''}{builder.filedBy ? ` · filed by ${readableName(builder.filedBy)}` : ''}</p>
        <div className="mt-1 flex flex-wrap gap-2">
          <Link href={projectPath(r)} className="inline-flex min-h-[44px] items-center rounded-xl bg-[#0f2340] px-4 text-sm font-semibold text-white no-underline">See project</Link>
          <Link href={`${projectPath(r)}#enquire`} className="inline-flex min-h-[44px] items-center rounded-xl border border-[#0f2340] px-4 text-sm font-semibold text-[#0f2340] no-underline">
            {price ? 'Ask about floor plans' : 'Get the price'}
          </Link>
          <CallbackButton topic={cardTopic(r)} />
          <PickButtons slug={r.slug} name={readableName(r.name)} />
        </div>
      </div>
    </li>
  )
}

/** A small card for a row of cards (ProjectRail), an area list and the home page, in the look every project card shares
 *  (components/site/cardParts.tsx, owner's redesign 2026-12-16): its picture slot (slideshow, rank, stage), name, builder,
 *  "From ₹X" with what it holds, size tags, possession and its one status, homes booked, the MahaRERA number. The picture
 *  links itself (its slideshow's arrows are buttons, which may not sit inside a link), so the name and the button link here. */
export function RailCard({ r, rank }: { r: FacetRow; rank?: number }) {
  const name = readableName(r.name)
  const href = projectPath(r)
  const sizes = sizeTags((r.budget_sizes?.length ? r.budget_sizes : r.sizes ?? []).map((x) => ({ bhk: x.bhk, price: x.from_inr })))
  // a size list's own price first: the cheapest of any size put a 1 BHK price on the 2 BHK row (96 Arrcade, 2026-10-26)
  const from = r.price_from ?? sizes[0]?.price ?? r.price?.from_inr ?? null
  const builder = builderShort(builderLine(r).name)
  return (
    <div className={CARD_SHELL} data-testid="rail-card">
      <ListPicture r={r} rank={rank} />
      <div className="flex flex-1 flex-col p-4">
        <h3 className="m-0 text-[17px] font-semibold leading-snug text-[#0f2340]"><Link href={href} className="text-inherit no-underline hover:underline">{name}</Link></h3>
        {builder && <p className="mt-0.5 text-[13px] text-slate-600">{builder}</p>}
        {/* a price as the list read it says what it holds; a size's starting price alone does not */}
        <PriceBlock from={from} allIn={r.price_from != null ? r.price_all_in : null} />
        <SizeTags sizes={sizes} />
        {/* the whole project's dates and counts when the card stands for several registrations (CLAUDE.md rule 11) */}
        <CardFacts possession={r.completion_now ? cardPossession(r) : null} date={rowDates(r)} booked={r} />
        <RegLine regno={r.regno} registrations={r.registrations} />
        <div className="mt-auto flex gap-2 pt-3.5">
          {from
            ? <Link href={href} className={VIEW_BUTTON}>View project</Link>
            : <OpenChatButton message={`What is the price of ${name}?`} context={{ page: 'project', project: r.slug }} label="Ask the price"
                className="inline-flex h-11 w-full items-center justify-center rounded-xl border-[1.5px] border-[#0f2340] text-sm font-semibold text-[#0f2340]" />}
        </div>
      </div>
    </div>
  )
}
