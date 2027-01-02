import robots, { CRAWL_TRAPS, PRIVATE_PATHS, SEO_TOOLS, TRAINING_ONLY } from '@/app/robots'
import { MOVED_UNTIL } from '@/lib/site/movedSitemap'

// robots.txt rules match by prefix: '/register' also shuts '/registered-...', so a new private path must never be the start of a
// page buyers and Google should reach. Every public page family, with a real-looking path each.
const PUBLIC = [
  '/', '/projects', '/projects/lodha-camelot-kharadi', '/projects/area/kharadi', '/projects/area/kharadi/new-launches',
  '/localities', '/localities/kharadi', '/localities/kharadi/eon-free-zone', '/builders', '/builders/lodha',
  '/2-bhk/kharadi', '/3-bhk/wagholi', '/price/under-80-lakh/wagholi', '/check', '/check/lodha-camelot-kharadi',
  '/news', '/insights', '/posts', '/guides/stamp-duty-pune', '/nri', '/pune-maharera-tracker', '/agent/avasetu', '/agents', '/for-agents',
  '/sitemap.xml', '/sitemaps/kharadi.xml', '/llms.txt',
]

describe('robots.txt never shuts a public page', () => {
  it.each(PUBLIC)('%s stays open to crawlers', (path) => {
    expect(PRIVATE_PATHS.filter((p) => path.startsWith(p))).toEqual([])
  })

  it('allows everything else and names the sitemap index, the news sitemap, the video sitemap and, for a while, the moved pages', () => {
    jest.useFakeTimers().setSystemTime(new Date('2027-01-02T00:00:00Z'))
    const r = robots()
    const rule = Array.isArray(r.rules) ? r.rules[0] : r.rules
    expect(rule.allow).toBe('/')
    expect(r.sitemap).toEqual([expect.stringMatching(/\/sitemap\.xml$/), expect.stringMatching(/\/news-sitemap\.xml$/),
      expect.stringMatching(/\/video-sitemap\.xml$/), expect.stringMatching(/\/sitemaps\/moved\.xml$/)])
    jest.setSystemTime(new Date(MOVED_UNTIL))
    expect(robots().sitemap).toHaveLength(3)
    jest.useRealTimers()
  })

  it('keeps crawlers off compare views, which come in endless combinations, and off nothing else', () => {
    const r = robots()
    const rule = Array.isArray(r.rules) ? r.rules[0] : r.rules
    expect(rule.disallow).toEqual(expect.arrayContaining(['/*?*compare=', '/compare']))
    // robots.txt wildcards as Google reads them: * is any run of characters, the rest a prefix
    const shut = (path: string) => CRAWL_TRAPS.some((p) => new RegExp('^' + p.replace(/[.?+^$()|[\]\\]/g, '\\$&').replace(/\*/g, '.*')).test(path))
    expect(shut('/projects?compare=godrej-ivara-pune%2Cvtp-altair-wagholi')).toBe(true)
    expect(shut('/projects?bhk=2&compare=a%2Cb')).toBe(true)
    expect(shut('/compare?projects=a%2Cb')).toBe(true)
    expect(PUBLIC.filter(shut)).toEqual([])
  })

  it("keeps crawlers off the home finder's filtered views and leaves the plain pages open", () => {
    const r = robots()
    const rule = Array.isArray(r.rules) ? r.rules[0] : r.rules
    expect(rule.disallow).toEqual(expect.arrayContaining(['/agent/*?', '/projects?']))
    const shut = (path: string) => CRAWL_TRAPS.some((p) => new RegExp('^' + p.replace(/[.?+^$()|[\]\\]/g, '\\$&').replace(/\*/g, '.*')).test(path))
    // what Search Console's 403 and never-crawled lists held on 2026-12-04
    expect(shut('/agent/house-deal?area=wagholi&movein=2028-29&type=apartment&held=1')).toBe(true)
    expect(shut('/agent/house-deal?bhk=3&video=1&sort=price')).toBe(true)
    expect(shut('/agent/house-deal/listings/abc123?src=whatsapp')).toBe(true)
    expect(shut('/projects?bhk=2')).toBe(true)
    expect(shut('/projects?area=ravet&budget=80')).toBe(true)
    for (const open of ['/agent/house-deal', '/agent/house-deal/listings/abc123', '/agent/house-deal/projects/godrej-ivara',
      '/projects', '/upcoming', '/upcoming/esbee-wagholi', '/projects/from-space', '/pune/kharadi', '/pune/kharadi/godrej-ivara-pune']) {
      expect([open, shut(open)]).toEqual([open, false])
    }
  })

  it("keeps crawlers off Next.js's page data for clicks, and off no page", () => {
    const shut = (path: string) => CRAWL_TRAPS.some((p) => new RegExp('^' + p.replace(/[.?+^$()|[\]\\]/g, '\\$&').replace(/\*/g, '.*')).test(path))
    expect(shut('/builders?_rsc=1x2y3')).toBe(true)
    expect(shut('/about?_rsc=abc')).toBe(true)
    expect(shut('/pune/kharadi/godrej-ivara-pune?src=whatsapp&_rsc=abc')).toBe(true)
    expect(PUBLIC.filter(shut)).toEqual([])
    expect(shut('/pune/kharadi?src=whatsapp')).toBe(false)
  })

  it('shuts the training-only crawlers out and leaves every AI search and answer fetcher open', () => {
    const r = robots()
    const rules = Array.isArray(r.rules) ? r.rules : [r.rules]
    expect(rules).toContainEqual({ userAgent: TRAINING_ONLY, disallow: '/' })
    expect(TRAINING_ONLY).toEqual(expect.arrayContaining(['GPTBot', 'ClaudeBot', 'meta-externalagent', 'CCBot']))
    const named = rules.flatMap((rule) => [rule.userAgent].flat()).map((ua) => String(ua).toLowerCase())
    for (const fetcher of ['oai-searchbot', 'chatgpt-user', 'perplexitybot', 'perplexity-user', 'claude-searchbot', 'claude-user',
      'bingbot', 'googlebot', 'google-extended']) {
      expect(named).not.toContain(fetcher)
    }
  })

  it('asks the SEO tools to slow down, keeps the shared rules for them, and leaves Google, Bing and OpenAI search in the open group', () => {
    const rules = (() => { const r = robots().rules; return Array.isArray(r) ? r : [r] })()
    const tools = rules.find((rule) => [rule.userAgent].flat().includes('AhrefsBot'))
    expect(tools).toMatchObject({ allow: '/', crawlDelay: 10 })
    expect(SEO_TOOLS).toEqual(expect.arrayContaining(['AhrefsBot', 'SemrushBot', 'rogerbot', 'dotbot', 'MJ12bot']))
    expect(tools?.disallow).toEqual(rules[0].disallow)   // a robot reads only its own group: the private paths stay shut
    const named = rules.flatMap((rule) => [rule.userAgent].flat()).map((ua) => String(ua).toLowerCase())
    for (const searcher of ['googlebot', 'bingbot', 'oai-searchbot']) expect(named).not.toContain(searcher)
    expect(rules[0]).toMatchObject({ userAgent: '*', allow: '/' })
    expect(rules[0].crawlDelay).toBeUndefined()
  })

  it('has no Host line, which Google ignores and Search Console flags (the canonical tags name the domain)', () => {
    expect(robots().host).toBeUndefined()
  })
})
