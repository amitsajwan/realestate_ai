'use client'
import React from 'react'
import { ApprovedMessage } from '@/components/app/ApprovedMessage'
import { followUpJustSent } from '@/components/app/LeadConversations'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn } from '@/components/app/ui'
import { timeAgo } from '@/lib/app/format'
import type { InboxThreadFull } from '@/lib/app/inbox'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

/**
 * The header's WhatsApp when there is no chat to write in: our approved message, read first and then sent from our number. All
 * WhatsApp goes from Studio (owner, 30 Dec 2026), and WhatsApp allows nothing else until the buyer writes.
 */
export function WhatsAppSheet({ lead, canBrand, chat, busy, onReply, onBrand, onDismiss }: {
  lead: LeadDetail
  /** Our business number can reach them. */
  canBrand: boolean
  /** Their WhatsApp chat with us, if there is one. */
  chat: InboxThreadFull | null
  busy: boolean
  onReply: () => void
  onBrand: () => void
  onDismiss: () => void
}) {
  const stopped = !!chat?.opted_out
  const open = !!chat?.can_reply && !stopped
  const justSent = !!chat && followUpJustSent(chat)
  const approved = !open && !stopped && canBrand
  return (
    <BottomSheet title={`WhatsApp ${lead.name.split(' ')[0]}`} onDismiss={onDismiss}>
      {stopped && <p className="rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-800">They replied STOP to our number. Do not message them on WhatsApp.</p>}
      {open && (
        <div className="space-y-1">
          <Btn variant="whatsapp" onClick={onReply} className="!bg-green-700">Reply here in Chat</Btn>
          <p className="text-xs text-gray-600">They wrote in the last 24 hours, so you can write anything. Suggest reply drafts it for you to edit.</p>
        </div>
      )}
      {approved && <p className="rounded-xl bg-amber-50 p-3 text-sm font-semibold text-amber-900">They have not written in the last 24 hours. WhatsApp allows only our approved message until they do.</p>}
      {approved && (justSent
        ? <p className="rounded-xl bg-gray-50 p-3 text-sm text-gray-700">It went {timeAgo(chat!.follow_up_sent_at!)}. The next one can go a day later; call them meanwhile.</p>
        : <ApprovedMessage leadId={lead.id} busy={busy} onSend={onBrand} />)}
      {!stopped && !open && !canBrand && <p className="text-sm text-gray-700">{t('whatsapp')} cannot reach them: the number they left is not a full 10-digit mobile number. Call them.</p>}
    </BottomSheet>
  )
}
