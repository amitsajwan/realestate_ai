// The news sitemap when the news API cannot be read. Found 2026-12-04: the list call timed out about one read in ten, and the
// route answered an empty sitemap with 200, cached for five minutes, which tells Google the site has no news.
;(global as any).Response = class {
  body: string; status: number; headers: Headers
  constructor(b: string, init: any) { this.body = b; this.status = init?.status ?? 200; this.headers = new Headers(init?.headers) }
  async text() { return this.body }
}

// eslint-disable-next-line @typescript-eslint/no-var-requires
const { GET } = require('@/app/news-sitemap.xml/route')

const realFetch = global.fetch
afterEach(() => { global.fetch = realFetch })

test('a news API that cannot be read gets a 503 to retry, never an empty sitemap that is kept', async () => {
  const calls: string[] = []
  global.fetch = jest.fn(async (url: string) => { calls.push(url); throw new Error('aborted') }) as any
  const res = await GET()
  expect(res.status).toBe(503)
  expect(res.headers.get('Retry-After')).toBe('120')
  expect(res.headers.get('Cache-Control')).toBe('no-store')
  expect(await res.text()).not.toContain('<urlset')
  expect(calls).toHaveLength(2)   // tried once more before giving up
})

test('a slow first call that works on the second try still serves the stories', async () => {
  let n = 0
  const story = { id: 'pune-homes-this-week-abc123', kind: 'story', headline: 'Pune homes this week', published_at: new Date().toISOString() }
  global.fetch = jest.fn(async () => {
    n += 1
    if (n === 1) throw new Error('aborted')
    return { ok: true, status: 200, json: async () => ({ items: [story] }) }
  }) as any
  const res = await GET()
  expect(res.status).toBe(200)
  expect(await res.text()).toContain('<urlset')
})

export {}
