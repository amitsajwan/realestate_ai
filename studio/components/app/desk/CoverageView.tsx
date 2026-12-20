'use client'
import React from 'react'
import { Btn, Chip, ErrorBox, inputCls, Spinner } from '@/components/app/ui'
import { errorMessage } from '@/lib/app/client'
import { deskApi, MODE_LABEL, MODE_NOTE, ruleLine, type Coverage, type CovAgent, type CovArea, type CovZone, type Mode } from '@/lib/app/desk'
import { useAsync } from '@/lib/app/useAsync'

type Pick = { level: 'area' | 'zone'; id: string } | null

/** Studio > Desk > Coverage: which agents get the leads of which place. Zones hold areas, areas hold places (the fixed list of Pune
 *  places, so a lead's place always matches). An admin changes it; pre-sales read it, and the "next lead goes to" column tells them where
 *  the next lead would go before it comes in. */
export function CoverageView({ canEdit }: { canEdit: boolean }) {
  const { data, error, loading, reload } = useAsync(() => deskApi.coverage(), [])
  const [pick, setPick] = React.useState<Pick>(null)
  if (loading && !data) return <Spinner />
  if (error && !data) return <ErrorBox message={error} onRetry={reload} />
  if (!data) return null
  const zone = pick?.level === 'zone' ? data.zones.find((z) => z.id === pick.id) : undefined
  const area = pick?.level === 'area' ? data.zones.flatMap((z) => z.areas).find((a) => a.id === pick.id) : undefined
  return (
    <div className="space-y-4" data-testid="desk-coverage">
      {error && <ErrorBox message={error} onRetry={reload} />}
      {data.gaps > 0 && (
        <p role="status" className="rounded-2xl bg-amber-50 p-3 text-sm font-semibold text-amber-900">
          {data.gaps} area{data.gaps === 1 ? ' had' : 's had'} buyers this month and no agent: those leads wait for presales.
        </p>
      )}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_420px]">
        <div className="space-y-4">
          {data.unsorted.length > 0 && <Unsorted data={data} canEdit={canEdit} onChanged={reload} />}
          {data.zones.map((z) => <ZoneBlock key={z.id} zone={z} pick={pick} onPick={setPick} />)}
          {canEdit && <Creators data={data} onChanged={reload} />}
          <History data={data} />
        </div>
        {(area || zone) && (
          <div className="lg:sticky lg:top-4 lg:self-start">
            {area && <AreaEditor key={area.id} area={area} data={data} canEdit={canEdit} onChanged={reload} onGone={() => setPick(null)} />}
            {zone && <ZoneEditor key={zone.id} zone={zone} data={data} canEdit={canEdit} onChanged={reload} onGone={() => setPick(null)} />}
          </div>
        )}
      </div>
    </div>
  )
}

