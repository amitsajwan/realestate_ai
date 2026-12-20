'use client'
import React from 'react'
import { PageTitle } from '@/components/app/ui'
import { useIsOwner, useManagesLeads } from '../agents/useIsOwner'
import { CoverageView } from './CoverageView'
import { SummaryView } from './SummaryView'

type Tab = 'summary' | 'coverage'

/** Studio > Desk (admin and pre-sales): how the leads and agents are doing, and which agents get which area. Pre-sales read both;
 *  only an admin changes Coverage. */
export function DeskScreen() {
  const manages = useManagesLeads()
  const admin = useIsOwner()
  const [tab, setTab] = React.useState<Tab>('summary')
  if (!manages) return <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">The Desk is for admin and pre-sales.</p>
  return (
    <div className="space-y-4 pb-4" data-testid="desk-screen">
      <PageTitle>Desk</PageTitle>
      <div role="tablist" aria-label="Desk" className="flex gap-2">
        {([['summary', 'Summary'], ['coverage', 'Coverage']] as [Tab, string][]).map(([k, label]) => (
          <button key={k} role="tab" type="button" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`min-h-[44px] rounded-full px-5 text-sm font-semibold ${tab === k ? 'bg-[#0f2340] text-white' : 'border border-gray-300 bg-white text-gray-700'}`}>{label}</button>
        ))}
      </div>
      {tab === 'summary' ? <SummaryView /> : <CoverageView canEdit={admin} />}
    </div>
  )
}
