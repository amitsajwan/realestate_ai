'use client'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import React from 'react'
import { ProjectLine } from '@/components/app/ProjectLine'
import { OutcomeBadge } from '@/components/app/OutcomeSheets'
import { STAGES, TempChip } from '@/components/app/ui'
import { buyerText, displayPhone, formatPrice } from '@/lib/app/format'
import { cardActions, leadHref, nextStep, type CardAction } from '@/lib/app/leadCard'
import { arrivalLine, buyerLine, channelLabel, CONTACT_TONE, originKey, sourceLabel, STAGES_CLOSED } from '@/lib/app/leads'
import { reasonLabel } from '@/lib/app/outcomes'
import { aboutOf, cardValue, wantsLine } from '@/lib/app/pipeline'
import { bhkOfLine } from '@/lib/app/projectLink'
import { t } from '@shared/strings'
import type { Lead, TodayFollowUp } from '@/lib/app/types'

/**
 * A lead wherever leads are listed: a row of Leads and a card of the Pipeline are this one component, so a buyer never says less on
 * one screen than on the other (owner, 22 Dec 2026). It answers, top to bottom: who, what to do now and is it late, what they want,
 * their last word, who has them. The buttons under it follow the state (lib/app/leadCard.ts). The whole card opens the lead.
 */
export function LeadCard({ lead, title, due, stage = false, who = true, canAssign = false, desk = false, back, now = new Date(), onAssign, onMore }: {
  lead: Lead
  /** The listing they enquired on. */
  title?: string
  /** The Follow-up today tab: why it is due. */
  due?: TodayFollowUp
  /** Say the stage: a list has no column to say it. */
  stage?: boolean
  /** Name who has it; off for a sales person, who has all of theirs. */
  who?: boolean
  canAssign?: boolean
  desk?: boolean
  back?: 'pipeline'
  now?: Date
  /** Assign on this screen; without it Assign opens the lead there. */
  onAssign?: () => void
  /** The board's More: move, value and the buttons that did not fit. */
  onMore?: () => void
}) {
  const closed = STAGES_CLOSED.includes(lead.stage)
  const step = nextStep(lead, now)
  const buyer = buyerLine(lead.buyer, now)
  // "They wrote 4:10 PM" is already the strip: the same moment is not said twice
  const buyerSaid = step?.kind === 'wrote' && !!buyer && !buyer.live && / · wrote/.test(buyer.text)
  const about = lead.project?.name ?? title ?? lead.first_touch?.enquiry_page ?? (lead.message ? '' : aboutOf(lead))
  const wants = wantsLine(lead, about)
  const value = cardValue(lead)
  const words = lead.message ? buyerText(lead.message) : null
  const theirs = words?.text ? (words.note ? words.text : `“${words.text}”`) : ''
  // someone waiting for an answer: their words. Else the newest note, else what they wrote
  const note = lead.last_note?.text && !(step?.kind === 'wrote' && theirs) ? lead.last_note.text : null
  const names = [lead.holder?.name, lead.assigned?.name].filter(Boolean).join(' · ')
  const { actions, filled } = lead.holder && desk ? { actions: [], filled: false } : cardActions(lead, { canAssign, desk, now })
  return (
    <div className="relative space-y-1">
      <div className="min-w-0 items-center justify-between gap-2 [display:flex]">
        {/* the link covers the card; not draggable itself, so the board drags the card and not an address */}
        <Link href={leadHref(lead.id, null, back)} draggable={false} className="!min-h-0 min-w-0 truncate font-semibold text-gray-900 no-underline after:absolute after:inset-0">{lead.name || 'Buyer'}</Link>
        <span className="flex-none items-center gap-1 whitespace-nowrap [display:flex]">
          {closed ? <OutcomeBadge outcome={lead.outcome} /> : <TempChip temperature={lead.temperature} score={lead.score} />}
        </span>
      </div>
      {due ? (
        <p data-testid="lead-step" className={`line-clamp-2 rounded-lg px-2 py-1 text-xs font-semibold ${CONTACT_TONE[due.overdue ? 'bad' : 'action']}`}>{due.overdue ? 'Overdue' : 'Due today'}: {due.reason}</p>
      ) : step && <p data-testid="lead-step" className={`line-clamp-2 rounded-lg px-2 py-1 text-xs font-semibold ${CONTACT_TONE[step.tone]}`}>{step.text}</p>}
      {step?.also && !due && <p data-testid="lead-also" className={`truncate text-xs ${step.alsoLate ? 'font-semibold text-red-700' : 'text-gray-600'}`}>{step.also}</p>}
      {buyer && !buyerSaid && (
        <p data-testid="buyer-line" className={`min-w-0 items-center gap-1.5 text-xs ${buyer.live ? 'font-semibold text-green-700' : 'text-gray-600'} [display:flex]`}>
          {buyer.live && <span aria-hidden className="h-2 w-2 flex-none animate-pulse rounded-full bg-green-600" />}
          <span className="truncate">{buyer.text}</span>
        </p>
      )}
      {lead.project ? <div data-testid="card-about"><ProjectLine compact project={lead.project} bhk={bhkOfLine(lead.requirement_line)} /></div>
        : about && <p data-testid="card-about" className="truncate text-sm font-semibold text-gray-900">{about}</p>}
      {wants && <p data-testid="lead-wants" className="line-clamp-2 text-sm text-gray-800">{wants}</p>}
      {value ? <p data-testid="card-value" className="text-sm font-semibold text-gray-900">{closed ? 'Deal' : 'Expected deal'} {formatPrice(value)}</p> : null}
      {lead.stage === 'lost' && lead.outcome?.lost_reason && <p className="text-xs text-gray-600">{reasonLabel(lead.outcome.lost_reason)}</p>}
      {note ? <p data-testid="last-note" className="line-clamp-2 text-sm text-gray-700">Note: {note}</p>
        : theirs && <p data-testid="buyer-words" className="line-clamp-2 text-sm text-gray-700">{theirs}</p>}
      <p data-testid="row-facts" className="line-clamp-2 text-xs text-gray-600">
        {stage && !closed && <><span className="font-semibold text-[#0f2340]">{STAGES.find((s) => s.key === lead.stage)?.label ?? lead.stage}</span> · </>}
        {who && names ? <><span className="font-semibold text-sky-800">With {names}</span> · </> : canAssign && <><span className="font-semibold text-amber-800">Not assigned</span> · </>}
        {[originKey(lead) !== 'unknown' ? sourceLabel(originKey(lead)) : channelLabel(lead.channel), arrivalLine(lead, now).split(' · ')[0]].filter(Boolean).join(' · ')}
      </p>
      {/* on a phone the Call button is the number */}
      {lead.phone_locked ? <p className="text-xs text-gray-600">Number hidden</p>
        : lead.phone && <p className="hidden text-xs text-gray-600 lg:block">{displayPhone(lead.phone)}</p>}
      {(actions.length > 0 || onMore) && (
        <div role="group" aria-label={`Actions for ${lead.name || 'Buyer'}`} className="relative z-10 gap-1.5 pt-1 [display:flex]">
          {actions.slice(0, onMore ? 2 : 3).map((a, i) => <ActionButton key={a.do} a={a} lead={lead} back={back} filled={filled && i === 0} onAssign={onAssign} />)}
          {onMore && (
            <button type="button" onClick={onMore} aria-label={`More for ${lead.name || 'Buyer'}`}
              className={`min-h-[44px] items-center justify-center rounded-xl border border-gray-300 bg-white px-2.5 text-sm font-semibold text-gray-800 [display:flex] ${actions.length ? 'flex-none' : 'flex-1'}`}>More</button>
          )}
        </div>
      )}
    </div>
  )
}

