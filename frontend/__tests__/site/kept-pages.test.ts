/** @jest-environment node */
// A release starts a new site container. The pages the last one made are answered from their copies (cache-handler.js), and the
// scripts those pages name come along (start.js). Each "container" here is the handler loaded afresh with its own .next folder.
import fs from 'fs'
import os from 'os'
import path from 'path'

const FILES = { ...fs, readFile: fs.promises.readFile, stat: fs.promises.stat, mkdir: (d: string) => fs.promises.mkdir(d, { recursive: true }), writeFile: fs.promises.writeFile }
const KEY = '/projects/area/kharadi'
const PAGE = { kind: 'APP_PAGE', html: '<p>42 projects</p>', rscData: Buffer.from('rsc'), headers: { 'x-next-cache-tags': '_N_T_/projects/area/kharadi' }, status: 200, segmentData: new Map([['/_tree', Buffer.from('seg')]]) }
const DAY = { revalidate: 86400, expire: 31536000 }
let root: string

beforeEach(() => { root = fs.mkdtempSync(path.join(os.tmpdir(), 'kept-')); process.env.KEPT_PAGES_DIR = path.join(root, 'volume') })
afterEach(() => { delete process.env.KEPT_PAGES_DIR; fs.rmSync(root, { recursive: true, force: true }) })

function container(build: string, others: string[] = []) {
  const next = path.join(root, build, '.next')
  for (const b of [build, ...others]) fs.mkdirSync(path.join(next, 'static', b), { recursive: true })
  fs.writeFileSync(path.join(next, 'BUILD_ID'), build)
  jest.resetModules()
  const Handler = require('../../cache-handler.js')
  const { SharedCacheControls } = require('next/dist/server/lib/incremental-cache/shared-cache-controls.external')
  const { tagsManifest } = require('next/dist/server/lib/incremental-cache/tags-manifest.external')
  SharedCacheControls.cacheControls.clear()
  tagsManifest.clear()
  const h = new Handler({ fs: FILES, flushToDisk: true, serverDistDir: path.join(next, 'server'), revalidatedTags: [], maxMemoryCacheSize: 1e7 })
  return { h, kept: () => SharedCacheControls.cacheControls.get(KEY), get: () => h.get(KEY, { kind: 'APP_PAGE' }), set: (v: unknown = PAGE, cacheControl: unknown = DAY) => h.set(KEY, v, { cacheControl }) }
}

test('a new release answers with the page the last one made, as old as it is and kept as long', async () => {
  const before = Date.now()
  await container('one').set()
  const two = container('two', ['one'])
  const got = await two.get()
  expect(got.value.html).toBe('<p>42 projects</p>')
  expect(got.value.rscData.toString()).toBe('rsc')
  expect(got.value.segmentData.get('/_tree').toString()).toBe('seg')
  expect(got.lastModified).toBeGreaterThanOrEqual(before)
  expect(got.lastModified).toBeLessThanOrEqual(Date.now())
  expect(two.kept()).toEqual(DAY)
  await two.set({ ...PAGE, html: '<p>43 projects</p>' })
  expect((await two.get()).value.html).toBe('<p>43 projects</p>')
})

test('a page asked to be remade is not answered from its copy', async () => {
  await container('one').set()
  const two = container('two', ['one'])
  expect(await two.get()).not.toBeNull()
  await new Promise((r) => setTimeout(r, 5))
  await two.h.revalidateTag('_N_T_/projects/area/kharadi')
  expect(await two.get()).toBeNull()
  await new Promise((r) => setTimeout(r, 5))
  await two.set({ ...PAGE, html: 'new' })
  expect((await two.get()).value.html).toBe('new')
})

test("a copy is left alone when its release's scripts are not here", async () => {
  await container('one').set()
  expect(await container('two').get()).toBeNull()
})

test('a page that is gone leaves no copy behind', async () => {
  const one = container('one')
  await one.set()
  await one.set({ ...PAGE, status: 404 })
  expect(await container('two', ['one']).get()).toBeNull()
})

test('a damaged copy is not used and breaks nothing', async () => {
  const warn = jest.spyOn(console, 'warn').mockImplementation(() => undefined)
  await container('one').set()
  const dir = path.join(root, 'volume', 'pages')
  for (const f of fs.readdirSync(dir)) fs.writeFileSync(path.join(dir, f), 'half a file')
  expect(await container('two', ['one']).get()).toBeNull()
  warn.mockRestore()
})

test('without KEPT_PAGES_DIR nothing is copied: the build and a local run use Next as it is', async () => {
  delete process.env.KEPT_PAGES_DIR
  const one = container('one')
  await one.set()
  expect((await one.get()).value.html).toBe('<p>42 projects</p>')
  expect(fs.existsSync(path.join(root, 'volume'))).toBe(false)
  expect(await container('two', ['one']).get()).toBeNull()
})

test("a read over 2 MB is not kept, as Next has it without a handler of one's own", async () => {
  const one = container('one')
  const read = (n: number) => ({ kind: 'FETCH', data: { headers: {}, body: 'x'.repeat(n), url: '' }, revalidate: 60 })
  await one.h.set('big', read(2 * 1024 * 1024), { fetchCache: true, tags: [] })
  await one.h.set('small', read(10), { fetchCache: true, tags: [] })
  expect(await one.h.get('big', { kind: 'FETCH', tags: [] })).toBeNull()
  expect(await one.h.get('small', { kind: 'FETCH', tags: [] })).not.toBeNull()
})

test("a release brings the last ones' scripts and forgets those of a month ago", () => {
  const { bringFiles, KEEP_DAYS } = require('../../start.js')
  const file = (p: string) => { fs.mkdirSync(path.dirname(p), { recursive: true }); fs.writeFileSync(p, p) }
  const kept = path.join(root, 'volume', 'static'), own = (b: string) => path.join(root, b, 'static')
  file(path.join(own('one'), 'chunks', 'a-1.js'))
  file(path.join(own('two'), 'chunks', 'b-2.js'))
  const now = Date.now(), day = 86400_000
  expect(bringFiles(own('one'), kept, now)).toBe(0)
  expect(bringFiles(own('two'), kept, now + day)).toBe(1)
  expect(fs.existsSync(path.join(own('two'), 'chunks', 'a-1.js'))).toBe(true)
  file(path.join(own('three'), 'c-3.js'))
  expect(bringFiles(own('three'), kept, now + (KEEP_DAYS + 1.5) * day)).toBe(0)
  expect(fs.readdirSync(path.join(kept, 'chunks'))).toEqual([])
})

test("the copies have their own ceiling: the oldest go first", async () => {
  const { capCopies } = require('../../lib/site/pageCacheCap')
  const dir = path.join(root, 'volume', 'pages')
  fs.mkdirSync(dir, { recursive: true })
  for (const [i, n] of ['old', 'mid', 'new'].entries()) {
    fs.writeFileSync(path.join(dir, n), 'x'.repeat(100))
    fs.utimesSync(path.join(dir, n), 1000 + i, 1000 + i)
  }
  expect((await capCopies(path.join(root, 'volume'), 250)).removed).toBe(1)
  expect(fs.readdirSync(dir).sort()).toEqual(['mid', 'new'])
})
