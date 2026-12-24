'use client'
import React from 'react'
import { useMinWidth } from '@/components/app/lead/useWide'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, ErrorBox, inputCls, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { deskApi, MODE_LABEL, MODE_NOTE, ruleLine, type Coverage, type CovAgent, type CovArea, type CovZone, type Mode } from '@/lib/app/desk'
import { useAsync } from '@/lib/app/useAsync'

/** What is open. `choose`: opened by Pick agent, so the agents are listed at once. */
type Pick = { level: 'area' | 'zone'; id: string; choose?: boolean } | null

/** Studio > More > Coverage: which agents get the leads of which area. An area (the fixed list of Pune places, so a lead's place always
 *  matches) sits in a zone, never in another area. An admin changes it; pre-sales read it, and "next lead" tells them where the next
 *  lead would go before it comes in. */
export function CoverageView({ canEdit }: { canEdit: boolean }) {
  const { data, error, loading, reload } = useAsync(() => deskApi.coverage(), [])
  const [pick, setPick] = React.useState<Pick>(null)
  const beside = useMinWidth(1024)
  if (loading && !data) return <Spinner />
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />
  if (!data) return null
  const zone = pick?.level === 'zone' ? data.zones.find((z) => z.id === pick.id) : undefined
  const area = pick?.level === 'area' ? data.zones.flatMap((z) => z.areas).find((a) => a.id === pick.id) : undefined
  const close = () => setPick(null)
  const same = { data, canEdit, choose: !!pick?.choose, onChanged: reload, onGone: close }
  const key = `${pick?.id}${pick?.choose ?? ''}`
  const editor = area ? <AreaEditor key={key} area={area} {...same} /> : zone ? <ZoneEditor key={key} zone={zone} {...same} /> : null
  return (
    <div className="space-y-4" data-testid="desk-coverage">
      {error && <ErrorBox message={error} onRetry={reload} />}
      {data.gaps > 0 && (
        <p role="status" className="rounded-2xl bg-amber-50 p-3 text-sm font-semibold text-amber-900">
          {data.gaps} area{data.gaps === 1 ? ' had' : 's had'} buyers this month and no agent set: pre-sales give those leads out by hand.
        </p>
      )}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_420px]">
        <div className="space-y-4">
          <Zones data={data} pick={pick} canEdit={canEdit} onPick={setPick} onChanged={reload} />
          {canEdit && <AddZone onChanged={reload} />}
          <History data={data} />
        </div>
        {editor && beside && <div className="lg:sticky lg:top-4 lg:self-start">{editor}</div>}
      </div>
      {/* on a phone it opened under the whole list, out of sight (owner, 24 Dec 2026: "Where") */}
      {editor && !beside && <BottomSheet title="Who gets the leads" onDismiss={close}>{editor}<Btn variant="secondary" onClick={close}>Close</Btn></BottomSheet>}
    </div>
  )
}

/** Every area under its zone: the ones with buyers this month or an agent of their own in view, the rest folded away. Moving one is one
 *  pick from the list beside it (owner, 24 Dec 2026: "area can go to zone only"). */
