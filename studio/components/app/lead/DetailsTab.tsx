'use client'
import React from 'react'
import { BuyerBrief, type Mind } from '@/components/app/BuyerBrief'
import { AiSummaryCard, RequirementChips } from '@/components/app/LeadPanels'
import { NumberApprovePanel, NumberHiddenPanel } from '@/components/app/NumberPanels'
import { OutcomeSummary } from '@/components/app/OutcomeSheets'
import { PassBox } from '@/components/app/PassBox'
import { AssignBox } from '@/components/app/team/AssignBox'
import { TeamNumberBox } from '@/components/app/team/TeamNumberBox'
import { StagePicker } from '@/components/app/StagePicker'
import { Btn } from '@/components/app/ui'
import { nextFollowUp, whenText } from '@/lib/app/followUp'
import { buyerText, displayPhone, timeAgo } from '@/lib/app/format'
import { buyerLine, cameFromLine, CONTACT_TONE, contactLine, pagesReadLine } from '@/lib/app/leads'
import { shownUrl } from '@/lib/app/projectLink'
import { isClosed } from '@/lib/app/stages'
import { resultWord, saidWord, stoppingWord } from '@/lib/app/visit'
import type { MoveStart } from '@/components/app/MoveLead'
import { t } from '@shared/strings'
import type { LeadDetail, PipelineColumn } from '@/lib/app/types'

/** The site pages named in a line ("enquired on /projects/x") open the page itself, so the owner sees what the buyer saw. */
function PageLinks({ text }: { text: string }) {
  return (
    <>
      {text.split(/(\/[^\s·()]+)/).map((part, i) =>
        part.startsWith('/') ? (
          <a key={i} href={part} target="_blank" rel="noopener noreferrer" className="text-blue-700 underline">{part}</a>
        ) : (
          part
        ),
      )}
    </>
  )
}

/** The lead's message as they wrote it, without our tracking tag; a sticker or voice note said in words, not quoted. */
function TheirMessage({ raw }: { raw: string }) {
  const m = buyerText(raw)
  if (!m.text) return null
  return <p className="rounded-xl bg-white p-3 text-gray-800">{m.note ? m.text : `“${m.text}”`}</p>
}

/** The site visit: when, how it went, and what the buyer said about it on WhatsApp. */
function VisitBox({ lead, closed, busy, onVisit }: { lead: LeadDetail; closed: boolean; busy: boolean; onVisit: (start: 'visit' | 'when') => void }) {
  if (!lead.visit_at && !lead.visit && !lead.visit_said && lead.stage !== 'site_visit') return null
  const past = !!lead.visit_at && Date.parse(lead.visit_at) <= Date.now()
  return (
    <section aria-label="Site visit" className="space-y-2 rounded-2xl border border-gray-200 bg-white p-3 text-sm">
      <h2 className="text-base font-semibold">Site visit</h2>
      <p className="text-gray-700">{lead.visit_at ? whenText(lead.visit_at) : 'No date set'}{lead.visit && <> · <b>{resultWord(lead.visit.result)}</b>{lead.visit.stopping && `, stopping them: ${stoppingWord(lead.visit.stopping).toLowerCase()}`}</>}</p>
      {lead.visit_said && <p className="text-green-800"><b>Buyer said on WhatsApp:</b> {saidWord(lead.visit_said)}</p>}
      {!closed && (
        <div className="grid grid-cols-2 gap-2">
          <Btn variant="secondary" disabled={busy} onClick={() => onVisit('when')} className="!min-h-[44px] !px-2 !text-sm">{lead.visit_at && !past ? 'Change the time' : lead.visit_at ? 'Book another visit' : 'Set the time'}</Btn>
          <Btn variant="secondary" disabled={busy} onClick={() => onVisit('visit')} className="!min-h-[44px] !px-2 !text-sm">How was the visit?</Btn>
        </div>
      )}
    </section>
  )
}

/**
 * Who they are, what they want and where the lead stands. What waits for an answer comes first, then the number, the call, the
 * stage, the visit and the follow-up, which change most; then the team, the assistant and where the buyer came from.
 *
 * A lead passed to an agent shows the same for the desk that gave it out (owner, 25 Dec 2026: every tab and action), with what the
 * agent got in place of Pass, and without the team's boxes, which are about this account's own sales people. Anyone else who opens
 * it only looks: the number as text, no call log, no stage to pick, no follow-up to set.
 */
