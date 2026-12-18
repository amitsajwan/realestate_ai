'use client'
import React from 'react'
import { buyerText, timeAgo } from '@/lib/app/format'
import type { InboxMessage } from '@/lib/app/inbox'

const STATUS: Record<string, string> = { failed: 'Not delivered', refused: 'Not sent', dry_run: 'Test mode, not sent' }
// a message that is not plain text says what it was: a pin read as the project's bare name (15 Dec 2026)
const KIND: Record<string, string> = { location: '📍 Map pin', document: '📄 Document', image: '🖼️ Photo', video: '🎬 Video' }

/** One chat message: theirs on the left, ours (bot or a person) on the right. Shared by the Inbox thread and the lead page. */
export function Bubble({ m }: { m: InboxMessage }) {
  const them = m.from === 'them'
  const tone = them ? 'bg-white border border-gray-200 text-gray-900' : m.from === 'you' ? 'bg-green-100 text-green-950' : 'bg-blue-50 text-blue-950'
  const bad = m.status && STATUS[m.status]
  // their words without our tracking tag, and "[sticker]" said in words (lib buyerText)
  const said = them ? buyerText(m.text) : { text: m.text, note: false }
  return (
    <li className={'flex ' + (them ? 'justify-start' : 'justify-end')}>
      <div className={'max-w-[85%] space-y-1 rounded-2xl px-3 py-2 ' + tone}>
        <p className="text-xs font-semibold opacity-70">{them ? 'They wrote' : m.from === 'you' ? (m.by_name || 'You') : 'Bot'}{m.at ? ` · ${timeAgo(m.at)}` : ''}</p>
        {m.kind && KIND[m.kind] ? (
          <p className="text-sm">
            <span className="font-semibold">{KIND[m.kind]}</span>
            {m.text ? ': ' : ''}
            {m.map ? <a href={m.map} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2">{m.text || 'open the map'}</a> : m.text}
          </p>
        ) : (
          <p className={'whitespace-pre-wrap break-words text-sm' + (said.note ? ' italic text-gray-600' : '')}>{said.text}</p>
        )}
        {!!m.buttons?.length && (
          // the buttons WhatsApp showed under this message; the buyer taps one and its words come back as their reply
          <ul className="flex flex-wrap gap-1 border-t border-blue-200 pt-1" aria-label="Buttons shown">
            {m.buttons.map((b) => (
              <li key={b} className="rounded-full border border-blue-300 bg-white px-2 py-0.5 text-xs font-semibold text-blue-900">{b}</li>
            ))}
          </ul>
        )}
        {!!m.cards?.length && (
          // the cards the visitor saw under this message; a page of the public site, so a plain <a>, never Next's Link
          <ul className="space-y-1 border-t border-blue-200 pt-1 text-sm" aria-label="Cards shown">
            {m.cards.map((c) => (
              <li key={c.title + (c.url ?? '')}>
                {c.url ? <a href={c.url} target="_blank" rel="noopener noreferrer" className="font-semibold underline underline-offset-2">{c.title}</a>
                  : <span className="font-semibold">{c.title}</span>}
                {c.price ? ` · ${c.price}` : ''}
              </li>
            ))}
          </ul>
        )}
        {bad && <p className="text-xs font-semibold text-red-700">{bad}{m.error ? `: ${m.error}` : ''}</p>}
      </div>
    </li>
  )
}
