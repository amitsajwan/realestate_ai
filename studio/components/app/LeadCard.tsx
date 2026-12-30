'use client'
import Link from 'next/link'
import React from 'react'
import { AbroadTag } from '@/components/app/AbroadTag'
import { InterestTag } from '@/components/app/InterestTag'
import { Icon, type IconName } from '@/components/app/icons'
import { OutcomeBadge } from '@/components/app/OutcomeSheets'
import { TempChip } from '@/components/app/ui'
import { cardText, formatPrice, timeAgo } from '@/lib/app/format'
import { useOpenLead } from '@/lib/app/leadPop'
import { cardActions, leadHref, nextStep, type CardAction, type LeadDo, type NextStep } from '@/lib/app/leadCard'
import { CONTACT_TONE, shortBuyer } from '@/lib/app/leads'
import { reasonLabel } from '@/lib/app/outcomes'
import { aboutOf, cardValue, wantsLine } from '@/lib/app/pipeline'
import { isClosed, stageLabel, stageMeaning, type Stage } from '@/lib/app/stages'
import type { Lead } from '@/lib/app/types'

/** The buttons a screen can answer itself with components/app/MoveLead; on any other screen they open the lead on that thing. */
export type SheetAct = Extract<LeadDo, 'assign' | 'visit' | 'next'>
export type OnAct = (what: SheetAct) => void

/** What to do now, in one coloured line: red is waiting on us or late, yellow is today, green is planned. */
export function StepLine({ step, className = '' }: { step: NextStep | null; className?: string }) {
  if (!step) return null
  return (
    <p data-testid="lead-step" className={`line-clamp-2 rounded-lg px-2 py-1 text-xs font-semibold ${CONTACT_TONE[step.tone]} ${className}`}>
      {step.text}{step.alsoLate && ` · ${step.also}`}
    </p>
  )
}

/** The state in words. New stands out: nobody has called or written to them. */
export function StatePill({ stage }: { stage: Stage }) {
  return (
    <span data-testid="lead-state" title={stageMeaning(stage)}
      className={`flex-none whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-semibold ${stage === 'new' ? 'bg-[#0f2340] text-white' : 'bg-[#e7ebf2] text-[#0f2340]'}`}>{stageLabel(stage)}</span>
  )
}

/** Who works it, or that nobody does. */
export function WhoText({ lead, canAssign }: { lead: Lead; canAssign: boolean }) {
  const names = [lead.holder?.name, lead.assigned?.name].filter(Boolean).join(' · ')
  if (names) return <span className="font-semibold text-sky-800">{names}</span>
  return canAssign ? <span className="font-semibold text-amber-800">Not assigned</span> : null
}

/** What the buyer is about and what they want: two short lines the card and the list share. */
export function aboutAndWants(lead: Lead, title?: string): { about: string; wants: string } {
  const about = lead.project?.name ?? title ?? lead.first_touch?.enquiry_page ?? (lead.message ? '' : aboutOf(lead))
  return { about, wants: wantsLine(lead, about) }
}

/**
 * A lead wherever leads are cards: the Pipeline, Leads on a phone and Home are this one component, so a buyer never says less on one
 * screen than on another. Kept short so more fit on a screen (owner's team, 24 Dec 2026): who, what to do now, what they want, their
 * last word, who has them, and one main button. The phone number, page link and source are inside the lead, which the whole card opens.
 */
