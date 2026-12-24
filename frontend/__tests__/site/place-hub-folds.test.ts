// The pages a place hub takes in (lib/site/placeHub.ts): each folded address answers one permanent redirect straight to the hub's
// section (from its old /projects/area/ address too), leaves the sitemap and the lists, and the site's own links name the hub.
// jsdom has no Request: a request is its URL, a response a marker of what was done (as in proxy-addresses.test.ts).
jest.mock('next/server', () => ({
  NextResponse: {
    next: () => ['next'],
    rewrite: (u: URL) => ['rewrite', u.pathname + u.search],
    redirect: (u: URL, status: number) => ['redirect', u.pathname + u.search + u.hash, status],
  },
}))
import type { NextRequest } from 'next/server'
import { resetAddresses, route } from '@/proxy'
import { siteAddress } from '@/lib/site/paths'
import { foldedInto } from '@/lib/site/placeHub'
import { getFacets } from '@/lib/site/facets'
import { getResearchPages, researchPath } from '@/lib/site/research'

const go = (url: string) => route({ nextUrl: new URL(url) } as unknown as NextRequest)
const reply = (body: unknown) => jest.fn(async () => ({ ok: true, status: 200, json: async () => body })) as unknown as typeof fetch

beforeEach(() => {
  resetAddresses()
  process.env.SITE_API_URL = 'http://backend:8000'
  global.fetch = reply({ addresses: {} })
})

describe('which addresses fold into the Upper Kharadi hub', () => {
  it('the hub\'s New launches and commute pages, the old locality page and the guide; nothing else', () => {
    expect(foldedInto('/pune/upper-kharadi/new-launches')).toBe('/pune/upper-kharadi#new-launches')
    expect(foldedInto('/pune/upper-kharadi/commute/')).toBe('/pune/upper-kharadi#connectivity')
    expect(foldedInto('/localities/upper-kharadi?src=x')).toBe('/pune/upper-kharadi')
    expect(foldedInto('/guides/upper-kharadi/')).toBe('/pune/upper-kharadi')   // stage 2: the guide's text is the hub's "Living in"
    // the insight that only helped choose between the three areas (2026-12-24); the buying guides stay pages
    expect(foldedInto('/insights/kharadi-upper-kharadi-wagholi')).toBe('/pune/upper-kharadi#compare')
    expect(foldedInto('/insights/metro-kharadi-wagholi-approved-not-running')).toBeNull()
    for (const kept of ['/pune/upper-kharadi', '/pune/upper-kharadi/top', '/pune/upper-kharadi/2-bhk', '/pune/upper-kharadi/schools',
      '/pune/upper-kharadi/new-launches/2-bhk', '/pune/kharadi/new-launches', '/pune/wagholi/commute', '/localities/kharadi',
      '/localities/upper-kharadi/from-space', '/guides/mhada-pune-lottery', '/guides/kharadi', '/localities/compare/kharadi-vs-upper-kharadi']) {
      expect([kept, foldedInto(kept)]).toEqual([kept, null])
    }
  })
})

describe('a folded address answers one redirect to the hub', () => {
  it('from the new address, with its query before the section', async () => {
    expect(await go('https://avasetu.in/pune/upper-kharadi/new-launches')).toEqual(['redirect', '/pune/upper-kharadi#new-launches', 308])
    expect(await go('https://avasetu.in/pune/upper-kharadi/commute?src=whatsapp')).toEqual(['redirect', '/pune/upper-kharadi?src=whatsapp#connectivity', 308])
    expect(await go('https://avasetu.in/localities/upper-kharadi')).toEqual(['redirect', '/pune/upper-kharadi', 308])
    expect(await go('https://avasetu.in/guides/upper-kharadi?utm_source=x')).toEqual(['redirect', '/pune/upper-kharadi?utm_source=x', 308])
  })

  it('from the old /projects/area/ address straight to the hub, never through /pune/.../new-launches first', async () => {
    expect(await go('https://avasetu.in/projects/area/upper-kharadi/new-launches')).toEqual(['redirect', '/pune/upper-kharadi#new-launches', 308])
    expect(await go('https://avasetu.in/projects/area/upper-kharadi/commute')).toEqual(['redirect', '/pune/upper-kharadi#connectivity', 308])
  })

  it('leaves the hub, its other lists, other guides and other places as they were', async () => {
    expect(await go('https://avasetu.in/pune/upper-kharadi')).toEqual(['rewrite', '/projects/area/upper-kharadi'])
    expect(await go('https://avasetu.in/pune/upper-kharadi/2-bhk')).toEqual(['rewrite', '/projects/area/upper-kharadi/2-bhk'])
    expect(await go('https://avasetu.in/pune/kharadi/new-launches')).toEqual(['rewrite', '/projects/area/kharadi/new-launches'])
    expect(await go('https://avasetu.in/projects/area/upper-kharadi/top')).toEqual(['redirect', '/pune/upper-kharadi/top', 308])
    expect(await go('https://avasetu.in/guides/mhada-pune-lottery')).toEqual(['next'])
    expect(await go('https://avasetu.in/localities/kharadi')).toEqual(['next'])
  })
})

describe('the site never links to a folded address', () => {
  it('writes a folded address the backend sends as the hub\'s section', () => {
    expect(siteAddress('/projects/area/upper-kharadi/new-launches')).toBe('/pune/upper-kharadi#new-launches')
    expect(siteAddress('/pune/upper-kharadi/commute')).toBe('/pune/upper-kharadi#connectivity')
    expect(siteAddress('/projects/area/kharadi/new-launches')).toBe('/pune/kharadi/new-launches')
    expect(researchPath('upper-kharadi', 'commute')).toBe('/pune/upper-kharadi#connectivity')
    expect(researchPath('upper-kharadi', 'schools')).toBe('/pune/upper-kharadi/schools')
  })

  it('takes a folded list out of search (sitemap, chips, rows of lists) and keeps every other list', async () => {
    global.fetch = reply([
      { key: 'upper_kharadi|new-launches', path: '/projects/area/upper-kharadi/new-launches', place: 'upper_kharadi', place_slug: 'upper-kharadi', intent: 'new-launches', indexable: true },
      { key: 'upper_kharadi|all|bhk=2', path: '/projects/area/upper-kharadi/2-bhk', place: 'upper_kharadi', place_slug: 'upper-kharadi', intent: 'all', bhk: 2, indexable: true },
      { key: 'kharadi|new-launches', path: '/pune/kharadi/new-launches', place: 'kharadi', place_slug: 'kharadi', intent: 'new-launches', indexable: true },
    ])
    const got = await getFacets()
    expect(got.map((f) => [f.path, f.indexable])).toEqual([
      ['/pune/upper-kharadi#new-launches', false], ['/pune/upper-kharadi/2-bhk', true], ['/pune/kharadi/new-launches', true]])
  })

  it('takes a folded research page out of the sitemap and llms.txt', async () => {
    global.fetch = reply({ pages: [{ place: 'upper-kharadi', kind: 'commute' }, { place: 'upper-kharadi', kind: 'schools' }, { place: 'kharadi', kind: 'commute' }] })
    expect((await getResearchPages()).map((r) => `${r.place}/${r.kind}`)).toEqual(['upper-kharadi/schools', 'kharadi/commute'])
  })
})