function Zones({ data, pick, canEdit, onPick, onChanged }: { data: Coverage; pick: Pick; canEdit: boolean; onPick: (p: Pick) => void; onChanged: () => void }) {
  const { busy, msg, run } = useSave(onChanged)
  const pickAgent = (name: string, onClick: () => void, set = false) => canEdit && (
    <button type="button" aria-label={`${set ? 'Change the' : 'Pick an'} agent for ${name}`} disabled={busy} onClick={onClick}
      className="min-h-[44px] flex-none text-sm font-semibold text-blue-700 underline">{set ? 'Change' : 'Pick'} agent</button>
  )
  const on = (level: string, id: string) => pick?.level === level && pick.id === id
  const move = (a: CovArea, to: string) => {
    const zone = data.zones.find((z) => z.id === to)!
    const follows = a.rule.mode === 'inherit' && zone.rule.mode !== 'inherit'
    void run(() => deskApi.moveArea(a.id, to), `${a.name} is in ${zone.name} now.${follows ? ` Its new leads follow ${zone.name}. ${ruleLine(zone.rule)}.` : ''}`)
  }
  const row = (a: CovArea, zone: CovZone) => (
    <li key={a.id} className={`items-center gap-2 border-t border-gray-100 pr-3 [display:flex] ${on('area', a.id) ? 'bg-[#e7ebf2]' : ''}`}>
      <div className="min-w-0 flex-1 px-4 py-2">
        <button type="button" onClick={() => onPick({ level: 'area', id: a.id })} aria-pressed={on('area', a.id)} className="min-h-[44px] w-full text-left">
          <span className="block font-semibold text-gray-900">{a.name}</span>
          <span className={`block text-sm ${a.gap ? 'font-semibold text-amber-800' : 'text-gray-600'}`}>{ruleLine(a.rule, zone)}</span>
          <span className="block text-xs text-gray-500">{a.buyers_30d} buyer{a.buyers_30d === 1 ? '' : 's'}{a.next && <> · next lead: <b className="text-gray-800">{a.next.name}</b></>}</span>
        </button>
        {pickAgent(a.name, () => onPick({ level: 'area', id: a.id, choose: true }), a.rule.mode !== 'inherit')}
      </div>
      {canEdit && (
        <label className="block flex-none py-2 text-xs font-semibold text-gray-600">Zone
          <select aria-label={`Zone of ${a.name}`} className="mt-0.5 block min-h-[44px] w-[8.5rem] rounded-lg border border-gray-300 bg-white px-2 text-sm" disabled={busy} value={zone.id} onChange={(e) => move(a, e.target.value)}>
            {data.zones.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}
          </select>
        </label>
      )}
    </li>
  )
  return (
    <>
      {canEdit && <p className="px-1 text-sm text-gray-600"><b>Agent</b> is who gets the leads. <b>Zone</b> is the part of Pune the area is in: change it to move the area.</p>}
      <Note msg={msg} />
      {data.zones.map((zone) => {
        const inUse = (a: CovArea) => a.buyers_30d > 0 || a.rule.mode !== 'inherit'
        const shown = zone.areas.filter(inUse).sort((a, b) => b.buyers_30d - a.buyers_30d)
        const quiet = zone.areas.filter((a) => !inUse(a))
        return (
          <section key={zone.id} className="rounded-2xl bg-white" aria-label={zone.name}>
            <div className={`items-center justify-between gap-2 rounded-t-2xl pr-4 [display:flex] ${on('zone', zone.id) ? 'bg-[#e7ebf2]' : ''}`}>
              <button type="button" onClick={() => onPick({ level: 'zone', id: zone.id })} aria-pressed={on('zone', zone.id)} className="min-h-[56px] min-w-0 flex-1 px-4 py-2 text-left">
                <span className="block font-bold text-gray-900">{zone.name}</span>
                <span className="block text-sm text-gray-600">{ruleLine(zone.rule)}</span>
              </button>
              {pickAgent(`all of ${zone.name}`, () => onPick({ level: 'zone', id: zone.id, choose: true }), zone.rule.mode !== 'inherit')}
            </div>
            <ul>{shown.map((a) => row(a, zone))}</ul>
            {quiet.length > 0 && (
              <details className="border-t border-gray-100 py-1">
                <summary className="min-h-[44px] cursor-pointer px-4 py-2.5 text-sm font-semibold text-gray-800">{quiet.length} more {quiet.length === 1 ? 'area' : 'areas'}, no buyers this month</summary>
                <ul>{quiet.map((a) => row(a, zone))}</ul>
              </details>
            )}
          </section>
        )
      })}
    </>
  )
}

function useSave(onChanged: () => void) {
  const [busy, setBusy] = React.useState(false)
  const [msg, setMsg] = React.useState<{ ok: boolean; text: string } | null>(null)
  const run = async (what: () => Promise<unknown>, done: string) => {
    setBusy(true)
    setMsg(null)
    try {
      await what()
      setMsg({ ok: true, text: done })
      onChanged()
    } catch (e) {
      setMsg({ ok: false, text: errorMessage(e) })
    } finally {
      setBusy(false)
    }
  }
  return { busy, msg, run }
}

