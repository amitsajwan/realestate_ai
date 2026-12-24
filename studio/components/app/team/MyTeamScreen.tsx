'use client'
import Link from 'next/link'
import React, { useState } from 'react'
import { ConfirmSheet } from '@/components/app/list'
import { MultiPick, pickedNames, type PickGroup } from '@/components/app/MultiPick'
import { Btn, ErrorBox, Field, inputCls, PageTitle, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { displayPhone } from '@/lib/app/format'
import { countOf, firstName, teamApi, type MemberAccess, type TeamPerson, type TeamPlace } from '@/lib/app/team'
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

/** The places as MultiPick lists them, by zone. */
function groupsOf(places: TeamPlace[]): PickGroup[] {
  const zones = new Map<string, PickGroup>()
  for (const p of places) {
    if (!zones.has(p.zone)) zones.set(p.zone, { name: p.zone, options: [] })
    zones.get(p.zone)!.options.push(p)
  }
  return [...zones.values()]
}

/** The names of these places, a whole zone by its own name, and not a wall of them. */
function namesOf(places: TeamPlace[], keys: string[]): string {
  const names = pickedNames(groupsOf(places), keys)
  return names.length > 5 ? `${names.slice(0, 4).join(', ')} and ${names.length - 4} more` : names.join(', ')
}

/** The agent's own areas to tick (owner, 25 Dec 2026), and the rest of Pune one tap away: they also get buyers from elsewhere. */
function AreasPick({ places, value, onChange }: { places: TeamPlace[]; value: string[]; onChange: (v: string[]) => void }) {
  const [every, setEvery] = useState(false)
  const own = places.some((p) => p.own)
  const shown = every || !own ? places : places.filter((p) => p.own || value.includes(p.key))
  // a zone shown in part must not read as the whole zone
  const groups = groupsOf(shown).map((g) => (g.options.length < places.filter((p) => p.zone === g.name).length ? { ...g, name: `Your areas in ${g.name}` } : g))
  return (
    <div>
      <MultiPick label="Areas they handle" all="None: I give them leads myself" groups={groups} value={value} onChange={onChange} />
      {own && (
        <button type="button" onClick={() => setEvery(!every)} className="min-h-[44px] text-sm font-semibold text-blue-700 underline">
          {every ? 'Show only my areas' : 'Show all Pune areas'}
        </button>
      )}
    </div>
  )
}

/** A steady function, so it runs when the code appears and not on every redraw. */
const intoView = (el: HTMLElement | null) => { el?.scrollIntoView?.({ block: 'center' }) }

function Team({ people, onChanged }: { people: TeamPerson[]; onChanged: () => void }) {
  const [access, setAccess] = useState<{ name: string; access: Pick<MemberAccess, 'code' | 'whatsapp_message' | 'whatsapp_url'> } | null>(null)
  const places = useAsync(() => teamApi.places().catch(() => [] as TeamPlace[]), [])   // an older server has none: the rest still works
  const all = places.data ?? []
  const own = all.filter((p) => p.own).map((p) => p.key)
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
      {own.length > 0 && <p className="px-1 text-sm text-gray-700" data-testid="own-areas">Your areas: <b>{namesOf(all, own)}</b></p>}
      {people.length === 0 && (
        <section className="rounded-2xl bg-white p-4 text-sm text-gray-700">
          <h2 className="mb-1 text-base font-semibold text-gray-900">Nobody in your team yet</h2>
          <p>Add your sales people and pick the areas each one handles: new leads there go to them by themselves. They see all your leads, work the ones that are theirs, and see a buyer&apos;s number only when you show it.</p>
        </section>
      )}
      {on.length > 0 && <People title="Working your leads" people={on} places={all} onChanged={onChanged} onAccess={setAccess} />}
      <AddPerson places={all} onAdded={(a) => { setAccess(a); onChanged() }} />
      {code}
      {off.length > 0 && <People title="Switched off" people={off} places={all} onChanged={onChanged} onAccess={setAccess} />}
    </>
  )
}

type Access = { name: string; access: Pick<MemberAccess, 'code' | 'whatsapp_message' | 'whatsapp_url'> } | null

