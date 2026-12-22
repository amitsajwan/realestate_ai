'use client'
import React from 'react'
import { LeadConversations } from '@/components/app/LeadConversations'
import { DraftPanel } from '@/components/app/LeadPanels'
import { Btn, LinkBtn, inputCls } from '@/components/app/ui'
import type { InboxThreadFull } from '@/lib/app/inbox'
import { buildWhatsappUrl } from '@/lib/app/leads'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

/** Every chat with the buyer and every way to write to them: a reply in place, our approved WhatsApp, or a message drafted for the
 *  agent's own WhatsApp. */
export function ChatTab({ lead, threads, hidden, canBrand, busy, shown, drafts, onDraft, onThread, onBrand, ownText, onOwnText, waitingText, showDraft, onShowDraft }: {
  lead: LeadDetail
  threads: InboxThreadFull[]
  hidden: boolean
  canBrand: boolean
  busy: boolean
  shown: boolean
  drafts: Record<string, string>
  onDraft: (threadId: string, text: string) => void
  onThread: (t: InboxThreadFull) => void
  onBrand: () => void
  /** A project to send where no chat can be answered: a message for the agent's own WhatsApp. Null when there is none. */
  ownText: string | null
  onOwnText: (text: string | null) => void
  /** The same with no way to write freely at all: kept until the buyer replies. */
  waitingText: string | null
  showDraft: boolean
  onShowDraft: () => void
}) {
  return (
    <div className="space-y-4">
      {waitingText && (
        <div role="note" data-testid="waiting-text" className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
          <p className="font-semibold">You cannot write to them freely yet.</p>
          <p>Send our approved WhatsApp first. Once they answer, this goes into the reply box:</p>
          <p className="whitespace-pre-line break-words rounded-lg bg-white p-2">{waitingText}</p>
        </div>
      )}
      {ownText !== null && (
        <section aria-label="Send from your phone" className="space-y-2 rounded-2xl border border-gray-200 bg-white p-3">
          <label htmlFor="own-text" className="block text-sm font-semibold text-gray-800">Message from your own WhatsApp</label>
          <textarea id="own-text" rows={4} className={`${inputCls} py-3`} value={ownText} onChange={(e) => onOwnText(e.target.value)} />
          <LinkBtn variant="whatsapp" href={buildWhatsappUrl(lead.phone, ownText)} target="_blank" rel="noopener noreferrer" className="!bg-green-700">{t('sendOnWhatsapp')}</LinkBtn>
          <button type="button" onClick={() => onOwnText(null)} className="min-h-[44px] w-full text-sm font-semibold text-gray-700 underline">Clear this message</button>
        </section>
      )}
      <LeadConversations threads={threads} whatsapp={canBrand} onThread={onThread} drafts={drafts} onDraft={onDraft} onBrand={onBrand} busy={busy} shown={shown} compact />
      {hidden ? null : showDraft ? (
        <DraftPanel leadId={lead.id} phone={lead.phone} />
      ) : (
        <div className="space-y-1">
          <Btn variant="secondary" onClick={onShowDraft}>{t('draftFollowUp')}</Btn>
          <p className="text-xs text-gray-600">Words to edit and send from your own WhatsApp, in English, Hindi or Marathi.</p>
        </div>
      )}
    </div>
  )
}
