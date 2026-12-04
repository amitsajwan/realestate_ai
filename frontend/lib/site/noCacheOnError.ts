/** When a server-side fetch fails, tell Next.js not to keep this render, so an error page is never cached and the next visit retries.
 *
 *  Not during `next build`: the build has no API, so every read fails there, and a page that called this while it was built was
 *  made a per-visit page for good (2026-12-04: the home page, /news and the trackers were rendered on every visit, sent
 *  `no-store`, and never kept). A page built without its data is kept as made and remade on its first visit after the deploy,
 *  which deploy/gcp/rolling.sh makes before the new container takes visitors. */
export async function dontCacheThisRender(): Promise<void> {
  if (process.env.NEXT_PHASE === 'phase-production-build') return
  try {
    const { unstable_noStore } = await import('next/cache')
    unstable_noStore()
  } catch {
    // outside a Next.js render (tests): nothing to do
  }
}
