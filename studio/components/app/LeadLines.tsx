'use client'
import React from 'react'
import { StatusPill } from '@/components/app/list'
import { ProjectLine } from '@/components/app/ProjectLine'
import { STAGES } from '@/components/app/ui'
import { nextFollowUp, whenText } from '@/lib/app/followUp'
import { buyerText, displayPhone } from '@/lib/app/format'
import { arrivalLine, buildWhatsappUrl, buyerLine, channelLabel, CONTACT_TONE, contactLine, originKey, sourceLabel } from '@/lib/app/leads'
import { wantsLine } from '@/lib/app/pipeline'
import { bhkOfLine } from '@/lib/app/projectLink'
import { t } from '@shared/strings'
import type { Lead, TodayFollowUp } from '@/lib/app/types'

/**
 * What Studio says about a lead wherever leads are listed: a row of Leads and a card of the Pipeline show the same lines, so a
 * buyer never says less on one screen than on the other (owner, 22 Dec 2026). A new detail goes here, not into either screen.
 */

const isOpen = (l: Lead) => l.stage !== 'won' && l.stage !== 'lost'

/** Stage, who has it and the next follow-up, on one line. The Follow-up today tab says why it is due instead. A pipeline card
 *  leaves out the stage (its column says it) and, for the desk, who has it (said beside Assign). */
function FactsLine({ lead, due, team, stage, who, now }: { lead: Lead; due?: TodayFollowUp; team: boolean; stage: boolean; who: boolean; now: Date }) {
  const next = due ? null : nextFollowUp(lead, now)
  const name = who ? lead.assigned?.name ?? lead.holder?.name : null
  const shownStage = stage && isOpen(lead)
  const nobody = who && !name && team && isOpen(lead)
  if (!shownStage && !name && !nobody && !next) return null
  return (
    <p data-testid="row-facts" className="mt-0.5 flex-wrap items-center gap-x-2 text-xs text-gray-700 [display:flex]">
      {shownStage && <span className="font-semibold text-[#0f2340]">{STAGES.find((s) => s.key === lead.stage)?.label ?? lead.stage}</span>}
      {name && <span className="max-w-[9rem] truncate">With {name}</span>}
      {nobody && <span className="font-semibold text-amber-800">Not assigned</span>}
      {next && <span className={next.overdue ? 'font-semibold text-red-700' : ''}>{next.overdue ? 'Overdue: ' : next.alert ? '⏰ ' : 'Due '}{whenText(next.iso, now)}</span>}
    </p>
  )
}

/** "Active now · on Alapshree Kothrud" with a green dot, or "Buyer last active 7:42 PM yesterday · on Elitas Kothrud". */
function BuyerLine({ lead, now, cut }: { lead: Lead; now: Date; cut: string }) {
  const b = buyerLine(lead.buyer, now)
  if (!b) return null
  return (
    <p data-testid="buyer-line" className={`mt-1 items-center gap-1.5 text-xs ${cut} ${b.live ? 'font-semibold text-green-700' : 'text-gray-600'} [display:flex]`}>
      {b.live && <span aria-hidden className="h-2 w-2 flex-none animate-pulse rounded-full bg-green-600" />}
      <span className={cut}>{b.text}</span>
    </p>
  )
}

/** "Instagram comment: “Dhanori maghe…”" -> "Dhanori maghe…": the channel is already on the last line (lib buyerText). */
function MessageLine({ m, cut }: { m: string; cut: string }) {
  const said = buyerText(m)
  if (!said.text) return null
  return <p data-testid="buyer-words" className={`mt-1 text-sm text-gray-700 ${cut}`}>{said.note ? said.text : `“${said.text}”`}</p>
}

/** The lines. `card`: a narrow pipeline card, where a line wraps to two instead of being cut at the edge. */
export function LeadLines({ lead, title, due, team = false, stage = true, who = true, card = false, now = new Date() }: {
  lead: Lead; title?: string; due?: TodayFollowUp; team?: boolean; stage?: boolean; who?: boolean; card?: boolean; now?: Date
}) {
  const cut = card ? 'line-clamp-2' : 'truncate'
  const contact = contactLine(lead.contact, now)
  const wants = wantsLine(lead)
  return (
    <>
      <FactsLine lead={lead} due={due} team={team} stage={stage} who={who} now={now} />
      {due && (
        <p className="mt-1 items-center gap-2 text-sm text-gray-700 [display:flex]">
          <StatusPill tone={due.overdue ? 'bad' : 'action'}>{due.overdue ? 'Overdue' : 'Due today'}</StatusPill>
          <span className="truncate">{due.reason}</span>
        </p>
      )}
      {contact && <p data-testid="contact-line" className={`mt-1 rounded-lg px-2 py-0.5 text-xs font-semibold ${cut} ${CONTACT_TONE[contact.tone]}`}>{contact.text}</p>}
      <BuyerLine lead={lead} now={now} cut={cut} />
      {wants && <p data-testid="lead-wants" className={`text-sm font-medium text-gray-800 ${cut}`}>{wants}</p>}
      <p className="text-sm text-gray-500">{lead.phone_locked ? 'Number hidden: message them in Studio' : displayPhone(lead.phone)}</p>
      {/* the newest word on the lead: our last note, else what they wrote */}
      {lead.last_note?.text ? <p data-testid="last-note" className={`mt-1 text-sm text-gray-700 ${cut}`}>Note: {lead.last_note.text}</p>
        : lead.message && <MessageLine m={lead.message} cut={cut} />}
      <p className={`mt-1 text-xs text-gray-500 ${cut}`}>
        {[originKey(lead) !== 'unknown' ? sourceLabel(originKey(lead)) : channelLabel(lead.channel),
          title ?? lead.first_touch?.enquiry_page ?? '', lead.buyer ? arrivalLine(lead, now).split(' · ')[0] : arrivalLine(lead, now)].filter(Boolean).join(' · ')}
      </p>
    </>
  )
}

/** The project the lead is about, with its price. A link of its own, so it stands beside a row's link and not inside it. */
export function LeadProject({ lead, className = '' }: { lead: Lead; className?: string }) {
  return <ProjectLine project={lead.project} bhk={bhkOfLine(lead.requirement_line)} className={`${className} [&_a]:!min-h-[24px]`} />
}

/** Call and WhatsApp, only for someone who may see the number. */
export function LeadContactButtons({ lead, className = '' }: { lead: Lead; className?: string }) {
  if (!lead.phone) return null
  const cls = 'min-h-[44px] items-center justify-center rounded-xl text-sm font-semibold [display:flex]'
  return (
    <div className={`grid-cols-2 gap-2 border-t border-gray-100 [display:grid] ${className}`}>
      <a href={`tel:${lead.phone}`} aria-label={`${t('call')} ${lead.name}`} className={`${cls} text-[#0f2340] active:bg-gray-100`}>📞 {t('call')}</a>
      <a href={buildWhatsappUrl(lead.phone, '')} target="_blank" rel="noopener noreferrer" aria-label={`${t('whatsapp')} ${lead.name}`}
        className={`${cls} text-green-700 active:bg-green-50`}>{t('whatsapp')}</a>
    </div>
  )
}
