// What the 2026-12-01 audit of ~950 live pages found, each pinned: builder and project results in MahaRERA's capitals, builder
// titles past 70 characters, descriptions past 160, video pages described in a fragment, weekly digests with one shared title,
// and pages that answered 404 or noindex because a backend read failed for a moment.
jest.mock('next/navigation', () => ({ notFound: () => { throw new Error('NOT_FOUND') }, permanentRedirect: jest.fn(), usePathname: () => '/' }))
const mockBuilder = jest.fn()
jest.mock('@/lib/site/hubs', () => ({ ...jest.requireActual('@/lib/site/hubs'), getBuilder: (s: string) => mockBuilder(s) }))

import { generateMetadata as builderMetadata } from '@/app/builders/[slug]/page'
import { buildMarketingConfig } from '@/lib/marketing/config'
import { pageMetadata } from '@/lib/marketing/seo'
import { newsMetadata } from '@/lib/news/seo'
import { FIXTURE_NEWS } from '@/lib/news/fixtures'
import { getAreaCompare } from '@/lib/site/compare'
import { shortCompanyName } from '@/lib/site/format'
import { registerDescription } from '@/lib/site/projectSeo'
import type { RegisterProject } from '@/lib/site/register'
import { getHubsOrThrow } from '@/lib/site/research'

const cfg = buildMarketingConfig({ NEXT_PUBLIC_SITE_URL: 'https://site.example' })
const builder = (name: string) => ({
  slug: 'b', name, projects_count: 16, areas: [], active: 2, units_total: 900, units_booked: 600, with_dates: 16, moved_later: 1,
  avg_months_later: null, record_ok: true, moved_min: 3, brand: false, companies: [{ name: 'KUMAR PROPERTIES LLP', projects: 3 }], projects: [], indexable: true,
})

describe('builder pages', () => {
  it('say a builder MahaRERA files in capitals in normal case, and fit the title by dropping "Private Limited"', async () => {
    mockBuilder.mockResolvedValue(builder('KUMAR PROPERTIES AND PROMOTERS PRIVATE LIMITED'))
    const m = await builderMetadata({ params: Promise.resolve({ slug: 'b' }) })
    expect(String(m.title).length).toBeLessThanOrEqual(70)
    expect(String(m.title)).toMatch(/^Kumar Properties and Promoters Projects in Pune \(16\)/)
    expect(String(m.description)).not.toMatch(/KUMAR|PRIVATE/)
    expect(String(m.description).length).toBeLessThanOrEqual(160)
  })

  it('keep a short name whole', async () => {
    mockBuilder.mockResolvedValue(builder('Kolte-Patil'))
    expect(String((await builderMetadata({ params: Promise.resolve({ slug: 'b' }) })).title)).toBe('Kolte-Patil Projects in Pune (16): Possession Dates and Delays')
  })

  it('drop only the legal tail of a company name', () => {
    expect(shortCompanyName('Kumar Properties and Promoters Private Limited')).toBe('Kumar Properties and Promoters')
    expect(shortCompanyName('Jindal Mittal Graha Nirman Pvt. Ltd.')).toBe('Jindal Mittal Graha Nirman')
    expect(shortCompanyName('Bagla Lahoti Associates LLP')).toBe('Bagla Lahoti Associates')
    expect(shortCompanyName('Kolte-Patil')).toBe('Kolte-Patil')
  })
})

describe('project results', () => {
  const P = {
    slug: 'amorapolis-baner', name: 'Amorapolis', regno: 'PM1260002602786', promoter: 'KRISNA NIRMAAN SKYSCRAPER LLP', pincode: null,
    area: { key: 'baner', slug: 'baner', name: 'Baner' }, completion_now: '2029-12-31', completion_at_registration: '2029-12-31',
    units_total: 54, units_booked: 0, details_read_at: null, listed_or_updated: null, maharera_url: null,
    paragraph: '', indexable: true, same_area: [], source: 'MahaRERA public records',
  } as unknown as RegisterProject

  it('name the builder in normal case and repeat no name the result already says', () => {
    const d = registerDescription(P)
    expect(d).toMatch(/^Amorapolis by Krisna Nirmaan Skyscraper LLP, Baner, Pune\./)
    expect(d).not.toMatch(/KRISNA|LLP,.*LLP/)
  })
})

describe('every page', () => {
  it('fits its description into 160 characters at a sentence or a word', () => {
    const long = 'How many MahaRERA-registered projects each Pune area has, how many homes are booked, when projects are due. ' +
      'Updated every day from the register, with the dates builders moved and the areas where most homes were booked this year.'
    const d = String(pageMetadata(cfg, { title: 't', description: long, path: '/x' }).description)
    expect(d.length).toBeLessThanOrEqual(160)
    expect(d).toBe('How many MahaRERA-registered projects each Pune area has, how many homes are booked, when projects are due.')
  })
})

describe('weekly digests', () => {
  it('say their week in the title, so no two share one', () => {
    const base = { ...FIXTURE_NEWS[1], headline: 'Kharadi and Wagholi this week' }
    const a = String(newsMetadata(cfg, { ...base, id: 'digest-2026-w47', published_at: '2026-11-23T03:30:00Z' }).title)
    const b = String(newsMetadata(cfg, { ...base, id: 'digest-2026-w48', published_at: '2026-11-30T03:30:00Z' }).title)
    expect(a).toBe('Kharadi and Wagholi this week, 23 Nov 2026 | Avasetu')
    expect(b).not.toBe(a)
    expect(String(newsMetadata(cfg, { ...base, id: 'some-story' }).title)).toBe('Kharadi and Wagholi this week | Avasetu')
  })
})

describe('a backend read that fails is an error Google retries, never a 404 or noindex it keeps', () => {
  const realFetch = global.fetch
  afterEach(() => { global.fetch = realFetch })

  it('area comparison: a 5xx or a timeout throws, a real 404 is null', async () => {
    global.fetch = jest.fn(async () => ({ ok: false, status: 503, json: async () => ({}) })) as never
    await expect(getAreaCompare('kharadi-vs-wagholi')).rejects.toThrow('temporarily unavailable')
    global.fetch = jest.fn(async () => { throw new Error('timeout') }) as never
    await expect(getAreaCompare('kharadi-vs-wagholi')).rejects.toThrow('temporarily unavailable')
    global.fetch = jest.fn(async () => ({ ok: false, status: 404, json: async () => ({ detail: 'no such pair' }) })) as never
    await expect(getAreaCompare('kharadi-vs-wagholi')).resolves.toBeNull()
  })

  it('work hubs: a 5xx or a timeout throws instead of an empty list that makes the page noindex', async () => {
    global.fetch = jest.fn(async () => ({ ok: false, status: 502, json: async () => null })) as never
    await expect(getHubsOrThrow()).rejects.toThrow('temporarily unavailable')
    global.fetch = jest.fn(async () => { throw new Error('timeout') }) as never
    await expect(getHubsOrThrow()).rejects.toThrow('temporarily unavailable')
  })
})
