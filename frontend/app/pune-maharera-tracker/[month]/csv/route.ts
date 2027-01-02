import { getMarketingConfig } from '@/lib/marketing/config'
import { getMonthlyReport, reportCsv } from '@/lib/site/monthlyReport'

export const dynamic = 'force-dynamic'
export const fetchCache = 'force-no-store'

export async function GET(_req: Request, { params }: { params: Promise<{ month: string }> }): Promise<Response> {
  const report = await getMonthlyReport((await params).month)
  if (!report) return new Response('No report for this month', { status: 404 })
  return new Response(reportCsv(report, getMarketingConfig().siteUrl), {
    headers: {
      'Content-Type': 'text/csv; charset=utf-8',
      'Content-Disposition': `attachment; filename="pune-maharera-${report.month}.csv"`,
    },
  })
}
