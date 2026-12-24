'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { ConfirmSheet } from '@/components/app/list'
import { Btn, ErrorBox, Field, inputCls, PageTitle, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { displayPhone } from '@/lib/app/format'
import { countOf, firstName, teamApi, type MemberAccess, type TeamPerson } from '@/lib/app/team'
import { useAsync } from '@/lib/app/useAsync'
import { useChair } from '../agents/useIsOwner'
import { SendCode } from './SendCode'

/** Studio > My team (22 Dec 2026, docs/plan/agent-teams.md): an agent's own sales people, added by name and mobile number without
 *  asking us. They need no agent sign-up, website or MahaRERA number. They see all the agent's leads and work the ones assigned to them (owner, 25 Dec 2026). */
export function MyTeamScreen() {
  const chair = useChair()
  const runs = !!chair?.runs_team
  const { data, loading, error, reload } = useAsync(() => (runs ? teamApi.mine() : Promise.resolve(null)), [runs])
  if (!chair) return <Spinner />
  if (!runs) return <NotYours role={chair.role} />
  return (
    <div className="space-y-4 pb-4" data-testid="my-team">
      <PageTitle>My team</PageTitle>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {/* a list that could not be read again keeps the screen: the one-time code on it shows only once */}
      {data ? <Team people={data} onChanged={reload} /> : loading && <Spinner />}
    </div>
  )
}

/** A steady function, so it runs when the code appears and not on every redraw. */
const intoView = (el: HTMLElement | null) => { el?.scrollIntoView?.({ block: 'center' }) }

function Team({ people, onChanged }: { people: TeamPerson[]; onChanged: () => void }) {
  const [access, setAccess] = useState<{ name: string; access: Pick<MemberAccess, 'code' | 'whatsapp_message' | 'whatsapp_url'> } | null>(null)
  const on = people.filter((p) => p.active)
  const off = people.filter((p) => !p.active)
  // right under the form, and brought into view: it shows only once
  const code = access && (
    <div className="space-y-2" key={access.access.code} ref={intoView}>
      <p className="font-semibold text-gray-900">{access.name} can sign in now</p>
      <SendCode access={access.access} />
    </div>
  )
  return (
    <>
      {people.length === 0 && (
        <section className="rounded-2xl bg-white p-4 text-sm text-gray-700">
          <h2 className="mb-1 text-base font-semibold text-gray-900">Nobody in your team yet</h2>
          <p>Add your sales people and give them leads to work. They see all your leads, work the ones you assign to them, and see a buyer&apos;s number only when you show it.</p>
        </section>
      )}
      {on.length > 0 && <People title="Working your leads" people={on} onChanged={onChanged} onAccess={setAccess} />}
      <AddPerson onAdded={(a) => { setAccess(a); onChanged() }} />
      {code}
      {off.length > 0 && <People title="Switched off" people={off} onChanged={onChanged} onAccess={setAccess} />}
    </>
  )
}

type Access = { name: string; access: Pick<MemberAccess, 'code' | 'whatsapp_message' | 'whatsapp_url'> } | null

/** Their one-time code and the message with it, when the server made one. */
function accessOf(name: string, r: Partial<MemberAccess> | null | undefined): Access {
  return r?.code ? { name, access: { code: r.code, whatsapp_message: r.whatsapp_message ?? null, whatsapp_url: r.whatsapp_url ?? null } } : null
}

function AddPerson({ onAdded }: { onAdded: (a: Access) => void }) {
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const digits = phone.replace(/\D/g, '').length
  const add = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const m = await teamApi.addMine(phone.trim(), name.trim())
      const who = m.name || name.trim()
      setMsg({ ok: true, text: `${who} is in your team. They sign in at avasetu.in/join with their mobile number. They see all your leads. To let them work one, open the lead and tap Assign.` })
      setName('')
      setPhone('')
      onAdded(accessOf(who, m))
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) })
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="space-y-2 rounded-2xl bg-white p-4" onSubmit={(e) => { e.preventDefault(); void add() }}>
      <h2 className="font-semibold text-gray-900">Add a sales person</h2>
      <Field label="Their name" htmlFor="mine-name">
        <input id="mine-name" value={name} maxLength={60} autoComplete="off" onChange={(e) => setName(e.target.value)} placeholder="e.g. Rahul Patil" className={inputCls} />
      </Field>
      <Field label="Their mobile number" htmlFor="mine-phone">
        <input id="mine-phone" type="tel" inputMode="tel" autoComplete="off" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="10-digit mobile number" className={inputCls} />
      </Field>
      <Btn type="submit" disabled={busy || digits < 10 || name.trim().length < 2}>{busy ? 'Adding…' : 'Add to my team'}</Btn>
      {msg && <p role={msg.ok ? 'status' : 'alert'} className={`text-sm ${msg.ok ? 'text-green-700' : 'text-red-700'}`}>{msg.text}</p>}
    </form>
  )
}

