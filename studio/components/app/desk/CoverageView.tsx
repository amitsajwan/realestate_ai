'use client'
import React from 'react'
import { useMinWidth } from '@/components/app/lead/useWide'
import { BottomSheet } from '@/components/app/OutcomeSheets'
import { Btn, Chip, ErrorBox, inputCls, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { deskApi, MODE_LABEL, MODE_NOTE, ruleLine, type Coverage, type CovAgent, type CovArea, type CovZone, type Mode } from '@/lib/app/desk'
import { useAsync } from '@/lib/app/useAsync'

/** What is open. `choose`: opened by Pick agent, so the agents are listed at once. */
type Pick = { level: 'area' | 'zone'; id: string; choose?: boolean } | null

/** Studio > Desk > Coverage: which agents get the leads of which place. Zones hold areas, areas hold places (the fixed list of Pune
 *  places, so a lead's place always matches). An admin changes it; pre-sales read it, and the "next lead goes to" column tells them where
 *  the next lead would go before it comes in. */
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
          {canEdit && <Creators data={data} onChanged={reload} />}
          <History data={data} />
        </div>
        {editor && beside && <div className="lg:sticky lg:top-4 lg:self-start">{editor}</div>}
      </div>
      {/* on a phone it opened under the whole list, out of sight (owner, 24 Dec 2026: "Where") */}
      {editor && !beside && <BottomSheet title="Who gets the leads" onDismiss={close}>{editor}<Btn variant="secondary" onClick={close}>Close</Btn></BottomSheet>}
    </div>
  )
}

/** Every place of Pune under its zone, so moving one is one pick from the list beside it (owner, 25 Dec 2026: "in coverage we just need to
 *  move an area to region"). A place nobody grouped or gave an agent yet has no area of its own on the server: moving it makes one. */