export function DetailsTab({ lead, titles, hidden, passedTo = null, canMove = true, approves = false, columns, busy, claimed, canPass, callLog, onMove, onVisit, onReopen, onFollowUp, onDraftFollowUp,
  onSchedule, onClaim, onLead, onActivity, briefStale, mind, onUseBrief, ai = true }: {
  lead: LeadDetail
  titles: Record<string, string>
  hidden: boolean
  /** The agent it was passed to, who works it now. */
  passedTo?: string | null
  /** False for someone who may only look at it: a passed lead moves only from the desk (the server's assign_leads). */
  canMove?: boolean
  /** Shows the panel that gives the agent the number or hides it again, on a passed lead. */
  approves?: boolean
  columns: PipelineColumn[]
  busy: boolean
  claimed: boolean
  /** Admin and pre-sales, on a lead that was not passed yet. */
  canPass: boolean
  /** Null while the call log shows under the actions instead. */
  callLog: React.ReactNode
  /** A place to move it to was picked; MoveLead asks the rest. */
  onMove: (to: PipelineColumn) => void
  onVisit: (start: Extract<MoveStart, 'visit' | 'when'>) => void
  onReopen: () => void
  onFollowUp: () => void
  onDraftFollowUp: () => void
  onSchedule: () => void
  onClaim: () => void
  /** The lead as the server sent it back after a change made in a box of its own. */
  onLead: (lead: LeadDetail) => void
  onActivity: () => void
  /** The buyer brief's suggested reply, which goes to the page's message box. */
  briefStale: boolean
  mind: Mind
  onUseBrief: (text: string) => void
  /** False on a computer, where the AI's summary and brief open from one line over the tabs (lead/AiLine). */
  ai?: boolean
}) {
  const contact = contactLine(lead.contact)
  const buyer = buyerLine(lead.buyer, undefined, true)
  const due = nextFollowUp(lead)
  const closed = isClosed(lead.stage)
  const lastNote = lead.notes[lead.notes.length - 1]
  return (
    <div className="space-y-4">
      {passedTo && (
        <section id="lead-passed" aria-label="Passed" className="flex-wrap items-center justify-between gap-x-3 rounded-xl bg-sky-50 px-3 py-1 [display:flex]">
          <p className="py-1.5 text-sm font-semibold text-sky-900">Passed to {passedTo}. They work this lead now.</p>
        </section>
      )}
      {lead.callback_time && <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm font-semibold text-amber-900">Requested call time: {lead.callback_time}</p>}
      {contact && <p className={`rounded-xl px-3 py-2 text-sm font-semibold ${CONTACT_TONE[contact.tone]}`}>{contact.text}</p>}
      {lead.message && <TheirMessage raw={lead.message} />}

      {hidden ? (
        <div id="lead-number" className="space-y-3">
          {lead.number && <NumberHiddenPanel leadId={lead.id} state={lead.number} onChanged={(number) => onLead({ ...lead, number })} />}
          {claimed ? (
            <p role="status" className="rounded-xl bg-green-50 px-3 py-2 text-sm text-green-900">Claimed. The team knows you are on it.</p>
          ) : (
            <Btn variant="secondary" disabled={busy} onClick={onClaim}>Claim: tell the team you are on it</Btn>
          )}
        </div>
      ) : passedTo && !canMove ? (
        <div id="lead-number" className="space-y-3">
          {lead.phone && <p className="text-gray-800">{displayPhone(lead.phone)}</p>}
          {approves && <NumberApprovePanel leadId={lead.id} />}
        </div>
      ) : (
        <div id="lead-number" className="space-y-3">
          <p className="text-gray-800">
            <a href={`tel:${lead.phone}`} aria-label={`Phone ${displayPhone(lead.phone)}`} className="font-semibold">{displayPhone(lead.phone)}</a>
            {!!lead.other_phones?.length && (
              <span className="block text-sm text-gray-600" data-testid="other-phones">
                Also: {lead.other_phones.map((p, i) => <React.Fragment key={p}>{i > 0 && ', '}<a className="underline" href={`tel:${p}`}>{displayPhone(p)}</a></React.Fragment>)}
              </span>
            )}
          </p>
          {passedTo && approves && <NumberApprovePanel leadId={lead.id} />}
        </div>
      )}
      {callLog}

      {lead.outcome && closed && (
        <OutcomeSummary
          outcome={lead.outcome}
          listingTitle={lead.outcome.listing_id ? titles[lead.outcome.listing_id] : null}
          busy={busy}
          onReopen={onReopen}
        />
      )}

      {canMove && (
        <section id="lead-stage">
          <h2 className="mb-2 font-semibold">Move to</h2>
          <StagePicker lead={lead} columns={columns} busy={busy} onPick={onMove} />
        </section>
      )}
      <VisitBox lead={lead} closed={closed || !canMove} busy={busy} onVisit={onVisit} />

      {!closed && canMove && (
        <section aria-label={t('followUpDue')} className="items-center justify-between gap-3 rounded-2xl border border-gray-200 bg-white p-3 [display:flex]">
          <div className="min-w-0">
            <h2 className="font-semibold">{t('followUpDue')}</h2>
            <p className={`text-sm ${due?.overdue ? 'font-semibold text-red-700' : 'text-gray-700'}`} data-testid="followup-line">
              {!due ? t('followUpNone') : due.overdue ? `Overdue since ${whenText(due.iso)}` : due.alert ? `Alert ${whenText(due.iso)}` : `Due ${whenText(due.iso)}`}
            </p>
          </div>
          <button type="button" disabled={busy} onClick={onFollowUp} className="min-h-[44px] flex-none rounded-full border border-gray-300 px-4 text-sm font-semibold text-[#0f2340]">
            {due ? 'Change' : 'Set a time'}
          </button>
        </section>
      )}

      {buyer && (
        <p data-testid="buyer-line" className={`items-center gap-2 px-1 text-sm ${buyer.live ? 'font-semibold text-green-700' : 'text-gray-700'} [display:flex]`}>
          {buyer.live && <span aria-hidden className="h-2 w-2 flex-none animate-pulse rounded-full bg-green-600" />}
          <span>{buyer.text}</span>
        </p>
      )}
      {!passedTo && (
        <div id="lead-team" className="space-y-4 empty:hidden">
          <AssignBox lead={lead} onChanged={onLead} />
          <TeamNumberBox lead={lead} onChanged={onLead} />
        </div>
      )}
      {canPass && !passedTo && <div id="lead-pass"><PassBox leadId={lead.id} /></div>}
      {lead.handover && (
        <section aria-label={passedTo ? 'What the agent got' : 'Passed to you'} className="space-y-1 rounded-2xl border border-sky-200 bg-sky-50 p-3">
          <h2 className="font-semibold text-sky-900">{passedTo ? `What ${passedTo} got` : 'Passed to you'}{lead.handover.at ? ` ${timeAgo(lead.handover.at)}` : ''}</h2>
          <p className="whitespace-pre-line break-words text-sm text-gray-900">{lead.handover.text}</p>
        </section>
      )}

      <RequirementChips requirement={lead.requirement} />
      {/* Call and WhatsApp (or asking for the number) are always on top, so a step of that kind is named without a second button */}
      {ai && <AiSummaryCard lead={lead} busy={busy} contactShown onSchedule={onSchedule} onFollowUp={onDraftFollowUp} />}
      {lastNote && (
        <section aria-label="Last note" className="rounded-xl bg-white p-3 text-sm">
          <p className="break-words text-gray-900">{lastNote.text}</p>
          <p className="items-center justify-between gap-2 text-xs text-gray-600 [display:flex]">
            <span>{['Last note', timeAgo(lastNote.ts), lastNote.by_name].filter(Boolean).join(' · ')}</span>
            <button type="button" onClick={onActivity} className="min-h-[44px] flex-none font-semibold text-blue-700 underline">All notes</button>
          </p>
        </section>
      )}
      {ai && !hidden && <BuyerBrief leadId={lead.id} mind={mind} stale={briefStale} onUse={onUseBrief} />}

      {(cameFromLine(lead) || pagesReadLine(lead) || lead.project) && (
        <section aria-label="Where they came from" className="space-y-1 text-sm text-gray-600">
          <h2 className="font-semibold text-gray-900">Where they came from</h2>
          {cameFromLine(lead) && <p className="break-words"><PageLinks text={cameFromLine(lead)} /></p>}
          {pagesReadLine(lead) && <p data-testid="pages-read" className="break-words">{pagesReadLine(lead)}</p>}
          {lead.project && <p className="break-words">Page: <a href={lead.project.url} target="_blank" rel="noopener noreferrer" className="break-all text-blue-700 underline">{shownUrl(lead.project.url)}</a></p>}
        </section>
      )}
    </div>
  )
}
