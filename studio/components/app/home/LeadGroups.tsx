'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { LeadCard, type OnAct } from '@/components/app/LeadCard'
import { useMinWidth } from '@/components/app/lead/useWide'
import { MoveLead, type MoveStart } from '@/components/app/MoveLead'
import { leadHref } from '@/lib/app/leadCard'
import { useOpenLead } from '@/lib/app/leadPop'
import { ALL_OPEN, leadsIn, NEED_GROUPS, type NeedGroup } from '@/lib/app/leadsView'
import { isUnassigned } from '@/lib/app/pipeline'
import type { Lead, Listing } from '@/lib/app/types'

/** Short on purpose: the rest of a group is one tap away. */
export const GROUP_MAX = 3

/** Who needs this person now, in the four groups of leadsView.needGroup: side by side on a computer, one at a time under their counts on
 *  a phone. */
export function LeadGroups({ leads, listings, desk, allLeads, onChanged, now = new Date() }: {
  leads: Lead[]; listings: Listing[]
  /** Gives leads out, so a new one can be assigned from here. */
  desk: boolean
  /** Link to all leads: off while the quick actions above have that button. */
  allLeads: boolean
  onChanged: () => void; now?: Date
}) {
  const openLead = useOpenLead()
  const wide = useMinWidth(1024)
  const groups = NEED_GROUPS.map((g) => ({
    ...g,
    // the newest of the New ones first; the other groups by who has waited longest or is most overdue
    // the ones nobody has yet come first: a buyer given out is somebody else's to answer
    leads: leadsIn(leads, { ...ALL_OPEN, need: g.key, sort: g.key === 'new' ? 'newest' : 'needs' }, {}, now).sort((a, b) => Number(!!a.holder) - Number(!!b.holder)),
  }))
  const [picked, setPicked] = useState<NeedGroup | null>(null)
  const [all, setAll] = useState<NeedGroup[]>([])
  const [moving, setMoving] = useState<{ lead: Lead; start?: MoveStart } | null>(null)
  const on = picked ?? groups.find((g) => g.leads.length)?.key ?? 'new'
  const titles = Object.fromEntries(listings.map((l) => [l.id, l.title]))
  const onAct = (lead: Lead): OnAct => (start) => (start === 'assign' && !desk ? openLead(leadHref(lead.id, 'assign')) : setMoving({ lead, start }))
  const colour = (g: { key: NeedGroup; leads: Lead[] }) => (g.key === 'overdue' && g.leads.length ? 'text-red-700' : 'text-[#0f2340]')

  const cards = (g: (typeof groups)[number]) => (
    <>
      <ul className="space-y-2 p-0">
        {(all.includes(g.key) ? g.leads : g.leads.slice(0, GROUP_MAX)).map((l) => (
          <li key={l.id} className="rounded-xl bg-white p-3 shadow-sm">
            <LeadCard lead={l} title={l.first_listing_id ? titles[l.first_listing_id] : undefined} who={desk} desk={desk} canAssign={desk && isUnassigned(l)} now={now} onAct={onAct(l)} onMore={() => setMoving({ lead: l })} />
          </li>
        ))}
      </ul>
      {g.leads.length === 0 && <p className="px-1 text-sm text-gray-600">Nobody here.</p>}
      {g.leads.length > GROUP_MAX && (
        <button type="button" onClick={() => setAll((a) => (a.includes(g.key) ? a.filter((k) => k !== g.key) : [...a, g.key]))} className="min-h-[44px] w-full text-sm font-semibold text-[#0f2340]">
          {all.includes(g.key) ? 'Show fewer' : `Show all ${g.leads.length}`}
        </button>
      )}
    </>
  )
  const shown = groups.find((g) => g.key === on)!
  return (
    <section aria-label="Your buyers" className="space-y-2">
      {wide ? (
        <div className="grid grid-cols-4 items-start gap-3">
          {groups.map((g) => (
            <section key={g.key} aria-label={g.label} className="min-w-0 space-y-2 rounded-2xl bg-gray-100 p-2.5">
              <header className="px-1">
                <h2 className="items-baseline justify-between font-semibold text-gray-900 [display:flex]">{g.label}<span className={`text-2xl font-bold tabular-nums ${colour(g)}`}>{g.leads.length}</span></h2>
                <p className="text-xs text-gray-600">{g.about}</p>
              </header>
              {cards(g)}
            </section>
          ))}
        </div>
      ) : (
        <>
          <div role="group" aria-label="Which buyers" className="grid grid-cols-2 gap-2">
            {groups.map((g) => (
              <button key={g.key} type="button" aria-pressed={g.key === on} onClick={() => setPicked(g.key)}
                className={`min-h-[60px] rounded-2xl px-3 py-2 text-left shadow-sm ${g.key === on ? 'bg-[#0f2340] text-white' : 'bg-white'}`}>
                <span className={`block text-2xl font-bold leading-tight tabular-nums ${g.key === on ? '' : colour(g)}`}>{g.leads.length}</span>
                <span className="block text-sm font-semibold">{g.label}</span>
              </button>
            ))}
          </div>
          <section aria-label={shown.label} className="space-y-2">
            <h2 className="px-1 font-semibold text-gray-900">{shown.label} <span className="block text-xs font-normal text-gray-600">{shown.about}</span></h2>
            {cards(shown)}
          </section>
        </>
      )}
      {allLeads && <Link href="/studio/leads" className="min-h-[44px] items-center px-1 text-sm font-semibold text-[#0f2340] underline [display:inline-flex]">All leads</Link>}
      {moving && (
        <MoveLead key={`${moving.lead.id}-${moving.start ?? ''}`} lead={moving.lead} start={moving.start} holder={moving.lead.holder?.name} listings={listings} desk={desk}
          canAssign={desk && isUnassigned(moving.lead)} onChanged={onChanged} onClose={() => setMoving(null)} />
      )}
    </section>
  )
}
