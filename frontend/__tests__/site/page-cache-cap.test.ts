// The site's kept pages filled the VM's disk to 92% in 12 hours (2026-12-05): the oldest go once they pass the budget.
import { promises as fs } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { builtPages, capOnce, toEvict, LOW_WATER, type Kept } from '@/lib/site/pageCacheCap'

const k = (key: string, bytes: number, newest: number): Kept => ({ key, bytes, newest, paths: [key] })

test('nothing is removed while the kept pages fit the budget', () => {
  expect(toEvict([k('a', 40, 1), k('b', 60, 2)], 100)).toEqual([])
  expect(toEvict([k('a', 400, 1)], 0)).toEqual([])   // 0 = off
})

test('past the budget the oldest pages go until what is left fits the low-water mark', () => {
  const kept = [k('new', 30, 30), k('old', 30, 10), k('mid', 30, 20), k('newest', 30, 40)]
  const gone = toEvict(kept, 100)   // 120 kept: down to 85
  expect(gone.map((g) => g.key)).toEqual(['old', 'mid'])
  expect(120 - 60).toBeLessThanOrEqual(100 * LOW_WATER)
})

test("the build's own pages are named as the files are", () => {
  expect(builtPages({ routes: { '/': {}, '/projects/upcoming': {} } })).toEqual(new Set(['index', 'projects/upcoming']))
  expect(builtPages(null)).toEqual(new Set())
})

async function write(p: string, bytes: number, at: number) {
  await fs.mkdir(path.dirname(p), { recursive: true })
  await fs.writeFile(p, Buffer.alloc(bytes))
  await fs.utimes(p, at / 1000, at / 1000)
}

test('one pass removes the oldest pages the server wrote, and never the code or the build\'s pages', async () => {
  const dist = await fs.mkdtemp(path.join(os.tmpdir(), 'pagecap-'))
  const app = path.join(dist, 'server', 'app')
  const built = Date.UTC(2026, 11, 4, 8, 0)
  const hour = 3600_000
  await write(path.join(dist, 'BUILD_ID'), 4, built)
  await fs.writeFile(path.join(dist, 'prerender-manifest.json'), JSON.stringify({ routes: { '/about': {} } }))
  await write(path.join(app, 'projects', '[slug]', 'page.js'), 500, built)                  // code: never
  await write(path.join(app, 'about.html'), 500, built + 5 * hour)                          // the build's page: never
  for (const [slug, at] of [['old', 1], ['mid', 2], ['new', 3]] as const) {
    await write(path.join(app, 'projects', `${slug}.html`), 300, built + at * hour)
    await write(path.join(app, 'projects', `${slug}.rsc`), 150, built + at * hour)
    await write(path.join(app, 'projects', `${slug}.meta`), 10, built + at * hour)
    await write(path.join(app, 'projects', `${slug}.segments`, '_tree.segment.rsc'), 40, built + at * hour)
    await fs.utimes(path.join(app, 'projects', `${slug}.segments`), (built + at * hour) / 1000, (built + at * hour) / 1000)
  }
  await write(path.join(dist, 'cache', 'fetch-cache', 'abc'), 100, built + 4 * hour)

  const r = await capOnce(dist, 1500)   // 3 pages x 500 + 100 of data = 1600: over, down to 1275
  expect(r).toEqual({ totalBytes: 1600, removed: 1, freedBytes: 500 })
  const left = (await fs.readdir(path.join(app, 'projects'))).sort()
  expect(left).toEqual(['[slug]', 'mid.html', 'mid.meta', 'mid.rsc', 'mid.segments', 'new.html', 'new.meta', 'new.rsc', 'new.segments'])
  expect(await fs.readdir(app)).toContain('about.html')
  expect((await capOnce(dist, 1500)).removed).toBe(0)
  await fs.rm(dist, { recursive: true, force: true })
})
