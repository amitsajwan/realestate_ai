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

/** A note the team wrote, set apart from the chat so it is never taken for something the buyer saw. Two lines at most until asked
 *  for, so notes do not crowd out the chat (owner, 2 Jan 2027: "Notes take lot of space. Shrink"). */
function Note({ note }: { note: LeadNote }) {
  const [open, setOpen] = React.useState(false)
  const long = note.text.length > 100 || note.text.split('\n').length > 2
  return (
    <li className="flex justify-center" data-testid="timeline-note">
      <div className="w-[92%] rounded-md border border-amber-300 bg-amber-50 px-2 py-1 text-[13px] leading-[18px] text-gray-900">
        <p className={`whitespace-pre-wrap break-words ${long && !open ? 'line-clamp-2' : ''}`}>
          <span className="text-xs font-semibold text-amber-900">Team note{note.by_name ? ` by ${note.by_name}` : ''} · <time dateTime={new Date(utc(note.ts)).toISOString()}>{clock(note.ts)}</time></span>
          <span className="sr-only">, buyer can&apos;t see it:</span> {note.text}
        </p>
        {long && (
          <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
            className="relative !min-h-0 text-xs font-semibold text-amber-900 underline after:absolute after:-inset-x-2 after:-inset-y-2">{open ? 'Less' : 'More'}</button>
        )}
      </div>
    </li>
  )
}

/** How many entries show before "Show earlier": enough for the last exchange, so the page stays about a screen tall. */
const LATEST = 8

/**
 * The lead's one view of chats and notes (owner, 30 Dec 2026: "single view for chats and notes. As a timeline ... Checkbox to filter
 * only chat or notes"). It has no scroll of its own: it is as long as what it shows, what holds it scrolls, and older entries come
 * in at the top on a tap.
 */
export function Timeline({ threads, notes, showChats = true, showNotes = true, fill }: {
  threads: InboxThreadFull[]
  notes: LeadNote[]
  showChats?: boolean
  showNotes?: boolean
  /** Beside the lead on a computer: as tall as its column even when little was said, the words at its foot. */
  fill: boolean
}) {
  const [all, setAll] = React.useState(false)
  const items = timelineOf(showChats ? threads : [], showNotes ? notes : [])
  const chats = threads.filter((t) => t.thread.length).length
  if (!items.length) return null
  const from = all ? 0 : Math.max(0, items.length - LATEST)
  const whatsapp = threads.every((t) => t.channel === 'whatsapp')
  let day = ''
  let channel = ''
  return (
    <ol aria-label="Chats and notes"
      className={`flex-col justify-end gap-2 rounded-xl p-2 [display:flex] [&_img]:max-h-36 [&_img]:object-contain ${whatsapp ? 'bg-[#efeae2]' : 'bg-gray-100'} ${
        fill ? 'shrink-0 grow' : ''}`}>
      {from > 0 && (
        <li className="flex justify-center">
          <button type="button" onClick={() => setAll(true)} className="min-h-[36px] rounded-full bg-white px-4 text-xs font-semibold text-blue-700 shadow">
            Show {from} earlier
          </button>
        </li>
      )}
      {items.slice(from).map((it, i) => {
        const d = it.iso ? dayOf(it.iso) : day
        const chip = d && d !== day
        day = d
        const of = it.kind === 'message' && chats > 1 && it.thread.channel !== channel ? it.thread.channel : null
        if (it.kind === 'message') channel = it.thread.channel
        return (
          <React.Fragment key={from + i}>
            {chip && <li className="flex justify-center"><span className="rounded-lg bg-white px-3 py-1 text-xs font-semibold text-gray-800 shadow">{d}</span></li>}
            {of && <li className="text-center text-xs font-semibold text-gray-600">{CHANNEL_LABEL[of] ?? of}</li>}
            {it.kind === 'note' ? <Note note={it.note} /> : <Bubble m={it.m} threadId={it.thread.id} />}
          </React.Fragment>
        )
      })}
    </ol>
  )
}
