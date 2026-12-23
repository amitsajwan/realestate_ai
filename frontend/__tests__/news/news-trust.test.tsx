import React from 'react'
import { render, screen, within } from '@testing-library/react'
import EditorialPolicyPage, { metadata as editorialMeta } from '@/app/editorial-policy/page'
import HowWeCheckPage, { metadata as checkMeta } from '@/app/how-we-check/page'
import CorrectionsPage, { metadata as correctionsMeta } from '@/app/corrections/page'
import NewsroomPage, { metadata as newsroomMeta } from '@/app/about/newsroom/page'
import NewsArticle from '@/components/news/NewsArticle'
import SiteFooter from '@/components/marketing/SiteFooter'
import sitemap from '@/lib/site/sitemap'
import { buildMarketingConfig } from '@/lib/marketing/config'
import { organizationJsonLd } from '@/lib/marketing/seo'
import { cleanNewsItem, storyKind } from '@/lib/news/data'
import { cleanCorrectionsLog } from '@/lib/news/corrections'
import { FIXTURE_NEWS } from '@/lib/news/fixtures'
import { newsJsonLd } from '@/lib/news/seo'

// The newsroom's trust pages and story kinds (owner 2026-11-28): Google credits the outlets we summarise unless it can see who
// stands behind our reporting and by what rules. The byline is the Avasetu team; no person is ever named.
jest.mock('@/components/site/ChatWidget', () => ({ __esModule: true, default: () => null }))
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn() }), usePathname: () => '/editorial-policy', notFound: () => { throw new Error('404') } }))
jest.mock('@/lib/site/noCacheOnError', () => ({ dontCacheThisRender: async () => undefined }))

const cfg = buildMarketingConfig({ NEXT_PUBLIC_SITE_URL: 'https://site.example' })
const report = FIXTURE_NEWS[1]
const digest = FIXTURE_NEWS.find((n) => n.kind === 'digest')!
const data = FIXTURE_NEWS.find((n) => n.story_kind === 'data')!
const analysis = FIXTURE_NEWS.find((n) => n.story_kind === 'analysis')!

/** What a personal name looks like on a page: a title before a capitalised word, "By <First> <Last>", an editor named, or a
 *  name we know is a person's (an agent's, from our own records). The pages must say "Avasetu team" instead. */
const PERSONAL = [
  /\b(Mr|Mrs|Ms|Dr|Shri|Smt|Sri)\.?\s+[A-Z][a-z]+/,
  /\bBy (?!the\b)[A-Z][a-z]+ [A-Z][a-z]+/,
  /\b([Ee]ditor|[Rr]eporter|[Ff]ounder|[Ww]ritten by)\s*:?\s+(?!the\b)[A-Z][a-z]+ [A-Z][a-z]+/,
  /Kausar|Patanwala/,
]
const expectNoPersonalName = (text: string) => { for (const re of PERSONAL) expect(text).not.toMatch(re) }

beforeAll(() => { process.env.SITE_USE_FIXTURES = '1' })
afterAll(() => { delete process.env.SITE_USE_FIXTURES })

