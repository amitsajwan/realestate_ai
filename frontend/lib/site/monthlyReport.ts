/** The monthly Pune report (backend areastats.report_month, docs/plan/seo-system.md 8b H4): homes booked and possession dates
 *  moved in one month, from Avasetu's own dated readings of MahaRERA. One dated page a month and its CSV. */
import { fixturesForced, serverApiBase, KEEP_S } from '@/lib/site/api'

export interface ReportArea { key: string; slug: string; name: string; compared: number; booked: number; with_bookings: number; moved: number }
interface Named { name: string; page?: string | null; regno: string; area: string }
export interface MonthlyReport {
  month: string
  label: string
  source: string
  totals: { compared: number; booked: number; with_bookings: number; moved: number }
  areas: ReportArea[]
  booked: Array<Named & { homes: number; registrations: number }>
  moved: Array<Named & { builder?: string; from: string; to: string; months: number }>
}

export const REPORT_BASE = '/pune-maharera-tracker'
export const reportPath = (month: string) => `${REPORT_BASE}/${month}`
const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/

const get = (path: string) => fetch(serverApiBase() + '/api/v1/public/areas/monthly-report' + path, {
  headers: { Accept: 'application/json' }, next: { revalidate: KEEP_S }, signal: AbortSignal.timeout(8000),
})

/** The months that have a report, newest first; none when the API cannot be read (the link and sitemap entry wait). */
export async function getReportMonths(): Promise<string[]> {
  if (fixturesForced()) return []
  try {
    const res = await get('')
    const body = res.ok ? await res.json() : null
    return Array.isArray(body?.months) ? body.months.filter((m: unknown) => typeof m === 'string' && MONTH_RE.test(m)) : []
  } catch {
    return []
  }
}

/** One month's report; null when there is none. A failed read throws: a 5xx is read again later, a 404 drops the page. */
export async function getMonthlyReport(month: string): Promise<MonthlyReport | null> {
  if (fixturesForced() || !MONTH_RE.test(month)) return null
  const res = await get('/' + month)
  if (res.status === 404) return null
  if (!res.ok) throw new Error('The monthly report is temporarily unavailable')
  return (await res.json()) as MonthlyReport
}

/** A cell for a spreadsheet: quoted, and a name that starts like a formula is kept as text. */
const cell = (v: string | number | null | undefined) => {
  const s = String(v ?? '')
  return `"${(typeof v === 'string' && /^[=+\-@]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`
}

export function reportCsv(r: MonthlyReport, siteUrl: string): string {
  const rows: Array<Array<string | number | null | undefined>> = [
    ['row', 'month', 'area', 'project', 'maharera_number', 'builder', 'homes_booked', 'projects_compared', 'projects_with_new_bookings',
      'projects_with_date_moved', 'date_before', 'date_now', 'months_later', 'page'],
    ...r.areas.map((a) => ['area', r.month, a.name, '', '', '', a.booked, a.compared, a.with_bookings, a.moved]),
    ...r.booked.map((p) => ['homes booked', r.month, p.area, p.name, p.registrations > 1 ? '' : p.regno, '', p.homes, '', '', '', '', '', '', p.page ? siteUrl + p.page : '']),
    ...r.moved.map((p) => ['date moved', r.month, p.area, p.name, p.regno, p.builder, '', '', '', '', p.from, p.to, p.months, p.page ? siteUrl + p.page : '']),
  ]
  return rows.map((row) => row.map(cell).join(',')).join('\r\n') + '\r\n'
}
