/**
 * A ceiling on the disk the site's kept pages use (Node only: started from instrumentation.ts).
 *
 * Next keeps every page it makes (ISR) as files in the container's own layer: .next/server/app/<path>.html, .rsc, .meta and a
 * .segments folder, about 550 KB a project page, plus the data cache in .next/cache/fetch-cache. Nothing ever removes them, so
 * the layer grows with every page made. After the 2026-12-04 deploy it took 6.3 GB in 12 hours (~9,300 project pages, ~4,400
 * files an hour) and the VM's disk reached 92%. Here the oldest kept pages are removed once the total passes the budget, down
 * to LOW_WATER of it. A removed page is made again on its next visit, as a page never visited is, so nothing breaks.
 *
 * Only what the server wrote is touched: files newer than the build (BUILD_ID's time), with a kept page's extensions, and never
 * a page the build made (prerender-manifest.json) nor the code beside them.
 */
import { promises as fs } from 'node:fs'
import path from 'node:path'

export const LOW_WATER = 0.85
const PAGE_EXT = /\.(html|rsc|meta|body)$/
const SEGMENTS = '.segments'

export interface Kept {
  key: string          // the page's path without extension (or the data-cache file)
  bytes: number
  newest: number       // ms: the last time any of its files was written
  paths: string[]      // files and .segments folders to remove together
}

/** The pages to remove, oldest first, so what is left fits in LOW_WATER x budget; none while the total is within the budget. */
export function toEvict(kept: Kept[], budgetBytes: number): Kept[] {
  const total = kept.reduce((n, k) => n + k.bytes, 0)
  if (budgetBytes <= 0 || total <= budgetBytes) return []
  const target = budgetBytes * LOW_WATER
  const out: Kept[] = []
  let left = total
  for (const k of [...kept].sort((a, b) => a.newest - b.newest)) {
    if (left <= target) break
    out.push(k)
    left -= k.bytes
  }
  return out
}

async function sizeOf(p: string): Promise<{ bytes: number; newest: number }> {
  const st = await fs.stat(p)
  if (!st.isDirectory()) return { bytes: st.size, newest: st.mtimeMs }
  let bytes = 0
  let newest = st.mtimeMs
  for (const name of await fs.readdir(p)) {
    const s = await sizeOf(path.join(p, name))
    bytes += s.bytes
    newest = Math.max(newest, s.newest)
  }
  return { bytes, newest }
}

/** The kept pages under `appDir` written after `builtAt`, grouped per page; `keep` holds the build's own pages (no extension). */
export async function scanPages(appDir: string, builtAt: number, keep: Set<string>): Promise<Kept[]> {
  const groups = new Map<string, Kept>()
  const add = (key: string, p: string, bytes: number, newest: number) => {
    const g = groups.get(key) ?? { key, bytes: 0, newest: 0, paths: [] }
    g.bytes += bytes
    g.newest = Math.max(g.newest, newest)
    g.paths.push(p)
    groups.set(key, g)
  }
  async function walk(dir: string): Promise<void> {
    let entries
    try {
      entries = await fs.readdir(dir, { withFileTypes: true })
    } catch {
      return
    }
    for (const e of entries) {
      const p = path.join(dir, e.name)
      try {
        if (e.isDirectory()) {
          if (e.name.endsWith(SEGMENTS)) {
            const s = await sizeOf(p)
            if (s.newest > builtAt) add(p.slice(0, -SEGMENTS.length), p, s.bytes, s.newest)
          } else {
            await walk(p)
          }
        } else if (PAGE_EXT.test(e.name)) {
          const st = await fs.stat(p)
          if (st.mtimeMs > builtAt) add(p.replace(PAGE_EXT, ''), p, st.size, st.mtimeMs)
        }
      } catch {
        // removed while we looked (the server remade it): skip
      }
    }
  }
  await walk(appDir)
  return [...groups.values()].filter((g) => !keep.has(path.relative(appDir, g.key).split(path.sep).join('/')))
}

