'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { PassedNote } from '@/components/app/PassBox'
import { errorMessage } from '@/lib/app/client'
import type { PassResult } from '@/lib/app/inbox'
import { expectedPrice } from '@/lib/app/projectLink'
import {
  askAgents, askLate, askTotals, boardApi, byOldestAsk, givenFromBoard, needLine, reachedShort, waitedText,
  type BoardCard, type OwnerAsk,
} from '@/lib/app/leadBoard'

/**
 * Agents asked (owner, 6 Dec 2026: "Studio only shows how many leads each agent asked for, not which"): every open ask on the
 * board, one card per lead with the agents who want it, oldest unanswered first, and Give / Decline on each ask. An ask unanswered
 * past two hours shows in red, because an agent left waiting for days stops asking. Under it, the leads already given from the
 * board, with whether anyone has reached the buyer since. It shows every date: the date range on the board does not apply.
 */
export function AgentAsks({ items, all, now, onChange }: { items: BoardCard[]; all: BoardCard[]; now: number; onChange: () => void }) {
  const [agent, setAgent] = useState<string | null>(null)
  const [given, setGiven] = useState<PassResult | null>(null)
  const agents = askAgents(items)
  const shown = byOldestAsk(agent ? items.filter((c) => c.asks?.some((a) => a.agent_id === agent)) : items)
  const t = askTotals(items)
  const handed = givenFromBoard(all)
  const late = t.oldest ? askLate(t.oldest, now) : false

  return (
    <div className="space-y-4 lg:space-y-5">
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4 lg:gap-3">
        <Tile label="Asks waiting for you" value={t.open} tone={t.open ? 'violet' : 'plain'}
          sub={t.leads ? `on ${t.leads} lead${t.leads === 1 ? '' : 's'}` : 'Nothing to answer'} />
        <Tile label="Oldest unanswered" value={t.oldest ? waitedText(t.oldest, now) : '—'} tone={late ? 'red' : 'plain'}
          sub={late ? 'Past 2 hours: answer it today' : 'Answer within 2 working hours'} />
        <Tile label="Agents asking" value={agents.length} tone="plain" sub={agents[0] ? `Most: ${agents[0].name} (${agents[0].count})` : 'No agent has asked yet'} />
        <Tile label="Given from the board" value={handed.length} tone="plain"
          sub={`${handed.filter((c) => !reachedOk(c, now)).length} not reached by a person yet`} />
      </div>

      {given && (
        <div className="space-y-2">
          <PassedNote r={given} />
          <button type="button" onClick={() => setGiven(null)} className="min-h-[36px] text-sm font-semibold text-gray-700 underline">Close</button>
        </div>
      )}

      {agents.length > 1 && (
        <div role="group" aria-label="Agent" className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1 lg:mx-0 lg:flex-wrap lg:px-0">
          {[{ agent_id: null as string | null, name: 'All agents', count: t.open }, ...agents].map((a) => (
            <button key={a.agent_id ?? 'all'} type="button" aria-pressed={agent === a.agent_id} onClick={() => setAgent(a.agent_id)}
              className={`flex min-h-[40px] shrink-0 items-center gap-2 whitespace-nowrap rounded-full border pl-1.5 pr-3 text-sm font-semibold ${agent === a.agent_id ? 'border-violet-700 bg-violet-700 text-white' : 'border-gray-300 bg-white text-gray-800'}`}>
              {a.agent_id ? <Avatar name={a.name} small inverted={agent === a.agent_id} /> : <span className="w-1" />}
              {a.name}<span className={agent === a.agent_id ? 'text-white/80' : 'text-gray-500'}>{a.count}</span>
            </button>
          ))}
        </div>
      )}

      {shown.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-gray-300 bg-white p-6 text-center">
          <p className="font-semibold text-gray-900">No agent is waiting on you</p>
          <p className="mt-1 text-sm text-gray-600">When an agent asks for a lead on the board, it shows here with Give and Decline.</p>
        </div>
      ) : (
        <ul className="grid gap-3 xl:grid-cols-2">
          {shown.map((c) => (
            <LeadAsks key={c.ref} c={c} now={now} only={agent} onGiven={(r) => { setGiven(r); onChange() }} onChange={onChange} />
          ))}
        </ul>
      )}

      <Handed items={handed} now={now} />
    </div>
  )
}

function reachedOk(c: BoardCard, now: number): boolean {
  return reachedShort(c.reached, now)?.tone === 'ok'
}