function Note({ msg }: { msg: { ok: boolean; text: string } | null }) {
  return msg ? <p role={msg.ok ? 'status' : 'alert'} className={`text-sm ${msg.ok ? 'text-green-700' : 'text-red-700'}`}>{msg.text}</p> : null
}

/** The rule on an area or a zone: how leads are given out, and to which agents in which order. */
function RuleEditor({ level, id, rule, agents, canEdit, choose, onChanged }: {
  level: 'area' | 'zone'; id: string; rule: { mode: Mode; agents: string[] }; agents: CovAgent[]; canEdit: boolean; choose: boolean; onChanged: () => void
}) {
  const [mode, setMode] = React.useState<Mode>(choose && rule.mode === 'inherit' ? 'partner' : rule.mode)
  const [chosen, setChosen] = React.useState<string[]>(rule.agents)
  const { busy, msg, run } = useSave(onChanged)
  const modes: Mode[] = ['inherit', 'partner', 'turns', 'presales']
  const label = (m: Mode) => (level === 'zone' && m === 'inherit' ? 'No rule' : MODE_LABEL[m])
  const withAgents = mode === 'partner' || mode === 'turns'
  const toggle = (a: string) => setChosen((c) => (c.includes(a) ? c.filter((x) => x !== a) : mode === 'partner' ? [a] : [...c, a]))
  const move = (i: number, d: number) => setChosen((c) => { const n = [...c]; const j = i + d; if (j < 0 || j >= n.length) return c; [n[i], n[j]] = [n[j], n[i]]; return n })
  const nameOf = (a: string) => agents.find((x) => x.agent_id === a)?.name ?? 'A retired account'
  return (
    <fieldset className="space-y-2" disabled={!canEdit || busy}>
      <legend className="font-semibold text-gray-900">Who gets the leads here</legend>
      {modes.map((m) => (
        <label key={m} className="flex min-h-[44px] items-start gap-2 text-sm">
          <input type="radio" name={`mode-${level}-${id}`} checked={mode === m} onChange={() => { setMode(m); if (m === 'partner') setChosen((c) => c.slice(0, 1)) }} className="mt-1" />
          <span><b className="text-gray-900">{label(m)}</b><span className="block text-gray-600">{m === 'inherit' && level === 'zone' ? 'Its areas decide, or presales.' : MODE_NOTE[m]}</span></span>
        </label>
      ))}
      {withAgents && (
        <div className="space-y-1 rounded-xl border border-gray-200 p-2">
          {chosen.length > 1 && <p className="text-xs text-gray-500">In this order:</p>}
          <ol className="space-y-1">
            {chosen.map((a, i) => (
              <li key={a} className="flex items-center justify-between gap-2 text-sm">
                <span>{i + 1}. {nameOf(a)}</span>
                {mode === 'turns' && canEdit && (
                  <span className="flex gap-1">
                    <button type="button" aria-label={`Move ${nameOf(a)} up`} onClick={() => move(i, -1)} className="min-h-[36px] min-w-[36px] rounded-lg border border-gray-300">↑</button>
                    <button type="button" aria-label={`Move ${nameOf(a)} down`} onClick={() => move(i, 1)} className="min-h-[36px] min-w-[36px] rounded-lg border border-gray-300">↓</button>
                  </span>
                )}
              </li>
            ))}
          </ol>
          <p className="pt-1 text-xs font-semibold text-gray-600">Agents</p>
          {agents.map((a) => (
            <label key={a.agent_id} className="flex min-h-[40px] items-center gap-2 text-sm">
              <input type={mode === 'partner' ? 'radio' : 'checkbox'} name={`agent-${level}-${id}`} checked={chosen.includes(a.agent_id)} onChange={() => toggle(a.agent_id)} disabled={!a.has_whatsapp} />
              {a.name}{!a.has_whatsapp && <span className="text-xs text-gray-500">(no WhatsApp number)</span>}{!a.available && a.has_whatsapp && <span className="text-xs text-amber-700">(away now)</span>}
            </label>
          ))}
        </div>
      )}
      {canEdit && (
        <>
          <p className="text-xs text-gray-500">New leads follow this. Leads already given out stay where they are.</p>
          <Btn disabled={busy || (withAgents && chosen.length === 0)} onClick={() => run(() => deskApi.setRule(level, id, mode, withAgents ? chosen : []), 'Saved.')}>{busy ? 'Saving…' : 'Save rule'}</Btn>
        </>
      )}
      <Note msg={msg} />
    </fieldset>
  )
}