describe('trust pages', () => {
  const pages: Array<[string, () => Promise<React.ReactElement> | React.ReactElement, string, { title?: unknown; alternates?: { canonical?: unknown } | null }]> = [
    ['editorial-policy', () => EditorialPolicyPage(), '/editorial-policy', editorialMeta],
    ['how-we-check', () => HowWeCheckPage(), '/how-we-check', checkMeta],
    ['corrections', () => CorrectionsPage(), '/corrections', correctionsMeta],
    ['newsroom', () => NewsroomPage(), '/about/newsroom', newsroomMeta],
  ]

  it.each(pages)('%s renders, is signed by the Avasetu team and dated, and names no person', async (testId, page, path, meta) => {
    const { container } = render(await page())
    const article = screen.getByTestId(testId)
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument()
    expect(screen.getByTestId('policy-byline')).toHaveTextContent('By the Avasetu team · Updated 28 November 2026')
    expect(article.textContent).toContain('Avasetu team')
    expectNoPersonalName(container.textContent!)
    expect(String(meta.title).length).toBeLessThanOrEqual(70)
    expect(String(meta.alternates?.canonical)).toMatch(new RegExp(path.replace(/\//g, '\\/') + '$'))
    // every page links the other three policies
    const nav = screen.getByRole('navigation', { name: 'Our newsroom policies' })
    expect(within(nav).getAllByRole('link')).toHaveLength(3)
  })

  it('the editorial policy says what we cover, how AI is used, how we make money and what we never do', () => {
    render(<EditorialPolicyPage />)
    expect(screen.getByRole('region', { name: 'What we cover' })).toHaveTextContent(/Pune homes/)
    const ai = screen.getByRole('region', { name: 'How we use AI' })
    expect(ai).toHaveTextContent(/Rules come first/)
    expect(ai).toHaveTextContent(/No AI publishes on its own judgement/)
    expect(ai).toHaveTextContent(/fall back to fixed wording/)
    const money = document.getElementById('independence')!.closest('section')!
    expect(money).toHaveTextContent(/property agents and listing partners, never from buyers/)
    expect(money).toHaveTextContent(/No agent, builder or listing partner pays for a story/)
    const never = screen.getByRole('region', { name: 'What we never do' })
    for (const t of [/paid or sponsored news/, /religion, caste or community/, /school fees/, /guaranteed returns/]) expect(never).toHaveTextContent(t)
  })

  it('how we check covers each kind of fact, and an opening waits for a person', () => {
    render(<HowWeCheckPage />)
    for (const name of ['Project facts', 'Prices', 'Drive times and distances', 'Rent', 'Schools', 'Tracker status']) {
      expect(screen.getByRole('region', { name })).toBeInTheDocument()
    }
    expect(screen.getByRole('region', { name: 'Rent' })).toHaveTextContent(/number of listings/)
    expect(screen.getByRole('region', { name: 'Schools' })).toHaveTextContent(/official lists of affiliated schools published by CBSE and CISCE/)
    expect(screen.getByRole('region', { name: 'Tracker status' })).toHaveTextContent(/waits for a person/)
  })

  it('the corrections page gives the policy and lists each correction with its story', async () => {
    render(await CorrectionsPage())
    expect(screen.getByRole('region', { name: 'What we do' })).toHaveTextContent(/within one working day/)
    expect(screen.getByTestId('corrections-contact')).toHaveTextContent(/enquiry form/)
    const log = screen.getByTestId('corrections-log')
    expect(within(log).getByRole('link', { name: analysis.headline })).toHaveAttribute('href', `/news/${analysis.id}`)
    expect(log).toHaveTextContent('27 Nov 2026')
  })

  describe('the corrections log from the API', () => {
    const realFetch = global.fetch
    beforeEach(() => { delete process.env.SITE_USE_FIXTURES })
    afterEach(() => { global.fetch = realFetch; process.env.SITE_USE_FIXTURES = '1' })
    const reply = (status: number, body: unknown) => {
      global.fetch = jest.fn(async () => ({ ok: status < 400, status, json: async () => body })) as unknown as typeof fetch
    }

    it('says "No corrections yet" when the log is empty, and while the backend has no log yet (404)', async () => {
      for (const [status, body] of [[200, []], [404, null]] as const) {
        reply(status, body)
        const { unmount } = render(await CorrectionsPage())
        expect(screen.getByTestId('corrections-log')).toHaveTextContent('No corrections yet.')
        unmount()
      }
    })

    it('says the log is not loading on an outage, never that there are none', async () => {
      reply(503, null)
      render(await CorrectionsPage())
      const log = screen.getByTestId('corrections-log')
      expect(log).toHaveTextContent(/not loading right now/)
      expect(log).not.toHaveTextContent('No corrections yet')
    })

    it('keeps only rows with words and a plain story address', () => {
      expect(cleanCorrectionsLog([
        { id: 'a-1', slug: 'story-a', headline: 'A', date: '2026-11-27', text: ' Fixed the count. ' },
        { id: 'b', slug: 'javascript:alert(1)', text: 'x' }, { id: 'c', slug: 'c', text: '' }, null, 'x',
        { id: 'only-id', text: 'Slug falls back to the id.' },
      ])).toEqual([
        { id: 'a-1', slug: 'story-a', headline: 'A', date: '2026-11-27', text: 'Fixed the count.' },
        { id: 'only-id', slug: 'only-id', headline: '', date: '', text: 'Slug falls back to the id.' },
      ])
      expect(cleanCorrectionsLog({ items: [{ slug: 's', text: 't' }] })).toHaveLength(1)
      expect(cleanCorrectionsLog(undefined)).toEqual([])
    })
  })
})

describe('story kinds from the API', () => {
  it('reads kind "data" / "analysis" / "report" as a story of that kind; older replies are reports', () => {
    expect(cleanNewsItem({ id: '1', headline: 'H', kind: 'data' })).toMatchObject({ kind: 'story', story_kind: 'data' })
    expect(cleanNewsItem({ id: '1', headline: 'H', kind: 'analysis' })).toMatchObject({ kind: 'story', story_kind: 'analysis' })
    expect(cleanNewsItem({ id: '1', headline: 'H', kind: 'story', story_kind: 'data' })!.story_kind).toBe('data')
    const old = cleanNewsItem({ id: '1', headline: 'H', kind: 'story' })!
    expect(old.story_kind).toBeUndefined()
    expect(storyKind(old)).toBe('report')
    expect(storyKind(cleanNewsItem({ id: 'd', headline: 'H', kind: 'digest' })!)).toBeNull()
  })

  it('reads the new fields defensively: tables as rows of cells or of objects, a check as a list or an object, https records only', () => {
    const item = cleanNewsItem({
      id: '1', headline: 'H', kind: 'data',
      table: { rows: [{ Project: 'A', Booked: 12 }, { Project: 'B', Booked: 1200 }, {}] },
      our_check: ['Two projects within 2 km.', '  ', 3],
      records: [{ name: 'MahaRERA', url: 'https://maharera.maharashtra.gov.in/x' }, { name: 'Bad', url: 'javascript:x' }, { url: 'https://x' }],
      corrections: [{ date: '2026-11-27', text: 'Fixed.' }, { date: '2026-11-28' }],
    })!
    expect(item.table).toEqual({ caption: '', columns: ['Project', 'Booked'], rows: [['A', '12'], ['B', '1,200']] })
    expect(item.our_check).toEqual({ projects: [], drive_time: '', maharera: '', lines: ['Two projects within 2 km.'] })
    expect(item.records).toEqual([{ name: 'MahaRERA', url: 'https://maharera.maharashtra.gov.in/x' }, { name: 'Bad', url: null }])
    expect(item.corrections).toEqual([{ date: '2026-11-27', text: 'Fixed.' }])
    const check = cleanNewsItem({ id: '1', headline: 'H', our_check: { nearby: [{ name: 'P', slug: 'Bad Slug!', km: '1.2', units_total: 300 }], drive: '12 min' } })!
    expect(check.our_check).toEqual({ projects: [{ name: 'P', slug: null, path: null, distance_km: 1.2, homes: 300, possession: null }], drive_time: '12 min', maharera: '', lines: [] })
    // without them, an item is exactly as before
    const plain = cleanNewsItem({ id: '1', headline: 'H', table: 'x', our_check: {}, records: [], corrections: null })!
    for (const k of ['story_kind', 'table', 'our_check', 'records', 'corrections']) expect(plain).not.toHaveProperty(k)
  })
})

describe('news markup by kind', () => {
  const policies = {
    publishingPrinciples: 'https://site.example/editorial-policy', correctionsPolicy: 'https://site.example/corrections',
    verificationFactCheckingPolicy: 'https://site.example/how-we-check', masthead: 'https://site.example/about/newsroom',
    ownershipFundingInfo: 'https://site.example/editorial-policy#independence',
  }

  it('a report stays our summary of the outlet: NewsArticle, Summary, isBasedOn', () => {
    const ld = newsJsonLd(cfg, report)
    expect(ld['@type']).toBe('NewsArticle')
    expect(ld.creativeWorkStatus).toBe('Summary')
    expect((ld.isBasedOn as Record<string, unknown>).name).toBe(`${report.source_name} report`)
  })

  it('a data story is ours: no Summary, no outlet, its records as citations', () => {
    const ld = newsJsonLd(cfg, data)
    expect(ld['@type']).toBe('NewsArticle')
    expect(ld.creativeWorkStatus).toBeUndefined()
    expect(ld.isBasedOn).toBeUndefined()
    expect(ld.citation).toEqual([
      { '@type': 'CreativeWork', name: 'MahaRERA project register', url: 'https://maharera.maharashtra.gov.in/' },
      { '@type': 'CreativeWork', name: 'Quarterly progress filings, read 27 Nov 2026' },
    ])
    expect(JSON.stringify(ld)).not.toMatch(/Summary|summary written/)
  })

  it('an analysis is an AnalysisNewsArticle still based on the outlet, with its corrections', () => {
    const ld = newsJsonLd(cfg, analysis)
    expect(ld['@type']).toBe('AnalysisNewsArticle')
    expect((ld.isBasedOn as Record<string, unknown>).url).toBe(analysis.source_url)
    expect(ld.creativeWorkStatus).toBeUndefined()
    expect(ld.correction).toEqual([{ '@type': 'CorrectionComment', text: analysis.corrections![0].text, datePublished: '2026-11-27' }])
  })

  it('every story\'s publisher is a news organisation with our policies; the site-wide Organization has them too, without masthead', () => {
    for (const item of [report, data, analysis, digest]) {
      expect(newsJsonLd(cfg, item).publisher).toMatchObject({ '@type': 'NewsMediaOrganization', name: 'Avasetu', ...policies })
    }
    const { masthead, ...rest } = policies
    expect(masthead).toBeTruthy()
    expect(organizationJsonLd(cfg, 'd')).toMatchObject(rest)
  })
})

describe('the article page by kind', () => {
  it('a data story says it is from our records, shows its table and records, and no outlet source', () => {
    render(<NewsArticle item={data} />)
    expect(screen.getByTestId('summary-badge')).toHaveTextContent('From our records')
    const table = within(screen.getByTestId('news-table')).getByRole('table')
    expect(within(table).getAllByRole('columnheader').map((c) => c.textContent)).toEqual(['Project', 'Homes', 'Booked before', 'Booked now'])
    expect(within(table).getByRole('rowheader', { name: 'Sample Heights' })).toBeInTheDocument()
    expect(within(screen.getByTestId('news-records')).getByRole('heading')).toHaveTextContent('Our records')
    expect(screen.queryByTestId('news-sources')).toBeNull()
    expect(screen.queryByText(/Summary of a news report/)).toBeNull()
  })

  it('an analysis shows the Avasetu checked box, and its corrections at the end', () => {
    render(<NewsArticle item={analysis} />)
    const box = screen.getByTestId('avasetu-checked')
    expect(within(box).getByRole('heading')).toHaveTextContent('Avasetu checked')
    expect(within(box).getByRole('link', { name: 'Sample Towers' })).toHaveAttribute('href', '/pune/viman-nagar/sample-towers')
    expect(box).toHaveTextContent('Sample Towers: 0.8 km away, 412 homes, possession Dec 2028 (filed with MahaRERA)')
    expect(box).toHaveTextContent(/12 minutes at 9 am/)
    expect(screen.getByTestId('news-sources')).toHaveTextContent('Punekar News')
    expect(screen.getByTestId('news-corrections')).toHaveTextContent(`Corrected 27 Nov 2026: ${analysis.corrections![0].text}`)
  })

  it.each([['report', report], ['data', data], ['analysis', analysis], ['digest', digest]] as const)(
    'a %s ends with "About our reporting": what it is and the four policies', (kind, item) => {
      render(<NewsArticle item={item} />)
      const box = screen.getByTestId('about-our-reporting')
      expect(box).toHaveTextContent('Written and checked by the Avasetu team')
      expect(box).toHaveTextContent(kind === 'data' ? /our own records/ : kind === 'analysis' ? /Avasetu checked/ : kind === 'digest' ? /weekly round-up/ : /our summary of a report/)
      expect(within(box).getAllByRole('link').map((l) => l.getAttribute('href'))).toEqual(['/about/newsroom', '/editorial-policy', '/how-we-check', '/corrections'])
      expect(screen.queryByTestId('news-corrections')).toBe(kind === 'analysis' ? screen.getByTestId('news-corrections') : null)
    })
})

describe('linked from everywhere', () => {
  it('the footer of every page links the newsroom and its policies', () => {
    render(<SiteFooter cfg={cfg} />)
    const footer = screen.getByRole('contentinfo')
    for (const [name, href] of [['Our newsroom', '/about/newsroom'], ['Editorial policy', '/editorial-policy'], ['How we check facts', '/how-we-check'], ['Corrections', '/corrections']]) {
      expect(within(footer).getByRole('link', { name })).toHaveAttribute('href', href)
    }
  })

  it('the sitemap lists the four pages (llms.txt: __tests__/site/llms-txt.test.ts)', async () => {
    const urls = (await sitemap()).map((s) => s.url)
    for (const p of ['/editorial-policy', '/corrections', '/how-we-check', '/about/newsroom']) expect(urls.some((u) => u.endsWith(p))).toBe(true)
  })
})
