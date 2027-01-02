/** @jest-environment node */
import React from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import MonthlyReportPage, { generateMetadata } from '@/app/pune-maharera-tracker/[month]/page'
import { GET as csv } from '@/app/pune-maharera-tracker/[month]/csv/route'
import { getReportMonths, reportCsv, type MonthlyReport } from '@/lib/site/monthlyReport'

jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <>{children}</> }))
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NEXT_NOT_FOUND') } }))

const REPORT: MonthlyReport = {
  month: '2026-12',
  label: 'December 2026',
  source: 'MahaRERA public records',
  totals: { compared: 400, booked: 31, with_bookings: 2, moved: 1 },
  areas: [{ key: 'wagholi', slug: 'wagholi', name: 'Wagholi', compared: 400, booked: 31, with_bookings: 2, moved: 1 }],
  booked: [
    { name: 'Green, Towers', regno: 'P1', area: 'Wagholi', page: '/pune/wagholi/green-towers', homes: 30, registrations: 2 },
    { name: '=Odd Name', regno: 'P3', area: 'Wagholi', page: null, homes: 1, registrations: 1 },
  ],
  moved: [{ name: 'Blue Park', regno: 'P2', builder: 'Blue Builders LLP', area: 'Wagholi', page: null, from: '2027-06-30', to: '2028-06-30', months: 12 }],
}

const answers = (body: unknown, status = 200) => jest.fn(async () => new Response(JSON.stringify(body), { status })) as unknown as typeof fetch
const params = Promise.resolve({ month: '2026-12' })

afterEach(() => jest.restoreAllMocks())

test('the page answers up top, names registrations and offers the CSV', async () => {
  global.fetch = answers(REPORT)
  const html = renderToStaticMarkup(await MonthlyReportPage({ params }))
  expect(html).toContain('rose by 31 homes across 2 projects')
  expect(html).toContain('1 project moved a possession date')
  expect(html).toContain('2 MahaRERA registrations together')
  expect(html).toContain('Blue Builders LLP, MahaRERA P2')
  expect(html).toContain('/pune-maharera-tracker/2026-12/csv')
  expect(html).toContain('"@type":"Dataset"')
})

test('a month without a report is not found and not indexed', async () => {
  global.fetch = answers({ detail: 'No report for this month' }, 404)
  await expect(MonthlyReportPage({ params })).rejects.toThrow('NEXT_NOT_FOUND')
  expect((await generateMetadata({ params })).robots).toEqual({ index: false, follow: true })
  expect((await csv(new Request('http://x'), { params })).status).toBe(404)
})

test('a failed read is an error, never a page that says there is no report', async () => {
  global.fetch = answers({}, 500)
  await expect(MonthlyReportPage({ params })).rejects.toThrow('temporarily unavailable')
  expect(await getReportMonths()).toEqual([])
})

test('the CSV quotes names and keeps one that looks like a formula as text', () => {
  const text = reportCsv(REPORT, 'https://example.in')
  expect(text).toContain('"Green, Towers"')
  expect(text).toContain(`"'=Odd Name"`)
  expect(text).toContain('"https://example.in/pune/wagholi/green-towers"')
  expect(text.split('\r\n')).toHaveLength(1 + REPORT.areas.length + REPORT.booked.length + REPORT.moved.length + 1)
})
