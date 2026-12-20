// The JavaScript a project page sends, from the last `npm run build`: the chunks its client components load, once each, raw and
// gzipped. The phone-page brief (step 3) wants this no bigger after the new look than before it. Usage:
//   node scripts/page-js-size.mjs [route]      route defaults to "projects/[slug]"
import { readFileSync, statSync } from 'node:fs'
import { gzipSync } from 'node:zlib'
import { createRequire } from 'node:module'

const route = process.argv[2] || 'projects/[slug]'
const manifest = {}
globalThis.__RSC_MANIFEST = manifest
createRequire(import.meta.url)(`../.next/server/app/${route}/page_client-reference-manifest.js`)
const [entry] = Object.values(manifest)
const files = new Set()
for (const m of Object.values(entry.clientModules)) {
  // chunks are listed as id, path, id, path ...
  for (const c of m.chunks || []) if (/\.js$/.test(c)) files.add(c)
}
let raw = 0, gz = 0
for (const f of files) {
  const path = `.next/${f}`
  try { raw += statSync(path).size; gz += gzipSync(readFileSync(path)).length } catch { /* a chunk of another build */ }
}
console.log(`${route}: ${files.size} chunks, ${raw} bytes, ${gz} bytes gzipped`)
