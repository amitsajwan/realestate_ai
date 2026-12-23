'use client'

import type { HealthGroup, HealthRow } from '@/lib/app/admin'
import { timeAgo } from '@/lib/app/format'

const DOT: Record<HealthRow['status'], string> = { ok: 'bg-green-600', warn: 'bg-amber-500', bad: 'bg-red-600' }
const WORD: Record<HealthRow['status'], string> = { ok: 'OK', warn: 'Check', bad: 'Fix now' }
const RANK: Record<HealthRow['status'], number> = { bad: 0, warn: 1, ok: 2 }

const GROUPS: [HealthGroup, string][] = [
  ['foundations', 'Site and server'],
  ['services', 'Outside services'],
  ['buyers', 'Buyers'],
  ['search', 'Google and search'],
  ['content', 'Posts and news'],
  ['facts', 'Project facts'],
]

const waiting = (r: HealthRow) => r.status !== 'ok' && (r.waits_for?.length ?? 0) > 0
const labels = (rows: HealthRow[]) => rows.map((r) => r.label).join(', ')

function HealthItem({ row }: { row: HealthRow }) {
  const dot = row.off ? 'bg-gray-300' : DOT[row.status]
  return (
    <li data-testid="health-row" data-status={row.status} className="flex gap-3 rounded-2xl border border-gray-200 bg-white p-3">
      <span aria-hidden className={`mt-1.5 h-3 w-3 shrink-0 rounded-full ${dot}`} />
      <div className="min-w-0 flex-1">
        <p className="font-semibold text-gray-900">
          {row.label} <span className="sr-only">{row.off ? 'Off' : WORD[row.status]}</span>
        </p>
        <p className="break-words text-sm text-gray-700">{row.text}</p>
        {row.status === 'bad' && !!row.stops?.length && <p className="mt-1 text-xs text-gray-700">Also stopped by it: {row.stops.join(', ')}</p>}
        {waiting(row)
          ? <p className="mt-1 text-xs text-gray-500">Waiting for {row.waits_for?.join(' and ')}: fix that first</p>
          : row.fix && row.status !== 'ok' && <p className="mt-1 text-xs text-gray-500">Fix: {row.fix}</p>}
        {row.last_output_at && <p className="mt-1 text-xs text-gray-500">Last did its work {timeAgo(row.last_output_at)}</p>}
        {row.fine_30d != null && row.fine_30d < 99 && <p className="mt-1 text-xs text-gray-500">Fine in {row.fine_30d}% of the last 30 days&apos; checks</p>}
        {row.last_run_at && <p className="mt-1 text-xs text-gray-500">Last run {timeAgo(row.last_run_at)}</p>}
      </div>
    </li>
  )
}

function Rows({ rows }: { rows: HealthRow[] }) {
  return <ul className="space-y-2 lg:grid lg:grid-cols-2 lg:gap-2 lg:space-y-0">{rows.map((h) => <HealthItem key={h.key} row={h} />)}</ul>
}

/** "Is anything down?", answered before any list. Down means buyers cannot use us; the rest is said, not shouted. */
function Verdict({ rows }: { rows: HealthRow[] }) {
  const red = rows.filter((r) => r.status === 'bad' && !waiting(r))
  const down = rows.filter((r) => r.status === 'bad' && r.level === 'down')
  const stopped = red.filter((r) => r.level !== 'down' && r.level !== 'todo')
  const [tone, head, line] = down.length
    ? ['border-red-300 bg-red-50 text-red-900', `Down: ${labels(down)}`, 'Buyers are affected. Fix this first.']
    : stopped.length
      ? ['border-amber-300 bg-amber-50 text-amber-900', 'Nothing is down for buyers', `Stopped behind it: ${labels(stopped)}`]
      : ['border-green-300 bg-green-50 text-green-900', 'Nothing is down', 'The site, the replies and the work behind them are running.']
  return (
    <div role="status" data-testid="health-verdict" className={`rounded-2xl border p-3 ${tone}`}>
      <p className="text-lg font-extrabold">{head}</p>
      <p className="text-sm">{line}</p>
    </div>
  )
}

/** Studio > Admin > Health: is anything down, then what needs somebody (red before amber, a cause before what waits for it), then
 *  everything that is fine, folded by group (owner review, 18 Dec 2026: OK lines mixed with problems hid "Fix now"). */
export function HealthBoard({ rows }: { rows: HealthRow[] }) {
  const order = (r: HealthRow) => (waiting(r) ? 10 : 0) + RANK[r.status] * 2 + (r.level === 'down' ? 0 : 1)
  const problems = rows.filter((h) => h.status !== 'ok').sort((a, b) => order(a) - order(b))
  const known = new Set(GROUPS.map(([g]) => g))
  return (
    <div className="space-y-2">
      <Verdict rows={rows} />
      {problems.length > 0 && <Rows rows={problems} />}
      {GROUPS.map(([group, title]) => {
        const all = rows.filter((r) => (r.group && known.has(r.group) ? r.group : 'foundations') === group)
        const fine = all.filter((r) => r.status === 'ok' && !r.off)
        const off = all.filter((r) => r.off)
        if (!fine.length && !off.length) return null
        return (
          <details key={group} className="rounded-2xl bg-white p-3 text-sm" data-testid={`health-group-${group}`}>
            <summary className="cursor-pointer font-semibold text-gray-800">
              {title}: {fine.length} of {all.length - off.length} fine{off.length ? `, ${off.length} off` : ''}
            </summary>
            <div className="mt-2"><Rows rows={[...fine, ...off]} /></div>
          </details>
        )
      })}
    </div>
  )
}
