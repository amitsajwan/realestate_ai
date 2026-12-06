'use client'
import Link from 'next/link'
import React, { useEffect, useMemo, useRef, useState } from 'react'
import { AgentTimes, DeskStrip } from '@/components/app/ActNow'
import { OwnerLeadBoard } from '@/components/app/OwnerLeadBoard'
import { deskApi, type DeskOverview } from '@/lib/app/leadDesk'
import { PassedNote } from '@/components/app/PassBox'
import { Btn, ErrorBox, PageTitle, Spinner, TempChip, inputCls } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import type { PassResult } from '@/lib/app/inbox'
import { BOARD_PATH, activityLine, areaCounts, bhkOptions, boardApi, type BoardDemand, type BoardLock, type BoardScope, boardTitle, filterCards, shareText, type BoardCard } from '@/lib/app/leadBoard'
import { useAsync } from '@/lib/app/useAsync'

/**
 * Lead board (owner, 2026-10-31; all of Pune, 2026-11-27): our open buyer leads without the buyer's name or number, for every
 * MahaRERA-verified agent in Pune. An agent asks for the ones they can serve, free (offers are off: nobody pays for a higher
 * place); the owner gives each lead to one agent, and only then do the name and number reach them. "Fits you" keeps the cards
 * with a reason they fit the agent (a listing in the project or area, an area they cover); "All Pune" shows every card.
 * The owner sends this page's link to agents on WhatsApp; the page is live (owner: "a realtime page for leads, not a WhatsApp
 * message only"): it reads the board again every LIVE_MS while open, and marks leads that came in since the viewer last looked.
 */
const LIVE_MS = 30_000

/** The response clock on the owner's board (spec, 6 Dec 2026): a red strip while any lead is past its time (it opens Act now), and
 *  each agent's time to first contact over the last 7 days. */
function OwnerDesk() {
  const [view, setView] = useState<DeskOverview | null>(null)
  useEffect(() => {
    const load = () => { deskApi.overview().then(setView, () => undefined) }
    load()
    const id = setInterval(load, LIVE_MS)
    return () => clearInterval(id)
  }, [])
  return (
    <div className="space-y-3">
      <DeskStrip view={view} />
      <details className="rounded-2xl">
        <summary className="min-h-[44px] cursor-pointer py-2 text-sm font-semibold text-gray-800">Response times by agent</summary>
        <AgentTimes view={view} />
      </details>
    </div>
  )
}
const SEEN_KEY = 'lead_board_seen'

function readSeen(): number {
  try { return Number(window.localStorage.getItem(SEEN_KEY)) || 0 } catch { return 0 }
}

function writeSeen(at: number) {
  try { window.localStorage.setItem(SEEN_KEY, String(at)) } catch { /* private window: no New marks next time */ }
}

