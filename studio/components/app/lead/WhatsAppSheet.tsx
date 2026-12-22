'use client'
import React from 'react'
import { ApprovedMessage } from '@/components/app/ApprovedMessage'
import { followUpJustSent } from '@/components/app/LeadConversations'
import { OwnMessage } from '@/components/app/lead/OwnMessage'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, LinkBtn } from '@/components/app/ui'
import { timeAgo, waDigits } from '@/lib/app/format'
import type { InboxThreadFull } from '@/lib/app/inbox'
import { whatsappChatUrl } from '@/lib/app/share'
import { t } from '@shared/strings'
import type { LeadDetail } from '@/lib/app/types'

export type WhatsAppWay = 'own' | 'approved'

/**
 * The header's WhatsApp. No tap here sends anything unseen (owner, 22 Dec 2026): the person writes their own message, starting from
 * the AI's draft, and sends it from their phone; or reads our approved message and then sends it from our number. When the buyer wrote
 * in the last 24 hours, the chat's reply box does both jobs, with suggested replies.
 */
export function WhatsAppSheet({ lead, hidden, canBrand, chat, busy, start = null, ownText, onOwnText, ready, onReply, onBrand, onDismiss }: {
  lead: LeadDetail
  hidden: boolean
  /** Our business number can reach them. */
  canBrand: boolean
  /** Their WhatsApp chat with us, if there is one. */
  chat: InboxThreadFull | null
  busy: boolean
  /** Open on one of the two ways. */
  start?: WhatsAppWay | null
  /** The message for their own WhatsApp, the same one the Chat tab shows. */
  ownText: string | null
  onOwnText: (text: string) => void
  /** The buyer brief's suggested reply. */
  ready?: string | null
  onReply: () => void
  onBrand: () => void
  onDismiss: () => void
}) {
  const [way, setWay] = React.useState<WhatsAppWay | null>(start)
  const stopped = !!chat?.opted_out
  const open = !!chat?.can_reply && !stopped
  const justSent = !!chat && followUpJustSent(chat)
  const own = !hidden && !stopped && !!lead.phone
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
      {own && (way === 'own' ? <OwnMessage id="sheet-text" leadId={lead.id} phone={lead.phone} text={ownText} onText={onOwnText} ready={ready} /> : (
        <div className="space-y-1">
          <Btn variant={open ? 'secondary' : 'primary'} onClick={() => setWay('own')}>Write your own message</Btn>
          <p className="text-xs text-gray-600">AI drafts it in English, Hindi or Marathi. Change anything, then send it from your phone&apos;s WhatsApp.</p>
        </div>
      ))}
      {approved && (justSent ? (
        <p className="rounded-xl bg-gray-50 p-3 text-sm text-gray-700">Our approved message went {timeAgo(chat!.follow_up_sent_at!)}. The next one can go a day later, or write freely here once they reply.</p>
      ) : way === 'approved' ? <ApprovedMessage leadId={lead.id} busy={busy} onSend={onBrand} /> : (
        <div className="space-y-1">
          <Btn variant="secondary" onClick={() => setWay('approved')}>{t('whatsappFromBrand')}</Btn>
          <p className="text-xs text-gray-600">Our approved message, from our business number. You read it before it goes.</p>
        </div>
      ))}
      {!stopped && !open && !canBrand && <p className="text-sm text-gray-700">Our number cannot reach them: the number they left is not a full 10-digit mobile number.</p>}
      {own && (
        <LinkBtn variant="secondary" href={whatsappChatUrl(waDigits(lead.phone), `Hi ${lead.name.split(' ')[0]}, this is regarding your property enquiry.`)}
          target="_blank" rel="noopener noreferrer" onClick={onDismiss}>
          {t('whatsappMyPhone')}
        </LinkBtn>
      )}
    </BottomSheet>
  )
}
