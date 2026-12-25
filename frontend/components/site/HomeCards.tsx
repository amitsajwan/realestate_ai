'use client'

import React, { useRef, useState } from 'react'
import { formatPrice, groupIndian } from '@/lib/site/format'
import type { ProfilePicture } from '@/lib/site/profile'
import type { HomeType, CardHome } from '@/lib/site/homeCards'
import { homeWhatsApp } from '@/lib/site/links'
import TrackedLink from '@/components/site/TrackedLink'
import { altOf, Viewer } from '@/components/site/FloorPlans'

/** The Homes block's cards (owner 2026-12-25, "you decide": docs/plan/project-pages.md, "Homes and prices"): a chip a home type, one
 *  card a type with its floor plan, each size's carpet area and price once, and one ask that names the home. A phone swipes one card
 *  a screen, a desktop shows two a row. Every card, size and price is in the HTML, so the page Google reads is the one a buyer sees;
 *  the chips and size buttons only choose what is in view. A type with no plan has no empty picture: its card asks for the plan. */
export interface HomeAsk { base: string | null; name: string; slug: string; pageUrl?: string; agentSlug: string; listingId?: string }

const sqft = (x: number) => x.toLocaleString('en-IN')

function Ask({ t, h, ask }: { t: HomeType; h: CardHome; ask: HomeAsk }) {
  const withPlan = t.homes.some((x) => x.plan)
  const label = withPlan ? `Get today's ${t.label} price` : `Get the ${t.label} plan and price`
  const wa = homeWhatsApp(ask.base, ask.name, h, ask.slug, ask.pageUrl, withPlan)
  const cls = 'mt-3 flex min-h-[48px] w-full items-center justify-center rounded-full bg-[#25D366] px-4 text-center font-bold text-slate-900 no-underline'
  if (wa) {
    return <TrackedLink href={wa} target="_blank" rel="noopener noreferrer" event="whatsapp_click" agentSlug={ask.agentSlug} listingId={ask.listingId}
      className={cls} data-testid="home-ask">{label}<span className="sr-only"> (opens WhatsApp)</span></TrackedLink>
  }
  // an agent's copy of the page has no WhatsApp ask: the enquiry form takes it, with the home filled in
  const note = withPlan ? `Please send today's price for the ${h.label}${h.carpet_sqft ? `, ${sqft(h.carpet_sqft)} sq ft` : ''}.`
    : `Please send the floor plan and price for the ${h.label}${h.carpet_sqft ? `, ${sqft(h.carpet_sqft)} sq ft` : ''}.`
  return <a href="#enquire" data-enquiry-note={note} className={cls} data-testid="home-ask">{label}</a>
}

