'use client'
import React, { useState } from 'react'
import { errorMessage } from '@/lib/app/client'
import { timeAgo } from '@/lib/app/format'
import { firstName, teamApi } from '@/lib/app/team'
import { useChair } from '../agents/useIsOwner'
import type { TeamBoxProps } from './AssignBox'

/** On the lead page, for an agent whose lead is with one of their sales people: whether that person sees the buyer's number. The
 *  agent can only show a number they can see themselves; the server refuses the rest (docs/plan/agent-teams.md, decision 4). */
export function TeamNumberBox({ lead, onChanged }: TeamBoxProps) {
  const chair = useChair()
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const who = lead.assigned
  if (!chair?.runs_team || !who) return null
  const name = firstName(who.name, 'your sales person')
  const hiddenFromMe = !!lead.number?.hidden
  const shown = !hiddenFromMe && !!lead.number_shown_to_assigned
  const req = lead.number?.request
  const asked = !shown && req?.status === 'waiting' && req.asked_by === who.id
  const set = async (show: boolean) => {
    setBusy(true)
    setErr(null)
    try {
      onChanged(await teamApi.showNumber(lead.id, show))
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <section aria-label={`The buyer's number for ${name}`} data-testid="team-number-box" className="space-y-2 rounded-2xl border border-gray-200 bg-white p-3">
      <div className="items-center gap-3 [display:flex]">
        <div className="min-w-0 flex-1">
          <p className="break-words font-semibold text-gray-900">{name} {shown ? 'can see' : "can't see"} the number</p>
          <p className="text-sm text-gray-600">{hiddenFromMe
            ? `It is hidden from you too. Ask us for it first, then you can show it to ${name}.`
            : shown ? 'They can call and WhatsApp the buyer.' : `${name} can still message the buyer from Studio.`}</p>
        </div>
        {!hiddenFromMe && (
          <button type="button" disabled={busy} onClick={() => void set(!shown)}
            className={`min-h-[44px] flex-none rounded-xl px-4 text-sm font-semibold ${shown ? 'border border-gray-300 text-gray-700' : 'bg-[#0f2340] text-white disabled:bg-gray-300'}`}>
            {busy ? 'Saving…' : shown ? 'Hide it' : 'Show it'}
          </button>
        )}
      </div>
      {asked && <p className="rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-950">{name} asked for it{req?.asked_at ? ` ${timeAgo(req.asked_at)}` : ''}{req?.note ? `: “${req.note}”` : '.'}</p>}
      {err && <p role="alert" className="text-sm font-semibold text-red-700">{err}</p>}
    </section>
  )
}
