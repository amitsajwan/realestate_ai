import React from 'react'
import { CHECK_STYLE } from '@/lib/site/check'
import { booked as bookedOf, type BookedInput } from '@/lib/site/booked'
import { dateStatus, type DateStatusInput } from '@/lib/site/dateStatus'

/** The possession date's one status on every card (lib/site/dateStatus): a pill in the project check's colours, and its note. */
export function DateStatusPill({ d, note = true, className = '' }: { d: DateStatusInput; note?: boolean; className?: string }) {
  const s = dateStatus(d)
  if (!s) return null
  return (
    <span className={'inline-flex flex-wrap items-center gap-x-2 gap-y-0.5 ' + className} data-testid="date-status" data-state={s.state}>
      <span className={'rounded-md px-2 py-0.5 text-xs font-semibold ring-1 ring-inset ' + CHECK_STYLE[s.state].pill}>{s.label}</span>
      {note && s.note && <span className="text-xs text-slate-600">{s.note}</span>}
    </span>
  )
}

/** How the project sells (lib/site/booked): a bar and one line, the same words on every card. */
export function BookedLine({ r, short = false, className = '' }: { r: BookedInput; short?: boolean; className?: string }) {
  const b = bookedOf(r)
  if (!b) return null
  return (
    <div className={className} data-testid="booked-line">
      {b.pct != null && (
        <div className="h-1.5 overflow-hidden rounded-full bg-slate-200" aria-hidden>
          <div className="h-full bg-[#0f2340]" style={{ width: `${b.pct}%` }} />
        </div>
      )}
      <p className="mt-1 text-xs text-slate-700 sm:text-sm">{short ? b.short : b.text}</p>
    </div>
  )
}