function Card({ t, allIn, ask, onOpen }: { t: HomeType; allIn: boolean; ask: HomeAsk; onOpen: (p: ProfilePicture) => void }) {
  const [pick, setPick] = useState(0)
  const h = t.homes[pick] ?? t.homes[0]
  const plan = h.plan
  // the size buttons only change the plan: with one plan for every size there is nothing to choose
  const choose = t.homes.length > 1 && new Set(t.homes.map((x) => x.plan?.url ?? '')).size > 1
  return (
    <article className="flex h-full flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white" data-testid="home-card" aria-labelledby={`home-${t.key}-${t.homes[0].i}`}>
      {plan && (
        <a href={plan.url} onClick={(e) => { if (!e.metaKey && !e.ctrlKey) { e.preventDefault(); onOpen(plan) } }}
          aria-label={`Open full screen: ${t.label} floor plan`} className="relative block aspect-[4/3] border-b border-slate-100 bg-white" data-testid="home-plan">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={plan.small_url || plan.url} alt={altOf(plan, ask.name)} width={plan.width ?? undefined} height={plan.height ?? undefined}
            loading="lazy" decoding="async" className="absolute inset-0 h-full w-full object-contain" />
          <span aria-hidden className="absolute bottom-2 right-2 rounded-full bg-slate-900/80 px-3 py-1 text-xs font-semibold text-white">Tap to zoom</span>
        </a>
      )}
      <div className="flex flex-1 flex-col p-3">
        <h3 id={`home-${t.key}-${t.homes[0].i}`} className="text-lg font-bold text-slate-900">{t.label}</h3>
        <ul className="mt-1 list-none p-0" data-testid="home-card-sizes">
          {t.homes.map((x, j) => {
            const body = (
              <>
                <span className="min-w-0">
                  <span className="block font-semibold text-slate-900">{x.carpet_sqft ? `${sqft(x.carpet_sqft)} sq ft carpet` : 'Size not given'}</span>
                  {x.price_inr && x.carpet_sqft ? <span className="block text-xs text-slate-600">₹{groupIndian(Math.round(x.price_inr / x.carpet_sqft))} a sq ft</span> : null}
                </span>
                <span className="shrink-0 text-right">
                  <span className="block text-lg font-extrabold text-slate-900">{x.price_inr ? formatPrice(x.price_inr) : 'Price on request'}</span>
                  {x.price_inr && allIn ? <span className="block text-xs text-slate-600">all in</span> : null}
                </span>
              </>
            )
            const row = 'flex w-full items-center justify-between gap-3 py-2 text-left'
            return (
              <li key={x.i} className="border-b border-slate-100 last:border-0" data-testid="home-size">
                {choose
                  ? <button type="button" aria-pressed={j === pick} onClick={() => setPick(j)}
                    className={`${row} min-h-[48px] rounded-lg px-2 ${j === pick ? 'bg-amber-50 ring-1 ring-inset ring-[#0f2340]' : ''}`}>{body}</button>
                  : <div className={row}>{body}</div>}
                {x.odd && <p className="pb-2 text-xs text-amber-800" data-testid="price-odd">Priced well above the other sizes per sq ft: ask the agent to confirm it.</p>}
              </li>
            )
          })}
        </ul>
        {plan?.credit && <p className="mt-1 text-xs text-slate-600">{plan.source_url
          ? <a href={plan.source_url} target="_blank" rel="noopener noreferrer nofollow" className="underline underline-offset-2">Plan: {plan.credit}</a> : `Plan: ${plan.credit}`}</p>}
        <div className="mt-auto"><Ask t={t} h={h} ask={ask} /></div>
      </div>
    </article>
  )
}

export default function HomeCards({ types, allIn, ask }: { types: HomeType[]; allIn: boolean; ask: HomeAsk }) {
  const [only, setOnly] = useState<string | null>(null)
  const [open, setOpen] = useState<ProfilePicture | null>(null)
  const row = useRef<HTMLUListElement>(null)
  const shown = types.filter((t) => !only || t.label === only)
  const pick = (label: string | null) => { setOnly(label); if (row.current) row.current.scrollLeft = 0 }
  const chip = (label: string | null, text: string) => (
    <button key={label ?? 'all'} type="button" aria-pressed={only === label} onClick={() => pick(label)}
      className={`min-h-[44px] shrink-0 rounded-full border px-4 text-sm font-semibold ${only === label
        ? 'border-[var(--site-primary,#0f2340)] bg-[var(--site-primary,#0f2340)] text-white' : 'border-slate-300 bg-white text-slate-800'}`}>{text}</button>
  )
  return (
    <div data-testid="home-cards">
      {types.length > 1 && (
        <div role="group" aria-label="Show homes of" className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 sm:mx-0 sm:flex-wrap sm:px-0" data-testid="home-chips">
          {chip(null, 'All')}
          {types.map((t) => chip(t.label, t.label))}
        </div>
      )}
      <ul ref={row} className="-mx-4 mt-3 flex list-none snap-x snap-mandatory items-stretch gap-3 overflow-x-auto px-4 pb-1 sm:mx-0 sm:grid sm:grid-cols-2 sm:gap-4 sm:overflow-visible sm:px-0">
        {shown.map((t) => (
          <li key={t.label} className={`${shown.length > 1 ? 'w-[88%]' : 'w-full'} shrink-0 snap-start sm:w-auto`}>
            <Card t={t} allIn={allIn} ask={ask} onOpen={setOpen} />
          </li>
        ))}
      </ul>
      {open && <Viewer p={open} name={ask.name} onClose={() => setOpen(null)} />}
    </div>
  )
}
