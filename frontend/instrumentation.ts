// Runs once when the server starts (Next's instrumentation hook). Node only: the Edge runtime has no ServerResponse.
export async function register() {
  if (process.env.NEXT_RUNTIME !== 'nodejs') return
  const [{ ServerResponse }, { keepOneLocation }] = await Promise.all([import('node:http'), import('./lib/site/singleLocation')])
  keepOneLocation(ServerResponse.prototype)   // a fresh redirect sent two Location headers: Search Console's "Redirect error"
  // the kept pages' files have a ceiling (PAGE_CACHE_MB): they filled the VM's disk to 92% in 12 hours (2026-12-05)
  if (process.env.NODE_ENV === 'production') (await import('./lib/site/pageCacheCap')).startPageCacheCap()
}
