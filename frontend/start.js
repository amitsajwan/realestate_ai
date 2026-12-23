/**
 * Starts the site in its container (Dockerfile CMD): brings the scripts and styles of earlier releases along, then runs Next's
 * server. A page kept from an earlier release (cache-handler.js) names that release's files, and so does a page a buyer still has
 * open. Next reads the list of files it may serve once, when it starts, so they must be in place before it does. Their names carry
 * a hash of what is in them, so releases share one folder. Never keeps the site from starting.
 */
const fs = require('node:fs')
const path = require('node:path')

const KEEP_DAYS = 30

/** Every file under `dir`, as paths relative to it. */
function filesIn(dir) {
  if (!fs.existsSync(dir)) return []
  return fs.readdirSync(dir, { recursive: true, withFileTypes: true }).filter((e) => e.isFile())
    .map((e) => path.relative(dir, path.join(e.parentPath, e.name)))
}

function copyInto(from, to, name) {
  const target = path.join(to, name)
  if (fs.existsSync(target)) return false
  fs.mkdirSync(path.dirname(target), { recursive: true })
  const part = `${target}.${process.pid}.part`
  fs.copyFileSync(path.join(from, name), part)
  fs.renameSync(part, target)
  return true
}

/** Saves this release's files in `kept`, forgets those no release of the last KEEP_DAYS had, and brings the rest into `own`. */
function bringFiles(own, kept, now = Date.now()) {
  const mine = filesIn(own)
  for (const name of mine) {
    copyInto(own, kept, name)
    fs.utimesSync(path.join(kept, name), new Date(now), new Date(now))
  }
  let brought = 0
  for (const name of filesIn(kept)) {
    const file = path.join(kept, name)
    if (now - fs.statSync(file).mtimeMs > KEEP_DAYS * 86400_000) fs.rmSync(file, { force: true })
    else if (!name.endsWith('.part') && copyInto(kept, own, name)) brought += 1
  }
  return brought
}

module.exports = { bringFiles, KEEP_DAYS }

if (require.main === module) {
  if (process.env.KEPT_PAGES_DIR) {
    try {
      const n = bringFiles(path.join(__dirname, '.next', 'static'), path.join(process.env.KEPT_PAGES_DIR, 'static'))
      console.log(`kept pages: ${n} files of earlier releases are here`)
    } catch (e) {
      console.warn(`kept pages: earlier releases' files not brought (${e.message})`)
    }
  }
  require('./server.js')
}
