'use client'
import React, { useState } from 'react'
import { LeadConversations } from '@/components/app/LeadConversations'
import { useManagesLeads } from '@/components/app/agents/useIsOwner'
import { MoveLead } from '@/components/app/MoveLead'
import { NumberApprovePanel } from '@/components/app/NumberPanels'
import { ProjectLine } from '@/components/app/ProjectLine'
import { Btn } from '@/components/app/ui'
import { displayPhone, timeAgo } from '@/lib/app/format'
import type { InboxThreadFull } from '@/lib/app/inbox'
import { columnOf } from '@/lib/app/pipeline'
import type { LeadDetail, PipelineColumn } from '@/lib/app/types'

/** A lead somebody else works. The desk looks at a buyer it passed, and can move its stage or take it back, nothing else. An agent's
 *  sales person looks at a colleague's lead or one nobody has yet, and changes nothing. */
export function PassedLead({ lead, threads, approves, columns, top, onChanged }: { lead: LeadDetail; threads: InboxThreadFull[]; approves: boolean; columns: PipelineColumn[]; top: React.ReactNode; onChanged: () => void }) {
  const manages = useManagesLeads()
  const [moving, setMoving] = useState(false)
  const note = lead.notes[lead.notes.length - 1]
  return (
    <div className="space-y-4 pb-4">
      {top}
      <h1 className="truncate text-xl font-bold">{lead.name}</h1>
      <p className="rounded-xl bg-sky-50 p-3 text-sm font-semibold text-sky-900">{lead.passed_to ? `Passed to ${lead.passed_to}. They work this lead now.`
        : `${lead.assigned ? `${lead.assigned.name} works this lead.` : 'Nobody works this lead yet.'} To work it yourself, ask your agent to assign it to you.`}</p>
      <section aria-label="Stage" className="space-y-2 rounded-2xl border border-gray-200 bg-white p-3">
        <p className="text-sm text-gray-700">State: <b className="text-gray-900">{columnOf(lead, columns).name}</b></p>
        {note && <p className="break-words text-sm text-gray-700">Last note{note.by_name ? ` by ${note.by_name}` : ''}, {timeAgo(note.ts)}: {note.text}</p>}
        {manages && <Btn variant="secondary" onClick={() => setMoving(true)}>Change stage or take back</Btn>}
      </section>
      {lead.phone && <p className="text-gray-600">{displayPhone(lead.phone)}</p>}
      {lead.read_only && lead.requirement_line && <p className="text-sm text-gray-700">Wants: {lead.requirement_line}</p>}
      <ProjectLine project={lead.project} bhk={lead.requirement?.bhk ?? null} />
      {approves && <NumberApprovePanel leadId={lead.id} />}
      {lead.handover && (
        <section aria-label="What the agent got" className="space-y-1 rounded-2xl border border-gray-200 bg-white p-3">
          <h2 className="font-semibold">What {lead.passed_to} got{lead.handover.at ? ` ${timeAgo(lead.handover.at)}` : ''}</h2>
          <p className="whitespace-pre-line break-words text-sm text-gray-900">{lead.handover.text}</p>
        </section>
      )}
      {!lead.read_only && <LeadConversations threads={threads} />}
      {moving && <MoveLead lead={lead} holder={lead.passed_to} listings={[]} columns={columns} desk onChanged={onChanged} onClose={() => setMoving(false)} />}
    </div>
  )
}
