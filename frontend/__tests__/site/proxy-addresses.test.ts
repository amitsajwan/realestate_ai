// Area and project addresses (lib/site/paths.ts, proxy.ts route): /pune/<place>/... is served by the old routes, and the old
// addresses answer 308 to the new ones. jsdom has no Request: a request is its URL, a response a marker of what was done.
jest.mock('next/server', () => ({
  NextResponse: {
    next: () => ['next'],
    rewrite: (u: URL) => ['rewrite', u.pathname + u.search],
    redirect: (u: URL, status: number) => ['redirect', u.pathname + u.search, status],
  },
}))
import type { NextRequest } from 'next/server'
import { resetAddresses, route } from '@/proxy'
import { placePath, projectPath, projectSlugOf, siteAddress } from '@/lib/site/paths'

const ADDRESSES = {
  'tranquil-wagholi': '/pune/wagholi/tranquil-wagholi',
  'tranquil-1-wagholi': '/pune/wagholi/tranquil-wagholi',          // a renamed page's old slug
  'lodha-camelot-upper-kharadi': '/pune/upper-kharadi/lodha-camelot-upper-kharadi',
}

const go = (url: string) => route({ nextUrl: new URL(url) } as unknown as NextRequest)

beforeEach(() => {
  resetAddresses()
  process.env.SITE_API_URL = 'http://backend:8000'
  global.fetch = jest.fn(async () => ({ ok: true, json: async () => ({ addresses: ADDRESSES }) })) as unknown as typeof fetch
})

describe('old addresses move to /pune', () => {
  it('sends an old place page or list to the same page under /pune, with its query', async () => {
    expect(await go('https://avasetu.in/projects/area/kharadi')).toEqual(['redirect', '/pune/kharadi', 308])
    expect(await go('https://avasetu.in/projects/area/wagholi/top?src=whatsapp')).toEqual(['redirect', '/pune/wagholi/top?src=whatsapp', 308])
    expect(await go('https://avasetu.in/projects/area/lohegaon/ready-to-move/2-bhk')).toEqual(['redirect', '/pune/lohegaon/ready-to-move/2-bhk', 308])
  })

  it('sends an old project page, its sub-pages and its renamed slugs to the page under its place', async () => {
    expect(await go('https://avasetu.in/projects/tranquil-wagholi')).toEqual(['redirect', '/pune/wagholi/tranquil-wagholi', 308])
    expect(await go('https://avasetu.in/projects/tranquil-1-wagholi')).toEqual(['redirect', '/pune/wagholi/tranquil-wagholi', 308])
    expect(await go('https://avasetu.in/projects/tranquil-wagholi/video')).toEqual(['redirect', '/pune/wagholi/tranquil-wagholi/video', 308])
  })

  it('leaves a project with no place, and the pages under /projects that are not projects, where they are', async () => {
    expect(await go('https://avasetu.in/projects/gulmohar-city-pune')).toEqual(['next'])
    expect(await go('https://avasetu.in/projects/upcoming/x')).toEqual(['next'])
    expect(await go('https://avasetu.in/projects')).toEqual(['next'])
    expect(await go('https://avasetu.in/projects/from-space')).toEqual(['next'])
  })

  it('serves an old project page where it is when the address list cannot be read', async () => {
    global.fetch = jest.fn(async () => { throw new Error('down') }) as unknown as typeof fetch
    expect(await go('https://avasetu.in/projects/tranquil-wagholi')).toEqual(['next'])
  })

  it('uses the register page canonical when an old slug is missing from the address index', async () => {
    global.fetch = jest.fn(async (input) => {
      const url = String(input)
      if (url.endsWith('/register/addresses')) return { ok: true, json: async () => ({ addresses: {} }) } as Response
      return { ok: true, json: async () => ({ path: '/pune/kharadi/lodha-camelot-kharadi' }) } as Response
    }) as unknown as typeof fetch
    expect(await go('https://avasetu.in/projects/lodha-camelot?src=old')).toEqual(['redirect', '/pune/kharadi/lodha-camelot-kharadi?src=old', 308])
  })
})

describe('new addresses are served by the page code', () => {
  it('serves a place, its lists and research pages from the place routes', async () => {
    expect(await go('https://avasetu.in/pune/kharadi')).toEqual(['rewrite', '/projects/area/kharadi'])
    expect(await go('https://avasetu.in/pune/kharadi/top')).toEqual(['rewrite', '/projects/area/kharadi/top'])
    expect(await go('https://avasetu.in/pune/kharadi/2-bhk/possession-2027')).toEqual(['rewrite', '/projects/area/kharadi/2-bhk/possession-2027'])
    expect(await go('https://avasetu.in/pune/kharadi/schools')).toEqual(['rewrite', '/projects/area/kharadi/schools'])
    expect(await go('https://avasetu.in/pune/wagholi/under-50-lakh')).toEqual(['rewrite', '/projects/area/wagholi/under-50-lakh'])
  })

  it('serves a project and its sub-pages from the project routes', async () => {
    expect(await go('https://avasetu.in/pune/wagholi/tranquil-wagholi')).toEqual(['rewrite', '/projects/tranquil-wagholi'])
    expect(await go('https://avasetu.in/pune/wagholi/tranquil-wagholi/from-space')).toEqual(['rewrite', '/projects/tranquil-wagholi/from-space'])
  })

  it('moves a project asked for under the wrong place, or by a renamed slug, to its one address', async () => {
    expect(await go('https://avasetu.in/pune/kharadi/tranquil-wagholi')).toEqual(['redirect', '/pune/wagholi/tranquil-wagholi', 308])
    expect(await go('https://avasetu.in/pune/wagholi/tranquil-1-wagholi')).toEqual(['redirect', '/pune/wagholi/tranquil-wagholi', 308])
  })
})

describe('the address helpers', () => {
  it('builds addresses as the backend does', () => {
    expect(placePath('upper_kharadi')).toBe('/pune/upper-kharadi')
    expect(placePath('wagholi', 'top', null)).toBe('/pune/wagholi/top')
    expect(projectPath({ slug: 'x-wagholi', pune_place: { key: 'wagholi' } })).toBe('/pune/wagholi/x-wagholi')
    expect(projectPath({ slug: 'x-kharadi', area: { slug: 'kharadi' } })).toBe('/pune/kharadi/x-kharadi')
    expect(projectPath({ slug: 'x', path: '/pune/baner/x' })).toBe('/pune/baner/x')
    expect(projectPath({ slug: 'gulmohar-city-pune' })).toBe('/projects/gulmohar-city-pune')
  })

  it('reads a project slug from either address and never from a list', () => {
    expect(projectSlugOf('/pune/wagholi/tranquil-wagholi/video?x=1')).toBe('tranquil-wagholi')
    expect(projectSlugOf('/projects/tranquil-wagholi#enquire')).toBe('tranquil-wagholi')
    expect(projectSlugOf('/pune/wagholi/top')).toBeNull()
    expect(projectSlugOf('/projects/area/wagholi')).toBeNull()
  })
})

describe('an old place address the backend still sends', () => {
  it('is written in its current form, so no page names a 308 as its canonical or link', () => {
    expect(siteAddress('/projects/area/kharadi/top')).toBe('/pune/kharadi/top')
    expect(siteAddress('/pune/kharadi/top')).toBe('/pune/kharadi/top')
    expect(siteAddress('/projects/lodha-camelot')).toBe('/projects/lodha-camelot')
  })
})
