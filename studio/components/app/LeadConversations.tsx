'use client'
import React from 'react'
import { ChatLog } from '@/components/app/ChatBubble'
import { ReplyBox } from '@/components/app/ReplyBox'
import { Btn } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { CHANNEL_CHIP, CHANNEL_LABEL, inboxApi, isComment, type InboxThreadFull } from '@/lib/app/inbox'
import { t as text } from '@shared/strings'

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

/** The messages of one chat in a box of their own that opens on the newest, so the reply box sits right under the last word. */
function Messages({ t, shown, fill }: { t: InboxThreadFull; shown: boolean; fill: boolean }) {
  const box = React.useRef<HTMLOListElement>(null)
  // It stays on the newest message when the box changes height (the reply grows, a bar goes) or a photo comes in late, unless the
  // person has scrolled up to read
  React.useEffect(() => {
    const el = box.current
    if (!el || typeof ResizeObserver === 'undefined') return
    let atEnd = true
    const seen = () => { atEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 40 }
    const keep = () => { if (atEnd) el.scrollTop = el.scrollHeight }
    const watch = new ResizeObserver(keep)
    watch.observe(el)
    for (const row of Array.from(el.children)) watch.observe(row)
    el.addEventListener('scroll', seen, { passive: true })
    return () => { watch.disconnect(); el.removeEventListener('scroll', seen) }
  }, [t.thread.length])
  // braces: an effect must not return what the browser's scroll calls return
  React.useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight }, [t.thread.length, shown])
  if (!t.thread.length) return null
  return (
    <ChatLog ref={box} messages={t.thread} threadId={t.id} whatsapp={t.channel === 'whatsapp'} label={`${CHANNEL_LABEL[t.channel] ?? t.channel} messages`}
      className={`overflow-y-auto ${fill ? 'min-h-[150px] flex-[1_1_0px]' : 'max-h-[46vh] overscroll-contain xl:max-h-[52vh]'}`} />
  )
}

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
 * Everything said with this buyer: every chat (WhatsApp, Messenger/Instagram, website chat), whether the bot is holding back, and
 * how long we can still write on WhatsApp for free. A chat we can answer (WhatsApp inside the 24-hour window, a website chat) has
 * its reply box right here, and a WhatsApp chat outside the window the approved follow-up: nothing sends the person to the Inbox
 * (docs/plan/agent-teams.md). `whatsapp` is whether the lead's number is a full mobile number; when it is not and no chat can be
 * answered, the page says plainly that Studio cannot reach them.
 */
