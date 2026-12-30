'use client'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import React, { useEffect } from 'react'
import { Icon } from '@/components/app/icons'
import { LeadDetailView } from '@/components/app/LeadDetailView'
import { leadHref } from '@/lib/app/leadCard'
import type { PipelineColumn } from '@/lib/app/types'

export interface LeadNav {
  /** Where ✕ goes. */
  close: string
  prev?: string
  next?: string
  /** "6 of 13" */
  place: string | null
  /** "All open, needs us first": which leads those are */
  of: string
}

/** One lead, over Leads up to the menu on a computer and over the whole phone. It scrolls on its own, so what is under it stays
 *  where it was. ← → are links that replace the address: the browser's Back closes the lead, however many were looked at. */
export function LeadPanel({ id, doing, columns, nav, onChanged }: { id: string; doing: string | null; columns?: PipelineColumn[]; nav: LeadNav; onChanged: () => void }) {
  const router = useRouter()
  const { close, next } = nav
  useEffect(() => {
    const esc = (e: KeyboardEvent) => { if (e.key === 'Escape' && !document.querySelector('[role="dialog"]')) router.push(close) }
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [router, close])
  // narrower on a phone, where they share the line with the buyer's name
  const btn = 'min-h-[44px] min-w-[36px] items-center justify-center rounded-xl border border-gray-300 bg-white text-[#0f2340] [display:flex] sm:min-w-[44px]'
  const arrow = (to: string | undefined, label: string, icon: 'left' | 'right') => (
    to ? <Link href={leadHref(to)} replace scroll={false} aria-label={label} className={btn}><Icon name={icon} /></Link>
      : <span aria-hidden className={`${btn} opacity-40`}><Icon name={icon} /></span>
  )
  return (
    <>
      <Link href={close} scroll={false} aria-hidden tabIndex={-1} className="fixed inset-0 z-30 !m-0 bg-[#0f2340]/40 xl:hidden" />
      <section aria-label="Open lead" data-lead-scroll className="fixed inset-y-0 right-0 z-40 !m-0 w-full overflow-y-auto bg-gray-50 px-4 pt-4 shadow-2xl lg:w-[min(960px,calc(100vw-6rem))] lg:px-6 xl:w-[calc(100vw-15rem)]">
        <LeadDetailView id={id} doing={doing} columns={columns} onChanged={onChanged} onNext={next ? () => router.replace(leadHref(next), { scroll: false }) : undefined}
          top={(
            <nav aria-label="Go through the leads" className="flex-none items-center gap-1.5 [display:flex]">
              {nav.place && (nav.prev || next) && <>{arrow(nav.prev, 'Previous lead', 'left')}{arrow(next, 'Next lead', 'right')}</>}
              <p className="hidden min-w-0 truncate px-1 text-sm text-gray-600 sm:block">{nav.place}{nav.place && <span className="hidden sm:inline xl:hidden"> · {nav.of}</span>}</p>
              <Link href={close} scroll={false} aria-label="Close" className={btn}><Icon name="close" /></Link>
            </nav>
          )} />
      </section>
    </>
  )
}