function ZoneBlock({ zone, pick, onPick }: { zone: CovZone; pick: Pick; onPick: (p: Pick) => void }) {
  const on = (level: string, id: string) => pick?.level === level && pick.id === id
  return (
    <section className="rounded-2xl bg-white" aria-label={zone.name}>
      <button type="button" onClick={() => onPick({ level: 'zone', id: zone.id })} aria-pressed={on('zone', zone.id)}
        className={`flex min-h-[52px] w-full items-center justify-between gap-2 rounded-t-2xl px-4 text-left ${on('zone', zone.id) ? 'bg-[#e7ebf2]' : ''}`}>
        <span className="font-bold text-gray-900">{zone.name}</span>
        <span className="text-xs text-gray-600">{zone.buyers_30d} buyers · {ruleLine(zone.rule, true)}</span>
      </button>
      <ul>
        {zone.areas.length === 0 && <li className="px-4 py-3 text-sm text-gray-500">No areas yet. Places here follow the zone's rule.</li>}
        {zone.areas.map((a) => (
          <li key={a.id} className="border-t border-gray-100">
            <button type="button" onClick={() => onPick({ level: 'area', id: a.id })} aria-pressed={on('area', a.id)}
              className={`grid min-h-[56px] w-full grid-cols-[1fr_auto] items-center gap-x-3 px-4 py-2 text-left ${on('area', a.id) ? 'bg-[#e7ebf2]' : ''}`}>
              <span className="font-semibold text-gray-900">{a.name} {a.gap && <Chip tone="amber" className="ml-1">no agent</Chip>}</span>
              <span className="text-right text-xs text-gray-600">{a.buyers_30d} buyers</span>
              <span className="text-sm text-gray-600">{ruleLine(a.rule)}</span>
              <span className="text-right text-xs text-gray-500">{a.next ? <>next lead: <b className="text-gray-800">{a.next.name}</b></> : a.presales ? 'presales decide' : ''}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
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
function RuleEditor({ level, id, rule, agents, canEdit, onChanged }: {
  level: 'area' | 'zone'; id: string; rule: { mode: Mode; agents: string[] }; agents: CovAgent[]; canEdit: boolean; onChanged: () => void
}) {
  const [mode, setMode] = React.useState<Mode>(rule.mode)
  const [chosen, setChosen] = React.useState<string[]>(rule.agents)
  const { busy, msg, run } = useSave(onChanged)
  const modes: Mode[] = level === 'area' ? ['inherit', 'partner', 'turns', 'presales'] : ['inherit', 'partner', 'turns', 'presales']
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

function AreaEditor({ area, data, canEdit, onChanged, onGone }: { area: CovArea; data: Coverage; canEdit: boolean; onChanged: () => void; onGone: () => void }) {
  const [name, setName] = React.useState(area.name)
  const [into, setInto] = React.useState('')
  const [place, setPlace] = React.useState('')
  const { busy, msg, run } = useSave(onChanged)
  const zone = data.zones.find((z) => z.areas.some((a) => a.id === area.id))
  const keys = area.places.map((p) => p.key)
  const addable = data.places.filter((p) => !keys.includes(p.key))
  const others = data.zones.flatMap((z) => z.areas).filter((a) => a.id !== area.id)
  const areaName = (id: string | null) => data.zones.flatMap((z) => z.areas).find((a) => a.id === id)?.name
  return (
    <section className="space-y-4 rounded-2xl bg-white p-4" aria-label={`Area ${area.name}`}>
      <h2 className="text-lg font-bold text-gray-900">{area.name}</h2>
      <p className="text-sm text-gray-600">{area.buyers_30d} buyers in 30 days{area.next ? ` · the next lead goes to ${area.next.name}` : ''}</p>
      {canEdit && (
        <div className="space-y-2">
          <label className="block text-sm font-semibold text-gray-800" htmlFor="area-name">Name</label>
          <div className="flex gap-2">
            <input id="area-name" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
            <Btn block={false} variant="secondary" disabled={busy || !name.trim() || name === area.name} onClick={() => run(() => deskApi.changeArea(area.id, { name }), 'Renamed.')}>Rename</Btn>
          </div>
          <label className="block text-sm font-semibold text-gray-800" htmlFor="area-zone">Zone</label>
          <select id="area-zone" className={inputCls} value={zone?.id ?? ''} disabled={busy} onChange={(e) => run(() => deskApi.changeArea(area.id, { zone_id: e.target.value }), 'Moved.')}>
            {data.zones.map((z) => <option key={z.id} value={z.id}>{z.name}</option>)}
          </select>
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
      <RuleEditor level="area" id={area.id} rule={area.rule} agents={data.agents} canEdit={canEdit} onChanged={onChanged} />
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

function ZoneEditor({ zone, data, canEdit, onChanged, onGone }: { zone: CovZone; data: Coverage; canEdit: boolean; onChanged: () => void; onGone: () => void }) {
  const [name, setName] = React.useState(zone.name)
  const { busy, msg, run } = useSave(onChanged)
  return (
    <section className="space-y-4 rounded-2xl bg-white p-4" aria-label={`Zone ${zone.name}`}>
      <h2 className="text-lg font-bold text-gray-900">{zone.name}</h2>
      <p className="text-sm text-gray-600">A zone's rule covers every place in it that no area claims, and every area that has no rule of its own.</p>
      {canEdit && (
        <div className="flex gap-2">
          <input aria-label="Zone name" className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
          <Btn block={false} variant="secondary" disabled={busy || !name.trim() || name === zone.name} onClick={() => run(() => deskApi.renameZone(zone.id, name), 'Renamed.')}>Rename</Btn>
        </div>
      )}
      <RuleEditor level="zone" id={zone.id} rule={zone.rule} agents={data.agents} canEdit={canEdit} onChanged={onChanged} />
      {canEdit && !zone.builtin && (
        <Btn variant="danger" disabled={busy || zone.areas.length > 0} onClick={() => run(async () => { await deskApi.retireZone(zone.id); onGone() }, 'Retired.')}>Retire this zone</Btn>
      )}
      <Note msg={msg} />
    </section>
  )
}

/** Places buyers asked about that no area holds: they follow their zone. One tap files each into an area. */
function Unsorted({ data, canEdit, onChanged }: { data: Coverage; canEdit: boolean; onChanged: () => void }) {
  const { busy, msg, run } = useSave(onChanged)
  const areas = data.zones.flatMap((z) => z.areas)
  return (
    <section aria-label="Unsorted places" className="rounded-2xl border border-amber-200 bg-amber-50 p-4">
      <h2 className="font-bold text-amber-900">Unsorted places ({data.unsorted.length})</h2>
      <p className="mb-2 text-sm text-amber-900">Buyers asked about these and no area holds them. They follow their zone's rule until you file them.</p>
      <ul className="space-y-2">
        {data.unsorted.map((u) => (
          <li key={u.key} className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-semibold text-gray-900">{u.name} <span className="font-normal text-gray-600">· {u.buyers_30d} buyer{u.buyers_30d === 1 ? '' : 's'}</span></span>
            {canEdit && (
              <select aria-label={`File ${u.name} in an area`} className="min-h-[40px] rounded-lg border border-gray-300 bg-white px-2 text-sm" disabled={busy} value=""
                onChange={(e) => { const a = areas.find((x) => x.id === e.target.value); if (a) run(() => deskApi.changeArea(a.id, { places: [...a.places.map((p) => p.key), u.key] }), `${u.name} is in ${a.name}.`) }}>
                <option value="">File in…</option>
                {areas.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
            )}
          </li>
        ))}
      </ul>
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
