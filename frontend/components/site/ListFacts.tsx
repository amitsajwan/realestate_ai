import React from 'react'
import type { FacetGlance, FacetRow } from '@/lib/site/facets'
import { formatPrice } from '@/lib/site/format'

/** What a list says beyond price and dates: the land and court cases from MahaRERA's filing on each card, and a size or budget
 *  list in figures. A figure not known is left out, never guessed. */

const n = (v: number) => v.toLocaleString('en-IN')

/** "Also 2 BHK from ₹78 L": the project's other published sizes, on a list for one size. */
export function otherSizes(r: Pick<FacetRow, 'sizes'>, bhk: number): string {
  const others = (r.sizes ?? []).filter((s) => s.bhk !== bhk)
  return others.length ? `Also ${others.map((s) => `${s.bhk} BHK from ${formatPrice(s.from_inr)}`).join(' · ')}` : ''
}

export function CardRegisterFacts({ r }: { r: Pick<FacetRow, 'land' | 'court' | 'selling_pace' | 'builder_record'> }) {
  const land = r.land
  if (!land && !r.court && !r.selling_pace && !r.builder_record) return null
  const parts = land ? [
    `${n(land.acres)} acre${land.acres === 1 ? '' : 's'}`,
    land.open_space_pct != null ? `${n(land.open_space_pct)}% open space for residents` : null,
    land.homes_per_acre != null ? `${n(land.homes_per_acre)} homes an acre` : null,
  ].filter(Boolean).join(' · ') : ''
  return (
    <div className="mt-2 text-sm text-slate-700" data-testid="card-register-facts">
      {r.selling_pace && <p>Selling pace: {r.selling_pace}.</p>}
      {r.builder_record && <p>Builder&apos;s record on MahaRERA: {r.builder_record}.</p>}
      {land && <p>Land filed on MahaRERA{land.regno ? ` for registration ${land.regno}` : ''}: {parts}.</p>}
      {r.court && <p className={r.court.listed ? 'font-medium text-amber-800' : ''}>{r.court.text}</p>}
    </div>
  )
}

/** A project's court cases are known only where we have read its MahaRERA page: the line says for how many, and never takes an
 *  unread one as having none. */
function courtLine(c: NonNullable<FacetGlance['court']>, projects: number): string {
  const one = c.read === 1
  const said = c.listed === 0
    ? one ? 'The one project whose MahaRERA page we have read for this declares no litigation.'
      : `None of the ${c.read} projects whose MahaRERA page we have read for this declares any litigation.`
    : one ? 'The one project whose MahaRERA page we have read for this lists litigation. Its card says what.'
      : `Of the ${c.read} projects whose MahaRERA page we have read for this, ${c.listed} ${c.listed === 1 ? 'lists' : 'list'} litigation. Each card says what.`
  return projects > c.read ? `${said} We have not read it for the other ${projects - c.read}.` : said
}

export function ListGlance({ g, bhk, asOf }: { g: FacetGlance; bhk: number | null; asOf: string }) {
  const year = Number(asOf.slice(0, 4))
  const court = g.court
  if (!g.carpet && !g.possession.length && !court && !g.pace_median) return null
  return (
    <section aria-labelledby="glance-title" className="mt-4 max-w-3xl rounded-2xl border border-slate-200 bg-white p-4" data-testid="list-glance">
      <h2 id="glance-title" className="text-lg font-semibold text-slate-900">These {g.projects} projects at a glance</h2>
      <dl className="mt-2 space-y-2 text-sm text-slate-800">
        {g.carpet && (
          <div>
            <dt className="font-semibold">{bhk ? `${bhk} BHK carpet area` : 'Carpet area'}</dt>
            <dd>{g.carpet.low === g.carpet.high ? n(g.carpet.low) : `${n(g.carpet.low)} to ${n(g.carpet.high)}`} sq ft, where published ({g.carpet.projects} of {g.projects}).</dd>
          </div>
        )}
        {g.possession.length > 0 && (
          <div>
            <dt className="font-semibold">Completion year filed with MahaRERA</dt>
            <dd>{g.possession.map((x) => `${x.year}${x.year < year ? ' (passed)' : ''}: ${x.projects}`).join(' · ')}</dd>
          </div>
        )}
        {g.pace_median && (
          <div>
            <dt className="font-semibold">Selling pace</dt>
            <dd>{g.pace_median.replace(/: (\d+)% a year$/, ' books $1% of its homes a year')}. Each card says its own.</dd>
          </div>
        )}
        {court && (
          <div>
            <dt className="font-semibold">Court cases on MahaRERA</dt>
            <dd>{courtLine(court, g.projects)}</dd>
          </div>
        )}
      </dl>
    </section>
  )
}