/** Their one-time code and the message with it, when the server made one. */
function accessOf(name: string, r: Partial<MemberAccess> | null | undefined): Access {
  return r?.code ? { name, access: { code: r.code, whatsapp_message: r.whatsapp_message ?? null, whatsapp_url: r.whatsapp_url ?? null } } : null
}

function AddPerson({ places, onAdded }: { places: TeamPlace[]; onAdded: (a: Access) => void }) {
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [areas, setAreas] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const digits = phone.replace(/\D/g, '').length
  const add = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const m = await teamApi.addMine(phone.trim(), name.trim(), areas.length ? areas : undefined)
      const who = m.name || name.trim()
      setMsg({ ok: true, text: `${who} is in your team. They sign in at avasetu.in/join with their mobile number. ${areas.length ? `New leads in ${namesOf(places, areas)} go to them by themselves.` : 'They see all your leads. To let them work one, open the lead and tap Assign.'}` })
      setName('')
      setPhone('')
      setAreas([])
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
      {places.length > 0 && <AreasPick places={places} value={areas} onChange={setAreas} />}
      <Btn type="submit" disabled={busy || digits < 10 || name.trim().length < 2}>{busy ? 'Adding…' : 'Add to my team'}</Btn>
      {msg && <p role={msg.ok ? 'status' : 'alert'} className={`text-sm ${msg.ok ? 'text-green-700' : 'text-red-700'}`}>{msg.text}</p>}
    </form>
  )
}

function People({ title, people, places, onChanged, onAccess }: { title: string; people: TeamPerson[]; places: TeamPlace[]; onChanged: () => void; onAccess: (a: Access) => void }) {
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
          <li key={p.user_id} className="p-4" data-testid="team-person">
            <div className="items-center gap-3 [display:flex]">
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
            </div>
            {p.active && places.length > 0 && <Areas p={p} places={places} onChanged={onChanged} />}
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

/** What one person handles, and changing it. Leads they already have stay with them. */
function Areas({ p, places, onChanged }: { p: TeamPerson; places: TeamPlace[]; onChanged: () => void }) {
  const [picked, setPicked] = useState<string[] | null>(null)   // null: not being changed
  const [openToo, setOpenToo] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const said = namesOf(places, p.areas ?? [])
  const save = async () => {
    setBusy(true)
    setErr(null)
    try {
      await teamApi.setAreas(p.user_id, picked!, openToo && picked!.length > 0)
      setPicked(null)
      onChanged()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }
  if (!picked) {
    return (
      <div className="items-center gap-3 [display:flex]">
        <p className="min-w-0 flex-1 text-sm text-gray-700">{said ? <>Gets new leads in <b>{said}</b></> : 'No areas: you give them leads yourself'}</p>
        <button type="button" onClick={() => { setPicked(p.areas ?? []); setOpenToo(false) }} aria-label={`${said ? 'Change' : 'Pick'} areas for ${p.name}`}
          className="min-h-[44px] flex-none px-2 text-sm font-semibold text-blue-700 underline">{said ? 'Change areas' : 'Pick areas'}</button>
      </div>
    )
  }
  return (
    <div className="mt-2 space-y-2 rounded-xl bg-gray-50 p-3">
      <AreasPick places={places} value={picked} onChange={setPicked} />
      {picked.length > 0 && (
        <label className="min-h-[44px] items-center gap-2 text-sm text-gray-800 [display:flex]">
          <input type="checkbox" checked={openToo} onChange={(e) => setOpenToo(e.target.checked)} className="h-4 w-4 flex-none" />
          Also give them my open leads there that nobody has
        </label>
      )}
      {err && <p role="alert" className="text-sm font-semibold text-red-700">{err}</p>}
      <div className="gap-2 [display:flex]">
        <Btn disabled={busy} onClick={() => void save()}>{busy ? 'Saving…' : 'Save areas'}</Btn>
        <Btn variant="secondary" disabled={busy} onClick={() => setPicked(null)}>Cancel</Btn>
      </div>
    </div>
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
