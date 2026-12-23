/**
 * The site's kept pages outlive its container.
 *
 * Next keeps every page it makes inside the container (.next/server/app), and each release of the site starts a new container: on
 * 2026-12-23 that was three times, and each time ~2,500 kept pages were thrown away and rendered again while crawlers asked for
 * them, which is what held the CPU after a release. With KEPT_PAGES_DIR set (deploy/gcp/docker-compose.yml: a volume), each page
 * made is also written there, and a new container answers with that copy until it has made the page itself. The backend's
 * page_rebuild loop remakes every page after a release at its own slow pace, as before; now nobody waits for it.
 *
 * Everything else is Next's own file cache, which this extends (next.config.js `cacheHandler`). Without KEPT_PAGES_DIR (the build,
 * tests, a local run) it is exactly that. Any trouble with a copy means it is not used, never an error: the page is then rendered.
 *
 * A copy is used only when
 *   - this process has not made the page itself,
 *   - nobody asked for it to be remade since it was made (revalidatePath: the rebuild loop, the pages the build made empty),
 *   - the scripts and styles its HTML names are here (start.js brings earlier releases' files along).
 * It keeps the time it was made, so a copy over a day old is remade in the background on a visit, as any kept page is.
 */
const crypto = require('node:crypto')
const fsp = require('node:fs/promises')
const path = require('node:path')
const v8 = require('node:v8')
const zlib = require('node:zlib')
const { promisify } = require('node:util')
const FileSystemCache = require('next/dist/server/lib/incremental-cache/file-system-cache').default
const { SharedCacheControls } = require('next/dist/server/lib/incremental-cache/shared-cache-controls.external')
const { areTagsExpired } = require('next/dist/server/lib/incremental-cache/tags-manifest.external')
const { toRoute } = require('next/dist/server/lib/to-route')

const gzip = promisify(zlib.gzip)
const gunzip = promisify(zlib.gunzip)
const TAGS = 'x-next-cache-tags'
// Next's own limit on one kept read; it does not apply it once a cache handler is set (incremental-cache/index.js)
const MAX_FETCH_BYTES = 2 * 1024 * 1024

const made = new Set()        // pages this process made: from then on Next's own cache answers
const releases = new Map()    // build id -> are its files here
let buildId = null

const dir = () => process.env.KEPT_PAGES_DIR || ''
const copyPath = (key) => path.join(dir(), 'pages', crypto.createHash('sha256').update(key).digest('hex'))

class KeptPages extends FileSystemCache {
  async get(key, ctx) {
    if (!dir() || ctx.kind !== 'APP_PAGE' || ctx.isFallback || ctx.isRoutePPREnabled) return super.get(key, ctx)
    if (made.has(key)) return (await super.get(key, ctx)) ?? this.copyOf(key)   // the copy: its files here were removed for room
    return (await this.copyOf(key)) ?? super.get(key, ctx)
  }

  async set(key, data, ctx) {
    if (data && data.kind === 'FETCH' && JSON.stringify(data).length > MAX_FETCH_BYTES) return
    await super.set(key, data, ctx)
    if (!dir() || ctx.fetchCache || ctx.isFallback || ctx.isRoutePPREnabled || (data && data.kind !== 'APP_PAGE')) return
    made.add(key)
    try {
      // a page that is gone, moved or cannot be kept has no copy, and an older one of it must not come back with a release
      if (!data || (data.status && data.status !== 200) || !ctx.cacheControl || !ctx.cacheControl.revalidate) {
        await fsp.rm(copyPath(key), { force: true })
        return
      }
      const packed = await gzip(v8.serialize({ key, at: Date.now(), build: await this.build(), cacheControl: ctx.cacheControl, value: data }), { level: 1 })
      const to = copyPath(key)
      const part = `${to}.${process.pid}.${crypto.randomBytes(4).toString('hex')}.part`
      await fsp.mkdir(path.dirname(to), { recursive: true })
      await fsp.writeFile(part, packed)
      await fsp.rename(part, to)   // whole or not at all: during a release two containers share the folder
    } catch (e) {
      console.warn(`kept pages: ${key} not saved (${e.message})`)
    }
  }

  /** The page's copy as a cache entry, or null when there is none to use. */
  async copyOf(key) {
    try {
      const memory = FileSystemCache.memoryCache
      let entry = memory && memory.get(key)
      if (!entry || !entry.copy) {
        const c = v8.deserialize(await gunzip(await fsp.readFile(copyPath(key))))
        if (c.key !== key || !(await this.hasRelease(c.build))) return null
        entry = { lastModified: c.at, value: c.value, copy: c.cacheControl }
      }
      const tags = entry.value.headers && entry.value.headers[TAGS]
      if (typeof tags === 'string' && areTagsExpired(tags.split(','), entry.lastModified)) return null
      // how long the page is kept lives only in the memory of the process that made it: without it Next calls the page old at once
      SharedCacheControls.cacheControls.set(toRoute(key), entry.copy)
      if (memory && !made.has(key)) memory.set(key, entry)
      return entry
    } catch (e) {
      if (e.code !== 'ENOENT') console.warn(`kept pages: the copy of ${key} is not usable (${e.message})`)
      return null
    }
  }

  async build() {
    buildId ??= (await fsp.readFile(path.join(this.serverDistDir, '..', 'BUILD_ID'), 'utf8')).trim()
    return buildId
  }

  async hasRelease(id) {
    if (!releases.has(id)) {
      releases.set(id, await fsp.access(path.join(this.serverDistDir, '..', 'static', String(id))).then(() => true, () => false))
    }
    return releases.get(id)
  }
}

module.exports = KeptPages
