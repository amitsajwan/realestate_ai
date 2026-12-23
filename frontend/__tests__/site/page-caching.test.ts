// Pages are kept and remade in the background (ISR), never rendered on every visit (2026-12-04: the home page, the area pages,
// the area guides, /news and the trackers were rendered per visit and sent `no-store`).
import fs from 'fs'
import path from 'path'

const noStore = jest.fn()
const revalidatePath = jest.fn()
jest.mock('next/cache', () => ({ unstable_noStore: () => noStore(), revalidatePath: (...a: unknown[]) => revalidatePath(...a) }))

jest.mock('next/server', () => ({ NextResponse: { next: () => null, rewrite: () => null, redirect: () => null } }))

import { dontCacheThisRender } from '@/lib/site/noCacheOnError'
import { POST } from '@/app/internal/remake-built-pages/route'
import { GET as rebuildStarted, POST as rebuild } from '@/app/internal/rebuild/route'
import { routeOf } from '@/proxy'
import { KEEP_S } from '@/lib/site/api'
import { getAreaPairs } from '@/lib/site/compare'
import { agentOffers } from '@/lib/site/offers'

const APP = path.join(__dirname, '..', '..', 'app')
const pages = (dir: string): string[] => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
  e.isDirectory() ? pages(path.join(dir, e.name)) : e.name === 'page.tsx' ? [path.join(dir, e.name)] : [])

beforeEach(() => { noStore.mockClear(); revalidatePath.mockClear(); delete process.env.NEXT_PHASE; delete process.env.SITE_INTERNAL_TOKEN })

test('a failed read keeps a page out of the cache at runtime, but not while `next build` makes it with no API', async () => {
  await dontCacheThisRender()
  expect(noStore).toHaveBeenCalledTimes(1)
  process.env.NEXT_PHASE = 'phase-production-build'
  await dontCacheThisRender()
  expect(noStore).toHaveBeenCalledTimes(1)
})

test('every kept page with a [segment] lists its params, else Next renders it on every visit', () => {
  const missing = pages(APP).filter((f) => {
    const src = fs.readFileSync(f, 'utf8')
    return /\[[^\]]+\]/.test(path.relative(APP, f)) && /export const revalidate = \d+/.test(src) && !/generateStaticParams/.test(src)
  }).map((f) => path.relative(APP, f))
  expect(missing).toEqual([])
})

// jsdom has no Response: the route's answer is its status and body
class FakeResponse { constructor(public body: unknown, public init: { status?: number } = {}) {} get status() { return this.init.status ?? 200 }
  static json(body: unknown, init?: { status?: number }) { return new FakeResponse(body, init) } }
;(globalThis as unknown as { Response: unknown }).Response ??= FakeResponse

test("the deploy has the pages built without data remade; a visitor's request cannot", async () => {
  // jsdom has no Request: a request is its Host header
  const req = (host: string) => ({ headers: { get: (k: string) => (k === 'host' ? host : null) } }) as unknown as Request
  expect((await POST(req('avasetu.in'))).status).toBe(403)
  expect(revalidatePath).not.toHaveBeenCalled()
  const read = jest.spyOn(fs.promises, 'readFile').mockResolvedValue(JSON.stringify({ routes: { '/': {}, '/news': {} } }))
  const ok = await POST(req('172.18.0.7:3000'))
  read.mockRestore()
  expect(ok.status).toBe(200)
  // the build's own pages, each by name: naming the whole site would throw away the copies kept from the last container
  expect(revalidatePath.mock.calls).toEqual([['/'], ['/news']])
})

// Next keeps a page only as long as the shortest of its reads. Two reads with their own window (30 s and 300 s) had every place page
// and area guide rendered again on nearly every crawler visit, and the check below for a number in the source saw neither (2026-12-23).
test('what a place page and an area guide read beside their own data is kept a day too', async () => {
  const windows: [string, unknown][] = []
  const real = global.fetch
  global.fetch = jest.fn(async (url: string, init?: { next?: { revalidate?: unknown } }) => {
    windows.push([String(url), init?.next?.revalidate])
    const listed = /sitemap\/listings/.test(String(url)) ? [{ agent_slug: 'house-deal', rera_no: 'P52100000001' }] : []
    return { ok: true, status: 200, json: async () => ({ items: listed, slug: 'house-deal' }) }
  }) as unknown as typeof fetch
  try {
    await agentOffers(KEEP_S)
    await getAreaPairs()
  } finally {
    global.fetch = real
  }
  expect(windows.length).toBeGreaterThanOrEqual(5)   // both sitemaps' entries, the agent, their listings, the pairs
  expect(windows.filter(([, w]) => w !== KEEP_S)).toEqual([])
})

test("a kept page never asks for agents' listings with their own short window", () => {
  const short = pages(APP).filter((f) => {
    const src = fs.readFileSync(f, 'utf8')
    return /export const revalidate = 86400/.test(src) && /(agentOffers|getSitemapEntries)\(\)/.test(src)
  }).map((f) => path.relative(APP, f))
  expect(short).toEqual([])
})

