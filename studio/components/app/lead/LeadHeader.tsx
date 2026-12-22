'use client'
import Link from 'next/link'
import React from 'react'
import { STAGES, TempChip } from '@/components/app/ui'
import { nextFollowUp, shortWhen } from '@/lib/app/followUp'
import { STAGES_CLOSED } from '@/lib/app/leads'
import { expectedPrice } from '@/lib/app/projectLink'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

const ACTION = 'min-h-[48px] min-w-0 flex-col items-center justify-center gap-0.5 whitespace-nowrap rounded-xl px-0.5 text-xs font-semibold leading-tight [display:flex] disabled:opacity-50'
const PLAIN = `${ACTION} border border-gray-300 bg-white text-[#0f2340] active:bg-gray-100`

const ICON = {
  call: 'M22 16.9v3a2 2 0 01-2.2 2 19.8 19.8 0 01-8.6-3.1 19.5 19.5 0 01-6-6A19.8 19.8 0 012.1 4.2 2 2 0 014.1 2h3a2 2 0 012 1.7c.1 1 .4 1.9.7 2.8a2 2 0 01-.5 2.1L8.1 9.9a16 16 0 006 6l1.3-1.3a2 2 0 012.1-.4c.9.3 1.8.6 2.8.7a2 2 0 011.7 2z',
  chat: 'M21 11.5a8.4 8.4 0 01-12 7.6L3 21l1.9-5.7A8.4 8.4 0 1121 11.5z',
  clock: 'M12 7v5l3 2M21 12a9 9 0 11-18 0 9 9 0 0118 0z',
  no: 'M15 9l-6 6M9 9l6 6M21 12a9 9 0 11-18 0 9 9 0 0118 0z',
  lock: 'M7 11V8a5 5 0 0110 0v3M6 11h12a1 1 0 011 1v8a1 1 0 01-1 1H6a1 1 0 01-1-1v-8a1 1 0 011-1z',
  back: 'M4 9h11a5 5 0 010 10h-3M4 9l4-4M4 9l4 4',
} as const

function Icon({ name }: { name: keyof typeof ICON }) {
  return (
    <svg aria-hidden viewBox="0 0 24 24" className="h-5 w-5 flex-none" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round">
      <path d={ICON[name]} />
    </svg>
  )
}

/**
 * What an agent needs in sight whatever they are reading on the lead page: who this is and how hot, the project and its price, the
 * stage, who has the lead and when it is due, and the four things done between calls (Call, WhatsApp, Follow-up, Not interested).
 */
export function LeadHeader({ lead, hidden, backHref, busy, who, onEdit, onStage, onWho, onCall, onAskNumber, onWhatsapp, onFollowUp, onNotInterested, onReopen }: {
  lead: LeadDetail
  /** The buyer's number is hidden from this person: ask for it takes the place of Call. */
  hidden: boolean
  backHref: string
  busy: boolean
  /** "With Priya", "Not assigned", or null when there is nobody to name. */
  who: string | null
  onEdit: () => void
  onStage: () => void
  onWho: () => void
  onCall: () => void
  onAskNumber: () => void
  onWhatsapp: () => void
  onFollowUp: () => void
  onNotInterested: () => void
  onReopen: () => void
}) {
  const closed = STAGES_CLOSED.includes(lead.stage)
  const price = expectedPrice(lead.project?.price, lead.requirement?.bhk ?? null)
  const due = nextFollowUp(lead)
  const stage = STAGES.find((s) => s.key === lead.stage)?.label ?? lead.stage
  return (
    <div className="space-y-1.5">
      <div className="items-center gap-2 [display:flex]">
        <Link href={backHref} className="-ml-2 min-h-[44px] min-w-[40px] items-center justify-center text-xl [display:flex]" aria-label={t('back')}>←</Link>
        <h1 className="min-w-0 flex-1 truncate text-lg font-bold leading-tight text-gray-900">{lead.name}</h1>
        <TempChip temperature={lead.temperature} score={lead.score} />
        {!hidden && (
          <button type="button" onClick={onEdit}
            className="min-h-[44px] flex-none rounded-full border border-gray-300 bg-white px-3 text-sm font-semibold text-gray-800">Edit</button>
        )}
      </div>

      {/* a line of its own: beside the name a phone cut the price off */}
      {lead.project && (lead.project.name || price) && (
        <p data-testid="header-project" className="!mt-0 truncate text-sm leading-5 text-gray-700">
          {/* a page of the public site: a plain link, never Next's Link (CLAUDE.md rule 10) */}
          {lead.project.name && <a href={lead.project.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-blue-700 underline">{lead.project.name}</a>}
          {lead.project.name && price && ' · '}
          {price && <span className="font-medium text-emerald-800">{price.replace(/^Expected /, '')}</span>}
        </p>
      )}
      <div data-testid="lead-facts" className="min-h-[24px] items-center gap-x-2 text-sm [display:flex]">
        <button type="button" onClick={onStage} aria-label={`Stage: ${stage}. Change it`}
          className="relative !min-h-0 flex-none rounded-full bg-[#e7ebf2] px-2.5 py-0.5 font-semibold text-[#0f2340] after:absolute after:-inset-y-2.5 after:inset-x-0">
          {stage}
        </button>
        {who && (
          <button type="button" onClick={onWho} className="relative !min-h-0 min-w-0 max-w-[45%] truncate text-gray-800 after:absolute after:-inset-y-2.5 after:inset-x-0">{who}</button>
        )}
        {!closed && (
          <span data-testid="header-followup" className={`ml-auto flex-none ${due?.overdue ? 'font-semibold text-red-700' : due ? 'font-semibold text-gray-900' : 'text-gray-600'}`}>
            {due ? <>{due.overdue ? 'Overdue ' : due.alert ? <><span aria-hidden>⏰ </span><span className="sr-only">Alert </span></> : 'Due '}{shortWhen(due.iso, due.overdue)}</> : 'No follow-up'}
          </span>
        )}
      </div>

      <div data-testid="contact-bar" role="group" aria-label="Actions" className={`gap-1.5 [display:grid] ${closed ? 'grid-cols-3' : 'grid-cols-[1fr_1fr_1fr_1.25fr]'}`}>
        {hidden ? (
          <button type="button" onClick={onAskNumber} className={PLAIN}><Icon name="lock" />Ask number</button>
        ) : (
          <a href={`tel:${lead.phone}`} onClick={onCall} className={`${ACTION} bg-[#0f2340] text-white active:bg-[#1c355c]`}><Icon name="call" />{t('call')}</a>
        )}
        <button type="button" disabled={busy} onClick={onWhatsapp} className={`${ACTION} bg-green-700 text-white active:bg-green-800`}><Icon name="chat" />{t('whatsapp')}</button>
        {closed ? (
          <button type="button" disabled={busy} onClick={onReopen} className={PLAIN} aria-label="Reopen this lead"><Icon name="back" />{t('reopen')}</button>
        ) : (
          <>
            <button type="button" disabled={busy} onClick={onFollowUp} className={PLAIN}><Icon name="clock" />{t('followUpDue')}</button>
            <button type="button" disabled={busy} onClick={onNotInterested} className={PLAIN}><Icon name="no" /><span className="truncate">{t('reasonNotInterested')}</span></button>
          </>
        )}
      </div>
    </div>
  )
}