export function LeadConversations({ threads: given, whatsapp = true, onThread, drafts, onDraft, onBrand, busy = false, shown = true, compact = false, ready, fill = false }: {
  threads: InboxThreadFull[]
  whatsapp?: boolean
  /** A chat after a reply or Done. Without it the section keeps the change to itself. */
  onThread?: (t: InboxThreadFull) => void
  /** What is typed in each chat's reply box, by thread id, when the page holds it. */
  drafts?: Record<string, string>
  onDraft?: (threadId: string, text: string) => void
  /** Shows our approved WhatsApp message, to read and then send. */
  onBrand?: () => void
  busy?: boolean
  /** On screen now: a chat opens on its newest message. */
  shown?: boolean
  compact?: boolean
  /** One chat, as tall as the column it is in. */
  fill?: boolean
  /** The buyer brief's suggested reply. */
  ready?: string | null
}) {
  const [own, setOwn] = React.useState(given)
  React.useEffect(() => setOwn(given), [given])
  const threads = onThread ? given : own
  const changed = onThread ?? ((t: InboxThreadFull) => setOwn((xs) => xs.map((x) => (x.id === t.id ? t : x))))
  const unreachable = !whatsapp && !threads.some((t) => t.can_reply)
  const onWhatsapp = threads.find((t) => t.channel === 'whatsapp')
  const brandButton = onBrand && whatsapp && (
    <div className="space-y-1">
      <Btn variant="whatsapp" disabled={busy} onClick={onBrand} className={`!bg-green-700 ${fill ? '!min-h-[44px] !text-sm' : ''}`}>{text('whatsappFromBrand')}</Btn>
      <p className="text-xs text-gray-600">{fill ? 'From our business number. You read it before it goes.' : text('whatsappFromBrandHint')}</p>
    </div>
  )
  return (
    <section aria-label="Messages" className={fill ? 'flex-1 flex-col [display:flex]' : 'space-y-3'}>
      {!compact && <h2 className="font-semibold">Messages</h2>}
      {unreachable && (
        <p className="rounded-xl bg-amber-50 p-3 text-sm font-semibold text-amber-900" data-testid="unreachable">
          Studio cannot message them: the number they left is not a full 10-digit mobile number, and they have no website chat to answer.
        </p>
      )}
      {threads.length === 0 && !unreachable && (
        <p className="rounded-xl bg-white p-3 text-sm text-gray-700">No messages with them yet. Call them, or send the WhatsApp follow-up from Avasetu.</p>
      )}
      {threads.map((t) => {
        const until = t.channel === 'whatsapp' && t.window_open ? windowUntil(t) : null
        const canWrite = t.can_reply && !t.opted_out
        return (
          <div key={t.id} data-testid="lead-chat" className={fill ? 'flex-1 flex-col gap-2 [display:flex]' : 'space-y-2 rounded-2xl border border-gray-200 bg-gray-50 p-2'}>
            <div className="flex flex-wrap items-center gap-1.5 px-1">
              <span className={'rounded-full px-2 py-0.5 text-xs font-semibold ' + (CHANNEL_CHIP[t.channel] ?? CHANNEL_CHIP.website)}>{CHANNEL_LABEL[t.channel] ?? t.channel}</span>
              {t.needs_you && <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-900">Waiting for you</span>}
              {fill && until && !t.opted_out && <span className="text-sm text-gray-700">You can write freely until {until}</span>}
              {t.bot_paused_until && <span className="rounded-full bg-gray-200 px-2 py-0.5 text-xs font-semibold text-gray-800">Bot paused until {clock(utc(t.bot_paused_until))}</span>}
              {t.opted_out && <span className="rounded-full bg-red-100 px-2 py-0.5 text-xs font-semibold text-red-800">Said STOP</span>}
              {t.post_url && (
                <a href={t.post_url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-[44px] items-center text-sm font-semibold text-blue-700 underline">
                  Open the post on {t.channel === 'instagram_comment' ? 'Instagram' : 'Facebook'}
                </a>
              )}
            </div>
            <Messages t={t} shown={shown} fill={fill} />
            {t.channel === 'whatsapp' && !t.opted_out && !(fill && until) && (
              <p className={`px-1 text-gray-600 ${fill ? 'text-sm' : 'text-xs'}`}>
                {until ? `You can write freely until ${until}.`
                  : t.follow_up_sent_at ? `Our approved message was sent ${timeAgo(t.follow_up_sent_at)}. You can write freely once they reply.`
                    : 'More than 24 hours since they wrote: only the approved follow-up message can go out.'}
              </p>
            )}
            {t.opted_out && <p className="rounded-xl bg-red-50 p-3 text-sm font-semibold text-red-800">They replied STOP. Do not message them on WhatsApp.</p>}
            {isComment(t.channel) && <CommentNote t={t} onThread={changed} />}
            {canWrite && (
              <ReplyBox thread={t} onSent={changed} ready={ready} fold={fill} draft={drafts ? drafts[t.id] ?? '' : undefined}
                onDraft={onDraft ? (s) => onDraft(t.id, s) : undefined} />
            )}
            {t === onWhatsapp && !canWrite && !t.opted_out && !followUpJustSent(t) && brandButton}
          </div>
        )
      })}
      {!onWhatsapp && !unreachable && brandButton}
    </section>
  )
}
