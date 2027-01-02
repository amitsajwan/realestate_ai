'use client'
import React from 'react'
import { Timeline } from '@/components/app/lead/Timeline'
import { ReplyBox } from '@/components/app/ReplyBox'
import { Btn } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { CHANNEL_CHIP, CHANNEL_LABEL, inboxApi, isComment, type InboxThreadFull } from '@/lib/app/inbox'
import { t as text } from '@shared/strings'
import type { LeadNote } from '@/lib/app/types'

const DAY_MS = 24 * 3600 * 1000

/** The server sends naive UTC: read it as UTC. */
const utc = (iso: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z')
const clock = (d: Date, day = false) => d.toLocaleString('en-IN', { ...(day ? { weekday: 'short' as const } : {}), hour: 'numeric', minute: '2-digit' })

/** When the free-reply window closes: 24 hours after their last message (WhatsApp only). */
function windowUntil(t: InboxThreadFull): string | null {
  const last = [...t.thread].reverse().find((m) => m.from === 'them' && m.at)
  return last?.at ? clock(new Date(utc(last.at).getTime() + DAY_MS), true) : null
}

/** Our approved follow-up went out in the last 24 hours: WhatsApp allows one a day. */
export const followUpJustSent = (t: InboxThreadFull) => !!t.follow_up_sent_at && Date.now() - utc(t.follow_up_sent_at).getTime() < DAY_MS

/** A comment under one of our posts: answered on Facebook or Instagram itself, then marked done here. */
function CommentNote({ t, onThread }: { t: InboxThreadFull; onThread: (t: InboxThreadFull) => void }) {
  const [busy, setBusy] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const place = t.channel === 'instagram_comment' ? 'Instagram' : 'Facebook'
  const done = async () => {
    setBusy(true)
    setError(null)
    try {
      onThread(await inboxApi.done(t.id))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  if (!t.needs_you) return <p className="text-xs text-gray-600">Comments are answered by the bot. To add something, reply under the post itself.</p>
  return (
    <div className="space-y-2">
      <p className="text-sm text-amber-900">{t.reason ? `Needs you: ${t.reason}. ` : ''}Answer under the post on {place}, then tap Done.</p>
      {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
      <Btn disabled={busy} onClick={done}>{busy ? 'Saving...' : 'Done'}</Btn>
    </div>
  )
}

/**
 * Everything said with this buyer and noted about them, on one timeline (WhatsApp, Messenger/Instagram, website chat, team notes),
 * and under it every way to write: a chat we can answer (WhatsApp inside the 24-hour window, a website chat) has its reply box right
 * here, and a WhatsApp chat outside the window the approved message: all WhatsApp goes from Studio (owner, 30 Dec 2026).
 * `whatsapp` is whether the lead's number is a full mobile number; when it is not and no chat can be answered, the page says plainly
 * that Studio cannot reach them.
 *
 * Nothing here scrolls by itself: the page does on a phone, the chat's column on a computer (`data-lead-scroll`). The box being
 * written in stays at the foot of it.
 */
export function LeadConversations({ threads: given, notes = [], whatsapp = true, onThread, drafts, onDraft, onBrand, busy = false, shown = true, ready, fill = false, between = null, tools = null }: {
  threads: InboxThreadFull[]
  /** The team's notes on the lead, on the same timeline. */
  notes?: LeadNote[]
  whatsapp?: boolean
  /** A chat after a reply or Done. Without it the section keeps the change to itself. */
  onThread?: (t: InboxThreadFull) => void
  /** What is typed in each chat's reply box, by thread id, when the page holds it. */
  drafts?: Record<string, string>
  onDraft?: (threadId: string, text: string) => void
  /** Shows our approved WhatsApp message, to read and then send. */
  onBrand?: () => void
  busy?: boolean
  /** On screen now: the page moves down, if it must, to the newest entry. */
  shown?: boolean
  /** A computer, with the chat in a column of its own. */
  fill?: boolean
  /** The buyer brief's suggested reply. */
  ready?: string | null
  /** Under the timeline and over the reply box: the suggestion. */
  between?: React.ReactNode
  /** Small actions on the reply box's first line: a note, the brochure. */
  tools?: React.ReactNode
}) {
  const [own, setOwn] = React.useState(given)
  React.useEffect(() => setOwn(given), [given])
  const [showChats, setShowChats] = React.useState(true)
  const [showNotes, setShowNotes] = React.useState(true)
  const threads = onThread ? given : own
  const changed = onThread ?? ((t: InboxThreadFull) => setOwn((xs) => xs.map((x) => (x.id === t.id ? t : x))))
  const unreachable = !whatsapp && !threads.some((t) => t.can_reply)
  const onWhatsapp = threads.find((t) => t.channel === 'whatsapp')
  const brandButton = onBrand && whatsapp && (
    <div className="space-y-1">
      <Btn variant="whatsapp" disabled={busy} onClick={onBrand} className="!min-h-[44px] !bg-green-700 !text-sm">{text('whatsappFromBrand')}</Btn>
      <p className="text-xs text-gray-600">From our business number. You read it before it goes.</p>
    </div>
  )
  const messages = threads.some((t) => t.thread.length)
  const box = (label: string, on: boolean, set: (v: boolean) => void) => (
    <label className="flex min-h-[36px] items-center gap-1.5 text-sm font-semibold text-gray-800">
      <input type="checkbox" className="h-5 w-5" checked={on} onChange={(e) => set(e.target.checked)} />{label}
    </label>
  )

  // The newest entry and the reply box come into sight when the chat is opened or something new arrives: the page only ever moves
  // down for it, and only as far as it must
  const end = React.useRef<HTMLDivElement>(null)
  const toNewest = React.useCallback(() => {
    const mark = end.current
    const page = mark?.closest('[data-lead-scroll]')
    if (!mark || !page) return
    const below = mark.getBoundingClientRect().bottom - page.getBoundingClientRect().bottom
    if (below > 0) page.scrollTop += below
  }, [])
  const count = threads.reduce((n, t) => n + t.thread.length, notes.length)
  React.useEffect(() => { if (shown) toNewest() }, [count, shown, toNewest])

  // the reply box that stays in sight is the chat that can be answered; any other chat's controls sit above it
  const main = threads.find((t) => t.can_reply && !t.opted_out) ?? onWhatsapp ?? threads[0]
  const controls = (t: InboxThreadFull) => {
    const until = t.channel === 'whatsapp' && t.window_open ? windowUntil(t) : null
    const canWrite = t.can_reply && !t.opted_out
    return (
      <div key={t.id} data-testid="lead-chat" className="space-y-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 px-1">
          <span className={'rounded-full px-2 py-0.5 text-xs font-semibold ' + (CHANNEL_CHIP[t.channel] ?? CHANNEL_CHIP.website)}>{CHANNEL_LABEL[t.channel] ?? t.channel}</span>
          {t.needs_you && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">Waiting for you</span>}
          {t.opted_out && <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">Said STOP</span>}
          {t.channel === 'whatsapp' && !t.opted_out && (
            <span className="text-xs text-gray-600">
              {until ? `You can write freely until ${until}.`
                : t.follow_up_sent_at ? `Our approved message was sent ${timeAgo(t.follow_up_sent_at)}. You can write freely once they reply.`
                  : 'More than 24 hours since they wrote: only our approved message can go out.'}
            </span>
          )}
          {t.post_url && (
            <a href={t.post_url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center text-sm font-semibold text-blue-700 underline">
              Open the post on {t.channel === 'instagram_comment' ? 'Instagram' : 'Facebook'}
            </a>
          )}
          {t === main && tools}
        </div>
        {t.opted_out && <p className="rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-800">They replied STOP. Do not message them on WhatsApp.</p>}
        {isComment(t.channel) && <CommentNote t={t} onThread={changed} />}
        {canWrite && (
          <ReplyBox thread={t} onSent={changed} ready={ready} fold draft={drafts ? drafts[t.id] ?? '' : undefined}
            onDraft={onDraft ? (s) => onDraft(t.id, s) : undefined} />
        )}
        {t === onWhatsapp && !canWrite && !t.opted_out && !followUpJustSent(t) && brandButton}
      </div>
    )
  }
  return (
    <section aria-label="Messages" onLoadCapture={shown ? toNewest : undefined} className={`flex-col gap-2 [display:flex] ${fill ? 'shrink-0 grow' : ''}`}>
      {(messages || notes.length > 0) && (
        <div role="group" aria-label="Show" className="flex items-center gap-4 px-1">
          {box('Chats', showChats, setShowChats)}
          {box('Notes', showNotes, setShowNotes)}
        </div>
      )}
      {unreachable && (
        <p className="rounded-xl bg-amber-50 p-3 text-sm font-semibold text-amber-900" data-testid="unreachable">
          Studio cannot message them: the number they left is not a full 10-digit mobile number, and they have no website chat to answer.
        </p>
      )}
      {threads.length === 0 && !unreachable && (
        <p className="rounded-xl bg-white p-3 text-sm text-gray-700">No messages with them yet. Call them, or send our approved WhatsApp message.</p>
      )}
      <Timeline threads={threads} notes={notes} showChats={showChats} showNotes={showNotes} fill={fill} />
      {!showChats && !showNotes && <p className="text-sm text-gray-600">Tick Chats or Notes to see them.</p>}
      {between}
      {threads.filter((t) => t !== main).map(controls)}
      <div data-testid="lead-composer" className="sticky bottom-0 z-10 space-y-1.5 border-t border-gray-200 bg-gray-50 pb-2 pt-1.5">
        {main ? controls(main) : <div className="flex flex-wrap gap-2">{tools}</div>}
        {!onWhatsapp && !unreachable && brandButton}
      </div>
      <div ref={end} aria-hidden />
    </section>
  )
}
