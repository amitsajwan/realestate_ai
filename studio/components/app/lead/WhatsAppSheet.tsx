'use client'
import React from 'react'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, LinkBtn } from '@/components/app/ui'
import { timeAgo, waDigits } from '@/lib/app/format'
import type { InboxThreadFull } from '@/lib/app/inbox'
import { whatsappChatUrl } from '@/lib/app/share'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

/** The header's WhatsApp: the one place that offers both ways, saying which number each uses and where the chat will be. */
export function WhatsAppSheet({ lead, hidden, canBrand, chat, busy, onReply, onBrand, onDismiss }: {
  lead: LeadDetail
  hidden: boolean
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
  return (
    <BottomSheet title={`WhatsApp ${lead.name.split(' ')[0]}`} onDismiss={onDismiss}>
      {stopped && <p className="rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-800">They replied STOP to our number. Do not message them on WhatsApp.</p>}
      {open && (
        <div className="space-y-1">
          <Btn variant="whatsapp" onClick={onReply} className="!bg-green-700">Reply here in Chat</Btn>
          <p className="text-xs text-gray-600">They wrote in the last 24 hours, so you can write anything.</p>
        </div>
      )}
      {!open && !stopped && canBrand && (
        <div className="space-y-1">
          <Btn variant="whatsapp" disabled={busy} onClick={onBrand} className="!bg-green-700">{busy ? t('sending') : t('whatsappFromBrand')}</Btn>
          <p className="text-xs text-gray-600">
            {chat?.follow_up_sent_at ? `Our follow-up went ${timeAgo(chat.follow_up_sent_at)}. ` : ''}{t('whatsappFromBrandHint')}
          </p>
        </div>
      )}
      {!stopped && !open && !canBrand && <p className="text-sm text-gray-700">Our number cannot reach them: the number they left is not a full 10-digit mobile number.</p>}
      {!hidden && !stopped && lead.phone && (
        <div className="space-y-1">
          <LinkBtn variant="secondary" href={whatsappChatUrl(waDigits(lead.phone), `Hi ${lead.name.split(' ')[0]}, this is regarding your property enquiry.`)}
            target="_blank" rel="noopener noreferrer" onClick={onDismiss}>
            {t('whatsappMyPhone')}
          </LinkBtn>
          <p className="text-xs text-gray-600">Opens WhatsApp on this phone. That chat is yours and does not show here.</p>
        </div>
      )}
    </BottomSheet>
  )
}
