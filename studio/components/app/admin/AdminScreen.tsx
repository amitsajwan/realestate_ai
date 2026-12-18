'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { adminApi, CONTROL_TEXT, setupHints } from '@/lib/app/admin'
import type { AdminControls, AdminOverview, ControlFlag, HealthRow } from '@/lib/app/admin'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { useAsync } from '@/lib/app/useAsync'
import { BRAND_NAME } from '@shared/brand'
import { AddAgentSheet } from '../agents/AddAgentSheet'
import { NavyBtn } from '../agents/InviteRequests'
import { Btn, ErrorBox, Spinner, inputCls } from '../ui'

const NAVY = 'bg-[#102340]'
const GOLD_TEXT = 'text-[#F0B13B]'

function Section({ title, id, children, action }: { title: string; id: string; children: React.ReactNode; action?: React.ReactNode }) {
  return (
    <section aria-labelledby={id} className="space-y-2" data-testid={`admin-${id}`}>
      <div className="flex items-end justify-between">
        <h2 id={id} className="border-b-4 border-[#F0B13B] pb-0.5 text-lg font-extrabold text-[#102340]">{title}</h2>
        {action}
      </div>
      {children}
    </section>
  )
}

/** One count tile; the whole tile links to the screen where the numbers come from. */
function Tile({ href, label, today, week, testId }: { href: string; label: string; today: number; week: number; testId: string }) {
  return (
    <Link href={href} data-testid={testId} className="flex min-h-[92px] flex-col justify-between rounded-2xl border border-gray-200 bg-white p-3 active:bg-gray-50">
      <span className="text-sm font-semibold text-gray-700">{label}</span>
      <span className="text-3xl font-extrabold text-[#102340]">{today}</span>
      <span className="text-xs text-gray-500">{week} in 7 days ›</span>
    </Link>
  )
}

const DOT: Record<HealthRow['status'], string> = { ok: 'bg-green-600', warn: 'bg-amber-500', bad: 'bg-red-600' }
const WORD: Record<HealthRow['status'], string> = { ok: 'OK', warn: 'Check', bad: 'Fix now' }

function HealthItem({ row }: { row: HealthRow }) {
  return (
    <li data-testid="health-row" data-status={row.status} className="flex gap-3 rounded-2xl border border-gray-200 bg-white p-3">
      <span aria-hidden className={`mt-1.5 h-3 w-3 shrink-0 rounded-full ${DOT[row.status]}`} />
      <div className="min-w-0 flex-1">
        <p className="font-semibold text-gray-900">
          {row.label} <span className="sr-only">{WORD[row.status]}</span>
        </p>
        <p className="text-sm text-gray-700">{row.text}</p>
        {row.fix && row.status !== 'ok' && <p className="mt-1 text-xs text-gray-500">Fix: {row.fix}</p>}
        {row.last_run_at && <p className="mt-1 text-xs text-gray-500">Last run {timeAgo(row.last_run_at)}</p>}
      </div>
    </li>
  )
}

const FLAGS: ControlFlag[] = ['posting_paused', 'comments_paused', 'news_paused']

