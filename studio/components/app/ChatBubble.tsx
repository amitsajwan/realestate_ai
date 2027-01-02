'use client'
import React from 'react'
import { buyerText } from '@/lib/app/format'
import { inboxApi, type InboxMessage } from '@/lib/app/inbox'

const STATUS: Record<string, string> = { failed: 'Not delivered', refused: 'Not sent', dry_run: 'Test mode, not sent' }
// WhatsApp's own ticks: one is sent, two delivered, blue read
const TICKS: Record<string, { mark: string; say: string }> = {
  sent: { mark: '✓', say: 'Sent' }, delivered: { mark: '✓✓', say: 'Delivered' }, read: { mark: '✓✓', say: 'Read' },
}
// a message that is not plain text says what it was: a pin read as the project's bare name (15 Dec 2026)
const KIND: Record<string, string> = { location: '📍 Map pin', document: '📄 Document', image: '🖼️ Photo', video: '🎬 Video' }
const LINK = 'text-[#027eb5] underline underline-offset-2'

/** The server sends naive UTC: read it as UTC. */
const utc = (iso: string) => new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z')
const time = (iso: string) => utc(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })

/** "Today", "Yesterday" or "12 Dec 2026", as WhatsApp's chip between days says it. */
export function dayOf(iso: string, now: Date = new Date()): string {
  const d = utc(iso)
  const back = Math.round((new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() - new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()) / 86_400_000)
  if (back === 0) return 'Today'
  if (back === 1) return 'Yesterday'
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' })
}

// no lookbehind (?<!…): Safari before iOS 16.4 cannot read it, and the whole screen stays blank on those iPhones
const TOKEN = /https?:\/\/[^\s<>"]+[^\s<>".,;:!?)]|\*[^*\s](?:[^*\n]*[^*\s])?\*(?![\w*])|_[^_\s](?:[^_\n]*[^_\s])?_(?![\w_])|~[^~\s](?:[^~\n]*[^~\s])?~(?![\w~])/g
/** What may not stand right before a mark for it to open one: "2*3*4" is not bold. */
const GLUED: Record<string, RegExp> = { '*': /[\w*]/, _: /\w/, '~': /[\w~]/ }

/** The text cut at its marks and links: plain, marked, plain, marked … plain. */
function cut(text: string): string[] {
  const parts: string[] = []
  const token = new RegExp(TOKEN)
  let from = 0
  for (let m = token.exec(text); m; m = token.exec(text)) {
    const before = text[m.index - 1]
    if (before && GLUED[m[0][0]]?.test(before)) {
      token.lastIndex = m.index + 1
      continue
    }
    parts.push(text.slice(from, m.index), m[0])
    from = token.lastIndex
  }
  parts.push(text.slice(from))
  return parts
}

/** The words as WhatsApp shows them: *bold*, _italic_, ~struck~ and links to tap. */
export function WhatsappText({ text }: { text: string }) {
  const parts = cut(text)
  return (
    <>
      {parts.map((p, i) => {
        if (i % 2 === 0) return p
        if (p.startsWith('http')) return <a key={i} href={p} target="_blank" rel="noopener noreferrer" className={LINK}>{p}</a>
        const said = p.slice(1, -1)
        return p[0] === '*' ? <strong key={i}>{said}</strong> : p[0] === '_' ? <em key={i}>{said}</em> : <s key={i}>{said}</s>
      })}
    </>
  )
}

/** The photo itself, whole, in a frame of one height so a photo that loads late does not push the newest message out of sight; a tap
 *  opens it full size. Ours has a public address, theirs is read through our server. */
function Photo({ m, threadId }: { m: InboxMessage; threadId?: string }) {
  const [src, setSrc] = React.useState<string | null>(m.link ?? null)
  const [failed, setFailed] = React.useState(false)
  React.useEffect(() => {
    if (m.link || !m.file || !threadId) return
    let live = true
    let made: string | null = null
    inboxApi.photo(threadId, m.file).then((u) => {
      if (!live) return URL.revokeObjectURL(u)
      made = u
      setSrc(u)
    }).catch(() => { if (live) setFailed(true) })
    return () => { live = false; if (made) URL.revokeObjectURL(made) }
  }, [m.link, m.file, threadId])
  if (failed) return <p className="flex h-48 items-center rounded-md bg-black/5 px-3 text-center text-sm text-gray-700">🖼️ Photo not available here. WhatsApp keeps photos for a limited time.</p>
  if (!src) return <p className="flex h-48 w-full items-center justify-center rounded-md bg-black/5 text-sm text-gray-700">Loading photo...</p>
  return (
    <a href={src} target="_blank" rel="noopener noreferrer" className="block">
      {/* eslint-disable-next-line @next/next/no-img-element -- a chat photo, often a local blob: next/image cannot serve it */}
      <img src={src} alt={m.from === 'them' ? 'Photo from the buyer' : 'Photo we sent'} loading="lazy" onError={() => setFailed(true)}
        className="h-48 w-full rounded-md bg-white object-contain" />
    </a>
  )
}

