'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { countOf, firstName, listNames, MY_TEAM_PATH, teamApi, type LeadTeam, type TeamPerson } from '@/lib/app/team'
import { useAsync } from '@/lib/app/useAsync'
import type { LeadDetail } from '@/lib/app/types'
import { useChair } from '../agents/useIsOwner'
import { ErrorBox } from '../ui'

export interface TeamBoxProps {
  lead: LeadDetail & LeadTeam
  /** The lead as the server has it after the change. */
  onChanged: (lead: LeadDetail) => void
}

/** On the lead page, for an agent who runs a team: who works this lead, give it to one of their sales people, or take it back.
 *  The lead stays the agent's; assigning only says who works it (docs/plan/agent-teams.md). */
export function AssignBox({ lead, onChanged }: TeamBoxProps) {
  const chair = useChair()
  const [open, setOpen] = useState(false)
  if (!chair?.runs_team) return null
  const who = lead.assigned
  return (
    <section aria-label="Who has this lead" data-testid="assign-box" className="space-y-3 rounded-2xl border border-gray-200 bg-white p-3">
      <div className="items-center gap-3 [display:flex]">
        <div className="min-w-0 flex-1">
          <p className="break-words font-semibold text-gray-900">{who ? `${who.name} has this lead` : 'You have this lead'}</p>
          <p className="text-sm text-gray-600">{who ? (who.at ? `Given ${timeAgo(who.at)}` : 'In your team') : 'Not assigned'}</p>
        </div>
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="min-h-[44px] flex-none rounded-xl border border-gray-300 px-4 text-sm font-semibold text-[#0f2340]">
          {open ? 'Close' : who ? 'Change' : 'Assign'}
        </button>
      </div>
      {open && <Pick lead={lead} onChanged={(l) => { setOpen(false); onChanged(l) }} />}
    </section>
  )
}

function Pick({ lead, onChanged }: TeamBoxProps) {
  const { data, loading, error, reload } = useAsync(() => teamApi.mine(), [])
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const who = lead.assigned
  const give = async (userId: string | null) => {
    setBusy(userId ?? 'back')
    setErr(null)
    try {
      onChanged(await teamApi.assign(lead.id, userId))
    } catch (e) {
      setErr(errorMessage(e))
      setBusy(null)
    }
  }
  if (error) return <ErrorBox message={error} onRetry={reload} />
  if (!data) return loading ? <p role="status" className="py-2 text-sm text-gray-600">Loading your team…</p> : null
  const people = data.filter((p) => p.active)
  return (
    <div className="space-y-2">
      {people.length === 0 ? (
        <p className="text-sm text-gray-700">You have no sales people in your team yet.{' '}
          <Link href={MY_TEAM_PATH} className="inline-flex min-h-[44px] items-center font-semibold text-blue-700 underline">Add them in My team</Link>
        </p>
      ) : (
        <ul aria-label="Your sales people" className="space-y-2">
          {people.map((p) => <Person key={p.user_id} p={p} has={p.user_id === who?.id} busy={busy} onGive={() => void give(p.user_id)} />)}
        </ul>
      )}
      {who && (
        <button type="button" disabled={busy !== null} onClick={() => void give(null)}
          className="min-h-[44px] w-full rounded-xl border border-gray-300 px-3 text-sm font-semibold text-gray-800">
          {busy === 'back' ? 'Saving…' : `Take it back from ${firstName(who.name)}`}
        </button>
      )}
      {err && <p role="alert" className="text-sm font-semibold text-red-700">{err}</p>}
    </div>
  )
}

function Person({ p, has, busy, onGive }: { p: TeamPerson; has: boolean; busy: string | null; onGive: () => void }) {
  return (
    <li>
      <button type="button" disabled={has || busy !== null} aria-current={has || undefined} onClick={onGive}
        className={`min-h-[52px] w-full items-center gap-3 rounded-xl border px-3 py-2 text-left [display:flex] ${has ? 'border-[#0f2340] bg-[#e7ebf2]' : 'border-gray-200 active:bg-gray-50'}`}>
        <span className="min-w-0 flex-1">
          <span className="block break-words font-semibold text-gray-900">{p.name || 'No name'}</span>
          {!!p.area_names?.length && <span className="block text-sm text-gray-600">{listNames(p.area_names)}</span>}
          <span className="block text-sm text-gray-600">{p.open_leads ? countOf(p.open_leads, 'open lead') : 'No open leads'}</span>
        </span>
        <span className="flex-none text-sm font-semibold text-[#0f2340]">{busy === p.user_id ? 'Saving…' : has ? 'Has it now' : 'Give'}</span>
      </button>
    </li>
  )
}
