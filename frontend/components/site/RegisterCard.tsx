import React from 'react'
import Link from 'next/link'
import CheckBadge from '@/components/site/CheckBadge'
import { pageWhatsApp } from '@/lib/site/links'
import { projectPath } from '@/lib/site/paths'
import { cardPossession, displayName, type RegisterListItem } from '@/lib/site/register'
import { AskButton, bookedFact, builderShort, CARD_SHELL, CardFacts, CardPlaceholder, OpenChip, PriceBlock, RegLine, SizeTags, sizeTags, VIEW_BUTTON } from '@/components/site/cardParts'

// The project card (owner's card redesign, 2026-12-16: "Avasetu project cards redesign" canvas). A picture first, one price
// line, then the same three facts in the same place on every card: possession and whether the builder moved it, homes booked
// with a bar, the MahaRERA number. A fact we do not have is said as a fact ("Builder hasn't filed it"), never left as a blank
// or a bare "Not filed". The whole card opens the project; one quiet WhatsApp button, the loud one is the page's.

export { builderShort } from '@/components/site/cardParts'

export default function RegisterCard({ r, wa, place }: { r: RegisterListItem; wa: string | null; place?: string | null }) {
  const name = displayName(r)
  const href = projectPath(r)
  const ask = pageWhatsApp(wa, name, r.slug)
  const homes = (r.homes ?? []).filter((h) => h.from_inr > 0)
  const cheapest = homes.length ? homes.reduce((x, y) => (y.from_inr < x.from_inr ? y : x)) : null
  const from = cheapest?.from_inr ?? r.price_from ?? null
  // what the price holds, as published: a size's own flag; the register's bare starting price says nothing
  const allIn = cheapest ? !!cheapest.all_in : null
  const booked = { units_total: r.units_total, units_booked: r.units_booked, stage: r.stage }
  const where = [builderShort(r.promoter), place ?? r.place_name].filter(Boolean).join(' · ')
  return (
    <article className={CARD_SHELL} data-testid="register-card">
      <div className="relative">
        {r.photo
          // eslint-disable-next-line @next/next/no-img-element
          ? <img src={r.photo} alt="" loading="lazy" className="aspect-[16/10] w-full bg-slate-200 object-cover" />
          : <CardPlaceholder />}
        <OpenChip pct={bookedFact(booked).pct} />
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
        <PriceBlock from={from} allIn={from ? allIn : null} />
        <SizeTags sizes={sizeTags(homes.map((h) => ({ bhk: h.bhk, price: h.from_inr })))} />
        {/* the card's counts and dates are the whole project's when it stands for several registrations (CLAUDE.md rule 11) */}
        <CardFacts possession={cardPossession(r)} date={{ now: r.completion_now, latest: r.possession_to, monthsLater: r.months_later ?? null }} booked={booked} />
        <RegLine regno={r.regno} registrations={r.registrations} />
        <div className="mt-auto flex gap-2.5 pt-3.5">
          <span className={VIEW_BUTTON} aria-hidden="true">View project</span>
          {ask && <AskButton href={ask} name={name} />}
        </div>
      </div>
    </article>
  )
}