/** One chat message as WhatsApp draws it: theirs white on the left, ours green on the right, the time and ticks in the corner. Shared by
 *  the Inbox thread, the lead page and the look at our approved message. */
export function Bubble({ m, threadId }: { m: InboxMessage; threadId?: string }) {
  const them = m.from === 'them'
  const bad = m.status && STATUS[m.status]
  const tick = !them && m.status ? TICKS[m.status] : undefined
  const photo = !!(m.link && m.kind === 'image') || !!m.file
  // their words without our tracking tag, and "[sticker]" said in words (lib buyerText); a photo's "[image]" is the photo
  const bare = m.kind || m.file ? m.text.replace(/^\[[a-z]+\]$/, '') : m.text
  const said = them && bare ? buyerText(bare) : { text: bare, note: false }
  const href = m.map ?? (photo ? undefined : m.link)
  return (
    <li className={'flex ' + (them ? 'justify-start' : 'justify-end')}>
      <div className={'max-w-[min(85%,520px)] ' + (photo ? 'w-64 ' : 'min-w-24 ')}>
        <div className={'rounded-lg p-1 text-gray-900 shadow-sm ' + (them ? 'rounded-tl-none bg-white' : 'rounded-tr-none bg-[#d9fdd3]')}>
          {them ? <span className="sr-only">They wrote</span>
            : <p className="px-1.5 text-xs font-semibold text-[#06705f]">{m.from === 'you' ? (m.by_name || 'You') : 'Bot'}</p>}
          {photo && <Photo m={m} threadId={threadId} />}
          <div className="px-1.5 pb-0.5 pt-0.5 text-sm">
            {!photo && m.kind && KIND[m.kind] ? (
              <p className="break-words">
                <span className="font-semibold">{KIND[m.kind]}</span>
                {m.file_hidden ? ' (hidden with their number)' : ''}
                {said.text || href ? ': ' : ''}
                {href ? <a href={href} target="_blank" rel="noopener noreferrer" className={LINK}>{said.text || (m.map ? 'open the map' : 'open it')}</a> : said.text}
              </p>
            ) : !!said.text && (
              <p className={'whitespace-pre-wrap break-words' + (said.note ? ' italic text-gray-600' : '')}><WhatsappText text={said.text} /></p>
            )}
            {!!m.cards?.length && (
              // the cards the visitor saw under this message; a page of the public site, so a plain <a>, never Next's Link
              <ul className="mt-1 space-y-1 border-t border-black/10 pt-1" aria-label="Cards shown">
                {m.cards.map((c) => (
                  <li key={c.title + (c.url ?? '')}>
                    {c.url ? <a href={c.url} target="_blank" rel="noopener noreferrer" className={LINK + ' font-semibold'}>{c.title}</a>
                      : <span className="font-semibold">{c.title}</span>}
                    {c.price ? ` · ${c.price}` : ''}
                  </li>
                ))}
              </ul>
            )}
            {(m.at || tick) && (
              <p className="text-right text-[11px] leading-4 text-gray-600">
                {m.at && <time dateTime={utc(m.at).toISOString()}>{time(m.at)}</time>}
                {tick && <span className={m.status === 'read' ? 'font-bold text-[#0277a8]' : ''} role="img" aria-label={tick.say} title={tick.say}> {tick.mark}</span>}
              </p>
            )}
            {bad && <p className="text-xs font-semibold text-red-700">{bad}{m.error ? `: ${m.error}` : ''}</p>}
          </div>
        </div>
        {!!m.buttons?.length && (
          // the buttons WhatsApp showed under this message; the buyer taps one and its words come back as their reply
          <ul className="mt-0.5 space-y-0.5" aria-label="Buttons shown">
            {m.buttons.map((b) => (
              <li key={b} className="rounded-lg bg-white px-3 py-1.5 text-center text-sm font-semibold text-[#027eb5] shadow-sm">{b}</li>
            ))}
          </ul>
        )}
      </div>
    </li>
  )
}

/** A chat's messages, a chip where the day changes that stays on top while that day is read (as WhatsApp's does), on WhatsApp's own background when it is a WhatsApp chat. */
export const ChatLog = React.forwardRef<HTMLOListElement, { messages: InboxMessage[]; threadId?: string; whatsapp?: boolean; label: string; className?: string }>(
  function ChatLog({ messages, threadId, whatsapp = false, label, className = '' }, ref) {
    let day = ''
    return (
      <ol ref={ref} aria-label={label} tabIndex={0} className={`relative space-y-2 rounded-xl p-2 ${whatsapp ? 'bg-[#efeae2]' : 'bg-gray-100'} ${className}`}>
        {messages.map((m, i) => {
          const d = m.at ? dayOf(m.at) : day
          const chip = d && d !== day
          day = d
          return (
            <React.Fragment key={i}>
              {chip && <li className="pointer-events-none sticky top-0 z-10 flex justify-center"><span className="rounded-lg bg-white px-3 py-1 text-xs font-semibold text-gray-800 shadow">{d}</span></li>}
              <Bubble m={m} threadId={threadId} />
            </React.Fragment>
          )
        })}
      </ol>
    )
  })