export function LeadCard({ lead, title, who = true, canAssign = false, desk = false, now = new Date(), onAct, onMore }: {
  lead: Lead
  /** The listing they enquired on. */
  title?: string
  /** Name who has it; off where every lead is the person's own (Home, a sales person). */
  who?: boolean
  canAssign?: boolean
  desk?: boolean
  now?: Date
  onAct?: OnAct
  /** ⋯: move it, its value and the buttons that did not fit. */
  onMore?: () => void
}) {
  const closed = isClosed(lead.stage)
  const step = nextStep(lead, now)
  const buyer = shortBuyer(lead.buyer, now)
  const { about, wants } = aboutAndWants(lead, title)
  const value = cardValue(lead)
  const words = lead.message ? cardText(lead.message) : null
  const theirs = words?.text ? (words.note ? words.text : `“${words.text}”`) : ''
  // someone waiting for an answer: their words. Else the newest note, else what they wrote
  const note = lead.last_note?.text && !(step?.kind === 'wrote' && theirs) ? lead.last_note.text : null
  const { actions, filled } = cardActions(lead, { canAssign, desk, now })
  const name = lead.name || 'Buyer'
  return (
    <div className="relative isolate space-y-1">
      <div className="min-w-0 items-center justify-between gap-2 [display:flex]">
        {/* the link covers the card; not draggable itself, so the board drags the card and not an address */}
        <Link href={leadHref(lead.id)} draggable={false} className="!min-h-0 min-w-0 truncate font-semibold text-gray-900 no-underline after:absolute after:inset-0">{name}</Link>
        <span className="flex-none whitespace-nowrap">
          {closed ? <OutcomeBadge outcome={lead.outcome} /> : <TempChip temperature={lead.temperature} score={lead.score} />}
        </span>
      </div>
      {/* the state is always said, also under its column (owner, 27 Dec 2026: "leads status not clear") */}
      {!closed && (
        <div className="flex-wrap items-center gap-1.5 [display:flex]">
          <StatePill stage={lead.stage} />
          <StepLine step={step} />
        </div>
      )}
      <AbroadTag abroad={lead.abroad} />
      <InterestTag eoi={lead.eoi} />
      {buyer?.live && (
        <p data-testid="buyer-line" className="min-w-0 items-center gap-1.5 text-xs font-semibold text-green-700 [display:flex]">
          <span aria-hidden className="h-2 w-2 flex-none animate-pulse rounded-full bg-green-600" />{buyer.text}
        </p>
      )}
      {about && <p data-testid="card-about" className="truncate text-sm font-semibold text-gray-900">{about}</p>}
      {(value || wants) && (
        <p data-testid="lead-wants" className="truncate text-sm text-gray-700">
          {value ? <b data-testid="card-value" className="font-semibold text-emerald-800">{formatPrice(value)}</b> : null}{value && wants ? ' · ' : ''}{wants}
        </p>
      )}
      {note ? <p data-testid="last-note" className="truncate text-sm text-gray-700">Note: {note}</p>
        : theirs && <p data-testid="buyer-words" className="truncate text-sm text-gray-700">{theirs}</p>}
      <p data-testid="row-facts" className="truncate text-xs text-gray-600">
        {[
          closed && lead.outcome?.lost_reason && reasonLabel(lead.outcome.lost_reason),
          who && (lead.holder || lead.assigned || canAssign) && <WhoText key="w" lead={lead} canAssign={canAssign} />,
          lead.created_at && timeAgo(lead.created_at, now),
        ].filter(Boolean).map((x, i) => <React.Fragment key={i}>{i > 0 && ' · '}{x}</React.Fragment>)}
      </p>
      {(actions.length > 0 || onMore) && (
        <div role="group" aria-label={`Actions for ${name}`} className="relative z-10 gap-1.5 pt-1 [display:flex]">
          {actions.slice(0, 2).map((a, i) => <ActionButton key={a.do} a={a} lead={lead} filled={filled && i === 0} small={i > 0} onAct={onAct} />)}
          {onMore && (
            <button type="button" onClick={onMore} aria-label={`More for ${name}`}
              className={`min-h-[44px] items-center justify-center rounded-xl border border-gray-300 bg-white px-3 text-lg font-bold leading-none text-gray-800 [display:flex] ${actions.length ? 'flex-none' : 'flex-1'}`}>⋯</button>
          )}
        </div>
      )}
    </div>
  )
}

const ICON: Record<LeadDo, IconName> = { call: 'call', reply: 'chat', whatsapp: 'chat', number: 'lock', assign: 'person', visit: 'clock', next: 'clock' }

/** One button. Each opens the lead on that thing, so a call is asked about and a message is read before it goes; Call also dials.
 *  `small`: the drawing alone, its words kept for a screen reader. */
export function ActionButton({ a, lead, filled = false, small = false, onAct }: { a: CardAction; lead: Lead; filled?: boolean; small?: boolean; onAct?: OnAct }) {
  const openLead = useOpenLead()
  const cls = `min-h-[44px] items-center justify-center whitespace-nowrap rounded-xl px-3 text-sm font-semibold no-underline [display:flex] ${small ? 'flex-none' : 'min-w-0 flex-1'} ${
    !filled ? 'border border-gray-300 bg-white text-[#0f2340] active:bg-gray-100' : a.do === 'reply' || a.do === 'whatsapp' ? 'bg-green-700 text-white active:bg-green-800' : 'bg-[#0f2340] text-white active:bg-[#1c355c]'}`
  const href = leadHref(lead.id, a.do)
  const name = `${a.label} ${lead.name || 'Buyer'}`
  const body = small ? <Icon name={ICON[a.do]} className="h-4 w-4" /> : a.label
  if (onAct && (a.do === 'assign' || a.do === 'visit' || a.do === 'next')) {
    const what = a.do
    return <button type="button" onClick={() => onAct(what)} aria-label={name} title={a.label} className={cls}>{body}</button>
  }
  if (a.do === 'call') return <a href={`tel:${lead.phone}`} onClick={() => openLead(href)} aria-label={name} title={a.label} draggable={false} className={cls}>{body}</a>
  return <Link href={href} aria-label={name} title={a.label} draggable={false} className={cls}>{body}</Link>
}
