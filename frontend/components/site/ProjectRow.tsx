import React from 'react'
import Link from 'next/link'
import { formatPrice } from '@/lib/site/format'
import { projectPath } from '@/lib/site/paths'

export interface RowProject {
  slug: string; path?: string | null; name: string; bhk?: string | null
  price_from?: number | null; price_all_in?: boolean | null; possession?: string | null
  /** said only where the list gives them ("Projects near <name>") */
  km?: number; area?: string | null; sold_out?: boolean
}

export function howFar(km: number): string {
  return km < 0.1 ? 'under 100 m' : km < 1 ? `${Math.round(km * 1000)} m` : `${km.toFixed(1)} km`
}

/** One other project in a project page's lists (near it, or in its area): the name, its price alone on a line at the left so prices
 *  can be read down the list and the chat button never covers them, then sizes and possession. A sold-out one says so in the
 *  price's place. The spaces between the parts are for readers of the raw HTML. */
export default function ProjectRow({ s, gap, onOpen }: { s: RowProject; gap?: string | null; onOpen?: () => void }) {
  const holds = s.price_all_in == null ? '' : s.price_all_in ? ' all in' : ' + taxes'
  return (
    <li className="flex">
      <Link href={projectPath(s)} prefetch={false} onClick={onOpen}
        className={`flex min-h-[44px] w-full flex-col rounded-xl border border-slate-200 px-3.5 py-2.5 no-underline hover:border-[#0f2340] ${s.sold_out ? 'bg-slate-50' : 'bg-white'}`}>
        <span className="flex items-baseline justify-between gap-3">
          <span className="min-w-0 break-words font-semibold text-[#0f2340]">{s.name}</span>{' '}
          {s.km != null && <span className="shrink-0 text-sm font-semibold tabular-nums text-slate-700">{howFar(s.km)}</span>}
        </span>{' '}
        {(s.sold_out || s.price_from || s.km != null) && <span className="mt-1 flex items-baseline justify-between gap-3">
          {s.sold_out
            ? <span className="shrink-0 rounded-full bg-slate-200 px-2 py-0.5 text-xs font-semibold text-slate-700">Sold out</span>
            : s.price_from
              ? <span className="shrink-0 text-xs text-slate-600">from <span className="text-base font-bold tabular-nums text-[#0f2340]">{formatPrice(s.price_from)}</span>{holds}</span>
              // the area's own list leaves a missing price out, as it always has
              : s.km != null && <span className="shrink-0 text-sm font-semibold text-[#0f2340]">Price on request</span>}{' '}
          {s.area && <span className="min-w-0 text-right text-xs text-slate-600">{s.area}</span>}
        </span>}{' '}
        {(s.bhk || s.possession) && (
          <span className="mt-0.5 block text-sm text-slate-600 first-letter:uppercase">
            {s.bhk}{s.bhk && s.possession ? ' · ' : ''}
            {s.possession && <span className="sm:whitespace-nowrap">{`possession ${s.possession}`}</span>}
          </span>
        )}{' '}
        {gap && !s.sold_out && <span className="mt-1 block text-xs font-semibold text-slate-700" data-testid="price-gap">{gap}</span>}
      </Link>
    </li>
  )
}
