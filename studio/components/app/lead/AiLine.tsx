'use client'
import React from 'react'
import { BuyerBrief, type Mind } from '@/components/app/BuyerBrief'
import { AiSummaryCard } from '@/components/app/LeadPanels'
import { Icon } from '@/components/app/icons'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

/**
 * On a computer, everything the AI says about a lead is one line over Details, and the rest opens over the page (owner, 2 Jan 2027:
 * "Ai summary can be links popup"). The line says the next step, so that much is read without opening anything.
 */
export function AiLine({ lead, mind, stale, hidden, busy, onSchedule, onFollowUp, onUse }: {
  lead: LeadDetail
  mind: Mind
  /** They wrote, or a note was added, after it was thought. */
  stale: boolean
  /** The buyer's number is hidden from this person, and with it the buyer brief. */
  hidden: boolean
  busy: boolean
  onSchedule: () => void
  onFollowUp: () => void
  /** The buyer brief's suggested reply, which goes to the page's message box. */
  onUse: (text: string) => void
}) {
  const [open, setOpen] = React.useState(false)
  React.useEffect(() => {
    if (!open) return
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', esc)
    return () => window.removeEventListener('keydown', esc)
  }, [open])
  if (hidden && !lead.ai_summary && !lead.next_action) return null
  const brief = hidden ? null : mind.view?.brief
  const says = brief && stale ? 'There is a newer message or note.' : brief?.next_step ?? lead.next_action?.reason ?? lead.ai_summary
  /** What was picked opens on the page itself, so the popup goes first. */
  const then = (go: () => void) => () => { setOpen(false); go() }
  return (
    <>
      <div data-testid="ai-line" className="items-center gap-2 rounded-xl border border-indigo-200 bg-indigo-50/60 px-3 text-sm [display:flex]">
        <p className="min-w-0 flex-1 truncate text-gray-900"><span className="font-semibold">AI</span>{says ? `: ${says}` : ''}</p>
        <button type="button" aria-haspopup="dialog" onClick={() => setOpen(true)} className="min-h-[44px] flex-none font-semibold text-indigo-900 underline">Summary</button>
      </div>
      {open && (
        <div className="fixed inset-0 z-50 items-center justify-center p-4 [display:flex]">
          <div aria-hidden data-testid="ai-backdrop" onClick={() => setOpen(false)} className="absolute inset-0 bg-black/40" />
          <div role="dialog" aria-modal="true" aria-label={t('aiSummary')} className="relative max-h-[85vh] w-full max-w-xl space-y-3 overflow-y-auto rounded-2xl bg-white p-4 shadow-xl">
            <div className="items-center justify-between gap-2 [display:flex]">
              <h2 className="min-w-0 truncate text-lg font-bold text-gray-900">{lead.name}</h2>
              <button type="button" autoFocus onClick={() => setOpen(false)} aria-label={t('close')}
                className="min-h-[44px] min-w-[44px] flex-none items-center justify-center rounded-xl border border-gray-300 text-[#0f2340] [display:flex]"><Icon name="close" /></button>
            </div>
            <AiSummaryCard lead={lead} busy={busy} contactShown onSchedule={then(onSchedule)} onFollowUp={then(onFollowUp)} />
            {!hidden && <BuyerBrief leadId={lead.id} mind={mind} stale={stale} onUse={(text) => then(() => onUse(text))()} />}
          </div>
        </div>
      )}
    </>
  )
}
