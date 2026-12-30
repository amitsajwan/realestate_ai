'use client'
import React from 'react'
import { StepsTrack } from '@/components/app/lead/StepsTrack'
import { VisitTrails } from '@/components/app/lead/VisitTrails'
import { eventLabel } from '@/lib/app/leads'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

/** What happened with this lead: the steps, their visits to the site and the timeline, newest first. Notes are with the chat
 *  (owner, 30 Dec 2026: one view of chats and notes). */
export function ActivityTab({ lead, titles }: {
  lead: LeadDetail
  titles: Record<string, string>
}) {
  return (
    <div className="space-y-4">
      <StepsTrack lead={lead} />

      {lead.visits && lead.visits.length > 0 && <VisitTrails visits={lead.visits} />}

      <section>
        <h2 className="mb-2 font-semibold">{t('timeline')}</h2>
        {lead.timeline.length === 0 && <p className="text-sm text-gray-600">Nothing recorded on the site yet.</p>}
        <ol className="space-y-2 border-l-2 border-blue-200 pl-4">
          {[...lead.timeline].reverse().map((ev, i) => (
            <li key={i} className="text-sm text-gray-800">{eventLabel(ev, ev.listing_id ? titles[ev.listing_id] : null)}</li>
          ))}
        </ol>
      </section>
    </div>
  )
}
