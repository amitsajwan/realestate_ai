'use client'
import React from 'react'
import { Icon } from '@/components/app/icons'
import { AbroadTag } from '@/components/app/AbroadTag'
import { InterestTag } from '@/components/app/InterestTag'
import { TempChip } from '@/components/app/ui'
import { dateText, nextFollowUp, shortWhen } from '@/lib/app/followUp'
import { expectedPrice } from '@/lib/app/projectLink'
import { isClosed } from '@/lib/app/stages'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

const ACTION = 'min-h-[44px] min-w-0 flex-row items-center justify-center gap-1.5 lg:gap-2 lg:text-sm whitespace-nowrap rounded-xl px-0.5 text-xs font-semibold leading-tight [display:flex] disabled:opacity-50'
const PLAIN = `${ACTION} border border-gray-300 bg-white text-[#0f2340] active:bg-gray-100`

/**
 * What an agent needs in sight whatever they are reading on the lead page: who this is and how hot, the project and its price, the
 * stage, who has the lead and when it is due, and the three things done between calls (Call, WhatsApp, Follow-up). Where
 * it goes next, Lost and Not interested among them, is under Move to on Details. A lead passed to an agent shows no Edit and no
 * actions: the agent calls, messages and follows up now, and the buyer's details are on their account (owner, 22 Dec 2026).
 */
export function LeadHeader({ lead, top = null, wide = false, hidden, passed = false, state, busy, who, onTakeBack, onEdit, onStage, onWho, onCall, onAskNumber, onWhatsapp, onFollowUp, onReopen }: {
  lead: LeadDetail
  /** On a lead passed to an agent, for the desk that passed it: in sight on every tab. */
  onTakeBack?: () => void
  /** ← → and ✕. */
  top?: React.ReactNode
  /** A computer: one band, two lines tall, so the height goes to the chat (owner, 30 Dec 2026: "utilise space at top"). */
  wide?: boolean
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
  const visit = lead.stage === 'site_visit' && lead.visit_at && Date.parse(lead.visit_at) > Date.now() ? lead.visit_at : null
  const name = (
    <>
        <h1 className={`min-w-0 truncate ${wide ? '' : 'flex-1'} text-lg font-bold leading-tight text-gray-900`}>{lead.name}</h1>
        <TempChip temperature={lead.temperature} score={lead.score} />
    </>
  )
  const edit = !hidden && !passed && (
          <button type="button" onClick={onEdit}
            className={wide ? 'min-h-[44px] flex-none rounded-full border border-gray-300 bg-white px-3 text-sm font-semibold text-gray-800'
              : 'relative !min-h-0 flex-none px-1 text-sm font-semibold text-blue-700 underline after:absolute after:-inset-y-3 after:inset-x-0'}>Edit</button>
        )
  // a line of its own: beside the name a phone cut the price off
  const project = lead.project && (lead.project.name || price) && (
        <p data-testid="header-project" className="!mt-0 truncate text-sm leading-5 text-gray-700">
          {/* a page of the public site: a plain link, never Next's Link (CLAUDE.md rule 10) */}
          {lead.project.name && <a href={lead.project.url} target="_blank" rel="noopener noreferrer" className="font-semibold text-blue-700 underline">{lead.project.name}</a>}
          {lead.project.name && price && ' · '}
          {price && <span className="font-medium text-emerald-800">{price.replace(/^Expected /, '')}</span>}
        </p>
      )
  const facts = (
      <div data-testid="lead-facts" className="min-h-[24px] flex-wrap items-center gap-x-2 text-sm [display:flex]">
        <button type="button" onClick={onStage} aria-label={`State: ${state}. Change it`}
          className="relative !min-h-0 flex-none rounded-full bg-[#e7ebf2] px-2.5 py-0.5 font-semibold text-[#0f2340] after:absolute after:-inset-y-2.5 after:inset-x-0">
          {state}{visit && ` · ${dateText(visit).replace(':00', '')}`}
        </button>
        {who && (
          <button type="button" onClick={onWho} className="relative !min-h-0 min-w-0 max-w-[45%] truncate text-gray-800 after:absolute after:-inset-y-2.5 after:inset-x-0">{who}</button>
        )}
        {onTakeBack && (
          <button type="button" disabled={busy} onClick={onTakeBack} aria-label="Change stage or take back"
            className="relative !min-h-0 flex-none font-semibold text-blue-700 underline after:absolute after:-inset-y-2.5 after:inset-x-0">Take back</button>
        )}
        {!closed && (due || !visit) && (
          <span data-testid="header-followup" className={`flex-none ${wide ? '' : 'ml-auto'} ${due?.overdue ? 'font-semibold text-red-700' : due ? 'font-semibold text-gray-900' : 'text-gray-600'}`}>
            {due ? <>{due.overdue ? 'Overdue ' : due.alert ? <><span aria-hidden>⏰ </span><span className="sr-only">Alert </span></> : 'Due '}{shortWhen(due.iso, due.overdue)}</> : 'No follow-up'}
          </span>
        )}
      </div>
  )
  const bar = !passed && (
      <div data-testid="contact-bar" role="group" aria-label="Actions" className={`grid-cols-3 gap-1.5 [display:grid] ${wide ? 'w-[340px] flex-none' : ''}`}>
        {hidden ? (
          <button type="button" onClick={onAskNumber} className={PLAIN}><Icon name="lock" />Ask number</button>
        ) : (
          <a href={`tel:${lead.phone}`} onClick={onCall} className={wide && onTakeBack ? PLAIN : `${ACTION} bg-[#0f2340] text-white active:bg-[#1c355c]`}><Icon name="call" />{t('call')}</a>
        )}
        <button type="button" disabled={busy} onClick={onWhatsapp} className={`${ACTION} bg-green-700 text-white active:bg-green-800`}><Icon name="chat" />{t('whatsapp')}</button>
        {closed ? (
          <button type="button" disabled={busy} onClick={onReopen} className={PLAIN} aria-label="Reopen this lead"><Icon name="reopen" />{t('reopen')}</button>
        ) : (
          <button type="button" disabled={busy} onClick={onFollowUp} className={PLAIN}><Icon name="clock" />{t('followUpDue')}</button>
        )}
      </div>
  )
  if (wide) {
    return (
      <div className="items-center gap-3 [display:flex]">
        <div className="min-w-0 flex-1">
          <div className="items-center gap-2 [display:flex]">
            {name}
            <AbroadTag abroad={lead.abroad} why />
          </div>
          <div className="min-w-0 flex-wrap items-center gap-x-3 [display:flex]">{project}{facts}</div>
          <InterestTag eoi={lead.eoi} all />
        </div>
        {bar}
        {edit}
        {top}
      </div>
    )
  }
  return (
    // the arrows share the name's line (owner, 30 Dec 2026: "utilise space at top")
    <div className="space-y-1">
      <div className="items-center gap-2 [display:flex]"><div className="min-w-0 flex-1 items-center gap-2 [display:flex]">{name}</div>{top}</div>
      <AbroadTag abroad={lead.abroad} why />
      <InterestTag eoi={lead.eoi} all />
      <div className="items-center gap-2 [display:flex]"><div className="min-w-0 flex-1">{project}</div>{edit}</div>
      {facts}
      {bar}
    </div>
  )
}
