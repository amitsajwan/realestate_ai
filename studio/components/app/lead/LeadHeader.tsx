'use client'
import React from 'react'
import { Icon } from '@/components/app/icons'
import { AbroadTag } from '@/components/app/AbroadTag'
import { TempChip } from '@/components/app/ui'
import { nextFollowUp, shortWhen } from '@/lib/app/followUp'
import { expectedPrice } from '@/lib/app/projectLink'
import { isClosed } from '@/lib/app/stages'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

const ACTION = 'min-h-[48px] min-w-0 flex-col items-center justify-center gap-0.5 lg:min-h-[44px] lg:flex-row lg:gap-2 lg:text-sm whitespace-nowrap rounded-xl px-0.5 text-xs font-semibold leading-tight [display:flex] disabled:opacity-50'
const PLAIN = `${ACTION} border border-gray-300 bg-white text-[#0f2340] active:bg-gray-100`

/**
 * What an agent needs in sight whatever they are reading on the lead page: who this is and how hot, the project and its price, the
 * stage, who has the lead and when it is due, and the three things done between calls (Call, WhatsApp, Follow-up). Where
 * it goes next, Lost and Not interested among them, is under Move to on Details. A lead passed to an agent shows no Edit and no
 * actions: the agent calls, messages and follows up now, and the buyer's details are on their account (owner, 22 Dec 2026).
 */
export function LeadHeader({ lead, hidden, passed = false, state, busy, who, onEdit, onStage, onWho, onCall, onAskNumber, onWhatsapp, onFollowUp, onReopen }: {
  lead: LeadDetail
  /** Passed to an agent, who works it now. */
  passed?: boolean
  /** The buyer's number is hidden from this person: ask for it takes the place of Call. */
  hidden: boolean
  /** The name of the column it is in. */
  state: string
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
  onReopen: () => void
}) {
  const closed = isClosed(lead.stage)
  const price = expectedPrice(lead.project?.price, lead.requirement?.bhk ?? null)
  const due = nextFollowUp(lead)
  return (
    <div className="space-y-1.5">
      <div className="items-center gap-2 [display:flex]">
        <h1 className="min-w-0 flex-1 truncate text-lg font-bold leading-tight text-gray-900">{lead.name}</h1>
        <TempChip temperature={lead.temperature} score={lead.score} />
        {!hidden && !passed && (
          <button type="button" onClick={onEdit}
            className="min-h-[44px] flex-none rounded-full border border-gray-300 bg-white px-3 text-sm font-semibold text-gray-800">Edit</button>
        )}
      </div>

      <AbroadTag abroad={lead.abroad} why />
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
        <button type="button" onClick={onStage} aria-label={`State: ${state}. Change it`}
          className="relative !min-h-0 flex-none rounded-full bg-[#e7ebf2] px-2.5 py-0.5 font-semibold text-[#0f2340] after:absolute after:-inset-y-2.5 after:inset-x-0">
          {state}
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

      {!passed && <div data-testid="contact-bar" role="group" aria-label="Actions" className="grid-cols-3 gap-1.5 [display:grid]">
        {hidden ? (
          <button type="button" onClick={onAskNumber} className={PLAIN}><Icon name="lock" />Ask number</button>
        ) : (
          <a href={`tel:${lead.phone}`} onClick={onCall} className={`${ACTION} bg-[#0f2340] text-white active:bg-[#1c355c]`}><Icon name="call" />{t('call')}</a>
        )}
        <button type="button" disabled={busy} onClick={onWhatsapp} className={`${ACTION} bg-green-700 text-white active:bg-green-800`}><Icon name="chat" />{t('whatsapp')}</button>
        {closed ? (
          <button type="button" disabled={busy} onClick={onReopen} className={PLAIN} aria-label="Reopen this lead"><Icon name="reopen" />{t('reopen')}</button>
        ) : (
          <button type="button" disabled={busy} onClick={onFollowUp} className={PLAIN}><Icon name="clock" />{t('followUpDue')}</button>
        )}
      </div>}
    </div>
  )
}