/** One button. Each opens the lead on that thing, so a call is asked about and a message is read before it goes; Call also dials. */
export function ActionButton({ a, lead, back, filled = false, onAssign }: { a: CardAction; lead: Lead; back?: 'pipeline'; filled?: boolean; onAssign?: () => void }) {
  const router = useRouter()
  const cls = `min-h-[44px] min-w-0 flex-1 items-center justify-center whitespace-nowrap rounded-xl px-2 text-sm font-semibold no-underline [display:flex] ${
    !filled ? 'border border-gray-300 bg-white text-[#0f2340] active:bg-gray-100' : a.do === 'reply' || a.do === 'whatsapp' ? 'bg-green-700 text-white active:bg-green-800' : 'bg-[#0f2340] text-white active:bg-[#1c355c]'}`
  const href = leadHref(lead.id, a.do, back)
  const label = a.do === 'call' ? t('call') : a.do === 'whatsapp' && !lead.phone_locked ? t('whatsapp') : a.label
  const name = `${label} ${lead.name || 'Buyer'}`
  if (a.do === 'assign' && onAssign) return <button type="button" onClick={onAssign} aria-label={name} className={cls}>{label}</button>
  if (a.do === 'call') return <a href={`tel:${lead.phone}`} onClick={() => router.push(href)} aria-label={name} draggable={false} className={cls}>{label}</a>
  return <Link href={href} aria-label={name} draggable={false} className={cls}>{label}</Link>
}
