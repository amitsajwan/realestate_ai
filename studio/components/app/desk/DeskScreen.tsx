'use client'
import Link from 'next/link'
import React from 'react'
import { PageTitle } from '@/components/app/ui'
import { useIsOwner, useManagesLeads } from '../agents/useIsOwner'
import { CoverageView } from './CoverageView'

/** Studio > Desk (admin and pre-sales): which agents get which area. Pre-sales read it; only an admin changes it. How the leads are
 *  doing per agent and area is the overview on top of Pipeline, next to the buyers themselves (owner, 21 Dec 2026). */
export function DeskScreen() {
  const manages = useManagesLeads()
  const admin = useIsOwner()
  if (!manages) return <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">The Desk is for admin and pre-sales.</p>
  return (
    <div className="space-y-4 pb-4" data-testid="desk-screen">
      <PageTitle>Coverage</PageTitle>
      <p className="rounded-2xl bg-white p-3 text-sm text-gray-700">
        Which agents get the leads of which area. To see the leads by agent or area,{' '}
        <Link href="/studio/pipeline" className="font-semibold text-[#0f2340] underline">open Pipeline</Link>.
      </p>
      <CoverageView canEdit={admin} />
    </div>
  )
}
