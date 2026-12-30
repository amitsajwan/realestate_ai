'use client'
import React from 'react'
import type { LeadInterest } from '@/lib/app/types'

/** A buyer who registered their interest in a project: which one, and how many more (the lead page lists every one). */
export function InterestTag({ eoi, all = false }: { eoi?: LeadInterest[]; all?: boolean }) {
  if (!eoi?.length) return null
  const one = (e: LeadInterest) => `${e.name}${e.bhk ? ` (${e.bhk} BHK)` : ''}`
  const said = all ? eoi.map(one).join(', ') : `${one(eoi[0])}${eoi.length > 1 ? ` +${eoi.length - 1}` : ''}`
  return (
    <p data-testid="interest-tag" className={`!mt-0 min-w-0 text-xs font-semibold text-violet-800 ${all ? '' : 'truncate'}`}>
      <span className="rounded-full bg-violet-100 px-2 py-0.5">Interest</span> {said}
    </p>
  )
}
