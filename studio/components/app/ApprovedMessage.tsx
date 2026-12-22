'use client'
import React from 'react'
import { ChatLog } from '@/components/app/ChatBubble'
import { Btn, ErrorBox, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { inboxApi, type Opening } from '@/lib/app/inbox'
import { BRAND_NAME } from '@shared/brand'
import { t } from '@shared/strings'

/** Our approved WhatsApp message to this lead, word for word, with Send under it: nobody sends words they have not read
 *  (owner, 22 Dec 2026). WhatsApp fixes the wording until the buyer replies, so it cannot be edited here. */
export function ApprovedMessage({ leadId, busy, onSend }: { leadId: string; busy: boolean; onSend: () => void }) {
  const [opening, setOpening] = React.useState<Opening | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [tries, setTries] = React.useState(0)
  React.useEffect(() => {
    let live = true
    setOpening(null)
    setError(null)
    inboxApi.opening(leadId).then((o) => { if (live) setOpening(o) }).catch((e) => { if (live) setError(errorMessage(e)) })
    return () => { live = false }
  }, [leadId, tries])
  if (error) return <ErrorBox message={error} onRetry={() => setTries((n) => n + 1)} />
  if (!opening) return <Spinner />
  // they wrote while the page was open: nothing is sent, the chat opens with its reply box
  if (opening.can_write) return <Btn variant="whatsapp" disabled={busy} onClick={onSend} className="!bg-green-700">They can be written to now. Open the chat</Btn>
  return (
    <div className="space-y-2" data-testid="approved-message">
      <p className="text-sm font-semibold text-gray-800">This is what they will get:</p>
      <ChatLog whatsapp label="What they will get" messages={[{ from: 'you', by_name: BRAND_NAME, text: opening.text ?? '', at: null, status: null, error: null }]} />
      <p className="text-xs text-gray-600">WhatsApp allows only this approved wording from our number until they reply. After that you can write anything.</p>
      <Btn variant="whatsapp" disabled={busy} onClick={onSend} className="!bg-green-700">{busy ? t('sending') : 'Send this message'}</Btn>
    </div>
  )
}
