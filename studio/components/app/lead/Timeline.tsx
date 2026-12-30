'use client'
import React from 'react'
import { Bubble, dayOf } from '@/components/app/ChatBubble'
import { CHANNEL_LABEL, type InboxMessage, type InboxThreadFull } from '@/lib/app/inbox'
import type { LeadNote } from '@/lib/app/types'

type Item =
  | { kind: 'message'; at: number; iso: string | null; m: InboxMessage; thread: InboxThreadFull }
  | { kind: 'note'; at: number; iso: string; note: LeadNote }

/** The server sends naive UTC: read it as UTC. */
const utc = (iso: string) => Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(iso) ? iso : iso + 'Z')
const clock = (iso: string) => new Date(utc(iso)).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit' })

/** Every chat message and every team note, oldest first. A message with no time stays after the one before it in its chat. */
export function timelineOf(threads: InboxThreadFull[], notes: LeadNote[]): Item[] {
  const items: Item[] = []
  for (const thread of threads) {
    let last = 0
    for (const m of thread.thread) {
      last = m.at ? utc(m.at) : last
      items.push({ kind: 'message', at: last, iso: m.at ?? null, m, thread })
    }
  }
  for (const note of notes) items.push({ kind: 'note', at: utc(note.ts) || 0, iso: note.ts, note })
  return items.sort((a, b) => a.at - b.at)   // stable: equal times keep the order they came in
}

/** A note the team wrote, set apart from the chat so it is never taken for something the buyer saw. */
function Note({ note }: { note: LeadNote }) {
  return (
    <li className="flex justify-center" data-testid="timeline-note">
      <div className="w-[92%] rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-gray-900">
        <p className="text-xs font-semibold text-amber-900">Team note{note.by_name ? ` by ${note.by_name}` : ''} · buyer can&apos;t see it</p>
        <p className="whitespace-pre-wrap break-words">{note.text}</p>
        <p className="text-right text-[11px] leading-4 text-gray-600"><time dateTime={new Date(utc(note.ts)).toISOString()}>{clock(note.ts)}</time></p>
      </div>
    </li>
  )
}

/**
 * The lead's one view of chats and notes (owner, 30 Dec 2026: "single view for chats and notes. As a timeline ... Checkbox to filter
 * only chat or notes"), in a box of its own that opens on the newest, so the reply box sits right under the last word.
 */
export function Timeline({ threads, notes, showChats = true, showNotes = true, shown, fill }: {
  threads: InboxThreadFull[]
  notes: LeadNote[]
  showChats?: boolean
  showNotes?: boolean
  /** On screen now: it opens on the newest entry. */
  shown: boolean
  /** As tall as the column it is in. */
  fill: boolean
}) {
  const box = React.useRef<HTMLOListElement>(null)
  const items = timelineOf(showChats ? threads : [], showNotes ? notes : [])
  const chats = threads.filter((t) => t.thread.length).length
  // It stays on the newest entry when the box changes height (the reply grows, a bar goes) or a photo comes in late, unless the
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
  }, [items.length])
  // braces: an effect must not return what the browser's scroll calls return
  React.useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight }, [items.length, shown])
  if (!items.length) return null
  const whatsapp = threads.every((t) => t.channel === 'whatsapp')
  let day = ''
  let channel = ''
  return (
    <ol ref={box} aria-label="Chats and notes" tabIndex={0}
      className={`relative space-y-2 overflow-y-auto rounded-xl p-2 ${whatsapp ? 'bg-[#efeae2]' : 'bg-gray-100'} ${
        fill ? 'min-h-[150px] flex-[1_1_0px]' : 'max-h-[52vh] overscroll-contain'}`}>
      {items.map((it, i) => {
        const d = it.iso ? dayOf(it.iso) : day
        const chip = d && d !== day
        day = d
        const from = it.kind === 'message' && chats > 1 && it.thread.channel !== channel ? it.thread.channel : null
        if (it.kind === 'message') channel = it.thread.channel
        return (
          <React.Fragment key={i}>
            {chip && <li className="pointer-events-none sticky top-0 z-10 flex justify-center"><span className="rounded-lg bg-white px-3 py-1 text-xs font-semibold text-gray-800 shadow">{d}</span></li>}
            {from && <li className="text-center text-xs font-semibold text-gray-600">{CHANNEL_LABEL[from] ?? from}</li>}
            {it.kind === 'note' ? <Note note={it.note} /> : <Bubble m={it.m} threadId={it.thread.id} />}
          </React.Fragment>
        )
      })}
    </ol>
  )
}
