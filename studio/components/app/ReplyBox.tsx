'use client'
import React from 'react'
import { Btn, inputCls } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { quickRepliesFor, STEERS, inboxApi, type InboxThreadFull, type ReplySteer, type ReplySuggestion } from '@/lib/app/inbox'

/** Where the message goes and what happens to it, in a line the person reads before pressing Send. */
export function replyNote(t: InboxThreadFull): string {
  if (t.channel !== 'website') {
    return t.bot_paused_until ? 'The bot is quiet in this chat while you handle it.' : 'After you reply, the bot stays quiet in this chat for 12 hours.'
  }
  const v = t.visitor
  const unseen = v && !v.since_reply && t.thread.some((m) => m.from === 'you')
  if (v?.here) return 'They are on the site now. Your message shows in their chat within a minute.'
  const left = v?.seen_at ? `They were last on the site ${timeAgo(v.seen_at)}.` : 'They have left the site.'
  return `${left} Your message waits in their chat and shows only if they come back on the same phone or computer.${unseen ? ' They have not seen your last message yet.' : ''}`
}

/**
 * The reply box for one chat, on the lead page and in the Inbox thread: WhatsApp inside the 24-hour window, or the website chat.
 * Suggest reply drafts two or three lines checked against the project's facts; a tap puts one in the box to edit. The person can
 * steer the AI too: a one-tap change to what is in the box (shorter, more formal, add the price, ...) or a rough note it writes up.
 * Nothing is sent until the person presses Send, and the sent message carries their name.
 *
 * `draft` and `onDraft` let the page hold the text, so it survives the box going away (a tab switch, a reload, the chat closing) and
 * a project can be put into it. `compact` keeps the AI's changes behind one button, so on a phone the box stays near the chat.
 */
export function ReplyBox({ thread, onSent, label, draft, onDraft, compact = false }: { thread: InboxThreadFull; onSent: (t: InboxThreadFull) => void; label?: string
  draft?: string; onDraft?: (text: string) => void; compact?: boolean }) {
  const [own, setOwn] = React.useState('')
  const text = draft ?? own
  const setText = onDraft ?? setOwn
  const [steering, setSteering] = React.useState(!compact)
  const [busy, setBusy] = React.useState<'send' | 'suggest' | null>(null)
  const [error, setError] = React.useState<string | null>(null)
  const [ideas, setIdeas] = React.useState<ReplySuggestion[] | null>(null)
  const [note, setNote] = React.useState('')
  const [empty, setEmpty] = React.useState(false)   // the AI had nothing that passed the checks for this change
  const web = thread.channel === 'website'
  const boxId = `reply-${thread.id}`

  async function send() {
    if (!text.trim()) return
    setBusy('send')
    setError(null)
    try {
      onSent(await inboxApi.reply(thread.id, text.trim()))
      setText('')
      setIdeas(null)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }

  async function suggest(steer?: ReplySteer) {
    setBusy('suggest')
    setError(null)
    setEmpty(false)
    try {
      const got = (await inboxApi.suggest(thread.id, steer)).replies
      setIdeas(got)
      setEmpty(!!steer && got.length === 0)
      if (steer?.note) setNote('')
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }

  return (
    <section aria-label="Reply" className="space-y-2 rounded-2xl border border-gray-200 bg-white p-3">
      <label htmlFor={boxId} className="text-sm font-semibold text-gray-800">{label ?? (web ? 'Reply in the website chat' : 'Reply on WhatsApp')}</label>
      {web && <p className="text-sm text-gray-700" data-testid="visitor-note">{replyNote(thread)}</p>}
      {!compact && (
        <div className="flex flex-wrap items-center gap-2">
          <Btn variant="secondary" disabled={busy !== null} onClick={() => suggest()}>{busy === 'suggest' ? 'Drafting...' : ideas ? 'Suggest again' : 'Suggest reply'}</Btn>
        </div>
      )}
      {ideas && (
        <ul className="space-y-2" aria-label="Suggested replies">
          {ideas.map((s) => (
            <li key={s.text}>
              <button type="button" onClick={() => setText(s.text)}
                className="w-full rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 text-left text-sm text-blue-950 active:bg-blue-100">
                <span className="block whitespace-pre-wrap">{s.text}</span>
                <span className="mt-0.5 block text-xs text-blue-800">{s.why} · tap to edit</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="-mx-1 overflow-x-auto [scrollbar-width:none]" role="group" aria-label="Quick replies">
        <div className="gap-2 px-1 [display:flex]">
          {compact && (
            <button type="button" disabled={busy !== null} onClick={() => suggest()}
              className="min-h-[44px] flex-none rounded-full border border-blue-300 bg-blue-50 px-3 text-sm font-semibold text-blue-900 disabled:opacity-50 active:bg-blue-100">
              {busy === 'suggest' ? 'Drafting...' : ideas ? 'Suggest again' : 'Suggest reply'}
            </button>
          )}
          {quickRepliesFor(thread).map((q) => (
            <button key={q} type="button" onClick={() => setText(q)}
              className="min-h-[44px] max-w-[16rem] flex-none truncate rounded-full border border-gray-300 bg-white px-3 text-sm text-gray-800 active:bg-gray-100">
              {q}
            </button>
          ))}
        </div>
      </div>
      <textarea id={boxId} rows={compact ? 3 : 4} maxLength={1000} className={inputCls + ' py-3'} value={text} onChange={(e) => setText(e.target.value)} placeholder="Write your message" />
      {steering && <div className="space-y-2 rounded-xl bg-gray-50 p-2" role="group" aria-label="Ask the AI to change it">
        <p className="text-xs font-semibold text-gray-700">Ask the AI to change what is in the box</p>
        <div className="flex flex-wrap gap-2">
          {STEERS.map((s) => (
            <button key={s.key} type="button" disabled={busy !== null || (s.key === 'shorter' && !text.trim())}
              onClick={() => suggest({ draft: text, steer: s.key })}
              className="min-h-[36px] rounded-full border border-blue-300 bg-white px-3 text-sm text-blue-900 disabled:opacity-50 active:bg-blue-50">
              {s.label}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <input aria-label="Tell the AI what to say" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)}
            placeholder="Or a rough note: visit sat 11, ask if parents come" className={inputCls + ' flex-1'} />
          <Btn variant="secondary" disabled={busy !== null || !note.trim()} onClick={() => suggest({ draft: text, note: note.trim() })}>Write it</Btn>
        </div>
        {empty && <p className="text-xs text-gray-700">The AI had no version that passed the fact checks. Edit the text yourself.</p>}
      </div>}
      {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
      <Btn disabled={busy !== null || !text.trim()} onClick={send}>{busy === 'send' ? 'Sending...' : 'Send'}</Btn>
      {compact && !steering && (
        <button type="button" onClick={() => setSteering(true)} className="min-h-[44px] w-full text-sm font-semibold text-blue-800 underline">Shorten, add the price, or write it from a note</button>
      )}
      {!web && <p className="text-xs text-gray-500">{replyNote(thread)}</p>}
      {web && <p className="text-xs text-gray-500">If they write back, the bot answers in the chat as usual, and you see it here.</p>}
    </section>
  )
}