// ---- kept a day, remade on a change by the backend's page_rebuild loop (backend app/modules/seo/rebuild.py) --------------------
const files = (dir: string, name: RegExp): string[] => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
  e.isDirectory() ? files(path.join(dir, e.name), name) : name.test(e.name) ? [path.join(dir, e.name)] : [])
const ROOT = path.join(__dirname, '..', '..')

const call = (host: string, body: unknown, token?: string) => ({
  headers: { get: (k: string) => (k === 'host' ? host : k === 'x-internal-token' ? token ?? null : null) },
  json: async () => body,
}) as unknown as Request

test('a page is kept under the route that serves its address', () => {
  expect(routeOf('/')).toBe('/')
  expect(routeOf('/news/n1')).toBe('/news/n1')
  expect(routeOf('/projects')).toBe('/projects/all')
  expect(routeOf('/pune/kharadi')).toBe('/projects/area/kharadi')
  expect(routeOf('/pune/kharadi/ready-to-move')).toBe('/projects/area/kharadi/ready-to-move')
  expect(routeOf('/pune/kharadi/2-bhk')).toBe('/projects/area/kharadi/2-bhk')
  expect(routeOf('/pune/kharadi/vtp-urban-life')).toBe('/projects/vtp-urban-life')
  expect(routeOf('/pune/kharadi/vtp-urban-life/video')).toBe('/projects/vtp-urban-life/video')
})

test('the rebuild endpoint remakes the pages it is given, by their routes, only for the backend', async () => {
  expect((await rebuild(call('avasetu.in', { paths: ['/pune/kharadi'] }))).status).toBe(403)
  expect((await rebuildStarted(call('avasetu.in', null))).status).toBe(403)
  for (const paths of [[], Array(21).fill('/news'), ['/news?x=1'], ['https://x.example/'], ['/../etc'], [3], 'x']) {
    expect((await rebuild(call('172.18.0.7:3000', { paths }))).status).toBe(400)
  }
  expect(revalidatePath).not.toHaveBeenCalled()
  const ok = await rebuild(call('172.18.0.7:3000', { paths: ['/pune/kharadi', '/projects/area/kharadi', '/'] }))
  expect(ok.status).toBe(200)
  expect(revalidatePath.mock.calls).toEqual([['/projects/area/kharadi'], ['/']])   // a page each, never a layout
  expect(((await rebuildStarted(call('172.18.0.7:3000', null))) as unknown as { body: { started: string } }).body.started)
    .toMatch(/^\d{4}-/)
})

test('with SITE_INTERNAL_TOKEN set, only a caller with it remakes a page', async () => {
  process.env.SITE_INTERNAL_TOKEN = 'secret-token'
  expect((await rebuild(call('172.18.0.7:3000', { paths: ['/'] }))).status).toBe(403)
  expect((await rebuild(call('172.18.0.7:3000', { paths: ['/'] }, 'wrong-token!'))).status).toBe(403)
  expect((await rebuild(call('172.18.0.7:3000', { paths: ['/'] }, 'secret-token'))).status).toBe(200)
})

test('the pages remade on a change are kept a day, and so is every fetch they make', () => {
  expect(KEEP_S).toBe(86400)
  const DAY = ['2-bhk/[area]', '3-bhk/[area]', 'price/[band]/[area]', 'localities/[slug]', 'localities/[slug]/[community]',
    'localities/[slug]/from-space', 'localities/compare/[pair]', 'projects/area/[place]', 'projects/area/[place]/[...facet]',
    'projects/area/[place]/commute', 'projects/area/[place]/rent', 'projects/area/[place]/schools', 'projects/details-coming',
    'projects/upcoming', 'projects/upcoming/[slug]', 'projects/from-space', 'projects/[slug]', 'projects/[slug]/from-space',
    'projects/[slug]/video', 'projects/[slug]/video/[key]', 'builders/[slug]', 'guides/[slug]', 'work-hubs/[slug]', 'stamp-duty-pune']
  const short = DAY.filter((d) => {
    const m = /export const revalidate = (\d+)/.exec(fs.readFileSync(path.join(APP, d, 'page.tsx'), 'utf8'))
    return !m || Number(m[1]) !== KEEP_S
  })
  expect(short).toEqual([])
  // a numeric window in a page's own data reads would remake the page at that window instead (Next keeps the lowest)
  const numeric = [...files(path.join(ROOT, 'lib', 'site'), /\.tsx?$/), ...files(path.join(ROOT, 'components', 'localities'), /\.tsx?$/)]
    .filter((f) => /revalidate:\s*\d/.test(fs.readFileSync(f, 'utf8'))).map((f) => path.relative(ROOT, f))
  expect(numeric).toEqual([])
})

test("a route rendered per request does not keep its fetches either (else a sitemap keeps last day's dates)", () => {
  const missing = files(APP, /^route\.ts$/).filter((f) => {
    const src = fs.readFileSync(f, 'utf8')
    return /dynamic = 'force-dynamic'/.test(src) && !/fetchCache = 'force-no-store'/.test(src)
  }).map((f) => path.relative(APP, f))
  expect(missing).toEqual([])
})