function Zones({ data, pick, canEdit, onPick, onChanged }: { data: Coverage; pick: Pick; canEdit: boolean; onPick: (p: Pick) => void; onChanged: () => void }) {
  const { busy, msg, run } = useSave(onChanged)
  const buyers = Object.fromEntries(data.unsorted.map((u) => [u.key, u.buyers_30d]))
  const areas = data.zones.flatMap((z) => z.areas)
  // an area left with no places: its own place is in another one now (Wagholi in Kharadi), and one tap takes it back
  const takenBy = (a: CovArea) => (a.places.length ? undefined : areas.find((x) => x.id !== a.id && x.places.some((p) => p.name === a.name)))
  // a place on its own: into the empty area of its name when there is one, else a new area
  const own = async (p: { key: string; name: string }, zoneId: string) => {
    const empty = areas.find((a) => a.name === p.name && !a.places.length)
    if (!empty) return (await deskApi.addArea(p.name, zoneId, [p.key])).id
    await deskApi.changeArea(empty.id, { places: [p.key], zone_id: zoneId })
    return empty.id
  }
  const pickAgent = (name: string, onClick: () => void, set = false) => canEdit && (
    <button type="button" aria-label={`${set ? 'Change the' : 'Pick an'} agent for ${name}`} disabled={busy} onClick={onClick}
      className="min-h-[44px] flex-none text-sm font-semibold text-blue-700 underline">{set ? 'Change' : 'Pick'} agent</button>
  )
  const on = (level: string, id: string) => pick?.level === level && pick.id === id
  const move = (name: string, to: string, what: () => Promise<unknown>, own = false) => {
    const zone = data.zones.find((z) => z.id === to)!
    void run(what, `${name} is in ${zone.name} now.${own || zone.rule.mode === 'inherit' ? '' : ` Its new leads follow ${zone.name}: ${ruleLine(zone.rule, true)}.`}`)
  }
  const zoneOf = (name: string, id: string, onMove: (to: string) => void) => canEdit && (
    <select aria-label={`Zone of ${name}`} className="min-h-[44px] w-[8.5rem] flex-none rounded-lg border border-gray-300 bg-white px-2 text-sm" disabled={busy} value={id} onChange={(e) => onMove(e.target.value)}>
      {data.zones.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}
    </select>
  )
  return (
    <>
      {canEdit && <p className="px-1 text-sm text-gray-600">To move an area, pick another zone beside its name.</p>}
      <Note msg={msg} />
      {data.zones.map((zone) => {
        const loose = data.places.filter((p) => !p.area_id && p.zone_id === zone.id).sort((a, b) => (buyers[b.key] ?? 0) - (buyers[a.key] ?? 0))
        return (
          <section key={zone.id} className="rounded-2xl bg-white" aria-label={zone.name}>
            <div className={`items-center justify-between gap-2 rounded-t-2xl pr-4 [display:flex] ${on('zone', zone.id) ? 'bg-[#e7ebf2]' : ''}`}>
              <button type="button" onClick={() => onPick({ level: 'zone', id: zone.id })} aria-pressed={on('zone', zone.id)} className="min-h-[56px] min-w-0 flex-1 px-4 py-2 text-left">
                <span className="block font-bold text-gray-900">{zone.name}</span>
                <span className="block text-sm text-gray-600">{ruleLine(zone.rule, true)}</span>
              </button>
              {pickAgent(`all of ${zone.name}`, () => onPick({ level: 'zone', id: zone.id, choose: true }), zone.rule.mode !== 'inherit')}
            </div>
            <ul>
              {zone.areas.map((a) => {
                const inside = takenBy(a)
                const more = a.places.filter((p) => p.name !== a.name).map((p) => p.name)
                return (
                  <li key={a.id} className={`border-t border-gray-100 pr-3 ${on('area', a.id) ? 'bg-[#e7ebf2]' : ''}`}>
                    <div className="items-center gap-2 [display:flex]">
                      <button type="button" onClick={() => onPick({ level: 'area', id: a.id })} aria-pressed={on('area', a.id)} className="min-h-[56px] min-w-0 flex-1 px-4 py-2 text-left">
                        <span className="block font-semibold text-gray-900">{a.name} {a.gap && <Chip tone="amber" className="ml-1">no agent set</Chip>}</span>
                        {more.length > 0 && <span className="block text-sm text-gray-700">with {more.join(', ')}</span>}
                        {!inside && <span className="block text-sm text-gray-600">{ruleLine(a.rule)}</span>}
                        {!inside && <span className="block text-xs text-gray-500">{a.buyers_30d} buyer{a.buyers_30d === 1 ? '' : 's'}{a.next ? <> · next lead: <b className="text-gray-800">{a.next.name}</b></> : a.presales ? ' · presales decide' : ''}</span>}
                        {inside && <span className="block text-sm text-gray-600">Counted in {inside.name} now</span>}
                      </button>
                      {!inside && zoneOf(a.name, zone.id, (to) => move(a.name, to, () => deskApi.changeArea(a.id, { zone_id: to }), a.rule.mode !== 'inherit'))}
                    </div>
                    <div className="px-4">
                      {inside ? canEdit && (
                        <button type="button" disabled={busy} className="min-h-[44px] text-sm font-semibold text-blue-700 underline"
                          onClick={() => void run(() => deskApi.changeArea(a.id, { places: inside.places.filter((p) => p.name === a.name).map((p) => p.key) }), `${a.name} is on its own again.`)}>Take {a.name} out of {inside.name}</button>
                      ) : pickAgent(a.name, () => onPick({ level: 'area', id: a.id, choose: true }), a.rule.mode !== 'inherit')}
                    </div>
                  </li>
                )
              })}
            </ul>
            {loose.length > 0 && (
              <details className="border-t border-gray-100 px-4 py-1">
                <summary className="min-h-[44px] cursor-pointer py-2.5 text-sm font-semibold text-gray-800">{loose.length} more {loose.length === 1 ? 'area' : 'areas'} with no agent of {loose.length === 1 ? 'its' : 'their'} own</summary>
                <ul className="pb-2">
                  {loose.map((p) => (
                    <li key={p.key} className="min-h-[52px] items-center gap-2 border-t border-gray-100 [display:flex]">
                      <span className="min-w-0 flex-1 text-sm font-semibold text-gray-900">{p.name}{buyers[p.key] ? <span className="font-normal text-gray-600"> · {buyers[p.key]} buyer{buyers[p.key] === 1 ? '' : 's'}</span> : null}</span>
                      {pickAgent(p.name, () => void run(async () => onPick({ level: 'area', id: await own(p, zone.id), choose: true }), `Say who gets the leads of ${p.name}.`))}
                      {zoneOf(p.name, zone.id, (to) => move(p.name, to, () => own(p, to)))}
                    </li>
                  ))}
                </ul>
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

function AreaEditor({ area, data, canEdit, choose, onChanged, onGone }: Editing & { area: CovArea }) {
  const [name, setName] = React.useState(area.name)
  const [into, setInto] = React.useState('')
  const [place, setPlace] = React.useState('')
  const { busy, msg, run } = useSave(onChanged)
  const keys = area.places.map((p) => p.key)
  const addable = data.places.filter((p) => !keys.includes(p.key))
  const others = data.zones.flatMap((z) => z.areas).filter((a) => a.id !== area.id)
  const areaName = (id: string | null) => data.zones.flatMap((z) => z.areas).find((a) => a.id === id)?.name
  return (
    <section className="space-y-4 rounded-2xl bg-white p-4" aria-label={`Area ${area.name}`}>
      <h2 className="text-lg font-bold text-gray-900">{area.name}</h2>
      <p className="text-sm text-gray-600">{area.buyers_30d} buyers in 30 days{area.next ? ` · the next lead goes to ${area.next.name}` : ''}</p>
      <RuleEditor level="area" id={area.id} rule={area.rule} agents={data.agents} canEdit={canEdit} choose={choose} onChanged={onChanged} />
      {canEdit && (
        <div className="space-y-2">
          <label className="block text-sm font-semibold text-gray-800" htmlFor="area-name">Name</label>
          <div className="flex gap-2">
            <input id="area-name" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
            <Btn block={false} variant="secondary" disabled={busy || !name.trim() || name === area.name} onClick={() => run(() => deskApi.changeArea(area.id, { name }), 'Renamed.')}>Rename</Btn>
          </div>
        </div>
      )}
      <div className="space-y-2">
        <p className="font-semibold text-gray-900">Places</p>
        <ul className="flex flex-wrap gap-2">
          {area.places.length === 0 && <li className="text-sm text-gray-500">None yet.</li>}
          {area.places.map((p) => (
            <li key={p.key} className="flex items-center gap-1 rounded-full bg-gray-100 pl-3 text-sm">
              {p.name}{p.buyers_30d ? <span className="text-xs text-gray-500">· {p.buyers_30d}</span> : null}
              {canEdit && <button type="button" aria-label={`Take ${p.name} out of ${area.name}`} disabled={busy} onClick={() => run(() => deskApi.changeArea(area.id, { places: keys.filter((k) => k !== p.key) }), `${p.name} is out of ${area.name}.`)} className="min-h-[32px] min-w-[32px] text-gray-500">✕</button>}
            </li>
          ))}
        </ul>
        {canEdit && (
          <div className="flex gap-2">
            <select aria-label="Add a place" className={inputCls} value={place} onChange={(e) => setPlace(e.target.value)}>
              <option value="">Add a place…</option>
              {addable.map((p) => <option key={p.key} value={p.key}>{p.name}{p.area_id ? ` (now in ${areaName(p.area_id)})` : ''}</option>)}
            </select>
            <Btn block={false} variant="secondary" disabled={busy || !place} onClick={() => run(async () => { await deskApi.changeArea(area.id, { places: [...keys, place] }); setPlace('') }, 'Place added.')}>Add</Btn>
          </div>
        )}
      </div>
      {canEdit && (
        <details className="rounded-xl border border-gray-200 p-3">
          <summary className="min-h-[36px] cursor-pointer text-sm font-semibold text-gray-800">Merge or retire</summary>
          <div className="mt-2 space-y-2">
            <label className="block text-sm text-gray-700" htmlFor="merge-into">Merge {area.name} into</label>
            <div className="flex gap-2">
              <select id="merge-into" className={inputCls} value={into} onChange={(e) => setInto(e.target.value)}>
                <option value="">Pick an area…</option>
                {others.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
              <Btn block={false} variant="secondary" disabled={busy || !into} onClick={() => run(async () => { await deskApi.mergeArea(area.id, into); onGone() }, 'Merged.')}>Merge</Btn>
            </div>
            <p className="text-xs text-gray-500">Its places and agents join the other area. {area.name} is kept in the history.</p>
            <Btn variant="danger" disabled={busy || area.places.length > 0} onClick={() => run(async () => { await deskApi.retireArea(area.id); onGone() }, 'Retired.')}>Retire this area</Btn>
            {area.places.length > 0 && <p className="text-xs text-gray-500">Move its places to another area first.</p>}
          </div>
        </details>
      )}
      <Note msg={msg} />
    </section>
  )
}

function ZoneEditor({ zone, data, canEdit, choose, onChanged, onGone }: Editing & { zone: CovZone }) {
  const [name, setName] = React.useState(zone.name)
  const { busy, msg, run } = useSave(onChanged)
  return (
    <section className="space-y-4 rounded-2xl bg-white p-4" aria-label={`Zone ${zone.name}`}>
      <h2 className="text-lg font-bold text-gray-900">{zone.name}</h2>
      <p className="text-sm text-gray-600">A zone's rule covers every place in it that no area claims, and every area that has no rule of its own.</p>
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

function Creators({ data, onChanged }: { data: Coverage; onChanged: () => void }) {
  const [zoneName, setZoneName] = React.useState('')
  const [areaName, setAreaName] = React.useState('')
  const [zoneId, setZoneId] = React.useState(data.zones[0]?.id ?? '')
  const { busy, msg, run } = useSave(onChanged)
  return (
    <section aria-label="Add" className="space-y-3 rounded-2xl bg-white p-4">
      <h2 className="font-semibold text-gray-900">Add</h2>
      <div className="flex gap-2">
        <input aria-label="New zone name" placeholder="New zone, e.g. Hills" className={inputCls} value={zoneName} onChange={(e) => setZoneName(e.target.value)} />
        <Btn block={false} variant="secondary" disabled={busy || !zoneName.trim()} onClick={() => run(async () => { await deskApi.addZone(zoneName); setZoneName('') }, 'Zone added.')}>Add zone</Btn>
      </div>
      <div className="flex flex-wrap gap-2">
        <input aria-label="New area name" placeholder="New area, e.g. Wagholi belt" className={`${inputCls} flex-1`} value={areaName} onChange={(e) => setAreaName(e.target.value)} />
        <select aria-label="Zone for the new area" className={`${inputCls} w-auto`} value={zoneId} onChange={(e) => setZoneId(e.target.value)}>
          {data.zones.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}
        </select>
        <Btn block={false} variant="secondary" disabled={busy || !areaName.trim() || !zoneId} onClick={() => run(async () => { await deskApi.addArea(areaName, zoneId, []); setAreaName('') }, 'Area added. Open it to add its places.')}>Add area</Btn>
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
