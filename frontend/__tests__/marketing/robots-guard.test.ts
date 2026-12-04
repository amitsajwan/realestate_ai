import robots, { CRAWL_TRAPS, PRIVATE_PATHS } from '@/app/robots'

// robots.txt rules match by prefix: '/register' also shuts '/registered-...', so a new private path must never be the start of a
// page buyers and Google should reach. Every public page family, with a real-looking path each.
const PUBLIC = [
  '/', '/projects', '/projects/lodha-camelot-kharadi', '/projects/area/kharadi', '/projects/area/kharadi/new-launches',
  '/localities', '/localities/kharadi', '/localities/kharadi/eon-free-zone', '/builders', '/builders/lodha',
  '/2-bhk/kharadi', '/3-bhk/wagholi', '/price/under-80-lakh/wagholi', '/check', '/check/lodha-camelot-kharadi',
  '/news', '/insights', '/posts', '/guides/stamp-duty-pune', '/pune-maharera-tracker', '/agent/avasetu', '/agents', '/for-agents',
  '/sitemap.xml', '/sitemaps/kharadi.xml', '/llms.txt',
]

describe('robots.txt never shuts a public page', () => {
  it.each(PUBLIC)('%s stays open to crawlers', (path) => {
    expect(PRIVATE_PATHS.filter((p) => path.startsWith(p))).toEqual([])
  })

  it('allows everything else and names the sitemap index, the news sitemap and the video sitemap', () => {
    const r = robots()
    const rule = Array.isArray(r.rules) ? r.rules[0] : r.rules
    expect(rule.allow).toBe('/')
    expect(r.sitemap).toEqual([expect.stringMatching(/\/sitemap\.xml$/), expect.stringMatching(/\/news-sitemap\.xml$/),
      expect.stringMatching(/\/video-sitemap\.xml$/)])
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
    expect(shut('/projects?bhk=2')).toBe(false)
  })

  it('has no Host line, which Google ignores and Search Console flags (the canonical tags name the domain)', () => {
    expect(robots().host).toBeUndefined()
  })
})
