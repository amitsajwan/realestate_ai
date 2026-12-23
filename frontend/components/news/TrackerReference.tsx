import React from 'react'
import Link from 'next/link'
import { areaDistances, project, type NearReference } from '@/lib/news/reference'
import { trackerDate, type TrackerReference as Ref } from '@/lib/news/trackers'
import { areaGuidePath } from '@/lib/site/areaGuide'
import { projectPath } from '@/lib/site/paths'

/**
 * A tracker's reference section: our own map, drawn from the checked positions (to scale, never a picture of something not
 * built), the list buyers search for (the road's villages, the airport's villages, the line's stations), how far our areas
 * are, our projects near it, and every source with the day we read it. A place without a checked position is in the list and
 * says so; it is never drawn at a guess.
 */
const W = 640
const H = 360
const NAVY = '#0f2340'
const GOLD = '#f0b440'
const TEAL = '#0d9488'

const fmt = (v: number) => (v >= 100 ? Math.round(v).toLocaleString('en-IN') : v.toFixed(v >= 10 ? 1 : 2))

type D = ReturnType<typeof project>[number]

/** The words beside a place: an end of a road says which end and where ("Start: Urse"). */
const labelOf = (d: D): string => {
  if (d.kind !== 'end') return d.name
  const where = (d.name.match(/\(([^,)]+)/) || [])[1] || d.name
  return `${/^end/i.test(d.name) ? 'End' : 'Start'}: ${where}`
}

/** Labels placed most important first (the site, the ends, our areas, then villages and stations), each on the right, else the
 *  left, else above, of its mark; one that would touch a label already placed is left off (the list below still names it). */
export function placeLabels(drawn: D[]): Map<D, { x: number; y: number; anchor: 'start' | 'end' | 'middle' }> {
  const st = drawn.filter((d) => d.kind === 'station')
  const terminus = new Set([st[0], st[st.length - 1]])   // a line's two ends are always named
  const rank = (d: D) => (d.kind === 'site' ? 0 : d.kind === 'end' || terminus.has(d) ? 1 : d.area ? 2 : d.kind === 'village' ? 3 : 4)
  const boxes: [number, number, number, number][] = drawn.map((d) => [d.x - 6, d.y - 6, d.x + 6, d.y + 6])
  const out = new Map<D, { x: number; y: number; anchor: 'start' | 'end' | 'middle' }>()
  const free = (b: [number, number, number, number]) => b[0] >= 2 && b[2] <= W - 2 && b[1] >= 2 && b[3] <= H - 2 &&
    boxes.every((o) => b[2] < o[0] || b[0] > o[2] || b[3] < o[1] || b[1] > o[3])
  for (const d of [...drawn].sort((a, b) => rank(a) - rank(b))) {
    const w = labelOf(d).length * 6.2, h = 13
    const tries: [number, number, 'start' | 'end' | 'middle', [number, number, number, number]][] = [
      [d.x + 9, d.y + 4, 'start', [d.x + 8, d.y - 8, d.x + 10 + w, d.y + 5]],
      [d.x - 9, d.y + 4, 'end', [d.x - 10 - w, d.y - 8, d.x - 8, d.y + 5]],
      [d.x, d.y - 11, 'middle', [d.x - w / 2, d.y - 11 - h + 3, d.x + w / 2, d.y - 9]],
      [d.x, d.y + 20, 'middle', [d.x - w / 2, d.y + 9, d.x + w / 2, d.y + 22]],
    ]
    const ok = tries.find((t) => free(t[3]))
    if (ok) { boxes.push(ok[3]); out.set(d, { x: ok[0], y: ok[1], anchor: ok[2] }) }
  }
  return out
}

