'use client'
import Link from 'next/link'
import React from 'react'
import { LeadConversations } from '@/components/app/LeadConversations'
import { NumberApprovePanel } from '@/components/app/NumberPanels'
import { ProjectLine } from '@/components/app/ProjectLine'
import { displayPhone, timeAgo } from '@/lib/app/format'
import type { InboxThreadFull } from '@/lib/app/inbox'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

/** The owner's look at a buyer he passed: the agent works the lead now, so nothing here changes it. */
export function PassedLead({ lead, threads, approves }: { lead: LeadDetail; threads: InboxThreadFull[]; approves: boolean }) {
  return (
    <div className="space-y-4 pb-4">
      <div className="flex items-center gap-2">
        <Link href="/studio/leads?tab=passed" className="flex min-h-[44px] min-w-[44px] items-center text-xl" aria-label={t('back')}>←</Link>
        <h1 className="flex-1 truncate text-xl font-bold">{lead.name}</h1>
      </div>
      <p className="rounded-xl bg-sky-50 p-3 text-sm font-semibold text-sky-900">Passed to {lead.passed_to}. They work this lead now; you see it here as it was passed.</p>
      {lead.phone && <p className="text-gray-600">{displayPhone(lead.phone)}</p>}
      <ProjectLine project={lead.project} bhk={lead.requirement?.bhk ?? null} />
      {approves && <NumberApprovePanel leadId={lead.id} />}
      {lead.handover && (
        <section aria-label="What the agent got" className="space-y-1 rounded-2xl border border-gray-200 bg-white p-3">
          <h2 className="font-semibold">What {lead.passed_to} got{lead.handover.at ? ` ${timeAgo(lead.handover.at)}` : ''}</h2>
          <p className="whitespace-pre-line break-words text-sm text-gray-900">{lead.handover.text}</p>
        </section>
      )}
      <LeadConversations threads={threads} />
    </div>
  )
}
