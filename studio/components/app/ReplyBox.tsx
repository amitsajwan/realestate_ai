'use client'
import React from 'react'
import { MessageComposer } from '@/components/app/MessageComposer'
import { Btn } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { quickRepliesFor, inboxApi, type InboxThreadFull } from '@/lib/app/inbox'

/** Where the message goes and what happens to it, in a line the person reads before pressing Send. */
export function replyNote(t: InboxThreadFull): string {
  if (t.channel !== 'website') {
    return t.bot_off ? 'The bot is off for this buyer: replies are yours.' : 'After you reply, the bot stays quiet with this buyer until you turn it back on.'
  }
  const v = t.visitor
  const unseen = v && !v.since_reply && t.thread.some((m) => m.from === 'you')
  if (v?.here) return 'They are on the site now. Your message shows in their chat within a minute.'
  const left = v?.seen_at ? `They were last on the site ${timeAgo(v.seen_at)}.` : 'They have left the site.'
  return `${left} Your message waits in their chat and shows only if they come back on the same phone or computer.${unseen ? ' They have not seen your last message yet.' : ''}`
}

/**
 * The reply to one chat, on the lead page and in the Inbox thread: WhatsApp inside the 24-hour window, or the website chat. The writing
 * and the AI's help are MessageComposer's; suggestions are checked against the project's facts. Nothing is sent until the person
 * presses Send, and the sent message carries their name.
 *
 * `draft` and `onDraft` let the page hold the text, so it survives the box going away (a tab switch, a reload, the chat closing) and
 * a project can be put into it.
 */
export function ReplyBox({ thread, onSent, label, draft, onDraft, ready, fold = false }: { thread: InboxThreadFull; onSent: (t: InboxThreadFull) => void; label?: string
  draft?: string; onDraft?: (text: string) => void
  /** The AI's help waits behind a button, so the chat above keeps its height. */
  fold?: boolean
  /** The buyer brief's suggested reply. */
  ready?: string | null }) {
  const [own, setOwn] = React.useState('')
  const text = draft ?? own
  const setText = onDraft ?? setOwn
  const [sending, setSending] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const [sent, setSent] = React.useState(0)
  const web = thread.channel === 'website'

  async function send() {
    if (!text.trim()) return
    setSending(true)
    setError(null)
    try {
      onSent(await inboxApi.reply(thread.id, text.trim()))
      setText('')
      setSent((n) => n + 1)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setSending(false)
    }
  }

  const failed = error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>
  const after = web ? 'After you reply, the bot stays quiet with this buyer. Their answer shows here.' : replyNote(thread)
  return (
    <section aria-label="Reply" className={fold ? 'space-y-1' : 'space-y-2 rounded-2xl border border-gray-200 bg-white p-3'}>
      {web && <p className="text-sm text-gray-700" data-testid="visitor-note">{replyNote(thread)}</p>}
      <MessageComposer id={`reply-${thread.id}`} label={label ?? (web ? 'Reply in the website chat' : 'Reply on WhatsApp')} text={text} onText={setText}
        ask={async (steer) => (await inboxApi.suggest(thread.id, steer)).replies} ready={ready} fold={fold} quick={quickRepliesFor(thread)} resetKey={sent} disabled={sending}
        send={<Btn block={false} variant="whatsapp" disabled={sending || !text.trim()} onClick={send} className="!min-h-[52px] flex-none !bg-green-700 disabled:!bg-gray-300">{sending ? 'Sending...' : 'Send'}</Btn>} aside={after}
        action={fold ? failed : (
          <>
            {failed}
            <Btn disabled={sending || !text.trim()} onClick={send}>{sending ? 'Sending...' : 'Send'}</Btn>
            <p className="text-xs text-gray-600">{after}</p>
          </>
        )} />
    </section>
  )
}
