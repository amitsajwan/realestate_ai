'use client'
import React from 'react'
import { Btn, inputCls } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { STEERS, type ReplySteer, type ReplySuggestion } from '@/lib/app/inbox'

const CHIP = 'min-h-[44px] flex-none rounded-full border px-3 text-sm disabled:opacity-50'

/** Tall enough to read the whole message on a phone (about 30 letters a line), up to ten lines. */
const rowsFor = (text: string) => Math.min(10, Math.max(2, text.split('\n').reduce((n, l) => n + Math.ceil((l.length + 1) / 30), 0)))

/** A row of taps that scrolls sideways, so on a phone the box stays near the chat. */
function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="-mx-1 overflow-x-auto [scrollbar-width:none]" role="group" aria-label={label}>
      <div className="gap-2 px-1 [display:flex]">{children}</div>
    </div>
  )
}

/**
 * The one box for writing to a buyer (owner, 22 Dec 2026: "same component, don't duplicate"): the chat's reply (ReplyBox) and a message
 * from the person's own WhatsApp (lead/OwnMessage). The text and how it is sent first; under them the AI's help: fresh drafts to pick from, one-tap changes and
 * a rough note written up. A change goes straight into the box with Undo beside it. Everything only fills the box; how it is sent is
 * `action`, given by the caller.
 */
