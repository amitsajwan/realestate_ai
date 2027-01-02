'use client'
import React from 'react'
import { LeadConversations } from '@/components/app/LeadConversations'
import { MaterialsSheet } from '@/components/app/lead/MaterialsSheet'
import { Btn, inputCls } from '@/components/app/ui'
import { timeAgo } from '@/lib/app/format'
import type { InboxThreadFull } from '@/lib/app/inbox'
import { t } from '@shared/strings'
import type { BotOff, LeadDetail } from '@/lib/app/types'

const TOOL = 'min-h-[36px] rounded-full border border-gray-300 bg-white px-2.5 text-xs font-semibold text-[#0f2340] active:bg-gray-100'

const WHY: Record<BotOff['why'], string> = {
  note: 'The team added a note',
  reply: 'Someone on the team wrote to them',
  handover: 'The bot had their details and handed them over',
}

/** A person has this buyer: the bot is quiet, and one tap gives them back to it. */
function BotOffBar({ off, busy, onBotOn }: { off: BotOff; busy: boolean; onBotOn?: () => void }) {
  return (
    <div role="note" aria-label="Bot" className="flex items-center justify-between gap-2 rounded-xl border border-sky-200 bg-sky-50 px-3 py-2 text-sm text-sky-950">
      <p><span className="font-semibold">Bot is off. Replies are yours.</span> {WHY[off.why]} {timeAgo(off.at)}.</p>
      {onBotOn && <button type="button" disabled={busy} onClick={onBotOn} className="min-h-[44px] flex-none rounded-xl border border-sky-300 bg-white px-3 font-semibold disabled:opacity-50">Turn bot on</button>}
    </div>
  )
}

/** A note for the team, written where the chat is. It stays closed until wanted, so the reply box keeps the room. */
function AddNote({ busy, onAddNote, onCancel }: { busy: boolean; onAddNote: (note: string) => Promise<boolean>; onCancel: () => void }) {
  const [note, setNote] = React.useState('')
  return (
    <div className="space-y-2 rounded-xl border border-amber-300 bg-amber-50 p-3">
      <textarea autoFocus aria-label={t('addNote')} className={`${inputCls} min-h-[80px] py-3`} placeholder={t('notePlaceholder')} value={note} onChange={(e) => setNote(e.target.value)} />
      <p className="text-xs text-amber-950">Only your team sees it. Adding a note turns the bot off for this buyer.</p>
      <div className="grid grid-cols-2 gap-2">
        <Btn variant="secondary" onClick={onCancel}>Cancel</Btn>
        <Btn disabled={busy || !note.trim()} onClick={async () => { if (await onAddNote(note.trim())) onCancel() }}>Save note</Btn>
      </div>
    </div>
  )
}

/** Every chat with the buyer and the team's notes on one timeline, the AI's suggestion, and every way to write: a reply in place or
 *  our approved WhatsApp, both sent by Studio. A lead passed to an agent shows the same to a person who may only look, with no way
 *  to write or note. */
export function ChatTab({ lead, threads, passedTo = null, canBrand, busy, shown, drafts, onDraft, onThread, onBrand, waitingText, ready, suggestion, onAddNote, onBotOn, onSent, fill = false }: {
  lead: LeadDetail
  /** The agent it was passed to, who works it now, for someone who may only look. */
  passedTo?: string | null
  threads: InboxThreadFull[]
  canBrand: boolean
  busy: boolean
  shown: boolean
  drafts: Record<string, string>
  onDraft: (threadId: string, text: string) => void
  onThread: (t: InboxThreadFull) => void
  onBrand: () => void
  /** A project to send where no chat can be written in yet: kept until the buyer writes. */
  waitingText: string | null
  /** The buyer brief's suggested reply. */
  ready?: string | null
  suggestion?: React.ReactNode
  /** Resolves true once saved. */
  onAddNote: (note: string) => Promise<boolean>
  onBotOn: () => void
  /** Files went to them: the page says so and reads the chats again. */
  onSent: (said: string) => void
  /** The chat has a column of its own on a computer. */
  fill?: boolean
}) {
  const [noting, setNoting] = React.useState(false)
  const [files, setFiles] = React.useState(false)
  const writes = !passedTo
  const actions = writes && (noting ? <div className="w-full"><AddNote busy={busy} onAddNote={onAddNote} onCancel={() => setNoting(false)} /></div> : (
    <div className="ml-auto flex gap-1.5">
      <button type="button" onClick={() => setNoting(true)} className={TOOL}>{t('addNote')}</button>
      <button type="button" onClick={() => setFiles(true)} className={TOOL}>Brochure and plans</button>
    </div>
  ))
  return (
    <div className={fill ? 'shrink-0 grow flex-col gap-2 [display:flex]' : 'space-y-2'}>
      {lead.bot_off && <BotOffBar off={lead.bot_off} busy={busy} onBotOn={writes ? onBotOn : undefined} />}
      {waitingText && (
        <div role="note" data-testid="waiting-text" className="space-y-1 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950">
          <p className="font-semibold">You cannot write to them freely yet.</p>
          <p>Send our approved WhatsApp first. Once they answer, this goes into the reply box:</p>
          <p className="whitespace-pre-line break-words rounded-lg bg-white p-2">{waitingText}</p>
        </div>
      )}
      {passedTo && threads.length === 0 && <p className="rounded-xl bg-white p-3 text-sm text-gray-700">No chats with us. {passedTo} writes to them now.</p>}
      {(!passedTo || threads.length > 0 || lead.notes.length > 0) && (
        <LeadConversations ready={ready} threads={threads} notes={lead.notes} whatsapp={canBrand || !writes} onThread={onThread} drafts={drafts} onDraft={onDraft}
          onBrand={writes ? onBrand : undefined} busy={busy} shown={shown} fill={fill} between={writes ? suggestion : null} tools={actions} />
      )}
      {files && <MaterialsSheet leadId={lead.id} name={lead.name.split(' ')[0]} onDismiss={() => setFiles(false)} onSent={(said) => { setFiles(false); onSent(said) }} />}
    </div>
  )
}
