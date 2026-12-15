'use client'
import React from 'react'
import { Btn, ErrorBox, Field, inputCls, PageTitle, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { ROLE_LABEL, ROLE_NOTE, ROLES, teamApi, type Member, type Role } from '@/lib/app/team'
import { useAsync } from '@/lib/app/useAsync'
import { useIsOwner } from '../agents/useIsOwner'

/** Studio > Team (admin only): who is admin, pre-sales and sales. Anyone else who signs in is an agent. A role is given to the
 *  Studio account on a mobile number, so the person signs in at /join once first. */
export function TeamScreen() {
  const admin = useIsOwner()
  const { data, loading, error, reload } = useAsync(() => (admin ? teamApi.list() : Promise.resolve([] as Member[])), [admin])
  if (!admin) return <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">Only an admin sees and changes the team.</p>
  return (
    <div className="space-y-4 pb-4" data-testid="team-screen">
      <PageTitle>Team</PageTitle>
      <RoleGuide />
      <GiveRole onDone={reload} />
      {error && <ErrorBox message={error} onRetry={reload} />}
      {loading && !data ? <Spinner /> : <Members items={data ?? []} onChanged={reload} />}
    </div>
  )
}

function RoleGuide() {
  return (
    <ul className="space-y-1 rounded-2xl bg-white p-4 text-sm text-gray-700">
      {ROLES.map((r) => (
        <li key={r}><span className="font-semibold text-gray-900">{ROLE_LABEL[r]}</span>: {ROLE_NOTE[r]}</li>
      ))}
    </ul>
  )
}

function RoleSelect({ value, onChange, id, disabled }: { value: Role; onChange: (r: Role) => void; id?: string; disabled?: boolean }) {
  return (
    <select id={id} value={value} disabled={disabled} onChange={(e) => onChange(e.target.value as Role)} className={inputCls}>
      {ROLES.map((r) => <option key={r} value={r}>{ROLE_LABEL[r]}</option>)}
    </select>
  )
}

function GiveRole({ onDone }: { onDone: () => void }) {
  const [phone, setPhone] = React.useState('')
  const [role, setRole] = React.useState<Role>('presales')
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null)
  const give = async () => {
    setBusy(true)
    setMsg(null)
    try {
      const m = await teamApi.setRole(phone, role)
      setMsg({ ok: true, text: `${m.name || m.phone} is now ${ROLE_LABEL[m.role]}.` })
      setPhone('')
      onDone()
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) })
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="space-y-2 rounded-2xl bg-white p-4" onSubmit={(e) => { e.preventDefault(); void give() }}>
      <h2 className="font-semibold text-gray-900">Give someone a role</h2>
      <Field label="Their mobile number" htmlFor="team-phone">
        <input id="team-phone" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="98765 43210" className={inputCls} />
      </Field>
      <Field label="Role" htmlFor="team-role">
        <RoleSelect id="team-role" value={role} onChange={setRole} />
      </Field>
      <Btn type="submit" disabled={busy || phone.replace(/\D/g, '').length < 10}>{busy ? 'Saving…' : 'Give role'}</Btn>
      {msg && <p role={msg.ok ? 'status' : 'alert'} className={`text-sm ${msg.ok ? 'text-green-700' : 'text-red-700'}`}>{msg.text}</p>}
    </form>
  )
}

function Members({ items, onChanged }: { items: Member[]; onChanged: () => void }) {
  const [err, setErr] = React.useState<string | null>(null)
  const change = async (m: Member, role: Role) => {
    setErr(null)
    try {
      await teamApi.setRole(m.phone, role)
      onChanged()
    } catch (e) {
      setErr(errorMessage(e))
    }
  }
  if (!items.length) return <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">Nobody has a role yet.</p>
  return (
    <div className="space-y-2">
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      <ul className="divide-y divide-gray-100 rounded-2xl bg-white" data-testid="team-members">
        {items.map((m) => (
          <li key={m.user_id} className="flex items-center gap-3 p-4">
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold text-gray-900">{m.name || m.phone || 'No name'}{m.owner ? ' (owner)' : ''}</p>
              <p className="text-sm text-gray-500">{m.phone}{m.active ? '' : ' · switched off'}</p>
            </div>
            <div className="w-40">
              {m.owner ? <p className="text-sm font-semibold text-gray-700">{ROLE_LABEL.admin}</p>
                : <RoleSelect value={m.role} onChange={(r) => void change(m, r)} />}
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