function People({ title, people, onChanged, onAccess }: { title: string; people: TeamPerson[]; onChanged: () => void; onAccess: (a: Access) => void }) {
  const [asking, setAsking] = useState<TeamPerson | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const turn = async (p: TeamPerson, active: boolean) => {
    setBusy(p.user_id)
    setErr(null)
    try {
      onAccess(accessOf(p.name, await teamApi.setMineActive(p.user_id, active)))
      onChanged()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(null)
      setAsking(null)
    }
  }
  return (
    <section aria-label={title} className="space-y-2">
      <h2 className="px-1 text-sm font-semibold text-gray-600">{title} · {people.length}</h2>
      {err && <p role="alert" className="text-sm font-semibold text-red-700">{err}</p>}
      <ul className="divide-y divide-gray-100 rounded-2xl bg-white">
        {people.map((p) => (
          <li key={p.user_id} className="items-center gap-3 p-4 [display:flex]" data-testid="team-person">
            <div className="min-w-0 flex-1">
              <p className="break-words font-semibold text-gray-900">{p.name || 'No name'}</p>
              <p className="text-sm text-gray-600">{displayPhone(p.phone)}</p>
              {p.active && <p className="text-sm text-gray-600">{p.open_leads ? countOf(p.open_leads, 'open lead') : 'No open leads'}</p>}
            </div>
            <button type="button" disabled={busy !== null} onClick={() => (p.active ? setAsking(p) : void turn(p, true))}
              aria-label={`Switch ${p.active ? 'off' : 'on'} ${p.name || 'this person'}`}
              className={`min-h-[44px] flex-none rounded-xl border px-3 text-sm font-semibold ${p.active ? 'border-gray-300 text-gray-700' : 'border-[#0f2340] text-[#0f2340]'}`}>
              {busy === p.user_id ? 'Saving…' : p.active ? 'Switch off' : 'Switch on'}
            </button>
          </li>
        ))}
      </ul>
      {asking && (
        <ConfirmSheet title={`Switch off ${asking.name || 'this person'}?`} confirmLabel={busy ? 'Switching off…' : 'Switch off'} busy={busy !== null}
          onConfirm={() => void turn(asking, false)} onCancel={() => setAsking(null)}>
          <p>{asking.open_leads > 0
            ? `Their ${countOf(asking.open_leads, 'lead')} ${asking.open_leads === 1 ? 'comes' : 'come'} back to you as not assigned.`
            : 'They have no open leads now.'}</p>
          <p>{firstName(asking.name, 'This person')} will not see your leads any more. You can switch them on again.</p>
        </ConfirmSheet>
      )}
    </section>
  )
}

/** The screen by a link, for someone who has no team of their own to run. */
function NotYours({ role }: { role: string }) {
  return (
    <div className="space-y-3 rounded-2xl bg-white p-5 text-center" data-testid="my-team-shut">
      <h1 className="text-lg font-bold text-gray-900">This screen is not part of your role</h1>
      <p className="text-sm text-gray-600">{role === 'admin' ? 'Agents add their own sales people here. Your team is under Team.' : 'Agents add their own sales people here.'}</p>
      <Link href={role === 'admin' ? '/studio/team' : '/studio'} className="inline-flex min-h-[48px] items-center justify-center rounded-xl bg-[#0f2340] px-5 font-semibold text-white">
        {role === 'admin' ? 'Open Team' : 'Back to Home'}
      </Link>
    </div>
  )
}
