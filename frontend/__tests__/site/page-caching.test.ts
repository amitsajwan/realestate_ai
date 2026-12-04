// Pages are kept and remade in the background (ISR), never rendered on every visit (2026-12-04: the home page, the area pages,
// the area guides, /news and the trackers were rendered per visit and sent `no-store`).
import fs from 'fs'
import path from 'path'

const noStore = jest.fn()
const revalidatePath = jest.fn()
jest.mock('next/cache', () => ({ unstable_noStore: () => noStore(), revalidatePath: (...a: unknown[]) => revalidatePath(...a) }))

import { dontCacheThisRender } from '@/lib/site/noCacheOnError'
import { POST } from '@/app/internal/remake-built-pages/route'

const APP = path.join(__dirname, '..', '..', 'app')
const pages = (dir: string): string[] => fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) =>
  e.isDirectory() ? pages(path.join(dir, e.name)) : e.name === 'page.tsx' ? [path.join(dir, e.name)] : [])

beforeEach(() => { noStore.mockClear(); revalidatePath.mockClear(); delete process.env.NEXT_PHASE })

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
  static json(body: unknown) { return new FakeResponse(body) } }
;(globalThis as unknown as { Response: unknown }).Response ??= FakeResponse

test("the deploy has the pages built without data remade; a visitor's request cannot", async () => {
  // jsdom has no Request: a request is its Host header
  const req = (host: string) => ({ headers: { get: (k: string) => (k === 'host' ? host : null) } }) as unknown as Request
  expect((await POST(req('avasetu.in'))).status).toBe(403)
  expect(revalidatePath).not.toHaveBeenCalled()
  const ok = await POST(req('172.18.0.7:3000'))
  expect(ok.status).toBe(200)
  expect(revalidatePath.mock.calls).toEqual([['/', 'layout']])
})