export function MessageComposer({ id, label, askLabel = 'Suggest reply', text, onText, ask, ready, quick = [], resetKey = '', disabled = false, fold = false, send, aside, action }: {
  id: string
  label: string
  /** The button for fresh drafts. */
  askLabel?: string
  text: string
  onText: (text: string) => void
  /** Drafts from the AI: fresh ones, or what is in the box changed. */
  ask: (steer?: ReplySteer) => Promise<ReplySuggestion[]>
  /** A reply already thought out for this buyer (the buyer brief's), offered first until it was used. */
  ready?: string | null
  /** Ready lines, one tap each, while the box is empty. */
  quick?: string[]
  /** A new value (sent, another language) puts the drafts away; an answer still on its way for the old one is dropped. */
  resetKey?: string | number
  disabled?: boolean
  /** Beside a chat: the box and Send share a row and the help starts shut, so the height stays with the messages. */
  fold?: boolean
  /** With `fold`: the button beside the box, and a line under it. */
  send?: React.ReactNode
  aside?: string
  action: React.ReactNode
}) {
  const [asking, setAsking] = React.useState(false)
  const [error, setError] = React.useState<string | null>(null)
  const [ideas, setIdeas] = React.useState<ReplySuggestion[] | null>(null)
  const [empty, setEmpty] = React.useState(false)   // the AI had nothing that passed the checks for this change
  const [note, setNote] = React.useState('')
  const [before, setBefore] = React.useState<{ was: string; now: string } | null>(null)   // what the last AI text replaced
  const [used, setUsed] = React.useState<string | null>(null)   // the ready reply that has been in the box
  React.useEffect(() => { if (ready && text === ready) setUsed(ready) }, [ready, text])
  const [help, setHelp] = React.useState(!fold)
  const round = React.useRef(0)
  const latest = React.useRef(text)
  latest.current = text
  React.useEffect(() => {
    round.current++
    setAsking(false)
    setError(null)
    setIdeas(null)
    setEmpty(false)
    setBefore(null)
  }, [resetKey])
  const busy = asking || disabled
  const offers = [...(ready && ready !== used && ready !== text ? [{ text: ready, why: 'From the buyer brief' }] : []), ...(ideas ?? [])]

  function put(next: string) {
    setBefore({ was: latest.current, now: next })
    setIdeas(null)
    onText(next)
  }

  async function suggest(steer?: ReplySteer) {
    const mine = round.current
    const asked = latest.current
    setAsking(true)
    setError(null)
    setEmpty(false)
    try {
      const got = await ask(steer)
      if (mine !== round.current) return
      // a change they asked for goes into the box, unless they typed on meanwhile: then it waits to be picked
      if (steer && got.length && latest.current === asked) put(got[0].text)
      else setIdeas(got)
      setEmpty(!!steer && got.length === 0)
      if (steer?.note) setNote('')
    } catch (e) {
      if (mine === round.current) setError(errorMessage(e))
    } finally {
      if (mine === round.current) setAsking(false)
    }
  }

  return (
    <div className="space-y-2">
      <label htmlFor={id} className={fold ? 'sr-only' : 'text-sm font-semibold text-gray-800'}>{label}</label>
      <div className={fold ? 'items-end gap-2 [display:flex]' : ''}>
      <textarea id={id} rows={fold ? Math.min(5, text ? rowsFor(text) - 1 : 1) : rowsFor(text)} maxLength={1000} className={inputCls + ' py-3' + (fold ? ' min-w-0 flex-1' : '')} value={text} onChange={(e) => onText(e.target.value)} placeholder="Write your message" />
      {fold && send}
      </div>
      {before && before.now === text && before.was.trim() && (
        <button type="button" onClick={() => { onText(before.was); setBefore(null); setUsed(null) }} className="min-h-[44px] text-sm font-semibold text-blue-700 underline">Undo, bring back my text</button>
      )}
      {/* Send right under the words: below the AI's help it was off the screen of a laptop (owner, 29 Dec 2026) */}
      {action}
      {fold && (
        <div className="!mt-0 items-center justify-between gap-3 [display:flex]">
          <button type="button" aria-expanded={help} onClick={() => setHelp(!help)} className="min-h-[44px] flex-none text-sm font-semibold text-blue-700 underline">{help ? 'Hide the help' : `Help me write${offers.length ? ' (a reply is ready)' : ''}`}</button>
          {aside && <p className="text-right text-xs text-gray-600">{aside}</p>}
        </div>
      )}
      {help && !text.trim() && !offers.length && quick.length > 0 && (
        <Row label="Quick replies">
          {quick.map((q) => (
            <button key={q} type="button" onClick={() => onText(q)} className={`${CHIP} max-w-[16rem] truncate border-gray-300 bg-white text-gray-800 active:bg-gray-100`}>{q}</button>
          ))}
        </Row>
      )}
      <div hidden={!help} className="space-y-2 rounded-xl bg-gray-50 p-2" role="group" aria-label="AI help">
        <Row label="One-tap changes">
          <button type="button" disabled={busy} onClick={() => suggest()} className={`${CHIP} border-blue-700 bg-blue-700 font-semibold text-white active:bg-blue-800`}>
            {asking ? 'Writing...' : ideas ? 'Suggest again' : askLabel}
          </button>
          {STEERS.map((s) => (
            <button key={s.key} type="button" disabled={busy || (s.key === 'shorter' && !text.trim())} onClick={() => suggest({ draft: text, steer: s.key })}
              className={`${CHIP} border-blue-300 bg-white text-blue-900 active:bg-blue-50`}>
              {s.label}
            </button>
          ))}
        </Row>
        {offers.length > 0 && (
          <ul className="space-y-2" aria-label="Suggested replies">
            {offers.map((s) => (
              <li key={s.text}>
                <button type="button" onClick={() => put(s.text)}
                  className="w-full rounded-xl border border-blue-200 bg-blue-50 px-3 py-2 text-left text-sm text-blue-950 active:bg-blue-100">
                  <span className="block whitespace-pre-wrap">{s.text}</span>
                  <span className="mt-0.5 block text-xs text-blue-800">{s.why} · tap to use</span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="flex gap-2">
          <input aria-label="Tell the AI what to say" maxLength={300} value={note} onChange={(e) => setNote(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing && note.trim() && !busy) { e.preventDefault(); void suggest({ draft: text, note: note.trim() }) } }}
            placeholder="Tell AI: visit sat 11" className={inputCls + ' min-w-0 flex-1'} />
          <Btn variant="secondary" block={false} disabled={busy || !note.trim()} onClick={() => suggest({ draft: text, note: note.trim() })} className="flex-none">Write it</Btn>
        </div>
        {empty && <p className="text-xs text-gray-700">The AI had no version that passed the fact checks. Edit the text yourself.</p>}
      </div>
      {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
    </div>
  )
}