export function ReferenceMap({ r, withAreas }: { r: Ref; withAreas: boolean }) {
  const pts = r.centre ? [...r.points, { name: 'Airport site', kind: 'site', lat: r.centre.lat, lng: r.centre.lng }] : r.points
  const drawn = project(pts, W, H, withAreas)
  if (drawn.filter((d) => !d.area).length < 2) return null
  const stations = drawn.filter((d) => d.kind === 'station')
  const ends = drawn.filter((d) => d.kind === 'end')
  const site = drawn.find((d) => d.kind === 'site')
  const nearest = r.centre ? areaDistances(r.centre)[0] : null
  const toArea = nearest ? drawn.find((d) => d.area && d.name === nearest.name) : undefined
  const labels = placeLabels(drawn)
  return (
    <figure className="mt-5" data-testid="reference-map">
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Map: ${r.heading}`} className="w-full rounded-2xl border border-slate-200 bg-[#f7f9fc]">
        <rect x={0} y={0} width={W} height={H} fill="#f7f9fc" />
        {ends.length === 2 && <line x1={ends[0].x} y1={ends[0].y} x2={ends[1].x} y2={ends[1].y} stroke={GOLD} strokeWidth={3} strokeDasharray="8 6" />}
        {stations.length > 1 && <polyline points={stations.map((d) => `${d.x},${d.y}`).join(' ')} fill="none" stroke={TEAL} strokeWidth={4} strokeLinecap="round" strokeLinejoin="round" />}
        {site && toArea && nearest && (
          <g>
            <line x1={site.x} y1={site.y} x2={toArea.x} y2={toArea.y} stroke={NAVY} strokeWidth={1.5} strokeDasharray="4 5" opacity={0.6} />
            <text x={(site.x + toArea.x) / 2 + 8} y={(site.y + toArea.y) / 2} fontSize={12} fontWeight={700} fill={NAVY}>about {nearest.km} km</text>
          </g>
        )}
        {drawn.map((d) => {
          const l = labels.get(d)
          return (
            <g key={`${d.kind}-${d.name}`}>
              {d.area ? <circle cx={d.x} cy={d.y} r={6} fill="white" stroke={NAVY} strokeWidth={2.5} />
                : d.kind === 'end' ? <rect x={d.x - 6} y={d.y - 6} width={12} height={12} fill={NAVY} />
                : d.kind === 'site' ? <path d={`M${d.x} ${d.y - 11} L${d.x + 10} ${d.y + 7} L${d.x - 10} ${d.y + 7} Z`} fill={NAVY} />
                : d.kind === 'station' ? <circle cx={d.x} cy={d.y} r={4.5} fill={d.status === 'open' ? TEAL : 'white'} stroke={TEAL} strokeWidth={2} />
                : <circle cx={d.x} cy={d.y} r={5} fill={GOLD} stroke={NAVY} strokeWidth={1} />}
              {l && <text x={l.x} y={l.y} textAnchor={l.anchor} fontSize={d.area || d.kind === 'site' ? 12 : 11}
                fontWeight={d.area || d.kind === 'site' || d.kind === 'end' ? 700 : 500} fill={NAVY}
                stroke="#f7f9fc" strokeWidth={3} paintOrder="stroke">{labelOf(d)}</text>}
            </g>
          )
        })}
      </svg>
      <figcaption className="mt-2 text-xs leading-relaxed text-slate-600">
        Drawn by Avasetu to scale from checked positions, north up.
        {ends.length === 2 && ' Gold dashes join the two ends MSRDC gives: the road itself bends between them.'}
        {stations.length > 1 && ' Filled teal: station open; hollow: not open yet.'}
        {site && ' The triangle is the middle of the site’s villages we can map; the dashed line is a straight line, not the road.'}
        {withAreas && ' White rings: our areas.'}
      </figcaption>
    </figure>
  )
}

export default function TrackerReference({ r, near }: { r: Ref; near: NearReference[] }) {
  const isStations = r.points.some((p) => p.kind === 'station')
  const listed = r.points.filter((p) => p.kind === 'village' || p.kind === 'station')
  const unplaced = listed.filter((p) => p.lat === undefined).length
  const dist = r.centre ? areaDistances(r.centre) : null
  return (
    <section aria-labelledby="ref-h" className="mt-10" data-testid="tracker-reference">
      <h2 id="ref-h" className="text-xl font-bold text-[#0f2340]">{r.heading}</h2>
      <p className="mt-2 max-w-3xl text-sm leading-relaxed text-slate-800">{r.intro}</p>

      {r.facts.length > 0 && (
        <dl className="mt-4 grid gap-x-6 gap-y-2 sm:grid-cols-2">
          {r.facts.map((f) => (
            <div key={f.label} className="border-b border-slate-100 pb-2">
              <dt className="text-xs font-semibold uppercase tracking-wide text-slate-500">{f.label}</dt>
              <dd className="text-sm font-medium text-slate-900">{f.value}</dd>
            </div>
          ))}
        </dl>
      )}

      <ReferenceMap r={r} withAreas={!isStations} />

      {dist && (
        <div className="mt-6">
          <h3 className="text-base font-bold text-[#0f2340]">How far it is from our areas</h3>
          <p className="text-xs text-slate-600">Straight-line distance to the middle of the site, not by road.</p>
          <ul className="mt-2 grid gap-1 text-sm sm:grid-cols-2" data-testid="reference-distances">
            {dist.map((d) => (
              <li key={d.slug}><Link href={areaGuidePath(d.slug)} className="font-semibold text-[#0f2340] underline-offset-2 hover:underline">{d.name}</Link>: about {d.km} km</li>
            ))}
          </ul>
        </div>
      )}

      {listed.length > 0 && (
        <div className="mt-6 overflow-x-auto">
          <table className="w-full min-w-[22rem] text-left text-sm" data-testid="reference-list">
            <caption className="mb-2 text-left text-base font-bold text-[#0f2340]">{isStations ? 'Stations, in order along the line' : 'The villages'}</caption>
            <thead>
              <tr className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500">
                <th className="py-2 pr-3 font-semibold">{isStations ? 'Station' : 'Village'}</th>
                <th className="py-2 pr-3 font-semibold">{isStations ? 'Status' : r.unit}</th>
                {!isStations && <th className="py-2 font-semibold">On our map</th>}
              </tr>
            </thead>
            <tbody>
              {listed.map((p) => (
                <tr key={p.name} className="border-b border-slate-100">
                  <td className="py-1.5 pr-3 font-medium text-slate-900">{p.name}</td>
                  <td className="py-1.5 pr-3 text-slate-800">{isStations ? p.status : p.value !== undefined ? fmt(p.value) : '-'}</td>
                  {!isStations && <td className="py-1.5 text-slate-600">{p.lat !== undefined ? 'Yes' : 'Not yet'}</td>}
                </tr>
              ))}
            </tbody>
          </table>
          {unplaced > 0 && <p className="mt-2 text-xs text-slate-600">{unplaced} of {listed.length} have no checked position yet, so they are listed but not drawn.</p>}
        </div>
      )}

      {near.length > 0 && (
        <div className="mt-6">
          <h3 className="text-base font-bold text-[#0f2340]">{isStations ? 'Our projects near an open station' : 'Our projects near it'}</h3>
          <ul className="mt-2 space-y-2" data-testid="reference-near">
            {near.map((n) => (
              <li key={n.slug} className="text-sm">
                <Link href={projectPath(n)} className="font-semibold text-[#0f2340] underline-offset-2 hover:underline">{n.name}</Link>
                <span className="text-slate-700">: {n.km} km from {n.near}{n.fact ? `. ${n.fact}` : ''}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <p className="mt-6 text-xs leading-relaxed text-slate-600">
        Checked {trackerDate(r.checked_on)}. Sources:{' '}
        {r.sources.map((s, i) => (
          <React.Fragment key={s.url + s.name}>
            {i > 0 && '; '}
            <a href={s.url} target="_blank" rel="noopener noreferrer nofollow" className="underline underline-offset-2">{s.name}</a>
            {s.read_on && ` (read ${trackerDate(s.read_on)})`}
          </React.Fragment>
        ))}.
      </p>
    </section>
  )
}
