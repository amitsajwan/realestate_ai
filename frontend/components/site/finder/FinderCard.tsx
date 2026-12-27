import React from 'react'
import Link from 'next/link'
import { BRAND_NAME } from '@/lib/brand'
import { formatArea, formatPrice } from '@/lib/site/format'
import { monthYear } from '@/lib/site/register'
import { builderShort, CARD_SHELL, CardFacts, HOLDS, OpenChip, PriceBlock, ShortCard, SizeTags, sizeTags, VIEW_BUTTON } from '../cardParts'
import { bhkRange, bookedShare, matchingHomes, MAX_COMPARE, toSearch, type FinderItem, type FinderQuery } from '@/lib/site/finder'

const bhkText = (b: number | null) => (b == null ? 'Plot' : `${b} BHK`)

/**
 * One project in the finder's results. When the buyer asked a BHK or budget it names the home that fits ("3 BHK · 1,115 sq ft ·
 * ₹1.84 Cr"), not the project's lowest price; otherwise its home types and starting price. Possession, whether the filed date
 * moved and the share booked come from MahaRERA. A partner agent's listing says whose it is ("Listed by House Deal", the line
 * their posts and reels carry); the card still opens our project page, where the enquiry is passed on to them. "Compare" adds it to the comparison in the address (up to three).
 */
export default function FinderCard({ item, q, basePath, anchor = '' }: { item: FinderItem; q: FinderQuery; basePath: string; anchor?: string }) {
  const fit = q.bhk || q.budget ? matchingHomes(item, q) : []
  const priced = item.homes.filter((h): h is typeof h & { price: number } => h.price != null && h.price > 0)
  const cheapest = priced.length ? priced.reduce((x, y) => (y.price < x.price ? y : x)) : null
  const share = bookedShare(item)
  const comparing = q.compare?.includes(item.id) ?? false
  const full = (q.compare?.length ?? 0) >= MAX_COMPARE
  const compareHref = basePath + toSearch(q, { compare: comparing ? q.compare!.filter((x) => x !== item.id) : [...(q.compare ?? []), item.id] }) + anchor
  const booked = { units_total: item.total, units_booked: item.booked }
  const compare = (comparing || !full) && (
    <Link href={compareHref} scroll={false} rel="nofollow" aria-pressed={comparing}
      className={'relative z-10 flex h-11 flex-none items-center rounded-xl border-[1.5px] px-3 text-sm font-semibold no-underline ' +
        (comparing ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-slate-300 text-slate-700 hover:border-[#0f2340]')}>
      {comparing ? '✓ Comparing' : '+ Compare'}
    </Link>
  )
  // our own account's listings are just Avasetu's page, so only a partner agent is named (owner 2026-10-30)
  const listedBy = item.listedBy && item.listedBy !== BRAND_NAME ? item.listedBy : null
  if (!item.image) {
    const from = fit.length ? fit[0].price : cheapest?.price
    return (
      <ShortCard testId="finder-card" href={item.href} name={item.name} sub={[builderShort(item.builder), item.area].filter(Boolean).join(' · ') || bhkRange(item)}
        price={from ? formatPrice(from) : null} starting={!fit.length} holds={fit.length ? null : HOLDS(cheapest?.allIn)}
        possession={item.possession ? monthYear(item.possession) : null} date={{ now: item.possession, monthsLater: item.monthsLater }} booked={booked} action={compare}
        extra={<>
          {fit.length > 0 && <p className="mt-1 text-sm font-semibold text-[#0f2340]" data-testid="fit">
            {bhkText(fit[0].bhk)}{fit[0].sqft ? ` · ${formatArea(fit[0].sqft)}` : ''}
            {fit.length > 1 && <span className="font-normal text-slate-600"> · {fit.length - 1} more {fit.length === 2 ? 'size' : 'sizes'}</span>}
          </p>}
          {(listedBy || item.video) && <p className="mt-1 text-xs font-semibold text-slate-700">{[listedBy ? `Listed by ${listedBy}` : null, item.video ? '▶ Video' : null].filter(Boolean).join(' · ')}</p>}
        </>} />
    )
  }
  return (
    // the card's look is the one every project card shares (components/site/cardParts.tsx, owner's redesign 2026-12-16)
    <article className={CARD_SHELL} data-testid="finder-card">
      <div className="relative">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={item.image} alt={item.name} loading="lazy" className="aspect-[16/10] w-full bg-slate-200 object-cover" />
        <OpenChip pct={share != null && item.booked != null ? Math.round(share * 100) : null} />
        {item.video && <span className="absolute right-3 top-3 z-[1] rounded-full bg-black/70 px-2.5 py-1 text-xs font-semibold text-white">▶ Video</span>}
        {listedBy && <span className="absolute bottom-3 left-3 z-[1] rounded-full bg-[var(--site-accent,#f0b440)] px-2.5 py-1 text-xs font-bold text-[var(--site-on-accent,#0f2340)]">Listed by {listedBy}</span>}
      </div>
      <div className="flex flex-1 flex-col p-4 sm:p-[18px]">
        <h3 className="m-0 text-[19px] font-semibold leading-snug text-[#0f2340]">
          {/* the name's link covers the whole card; Compare sits above it */}
          <Link href={item.href} className="text-inherit no-underline after:absolute after:inset-0 after:content-[''] hover:underline">{item.name}</Link>
        </h3>
        <p className="mt-0.5 text-[13px] text-slate-600">{[builderShort(item.builder), item.area].filter(Boolean).join(' · ') || bhkRange(item)}</p>
        {fit.length > 0 ? (
          <p className="mt-3 font-semibold text-[#0f2340]" data-testid="fit">
            {bhkText(fit[0].bhk)}{fit[0].sqft ? ` · ${formatArea(fit[0].sqft)}` : ''}{fit[0].price ? ` · ${formatPrice(fit[0].price)}` : ''}
            {fit.length > 1 && <span className="font-normal text-slate-600"> · {fit.length - 1} more {fit.length === 2 ? 'size' : 'sizes'}</span>}
          </p>
        ) : (
          <>
            <PriceBlock from={cheapest?.price ?? null} allIn={cheapest && cheapest.allIn != null ? cheapest.allIn : null} />
            <SizeTags sizes={sizeTags(priced)} />
          </>
        )}
        <CardFacts possession={item.possession ? monthYear(item.possession) : null} date={{ now: item.possession, monthsLater: item.monthsLater }} booked={booked} />
        <div className="mt-auto flex gap-2.5 pt-3.5">
          <span className={VIEW_BUTTON} aria-hidden="true">View project</span>
          {compare}
        </div>
      </div>
    </article>
  )
}
