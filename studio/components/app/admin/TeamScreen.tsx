'use client'
import React from 'react'
import { Btn, ErrorBox, Field, inputCls, PageTitle, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { ROLE_LABEL, ROLE_NOTE, ROLES, teamApi, type Member, type MemberAccess, type Role } from '@/lib/app/team'
import { useAsync } from '@/lib/app/useAsync'
import { useIsOwner } from '../agents/useIsOwner'

/** Studio > Team (admin only): who is admin, pre-sales and sales. Anyone else who signs in is an agent. Adding someone makes
 *  their Studio account and sign-in on their mobile number; each member can be switched off (they can't sign in) and on again. */
export function TeamScreen() {
  const admin = useIsOwner()
  const { data, loading, error, reload } = useAsync(() => (admin ? teamApi.list() : Promise.resolve([] as Member[])), [admin])
  if (!admin) return <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">Only an admin sees and changes the team.</p>
  return (
    <div className="space-y-4 pb-4" data-testid="team-screen">
      <PageTitle>Team</PageTitle>
      <RoleGuide />
      <AddMember onDone={reload} />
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

/** Add someone to the team: their mobile number, name and role. The server makes their Studio account and their sign-in when
 *  they have none, so they need not join as an agent first, and switches a switched-off account back on (owner, 18 Dec 2026). */
function AddMember({ onDone }: { onDone: () => void }) {
  const [phone, setPhone] = React.useState('')
  const [name, setName] = React.useState('')
  const [role, setRole] = React.useState<Role>('presales')
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null)
  const [access, setAccess] = React.useState<MemberAccess | null>(null)
  const add = async () => {
    setBusy(true)
    setMsg(null)
    setAccess(null)
    try {
      const m = await teamApi.addMember(phone, name.trim(), role)
      setMsg({ ok: true, text: `${m.name || m.phone} is on the team as ${ROLE_LABEL[m.role]}. They sign in at /join with their mobile number.` })
      setAccess(m.code ? m : null)
      setPhone('')
      setName('')
      onDone()
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) })
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="space-y-2 rounded-2xl bg-white p-4" onSubmit={(e) => { e.preventDefault(); void add() }}>
      <h2 className="font-semibold text-gray-900">Add a team member</h2>
      <Field label="Their mobile number" htmlFor="team-phone">
        <input id="team-phone" inputMode="tel" value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="98765 43210" className={inputCls} />
      </Field>
      <Field label="Their name" htmlFor="team-name">
        <input id="team-name" value={name} maxLength={60} onChange={(e) => setName(e.target.value)} placeholder="Riya Shah" className={inputCls} />
      </Field>
      <Field label="Role" htmlFor="team-role">
        <RoleSelect id="team-role" value={role} onChange={setRole} />
      </Field>
      <Btn type="submit" disabled={busy || phone.replace(/\D/g, '').length < 10}>{busy ? 'Saving…' : 'Add to the team'}</Btn>
      {msg && <p role={msg.ok ? 'status' : 'alert'} className={`text-sm ${msg.ok ? 'text-green-700' : 'text-red-700'}`}>{msg.text}</p>}
      {access && <SendCode access={access} />}
    </form>
  )
}

/** Their personal sign-in code, shown once. Each sign-in also sends a code on WhatsApp; this one works if that does not arrive. */
function SendCode({ access }: { access: MemberAccess }) {
  return (
    <div className="space-y-2 rounded-xl border border-sky-200 bg-sky-50 p-3 text-sm text-sky-900" data-testid="team-code">
      <p>Their personal code is <span className="font-mono font-semibold">{access.code}</span>. It shows only now, so send it to them.</p>
      {access.whatsapp_message && <p className="whitespace-pre-line break-words text-gray-800">{access.whatsapp_message}</p>}
      {access.whatsapp_url && (
        <a href={access.whatsapp_url} target="_blank" rel="noreferrer" className="inline-block font-semibold text-sky-800 underline">
          Send it to them on WhatsApp
        </a>
      )}
    </div>
  )
}

function Members({ items, onChanged }: { items: Member[]; onChanged: () => void }) {
  const [err, setErr] = React.useState<string | null>(null)
  const [busy, setBusy] = React.useState<string | null>(null)
  const [access, setAccess] = React.useState<MemberAccess | null>(null)
  const change = async (m: Member, role: Role) => {
    setErr(null)
    try {
      await teamApi.setRole(m.phone, role)
      onChanged()
    } catch (e) {
      setErr(errorMessage(e))
    }
  }
  const switchTo = async (m: Member, active: boolean) => {
    setErr(null)
    setAccess(null)
    setBusy(m.user_id)
    try {
      const r = await teamApi.setActive(m.user_id, active)
      if (r.code) setAccess(r)
      onChanged()
    } catch (e) {
      setErr(errorMessage(e))
    } finally {
      setBusy(null)
    }
  }
  if (!items.length) return <p className="rounded-2xl bg-white p-4 text-sm text-gray-600">Nobody has a role yet.</p>
  return (
    <div className="space-y-2">
      {err && <p role="alert" className="text-sm text-red-700">{err}</p>}
      {access && <SendCode access={access} />}
      <ul className="divide-y divide-gray-100 rounded-2xl bg-white" data-testid="team-members">
        {items.map((m) => (
          <li key={m.user_id} className="space-y-2 p-4">
            <div className="flex items-center gap-3">
              <div className="min-w-0 flex-1">
                <p className="truncate font-semibold text-gray-900">{m.name || m.phone || 'No name'}{m.owner ? ' (owner)' : ''}</p>
                <p className="text-sm text-gray-500">{m.phone}{signInNote(m)}</p>
              </div>
              <div className="w-40">
                {m.owner ? <p className="text-sm font-semibold text-gray-700">{ROLE_LABEL.admin}</p>
                  : <RoleSelect value={m.role} onChange={(r) => void change(m, r)} />}
              </div>
            </div>
            {!m.owner && (
              <div className="flex items-center gap-3">
                {m.active && m.can_sign_in === false && (
                  <p className="flex-1 text-sm text-amber-800">Can&apos;t sign in yet: add them again above to make their sign-in.</p>
                )}
                <button type="button" disabled={busy === m.user_id} onClick={() => void switchTo(m, !m.active)}
                  className={`ml-auto min-h-[44px] rounded-xl border px-3 text-sm font-semibold ${m.active ? 'border-gray-300 text-gray-700' : 'border-green-600 text-green-700'}`}>
                  {busy === m.user_id ? 'Saving…' : m.active ? `Switch off ${firstName(m)}` : `Switch on ${firstName(m)}`}
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}

function firstName(m: Member): string {
  return (m.name || '').split(' ')[0] || 'this account'
}

function signInNote(m: Member): string {
  if (!m.active) return ' · switched off: they can\'t sign in'
  return ''
}