function Tile({ label, value, sub, tone }: { label: string; value: React.ReactNode; sub: string; tone: 'violet' | 'red' | 'plain' }) {
  const ring = tone === 'violet' ? 'border-violet-200' : tone === 'red' ? 'border-red-200' : 'border-gray-200'
  const head = tone === 'violet' ? 'text-violet-800' : tone === 'red' ? 'text-red-700' : 'text-gray-700'
  return (
    <div className={`flex flex-col gap-1 rounded-2xl border bg-white p-3 lg:px-[18px] lg:py-4 ${ring}`}>
      <span className={`text-xs font-semibold ${head}`}>{label}</span>
      <span className={`text-3xl font-bold ${tone === 'red' ? 'text-red-700' : 'text-gray-900'}`}>{value}</span>
      <span className="text-xs text-gray-600">{sub}</span>
    </div>
  )
}

function Avatar({ name, small = false, inverted = false }: { name: string; small?: boolean; inverted?: boolean }) {
  const letters = name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]!.toUpperCase()).join('')
  return (
    <span aria-hidden className={`inline-flex shrink-0 items-center justify-center rounded-full font-bold ${small ? 'h-7 w-7 text-[11px]' : 'h-10 w-10 text-sm'} ${inverted ? 'bg-white/20 text-white' : 'bg-violet-100 text-violet-800'}`}>
      {letters || '?'}
    </span>
  )
}

function Temp({ t }: { t: BoardCard['temperature'] }) {
  const cls = t === 'hot' ? 'bg-orange-100 text-orange-800' : t === 'warm' ? 'bg-amber-100 text-amber-800' : 'bg-gray-100 text-gray-700'
  return <span className={`shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${cls}`}>{t === 'hot' ? 'Hot' : t === 'warm' ? 'Warm' : 'Cold'}</span>
}