interface Editing { data: Coverage; canEdit: boolean; choose: boolean; onChanged: () => void; onGone: () => void }

function AreaEditor({ area, data, canEdit, choose, onChanged }: Editing & { area: CovArea }) {
  return (
    <section className="space-y-4 rounded-2xl bg-white p-4" aria-label={`Area ${area.name}`}>
      <h2 className="text-lg font-bold text-gray-900">{area.name}</h2>
      <p className="text-sm text-gray-600">{area.buyers_30d} buyer{area.buyers_30d === 1 ? '' : 's'} in 30 days{area.next ? ` · the next lead goes to ${area.next.name}` : ''}</p>
      <RuleEditor level="area" id={area.id} rule={area.rule} agents={data.agents} canEdit={canEdit} choose={choose} onChanged={onChanged} />
    </section>
  )
}

function ZoneEditor({ zone, data, canEdit, choose, onChanged, onGone }: Editing & { zone: CovZone }) {
  const [name, setName] = React.useState(zone.name)
  const { busy, msg, run } = useSave(onChanged)
  return (
    <section className="space-y-4 rounded-2xl bg-white p-4" aria-label={`Zone ${zone.name}`}>
      <h2 className="text-lg font-bold text-gray-900">{zone.name}</h2>
      <p className="text-sm text-gray-600">This covers every area in {zone.name} that has no agent of its own.</p>
      <RuleEditor level="zone" id={zone.id} rule={zone.rule} agents={data.agents} canEdit={canEdit} choose={choose} onChanged={onChanged} />
      {canEdit && (
        <div className="flex gap-2">
          <input aria-label="Zone name" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
          <Btn block={false} variant="secondary" disabled={busy || !name.trim() || name === zone.name} onClick={() => run(() => deskApi.renameZone(zone.id, name), 'Renamed.')}>Rename</Btn>
        </div>
      )}
      {canEdit && !zone.builtin && (
        <Btn variant="danger" disabled={busy || zone.areas.length > 0} onClick={() => run(async () => { await deskApi.retireZone(zone.id); onGone() }, 'Retired.')}>Retire this zone</Btn>
      )}
      <Note msg={msg} />
    </section>
  )
}

function AddZone({ onChanged }: { onChanged: () => void }) {
  const [name, setName] = React.useState('')
  const { busy, msg, run } = useSave(onChanged)
  return (
    <section aria-label="Add a zone" className="space-y-3 rounded-2xl bg-white p-4">
      <h2 className="font-semibold text-gray-900">Add a zone</h2>
      <div className="flex gap-2">
        <input aria-label="New zone name" placeholder="New zone, e.g. Hills" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
        <Btn block={false} variant="secondary" disabled={busy || !name.trim()} onClick={() => run(async () => { await deskApi.addZone(name); setName('') }, 'Zone added.')}>Add zone</Btn>
      </div>
      <Note msg={msg} />
    </section>
  )
}

function History({ data }: { data: Coverage }) {
  if (!data.history.length) return null
  return (
    <details className="rounded-2xl bg-white p-4">
      <summary className="min-h-[36px] cursor-pointer text-sm font-semibold text-gray-800">Recent changes</summary>
      <ul className="mt-2 space-y-1 text-xs text-gray-600">
        {data.history.map((h, i) => <li key={i}>{new Date(h.at).toLocaleString()} · {h.action.replace(/_/g, ' ')} · {h.target}</li>)}
      </ul>
    </details>
  )
}
