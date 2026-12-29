'use client'
import React from 'react'
import { LeadConversations } from '@/components/app/LeadConversations'
import { OwnMessage } from '@/components/app/lead/OwnMessage'
import { Btn } from '@/components/app/ui'
import type { InboxThreadFull } from '@/lib/app/inbox'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

/** Every chat with the buyer and every way to write to them: a reply in place, our approved WhatsApp, or a message drafted for the
 *  agent's own WhatsApp. A lead passed to an agent shows its chats with us as before, but offers no new way to write: the agent
 *  writes to the buyer now. */
export function ChatTab({ lead, threads, hidden, passedTo = null, canBrand, busy, shown, drafts, onDraft, onThread, onBrand, ownText, onOwnText, waitingText, showDraft, onShowDraft, onCloseOwn, ready, fill = false }: {
  lead: LeadDetail
  /** The agent it was passed to, who works it now. */
  passedTo?: string | null
  threads: InboxThreadFull[]
  hidden: boolean
  canBrand: boolean
  busy: boolean
  shown: boolean
  drafts: Record<string, string>
  onDraft: (threadId: string, text: string) => void
  onThread: (t: InboxThreadFull) => void
  onBrand: () => void
  /** The message for the person's own WhatsApp: a draft, or a project to send where no chat can be answered. Null when there is none. */
  ownText: string | null
  onOwnText: (text: string) => void
  onCloseOwn: () => void
  /** The chat has a column of its own: one chat fills it, so the messages are the only thing that scrolls. */
  fill?: boolean
  /** The buyer brief's suggested reply. */
  ready?: string | null
  /** The same with no way to write freely at all: kept until the buyer replies. */
  waitingText: string | null
  showDraft: boolean
  onShowDraft: () => void
}) {
  const one = fill && threads.length === 1
  return (
    <div className={one ? 'h-full flex-col gap-2 [display:flex]' : 'space-y-4'}>
      {waitingText && (
        <div role="note" data-testid="waiting-text" className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
          <p className="font-semibold">You cannot write to them freely yet.</p>
          <p>Send our approved WhatsApp first. Once they answer, this goes into the reply box:</p>
          <p className="whitespace-pre-line break-words rounded-lg bg-white p-2">{waitingText}</p>
        </div>
      )}
      {passedTo && threads.length === 0 ? (
        <p className="rounded-xl bg-white p-3 text-sm text-gray-700">No chats with us. {passedTo} writes to them now.</p>
      ) : (
        <LeadConversations ready={ready} threads={threads} whatsapp={canBrand} onThread={onThread} drafts={drafts} onDraft={onDraft}
          onBrand={passedTo ? undefined : onBrand} busy={busy} shown={shown} compact fill={one} />
      )}
      {hidden || passedTo || one ? null : showDraft || ownText !== null ? (
        <OwnMessage id="own-text" leadId={lead.id} phone={lead.phone} text={ownText} onText={onOwnText} ready={ready} onClose={onCloseOwn} />
      ) : (
        <div className="space-y-1">
          <Btn variant="secondary" onClick={onShowDraft}>{t('draftFollowUp')}</Btn>
          <p className="text-xs text-gray-600">Words to edit and send from your own WhatsApp, in English, Hindi or Marathi.</p>
        </div>
      )}
    </div>
  )
}