/** One lead and the agents who asked for it. Giving it to one closes the others' asks (they are told). */
function LeadAsks({ c, now, only, onGiven, onChange }: { c: BoardCard; now: number; only: string | null; onGiven: (r: PassResult) => void; onChange: () => void }) {
  const asks = c.asks ?? []
  const detail = [c.budget ?? expectedPrice(c.project_price, c.bhk), c.came_from, c.came_in && `came in ${c.came_in}`].filter(Boolean).join(' · ')
  const reached = reachedShort(c.reached, now)
  return (
    <li className="overflow-hidden rounded-2xl border border-gray-200 bg-white">
      <div className="space-y-1.5 border-b border-gray-100 p-4">
        <div className="flex items-start justify-between gap-3">
          <p className="flex min-w-0 items-center gap-2">
            <Temp t={c.temperature} />
            <span className="break-words text-base font-semibold text-gray-900">{needLine(c)}</span>
          </p>
          {c.lead_id && (
            <Link href={`/studio/leads/${c.lead_id}`} className="shrink-0 text-sm font-semibold text-blue-700 underline">Open lead</Link>
          )}
        </div>
        {detail && <p className="text-[13px] text-gray-600">{detail}</p>}
        <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
          {c.holder ? <span className="text-gray-700">Now with {c.holder}</span> : <span className="font-semibold text-orange-800">Still ours, unassigned</span>}
          {reached && <span className={`font-semibold ${reached.tone === 'ok' ? 'text-green-700' : 'text-red-700'}`}>{reached.text}</span>}
        </p>
        {c.project_url && <a href={c.project_url} target="_blank" rel="noopener noreferrer" className="block truncate text-xs text-blue-700 underline">{c.project_url.replace(/^https?:\/\//, '')}</a>}
      </div>
      <div className="bg-violet-50/40 px-4 pt-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-violet-800">
          {asks.length} agent{asks.length === 1 ? '' : 's'} asked
        </p>
      </div>
      <ul className="divide-y divide-violet-100 bg-violet-50/40">
        {asks.map((a) => (
          <AskRow key={a.agent_id} c={c} a={a} now={now} dim={!!only && only !== a.agent_id} onGiven={onGiven} onChange={onChange} />
        ))}
      </ul>
    </li>
  )
}

function AskRow({ c, a, now, dim, onGiven, onChange }: { c: BoardCard; a: OwnerAsk; now: number; dim: boolean; onGiven: (r: PassResult) => void; onChange: () => void }) {
  const [confirm, setConfirm] = useState<'give' | 'decline' | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const late = askLate(a.at, now)
  const others = (c.asks?.length ?? 1) - 1

  async function act() {
    if (!confirm) return
    setBusy(true)
    setError(null)
    try {
      if (confirm === 'give') onGiven(await boardApi.give(c.ref, a.agent_id))
      else { await boardApi.decline(c.ref, a.agent_id); onChange() }
      setConfirm(null)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <li className={`space-y-2.5 px-4 py-3 ${dim ? 'opacity-50' : ''}`}>
      <div className="flex items-start gap-3">
        <Avatar name={a.agent_name} />
        <div className="min-w-0 flex-1">
          <p className="font-semibold text-gray-900">{a.agent_name}</p>
          <p className={`text-xs ${late ? 'font-semibold text-red-700' : 'text-gray-600'}`}>
            Asked {waitedText(a.at, now)} ago{late ? ', no answer yet' : ''}
          </p>
        </div>
        {!confirm && (
          <div className="flex shrink-0 gap-2">
            <button type="button" onClick={() => { setError(null); setConfirm('decline') }}
              className="min-h-[40px] rounded-xl border border-gray-300 bg-white px-3 text-sm font-medium text-gray-800">Decline</button>
            <button type="button" onClick={() => { setError(null); setConfirm('give') }}
              className="min-h-[40px] rounded-xl bg-blue-700 px-4 text-sm font-semibold text-white">Give</button>
          </div>
        )}
      </div>
      {a.note && <p className="ml-[52px] rounded-xl border border-violet-100 bg-white px-3 py-2 text-sm text-gray-800">“{a.note}”</p>}
      {confirm && (
        <div className={`ml-[52px] space-y-2 rounded-xl border p-3 ${confirm === 'give' ? 'border-blue-200 bg-blue-50' : 'border-gray-200 bg-white'}`}>
          <p className="text-sm text-gray-900">
            {confirm === 'give'
              ? <>Give this lead to <b>{a.agent_name}</b>? The buyer’s name, number and chats go to them on WhatsApp.{others > 0 ? ` The ${others === 1 ? 'other agent who asked is' : `${others} other agents who asked are`} told it went elsewhere.` : ''}</>
              : <>Decline <b>{a.agent_name}</b>’s ask? They get a note that this lead is not coming to them. The lead stays on the board.</>}
          </p>
          <div className="flex gap-2">
            <button type="button" disabled={busy} onClick={act}
              className={`min-h-[40px] flex-1 rounded-xl px-4 text-sm font-semibold disabled:opacity-60 ${confirm === 'give' ? 'bg-blue-700 text-white' : 'bg-gray-900 text-white'}`}>
              {busy ? 'Saving…' : confirm === 'give' ? `Give to ${a.agent_name}` : 'Decline'}
            </button>
            <button type="button" disabled={busy} onClick={() => { setConfirm(null); setError(null) }}
              className="min-h-[40px] rounded-xl border border-gray-300 bg-white px-4 text-sm font-medium text-gray-800">Cancel</button>
          </div>
          {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
        </div>
      )}
    </li>
  )
}

/** Leads given out from the board: to whom, when, and whether a person reached the buyer since (red when nobody has). */
function Handed({ items, now }: { items: BoardCard[]; now: number }) {
  if (!items.length) return null
  return (
    <section aria-label="Given from the board" className="space-y-2">
      <h2 className="pt-2 text-sm font-semibold text-gray-800">Given from the board</h2>
      <ul className="divide-y divide-gray-100 overflow-hidden rounded-2xl border border-gray-200 bg-white">
        {items.map((c) => {
          const r = reachedShort(c.reached, now)
          return (
            <li key={c.ref} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3">
              <div className="min-w-0 flex-1">
                <p className="flex items-center gap-2"><Temp t={c.temperature} /><span className="font-semibold text-gray-900">{needLine(c)}</span></p>
                <p className="mt-0.5 text-[13px] text-gray-600">
                  To <b className="font-semibold text-gray-800">{c.passed?.to ?? c.holder ?? 'an agent'}</b>
                  {c.passed?.at ? ` ${waitedText(c.passed.at, now)} ago` : ''}{c.came_in ? ` · came in ${c.came_in}` : ''}
                </p>
              </div>
              {r && (
                <span className={`rounded-full px-2.5 py-1 text-xs font-semibold ${r.tone === 'ok' ? 'bg-green-100 text-green-800' : 'bg-red-100 text-red-800'}`}>
                  {r.tone === 'ok' ? r.text : r.text === 'Nobody yet' ? 'Not contacted yet' : `Not contacted · ${r.text.toLowerCase()}`}
                </span>
              )}
              {c.lead_id && <Link href={`/studio/leads/${c.lead_id}`} className="text-sm font-semibold text-blue-700 underline">Open</Link>}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