/** Every file of the data cache (fetch-cache) as its own entry. */
export async function scanFiles(dir: string): Promise<Kept[]> {
  const out: Kept[] = []
  let names: string[] = []
  try {
    names = await fs.readdir(dir)
  } catch {
    return out
  }
  for (const name of names) {
    const p = path.join(dir, name)
    try {
      const st = await fs.stat(p)
      if (st.isFile()) out.push({ key: p, bytes: st.size, newest: st.mtimeMs, paths: [p] })
    } catch {
      // gone
    }
  }
  return out
}

/** The build's own pages ("projects/upcoming" for /projects/upcoming, "index" for /), which are never removed. */
export function builtPages(manifest: { routes?: Record<string, unknown> } | null): Set<string> {
  return new Set(Object.keys(manifest?.routes ?? {}).map((r) => (r === '/' ? 'index' : r.replace(/^\//, ''))))
}

export interface CapResult {
  totalBytes: number
  removed: number
  freedBytes: number
}

/** One pass: measure the kept pages under `distDir` (.next) and remove the oldest past the budget. */
export async function capOnce(distDir: string, budgetBytes: number): Promise<CapResult> {
  const builtAt = (await fs.stat(path.join(distDir, 'BUILD_ID'))).mtimeMs + 60_000
  let manifest = null
  try {
    manifest = JSON.parse(await fs.readFile(path.join(distDir, 'prerender-manifest.json'), 'utf8'))
  } catch {
    // no manifest: every runtime page counts
  }
  const kept = [
    ...(await scanPages(path.join(distDir, 'server', 'app'), builtAt, builtPages(manifest))),
    ...(await scanFiles(path.join(distDir, 'cache', 'fetch-cache'))),
  ]
  const gone = toEvict(kept, budgetBytes)
  let freed = 0
  for (const k of gone) {
    for (const p of k.paths) await fs.rm(p, { recursive: true, force: true }).catch(() => undefined)
    freed += k.bytes
  }
  return { totalBytes: kept.reduce((n, k) => n + k.bytes, 0), removed: gone.length, freedBytes: freed }
}

/** The copies that outlive the container (cache-handler.js, KEPT_PAGES_DIR): the oldest go once they pass their own budget. */
export async function capCopies(dir: string, budgetBytes: number): Promise<CapResult> {
  const kept = await scanFiles(path.join(dir, 'pages'))
  const gone = toEvict(kept, budgetBytes)
  for (const k of gone) await fs.rm(k.key, { force: true }).catch(() => undefined)
  return { totalBytes: kept.reduce((n, k) => n + k.bytes, 0), removed: gone.length, freedBytes: gone.reduce((n, k) => n + k.bytes, 0) }
}

const EVERY_MS = 10 * 60 * 1000

/** Start the pass every 10 minutes (the first two minutes after start). PAGE_CACHE_MB: the budget; 0 turns it off. The copies in
 *  KEPT_PAGES_DIR have KEPT_PAGES_MB (about 150 KB a page). */
export function startPageCacheCap(distDir = path.join(process.cwd(), '.next')): void {
  const mb = Number(process.env.PAGE_CACHE_MB ?? 6144)
  const copies = process.env.KEPT_PAGES_DIR
  const copiesMb = Number(process.env.KEPT_PAGES_MB ?? 1024)
  if (!Number.isFinite(mb) || mb <= 0) return
  let running = false
  const pass = async () => {
    if (running) return
    running = true
    try {
      const r = await capOnce(distDir, mb * 2 ** 20)
      if (r.removed) {
        console.log(`page cache: ${Math.round(r.totalBytes / 2 ** 20)} MB kept, over ${mb} MB: removed the ${r.removed} oldest ` +
          `(${Math.round(r.freedBytes / 2 ** 20)} MB)`)
      }
      if (copies && copiesMb > 0) await capCopies(copies, copiesMb * 2 ** 20)
    } catch (e) {
      console.warn(`page cache: could not measure (${(e as Error).message})`)
    } finally {
      running = false
    }
  }
  setTimeout(pass, 2 * 60 * 1000).unref()
  setInterval(pass, EVERY_MS).unref()
}