function Controls({ controls, onChange }: { controls: AdminControls; onChange: (c: AdminControls) => void }) {
  const [asking, setAsking] = useState<ControlFlag | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function apply(flag: ControlFlag) {
    setBusy(true)
    setError(null)
    try {
      onChange(await adminApi.setControls({ [flag]: !controls[flag] }))
      setAsking(null)
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="space-y-2">
      {error && <ErrorBox message={error} />}
      <ul className="space-y-2">
        {FLAGS.map((flag) => {
          const on = controls[flag]
          const text = CONTROL_TEXT[flag]
          return (
            <li key={flag} className="rounded-2xl border border-gray-200 bg-white p-3" data-testid={`control-${flag}`}>
              <div className="flex items-center justify-between gap-3">
                <div>
                  <p className="font-semibold text-gray-900">{text.label}</p>
                  <p className={`text-sm ${on ? 'font-semibold text-amber-700' : 'text-gray-600'}`}>{on ? 'Paused' : 'Running'}</p>
                </div>
                <button type="button" role="switch" aria-checked={on} aria-label={text.label} onClick={() => setAsking(flag)} disabled={busy}
                  className={`relative h-8 w-14 shrink-0 rounded-full transition-colors ${on ? 'bg-amber-500' : 'bg-gray-300'}`}>
                  <span className={`absolute top-1 h-6 w-6 rounded-full bg-white shadow transition-all ${on ? 'left-7' : 'left-1'}`} />
                </button>
              </div>
              {asking === flag && (
                <div className="mt-3 space-y-2 rounded-xl bg-amber-50 p-3" data-testid="control-confirm">
                  <p className="text-sm text-amber-900">{on ? text.resume : text.pause}</p>
                  <div className="flex gap-2">
                    <NavyBtn onClick={() => apply(flag)} disabled={busy}>
                      {busy ? 'Saving...' : on ? `Yes, resume ${text.label.replace('Pause ', '')}` : `Yes, ${text.label.toLowerCase()}`}
                    </NavyBtn>
                    <Btn variant="ghost" onClick={() => setAsking(null)} disabled={busy}>Cancel</Btn>
                  </div>
                </div>
              )}
            </li>
          )
        })}
      </ul>
      {controls.updated_at && <p className="text-xs text-gray-500">Last changed {timeAgo(controls.updated_at)}</p>}
    </div>
  )
}

/** "3 agents · 2 still setting up · 1 asked to join": the Agents screen has the rows. */
export function agentsLine(o: AdminOverview): string {
  const n = o.agents.length
  const setting = o.agents.filter((a) => setupHints(a).length > 0).length
  const asked = o.invite_requests.length
  return [n ? `${n} agent${n === 1 ? '' : 's'}` : 'No agents yet', setting ? `${setting} still setting up` : '', asked ? `${asked} asked to join` : '']
    .filter(Boolean).join(' · ')
}

const RANK: Record<HealthRow['status'], number> = { bad: 0, warn: 1, ok: 2 }

/** Problems first, red before amber, and the checks that are fine folded into one line (owner review, 18 Dec 2026: the list mixed
 *  OK lines with problems, so "Fix now" could sit seventh). */
function HealthList({ rows }: { rows: HealthRow[] }) {
  const sorted = [...rows].sort((a, b) => RANK[a.status] - RANK[b.status])
  const problems = sorted.filter((h) => h.status !== 'ok')
  const fine = sorted.filter((h) => h.status === 'ok')
  return (
    <div className="space-y-2">
      {problems.length > 0 && <ul className="space-y-2 lg:grid lg:grid-cols-2 lg:gap-2 lg:space-y-0">{problems.map((h) => <HealthItem key={h.key} row={h} />)}</ul>}
      {fine.length > 0 && (
        <details className="rounded-2xl bg-white p-3 text-sm" open={problems.length === 0}>
          <summary className="cursor-pointer font-semibold text-gray-800" data-testid="health-ok">
            {problems.length ? `${fine.length} more ${fine.length === 1 ? 'check is' : 'checks are'} OK` : 'Everything is OK'}: {fine.map((h) => h.label).join(', ')}
          </summary>
          <ul className="mt-2 space-y-2 lg:grid lg:grid-cols-2 lg:gap-2 lg:space-y-0">{fine.map((h) => <HealthItem key={h.key} row={h} />)}</ul>
        </details>
      )}
    </div>
  )
}

/** Studio > Admin (owner only): the day's numbers, the agents and the site in a line each, and the system's health and switches. */
export function AdminScreen() {
  const { data, error, loading, reload, setData } = useAsync(() => adminApi.overview(), [])
  const [adding, setAdding] = useState(false)

  if (loading && !data) return <Spinner />
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />
  const o = data as AdminOverview
  const t = o.counts.today
  const w = o.counts.week
  const posts = (c: typeof t) => c.posts_published.facebook_page + c.posts_published.instagram

  return (
    <div className="space-y-6 pb-4" data-testid="admin-screen">
      <header className={`rounded-3xl ${NAVY} px-4 pb-5 pt-5 text-white`}>
        <p className={`text-sm font-semibold ${GOLD_TEXT}`}>{BRAND_NAME} Admin</p>
        <h1 className="text-2xl font-extrabold">Your day at a glance</h1>
        <p className="mt-1 text-xs text-white/70">Updated {timeAgo(o.generated_at)} · <button type="button" className="underline" onClick={reload}>{loading ? 'Refreshing...' : 'Refresh'}</button></p>
        <button type="button" onClick={() => setAdding(true)} data-testid="admin-add-agent"
          className="mt-4 flex min-h-[60px] w-full items-center justify-center rounded-2xl bg-[#F0B13B] text-lg font-extrabold text-[#102340] active:opacity-90 lg:w-auto lg:px-10">
          + Add agent
        </button>
      </header>

      {error && <ErrorBox message={error} onRetry={reload} />}

      <Section title="Today" id="today">
        <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
          <Tile testId="tile-leads" href="/studio/leads" label="New leads" today={t.leads} week={w.leads} />
          <Tile testId="tile-interest" href="/studio/results" label="Interest taps" today={t.interest_taps} week={w.interest_taps} />
          <Tile testId="tile-chats" href="/studio/inbox?tab=buyers" label="Chat leads" today={t.chat_leads} week={w.chat_leads} />
          <Tile testId="tile-whatsapp" href="/studio/leads" label="WhatsApp leads" today={t.whatsapp_leads} week={w.whatsapp_leads} />
          <Tile testId="tile-comments" href="/studio/inbox?tab=comments" label="Comments answered" today={t.comments_answered} week={w.comments_answered} />
          <Tile testId="tile-posts" href="/studio/content" label="Posts published" today={posts(t)} week={posts(w)} />
          <Tile testId="tile-news" href="/studio/newsroom" label="News published" today={t.news_published} week={w.news_published} />
        </div>
      </Section>

      {/* What waits for the owner is on Home's To do (posts, join requests) and the Newsroom tab's count; the agents' own rows
          are on Agents; the site's banner, pins and pictures are on Site. Admin keeps the day's numbers and the system
          (2026-11-19: it had grown to eight sections, five screens on a phone). */}
      <Section title="Agents" id="agents">
        <Link href="/studio/agents" data-testid="admin-agents-link"
          className="flex min-h-[56px] items-center justify-between rounded-2xl border border-gray-200 bg-white p-3 active:bg-gray-50">
          <span>{agentsLine(o)}</span><span aria-hidden className="text-xl text-gray-400">›</span>
        </Link>
      </Section>

      <Section title="Site" id="site">
        <Link href="/studio/site" data-testid="admin-site-link"
          className="flex min-h-[56px] items-center justify-between rounded-2xl border border-gray-200 bg-white p-3 active:bg-gray-50">
          <span>Hot projects banner, map pins, floor plans, pictures from above, area photos</span><span aria-hidden className="text-xl text-gray-400">›</span>
        </Link>
      </Section>

      <Section title="Health" id="health">
        <HealthList rows={o.health} />
        <WhatsAppBalance onSaved={reload} />
      </Section>

      <Section title="Controls" id="controls">
        <Controls controls={o.controls} onChange={(c) => { setData({ ...o, controls: c }); reload() }} />
      </Section>

      {adding && <AddAgentSheet onClose={() => setAdding(false)} onCreated={reload} />}
    </div>
  )
}


/** The WhatsApp balance as read in Meta Business Settings > Billing (6 Dec 2026: it went from Rs 40 to 0 with no warning, and login
 *  codes stopped). Meta gives no API for it, so the owner types it in; the Health row counts paid messages since and warns. */
function WhatsAppBalance({ onSaved }: { onSaved: () => void }) {
  const [value, setValue] = React.useState('')
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState<string | null>(null)
  const save = async () => {
    const inr = Number(value)
    if (!Number.isFinite(inr) || inr < 0) return setMsg('Type the balance in rupees, e.g. 84')
    setBusy(true)
    try {
      await adminApi.setWhatsAppBalance(inr)
      setMsg('Saved.')
      setValue('')
      onSaved()
    } catch (e) {
      setMsg(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="mt-3 space-y-2 rounded-2xl border border-gray-200 bg-white p-3" data-testid="wa-balance">
      <label htmlFor="wa-balance" className="block text-sm font-semibold text-gray-900">WhatsApp balance in Meta Billing (Rs)</label>
      <div className="flex gap-2">
        <input id="wa-balance" inputMode="decimal" className={inputCls} value={value} placeholder="e.g. 84" onChange={(e) => setValue(e.target.value)} />
        <Btn block={false} disabled={busy || !value} onClick={save}>Save</Btn>
      </div>
      {msg && <p className="text-sm text-gray-700">{msg}</p>}
    </div>
  )
}
