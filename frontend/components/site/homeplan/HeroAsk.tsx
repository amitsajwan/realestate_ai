'use client'

import React, { useState } from 'react'

/** The home page hero's two ways in (audit 2026-12-11): search a project, or the home plan's three questions. Both panels come
 *  from the server; this only shows one at a time. The search is the default, so the page opens as it always has. */
export default function HeroAsk({ search, plan }: { search: React.ReactNode; plan: React.ReactNode }) {
  const [tab, setTab] = useState<'search' | 'plan'>('search')
  const tabClass = (on: boolean) => 'min-h-[44px] flex-1 rounded-lg px-3 text-sm font-semibold sm:text-[15px] '
    + (on ? 'bg-white text-[#07111f]' : 'text-white/75 hover:text-white')
  return (
    <div className="mt-6 rounded-2xl bg-[#07111f]/70 p-2 ring-1 ring-inset ring-white/15" data-testid="hero-ask">
      <div role="tablist" aria-label="How to start" className="flex gap-1 p-1">
        <button type="button" role="tab" id="ask-tab-search" aria-controls="ask-search" aria-selected={tab === 'search'}
          onClick={() => setTab('search')} className={tabClass(tab === 'search')}>Search a project</button>
        <button type="button" role="tab" id="ask-tab-plan" aria-controls="ask-plan" aria-selected={tab === 'plan'}
          onClick={() => setTab('plan')} className={tabClass(tab === 'plan')}>Find homes that fit my life</button>
      </div>
      <div role="tabpanel" id="ask-search" aria-labelledby="ask-tab-search" hidden={tab !== 'search'} className="px-2 pb-2">{search}</div>
      <div role="tabpanel" id="ask-plan" aria-labelledby="ask-tab-plan" hidden={tab !== 'plan'} className="px-2 pb-3 pt-2">{plan}</div>
    </div>
  )
}