export default function LeadBoardPage() {
  const [asAgent, setAsAgent] = useState(false)
  const { data, error, loading, reload } = useAsync(() => boardApi.get(asAgent), [asAgent])
  const [area, setArea] = useState<string | null>(null)
  const [bhk, setBhk] = useState<string | null>(null)
  const [scope, setScope] = useState<BoardScope | null>(null)
  const [updated, setUpdated] = useState<Date | null>(null)
  const [, tick] = useState(0)
  const seen = useRef<number | null>(null)
  if (seen.current === null && typeof window !== 'undefined') seen.current = readSeen()

  useEffect(() => {
    if (data) setUpdated(new Date())
  }, [data])
  useEffect(() => {
    const id = setInterval(() => {
      if (document.visibilityState === 'visible') reload()
      tick((n) => n + 1)
    }, LIVE_MS)
    const back = () => { if (document.visibilityState === 'visible') reload() }
    document.addEventListener('visibilitychange', back)
    writeSeen(Date.now())
    return () => { clearInterval(id); document.removeEventListener('visibilitychange', back) }
  }, [reload])
  const isNew = (c: BoardCard) => !!seen.current && Date.parse(c.created_at.endsWith('Z') ? c.created_at : `${c.created_at}Z`) > seen.current
  // lead counts per area, busiest first (owner, 2026-10-31: "show numbers against areas")
  const areas = useMemo(() => areaCounts(data?.items ?? []), [data])
  const bhks = useMemo(() => bhkOptions(data?.items ?? []), [data])
  const agentView = !!data && !data.owner && !data.preview
  const fitting = (data?.items ?? []).filter((c) => c.fit?.length).length
  // an agent opens on "Fits you" when anything fits them, else on "All Pune"; the owner always sees all
  const shownScope: BoardScope = !agentView ? 'all' : scope ?? (fitting ? 'fits' : 'all')
  const items = filterCards((data?.items ?? []).map((c) => ({ ...c, fit: c.fit ?? [] })), shownScope, area, bhk)

  if (data?.locked) return <div className="mx-auto max-w-md"><Locked lock={data.locked} /></div>

  // the owner's own board: who is waiting on us and what we promised (owner's design, 5 Dec 2026); "View as an agent" and every
  // agent keep the cards below
  if (data?.owner && !asAgent) {
    return (
      <div className="space-y-4">
        {error && <ErrorBox message={error} onRetry={reload} />}
        <OwnerDesk />
        <OwnerLeadBoard items={data.items} totals={data.totals} onChange={reload} onViewAsAgent={() => setAsAgent(true)} />
        <div className="mx-auto max-w-md space-y-4 lg:mx-0">
        <details className="rounded-2xl">
          <summary className="min-h-[44px] cursor-pointer py-2 text-sm font-semibold text-gray-800">Send this board to agents</summary>
          <ShareBox items={data.items} />
        </details>
        </div>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-md space-y-4">
      <PageTitle action={updated && <span className="flex items-center gap-1.5 text-xs font-semibold text-green-700"><span className="h-2 w-2 animate-pulse rounded-full bg-green-600" />Live · {timeAgo(updated.toISOString())}</span>}>Lead board</PageTitle>
      <p className="text-sm text-gray-700">
        Every buyer in Pune who asked {data?.owner ? 'us' : 'Avasetu'} about a home, newest first. Their name and number stay
        hidden: {data?.owner ? 'verified agents ask for a lead, free, and you give it to one of them.' : 'ask for the ones you can serve, free. When a lead is given to you it comes to your Leads with the full details.'}
      </p>
      {agentView && (
        <p className="inline-flex items-center gap-1.5 rounded-full bg-[#F0B13B] px-3 py-1 text-xs font-bold text-[#102340]">
          <svg width="12" height="12" viewBox="0 0 20 20" aria-hidden="true"><path d="M5 10.5l3.5 3.5L15 7" stroke="currentColor" strokeWidth="2.6" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
          MahaRERA verified
        </p>
      )}
      <button type="button" onClick={() => setAsAgent((v) => !v)}
        className={`min-h-[44px] w-full rounded-xl border px-4 text-sm font-semibold ${asAgent ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-800'}`}>
        {asAgent ? 'Viewing as an agent · back to my view' : 'View as an agent'}
      </button>
      {asAgent && <p className="rounded-xl bg-sky-50 p-3 text-sm text-sky-900">This is the board exactly as another agent sees it. Buttons are off here.</p>}
      {data?.demand && <DemandStrip d={data.demand} />}
      {data?.owner && <ShareBox items={data.items} />}
      {agentView && (
        <div className="flex gap-2" role="group" aria-label="Which buyers">
          {([['fits', `Fits you · ${fitting}`], ['all', `All Pune · ${data?.items.length ?? 0}`]] as const).map(([k, label]) => (
            <button key={k} type="button" aria-pressed={shownScope === k} onClick={() => setScope(k)}
              className={`min-h-[44px] flex-1 rounded-full border px-3 text-sm font-semibold ${shownScope === k ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-800'}`}>
              {label}
            </button>
          ))}
        </div>
      )}
      {areas.length > 1 && (
        <div className="-mx-1 flex flex-wrap gap-2" role="group" aria-label="Area">
          {[{ area: null as string | null, count: data?.items.length ?? 0 }, ...areas].map(({ area: a, count }) => (
            <button key={a ?? 'all'} type="button" onClick={() => setArea(a)}
              className={`min-h-[40px] rounded-full border px-3 text-sm font-semibold ${area === a ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-800'}`}>
              {a ?? 'All areas'} <span className={area === a ? 'text-white/80' : 'text-gray-500'}>{count}</span>
            </button>
          ))}
        </div>
      )}
      {bhks.length > 1 && (
        <div className="-mx-1 flex flex-wrap gap-2" role="group" aria-label="BHK">
          {[null, ...bhks].map((b) => (
            <button key={b ?? 'any'} type="button" aria-pressed={bhk === b} onClick={() => setBhk(b)}
              className={`min-h-[40px] rounded-full border px-3 text-sm font-semibold ${bhk === b ? 'border-[#0f2340] bg-[#0f2340] text-white' : 'border-gray-300 bg-white text-gray-800'}`}>
              {b ?? 'Any BHK'}
            </button>
          ))}
        </div>
      )}
      {loading && !data && <Spinner />}
      {error && <ErrorBox message={error} onRetry={reload} />}
      {data && items.length === 0 && (
        <p className="rounded-2xl bg-gray-50 p-4 text-sm text-gray-700">
          {data.items.length === 0 ? 'No open leads right now. New ones come up here as buyers ask.'
            : shownScope === 'fits' ? 'Nothing here fits your listings or areas yet. Try All Pune.' : 'No lead matches these filters.'}
        </p>
      )}
      <ul className="space-y-3">
        {items.map((c) => <BoardRow key={c.ref} card={c} owner={data!.owner} preview={!!data!.preview} fresh={isNew(c)} onChange={reload} />)}
      </ul>
    </div>
  )
}

/** An agent whose MahaRERA agent number is not verified yet: why, and what to do. */
function Locked({ lock }: { lock: BoardLock }) {
  return (
    <div className="space-y-4">
      <PageTitle>Lead board</PageTitle>
      <section aria-label="MahaRERA check" className={`space-y-2 rounded-2xl border p-4 ${lock.status === 'rejected' ? 'border-red-200 bg-red-50' : 'border-amber-200 bg-amber-50'}`}>
        <p className="font-semibold text-gray-900">{lock.status === 'rejected' ? 'Your MahaRERA number did not match' : 'Only MahaRERA-verified agents see the board'}</p>
        <p className="text-sm text-gray-800">{lock.reason}</p>
        <Link href="/studio/profile" className="inline-flex min-h-[44px] items-center text-sm font-semibold text-blue-700 underline">Open my profile</Link>
      </section>
    </div>
  )
}

const SENT_KEY = 'lead_board_sent'

function readSent(): Record<string, number> {
  try { return JSON.parse(window.localStorage.getItem(SENT_KEY) || '{}') } catch { return {} }
}

/**
 * Owner: send the board from your own WhatsApp (owner, 2026-10-31: "how will I get the agent list; there should be a button to
 * select agents"). Pick agents (the ones with no listings are picked first), then tap Send by each: WhatsApp opens with the
 * message typed and their name in it. One tap per agent, since WhatsApp opens one chat at a time. Sent ones are ticked on this
 * device for a day.
 */
function ShareBox({ items }: { items: BoardCard[] }) {
  const { data: agents, error } = useAsync(() => boardApi.agents(), [])
  const [picked, setPicked] = useState<Set<string> | null>(null)
  const [sent, setSent] = useState<Record<string, number>>({})
  const [copied, setCopied] = useState(false)
  useEffect(() => setSent(readSent()), [])
  useEffect(() => {
    if (agents && picked === null) setPicked(new Set(agents.filter((a) => a.listings === 0).map((a) => a.agent_id)))
  }, [agents, picked])
  const url = typeof window !== 'undefined' ? `${window.location.origin}${BOARD_PATH}` : BOARD_PATH
  const fresh = (id: string) => !!sent[id] && Date.now() - sent[id] < 86_400_000

  function toggle(id: string) {
    setPicked((p) => {
      const n = new Set(p ?? [])
      if (n.has(id)) n.delete(id)
      else n.add(id)
      return n
    })
  }
  function markSent(id: string) {
    const next = { ...readSent(), [id]: Date.now() }
    try { window.localStorage.setItem(SENT_KEY, JSON.stringify(next)) } catch { /* private window: no ticks */ }
    setSent(next)
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(url)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }
  const chosen = (agents ?? []).filter((a) => picked?.has(a.agent_id))
  return (
    <section aria-label="Send to agents" className="space-y-3 rounded-2xl border border-green-200 bg-green-50 p-3">
      <div>
        <p className="text-sm font-semibold text-green-900">Send this board to agents from your WhatsApp</p>
        <p className="text-xs text-green-900">Pick the agents, then tap Send by each one. WhatsApp opens with the message typed; press send there.</p>
      </div>
      {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
      {!agents && !error && <Spinner />}
      {agents && (
        <ul className="space-y-1">
          {agents.map((a) => (
            <li key={a.agent_id}>
              <label className="flex min-h-[44px] items-center gap-3 rounded-lg bg-white px-3 text-sm text-gray-900">
                <input type="checkbox" checked={!!picked?.has(a.agent_id)} onChange={() => toggle(a.agent_id)} />
                <span className="min-w-0 flex-1 truncate font-semibold">{a.name}</span>
                <span className="shrink-0 text-xs text-gray-500">{a.listings ? `${a.listings} listings` : 'no listings'}{a.asked ? ` · asked ${a.asked}` : ''}</span>
              </label>
            </li>
          ))}
        </ul>
      )}
      {chosen.length > 0 && (
        <div className="space-y-2">
          <p className="text-xs font-semibold text-green-900">{chosen.filter((a) => fresh(a.agent_id)).length} of {chosen.length} sent</p>
          {chosen.map((a) => (
            <a key={a.agent_id} href={`https://wa.me/${a.whatsapp}?text=${encodeURIComponent(shareText(items, url, a.first_name))}`}
              target="_blank" rel="noreferrer" onClick={() => markSent(a.agent_id)}
              className={`flex min-h-[48px] items-center justify-center rounded-xl px-4 font-semibold ${fresh(a.agent_id) ? 'border border-green-600 text-green-700' : 'bg-green-600 text-white'}`}>
              {fresh(a.agent_id) ? `✓ Sent to ${a.name} · send again` : `Send to ${a.name}`}
            </a>
          ))}
        </div>
      )}
      <Btn variant="secondary" onClick={copy}>{copied ? 'Link copied' : 'Copy the board link'}</Btn>
    </section>
  )
}

/** The last week on our pages, as it happened: people reading, enquiries, new leads, and the most-read areas. */
function DemandStrip({ d }: { d: BoardDemand }) {
  const stats = [[d.visitors, 'people read our pages'], [d.enquiries, 'enquiries'], [d.new_leads, 'new leads']] as const
  return (
    <section aria-label={`Last ${d.days} days`} className="space-y-2 rounded-2xl border border-gray-200 bg-white p-3">
      <p className="text-xs font-bold uppercase tracking-wide text-gray-500">Last {d.days} days</p>
      <div className="grid grid-cols-3 gap-2 text-center">
        {stats.map(([n, label]) => (
          <div key={label} className="rounded-xl bg-gray-50 px-1 py-2">
            <p className="text-xl font-bold text-gray-900">{n.toLocaleString('en-IN')}</p>
            <p className="text-xs text-gray-600">{label}</p>
          </div>
        ))}
      </div>
      {d.areas.length > 0 && (
        <div>
          <p className="text-xs font-semibold text-gray-700">Most read areas</p>
          <ul className="mt-1 space-y-0.5 text-sm text-gray-800">
            {d.areas.map((a) => (
              <li key={a.area} className="flex justify-between gap-2">
                <span>{a.area}</span>
                <span className="text-xs text-gray-500">{a.readers} reading{a.enquiries ? ` · ${a.enquiries} enquir${a.enquiries === 1 ? 'y' : 'ies'}` : ''}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

function Chip({ children }: { children: React.ReactNode }) {
  return <span className="rounded-full bg-gray-100 px-2.5 py-1 text-xs font-semibold text-gray-800">{children}</span>
}

function BoardRow({ card: c, owner, preview, fresh, onChange }: { card: BoardCard; owner: boolean; preview: boolean; fresh: boolean; onChange: () => void }) {
  const facts = [c.bhk, c.budget, c.when && `Buying: ${c.when}`, c.paying, c.wants].filter(Boolean) as string[]
  return (
    <li className={`space-y-3 rounded-2xl border bg-white p-4 ${fresh ? 'border-green-500' : 'border-gray-200'}`}>
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          {fresh && <p className="text-xs font-bold uppercase tracking-wide text-green-700">New</p>}
          {c.contact_only && <p className="text-xs font-bold uppercase tracking-wide text-gray-500">Contact only: nothing known of what they want yet</p>}
          <h2 className="break-words font-semibold text-gray-900">{boardTitle(c)}</h2>
          {c.project && c.areas.length > 0 && <p className="text-sm text-gray-600">{c.areas.join(', ')}</p>}
        </div>
        <TempChip temperature={c.temperature} />
      </div>
      {facts.length > 0 && <div className="flex flex-wrap gap-1.5">{facts.map((f) => <Chip key={f}>{f}</Chip>)}</div>}
      {c.genuine === 'called' && <p className="rounded-lg bg-green-50 px-2 py-1 text-xs font-semibold text-green-800">Spoke with us on the phone</p>}
      {c.genuine === 'replied' && <p className="rounded-lg bg-green-50 px-2 py-1 text-xs font-semibold text-green-800">Replied on WhatsApp</p>}
      <ul className="space-y-0.5 text-sm text-gray-700">
        {c.signals.map((s) => <li key={s}>✓ {s}</li>)}
      </ul>
      <Looked card={c} />
      {c.waiting && !c.given && <p data-testid="board-waiting" className="rounded-lg bg-red-50 px-2 py-1 text-xs font-semibold text-red-800">{c.waiting}</p>}
      {c.given && <p className="rounded-lg bg-gray-900 px-2 py-1.5 text-xs font-semibold text-white">{c.given}</p>}
      {c.caution && <p className="rounded-lg bg-amber-50 px-2 py-1 text-xs font-semibold text-amber-800">⚠ {c.caution}</p>}
      {(c.fit ?? []).length > 0 && <p className="rounded-lg bg-[#FFF1CC] px-2 py-1 text-xs font-semibold text-[#6b4a00]">Fits you: {c.fit.join(' · ')}</p>}
      <p className="text-xs text-gray-500">{c.age} · from {c.came_from} · active {timeAgo(c.last_active_at)}{c.asked ? ` · ${c.asked} agent${c.asked === 1 ? '' : 's'} asked` : ''}</p>
      {preview || c.given ? <Btn disabled>{c.given ? 'Taken' : 'Ask for this lead'}</Btn> : owner ? <OwnerAsks card={c} onChange={onChange} /> : <AskBox card={c} onChange={onChange} />}
    </li>
  )
}

/** What they looked at on the site: visits, reading time, device and city, then the pages in order with minutes read. */
function Looked({ card: c }: { card: BoardCard }) {
  const a = c.activity
  if (!a || (!a.pages.length && !a.visits)) return null
  const line = activityLine(a)
  return (
    <details className="rounded-xl bg-gray-50 p-3 text-sm" open={a.pages.length <= 4}>
      <summary className="cursor-pointer font-semibold text-gray-800">
        What they looked at{a.page_count ? ` (${a.page_count} page${a.page_count === 1 ? '' : 's'})` : ''}
      </summary>
      {line && <p className="mt-1 text-xs text-gray-600">{line}</p>}
      <ol className="mt-2 space-y-0.5 text-gray-800">
        {a.pages.map((p) => (
          <li key={p.label} className="flex justify-between gap-2">
            <span className="min-w-0 break-words">{p.label}</span>
            {p.minutes > 0 && <span className="shrink-0 text-xs text-gray-500">{p.minutes} min</span>}
          </li>
        ))}
      </ol>
      {a.more_pages > 0 && <p className="mt-1 text-xs text-gray-500">and {a.more_pages} more</p>}
    </details>
  )
}

function AskBox({ card: c, onChange }: { card: BoardCard; onChange: () => void }) {
  const [open, setOpen] = useState(false)
  const [note, setNote] = useState(c.mine?.note ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function run(fn: () => Promise<unknown>) {
    setBusy(true)
    setError(null)
    try {
      await fn()
      setOpen(false)
      onChange()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return c.mine ? (
      <div className="space-y-2 rounded-xl bg-sky-50 p-3 text-sm text-sky-900">
        <p className="font-semibold">You asked {timeAgo(c.mine.at)}</p>
        <p>We will tell you here and on WhatsApp if it is given to you.</p>
        <div className="flex gap-2">
          <Btn variant="secondary" onClick={() => setOpen(true)}>Change</Btn>
          <Btn variant="secondary" disabled={busy} onClick={() => run(() => boardApi.withdraw(c.ref))}>Take back</Btn>
        </div>
        {error && <p role="alert" className="font-semibold text-red-700">{error}</p>}
      </div>
    ) : <Btn onClick={() => setOpen(true)}>Ask for this lead</Btn>
  }
  return (
    <section aria-label="Ask for this lead" className="space-y-3 rounded-xl border border-gray-200 p-3">
      <p className="text-sm text-gray-700">Asking is free. Nobody can pay for a higher place.</p>
      <label className="block space-y-1 text-sm font-semibold text-gray-800">
        <span>Why you (optional)</span>
        <input className={inputCls} maxLength={200} placeholder="e.g. I have 3 resale 2 BHKs there" value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
      <Btn disabled={busy} onClick={() => run(() => boardApi.ask(c.ref, note))}>{busy ? 'Sending...' : 'Ask for this buyer'}</Btn>
      <button type="button" className="min-h-[44px] w-full text-sm font-semibold text-gray-600" onClick={() => setOpen(false)}>Cancel</button>
    </section>
  )
}

function OwnerAsks({ card: c, onChange }: { card: BoardCard; onChange: () => void }) {
  const [busy, setBusy] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<PassResult | null>(null)

  async function remove() {
    if (!window.confirm('Take this lead off the board? Agents will no longer see it.')) return
    setBusy('remove')
    setError(null)
    try {
      await boardApi.remove(c.ref)
      onChange()
    } catch (e) {
      setError(errorMessage(e))
      setBusy(null)
    }
  }

  async function give(agentId: string) {
    setBusy(agentId)
    setError(null)
    try {
      setDone(await boardApi.give(c.ref, agentId))
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }

  if (done) {
    return (
      <div className="space-y-2">
        <PassedNote r={done} />
        <Btn variant="secondary" onClick={onChange}>Done</Btn>
      </div>
    )
  }
  return (
    <div className="space-y-2">
      {c.lead_id && <Link href={`/studio/leads/${c.lead_id}`} className="text-sm font-semibold text-blue-700 underline">Open the lead</Link>}
      {(c.asks ?? []).length === 0 ? <p className="text-sm text-gray-600">No agent has asked yet.</p> : (
        <ul className="space-y-2">
          {c.asks!.map((a) => (
            <li key={a.agent_id} className="space-y-2 rounded-xl bg-gray-50 p-3 text-sm">
              <p><b>{a.agent_name}</b> · {timeAgo(a.at)}</p>
              {a.note && <p className="text-gray-700">“{a.note}”</p>}
              <Btn disabled={!!busy} onClick={() => give(a.agent_id)}>{busy === a.agent_id ? 'Giving...' : `Give to ${a.agent_name}`}</Btn>
            </li>
          ))}
        </ul>
      )}
      {error && <p role="alert" className="text-sm font-semibold text-red-700">{error}</p>}
      <button type="button" disabled={!!busy} onClick={remove} className="min-h-[44px] w-full text-sm font-semibold text-red-700">
        {busy === 'remove' ? 'Removing...' : 'Remove from board (a test, or I keep it)'}
      </button>
    </div>
  )
}
