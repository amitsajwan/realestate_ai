// The proxy forwards only requests that may be AI fetchers or visitors from AI answers (backend app/modules/seo/aivisits.py).
// jsdom has no Request: a request is its headers and URL, the response a marker
jest.mock('os', () => ({ ...jest.requireActual('os'), loadavg: () => [0, 0, 0] }))   // an idle machine: robots are not shed here
jest.mock('next/server', () => {
  class Res { constructor(_body: string, init: { status: number; headers: unknown }) { Object.assign(this, init) } }
  return { NextResponse: Object.assign(Res, { next: () => 'next', rewrite: () => 'next' }) }
})   // routing: proxy-addresses.test.ts
import type { NextFetchEvent, NextRequest } from 'next/server'
import { overPace, proxy, ROBOT_READS_A_MINUTE, shedRobot, shouldLog } from '@/proxy'

function req(url: string, headers: Record<string, string>): NextRequest {
  const u = new URL(url)
  return { headers: { get: (k: string) => headers[k.toLowerCase()] ?? null }, nextUrl: u } as unknown as NextRequest
}

const CHROME = 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/129.0 Mobile Safari/537.36'

describe('which requests the AI visit log sees', () => {
  it('sends AI fetchers, AI referrals and tagged links, never ordinary or internal visits', () => {
    expect(shouldLog('Mozilla/5.0; compatible; ChatGPT-User/1.0', '', 'avasetu.in', null)).toBe(true)
    expect(shouldLog('Mozilla/5.0 (compatible; bingbot/2.0)', '', 'avasetu.in', null)).toBe(true)
    expect(shouldLog(CHROME, 'https://chatgpt.com/', 'avasetu.in', null)).toBe(true)
    expect(shouldLog(CHROME, '', 'avasetu.in', 'chatgpt.com')).toBe(true)
    expect(shouldLog(CHROME, '', 'avasetu.in', null)).toBe(false)
    expect(shouldLog(CHROME, 'https://avasetu.in/projects', 'avasetu.in', null)).toBe(false)
  })

  it('sends every other robot too, so we can see who reads the site', () => {
    for (const ua of ['Mozilla/5.0 (compatible; Google-InspectionTool/1.0;)', 'Mozilla/5.0 (compatible; AhrefsBot/7.0)', 'facebookexternalhit/1.1',
      'WhatsApp/2.23.20.0', 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) HeadlessChrome/157.0 Safari/537.36',
      'python-requests/2.31', 'curl/8.5.0', 'Mozilla/5.0 (Linux; Android 11; moto g power) Chrome-Lighthouse']) {
      expect(shouldLog(ua, '', 'avasetu.in', null)).toBe(true)
    }
    expect(shouldLog('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Instagram 300.0', '', 'avasetu.in', null)).toBe(false)
  })

  it('posts to the internal endpoint after the response and never on prefetches', async () => {
    const calls: [string, RequestInit][] = []
    global.fetch = jest.fn(async (url: string, init: RequestInit) => { calls.push([url, init]); return { ok: true, status: 204 } }) as unknown as typeof fetch
    const waits: Promise<unknown>[] = []
    const event = { waitUntil: (p: Promise<unknown>) => waits.push(p) } as unknown as NextFetchEvent
    process.env.SITE_API_URL = 'http://backend:8000'
    const res = await proxy(req('https://avasetu.in/projects?utm_source=chatgpt.com', { 'user-agent': CHROME, host: 'avasetu.in' }), event)
    expect(res).toBe('next')
    await Promise.all(waits)
    expect(calls[0][0]).toBe('http://backend:8000/internal/seo/visit')
    expect(JSON.parse(String(calls[0][1].body))).toEqual({ ua: CHROME, referer: '', path: '/projects', utm_source: 'chatgpt.com' })

    calls.length = 0
    await proxy(req('https://avasetu.in/projects', { 'user-agent': 'GPTBot', rsc: '1' }), event)
    expect(calls).toHaveLength(0)
  })
})

describe('robots wait while the machine is busy', () => {
  const OAI = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36; compatible; OAI-SearchBot/1.4; +https://openai.com/searchbot'

  it('turns training crawlers, SEO tools and other robots away only above the load mark', () => {
    for (const ua of ['Mozilla/5.0 (compatible; GPTBot/1.2)', 'Mozilla/5.0 (compatible; ClaudeBot/1.0)', 'Mozilla/5.0 (compatible; AhrefsBot/7.0)',
      'Mozilla/5.0 (Macintosh) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15 (Applebot/0.1)',
      'meta-externalagent/1.1', 'python-requests/2.31']) {
      expect(shedRobot(ua, 2.4)).toBe(true)
      expect(shedRobot(ua, 1.2)).toBe(false)
    }
  })

  it('never turns away people, Google, link previews or our own rebuild and audit', () => {
    for (const ua of [CHROME, '', 'Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)',
      'Mozilla/5.0 (Linux; Android 6.0.1; Nexus 5X Build/MMB29P) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36 (compatible; Googlebot/2.1)',
      'Mozilla/5.0 (compatible; Google-InspectionTool/1.0;)', 'facebookexternalhit/1.1', 'WhatsApp/2.23.20.0', 'avasetu-rebuild',
      'Mozilla/5.0 (compatible; AvasetuSeoAudit-Google)']) {
      expect(shedRobot(ua, 5)).toBe(false)
    }
  })

  it('never turns away the readers behind AI answers, or Bing: ChatGPT sends more leads than Google', () => {
    for (const ua of [OAI, 'Mozilla/5.0 AppleWebKit/537.36 (KHTML, like Gecko); compatible; ChatGPT-User/1.0; +https://openai.com/bot',
      'Mozilla/5.0 (compatible; PerplexityBot/1.0)', 'Mozilla/5.0 (compatible; Perplexity-User/1.0)', 'Mozilla/5.0 (compatible; Claude-User/1.0)',
      'Mozilla/5.0 (compatible; Claude-SearchBot/1.0)', 'MistralAI-User/1.0', 'DuckAssistBot/1.0', 'Mozilla/5.0 (compatible; bingbot/2.0)']) {
      expect([ua, shedRobot(ua, 5)]).toEqual([ua, false])
    }
  })

  it('always answers robots.txt, which the deploy reads with curl to see the new site is up', () => {
    expect(shedRobot('curl/8.5.0', 5, '/robots.txt')).toBe(false)
    expect(shedRobot(OAI, 5, '/robots.txt')).toBe(false)
    expect(shedRobot('curl/8.5.0', 5, '/')).toBe(true)
  })

  it('always answers the deploy, which asks with curl, on a busy machine, for the pages built without data to be remade', () => {
    for (let i = 0; i < 20; i++) {
      expect(shedRobot('curl/8.5.0', 5, '/internal/remake-built-pages')).toBe(false)
      expect(overPace('curl/8.5.0', '/internal/rebuild')).toBe(0)
    }
  })
})

describe('every other robot has a pace, busy machine or not', () => {
  const AWARIO = 'Mozilla/5.0 (compatible; AwarioBot/1.0; +https://awario.com/bots.html)'
  const read = (ua: string, times: number, now: number, path = '/pune/kharadi') => Array.from({ length: times }, () => overPace(ua, path, now))

  it('turns a robot away past its reads of the minute, and lets it back in the next', () => {
    const now = 60_000 * 1000 + 15_000
    expect(read(AWARIO, ROBOT_READS_A_MINUTE, now)).toEqual(Array(ROBOT_READS_A_MINUTE).fill(0))
    expect(overPace(AWARIO, '/projects', now)).toBe(45)   // told when the minute ends
    expect(overPace('crawler', '/projects', now)).toBe(0)   // another robot has its own count
    expect(overPace(AWARIO, '/robots.txt', now)).toBe(0)
    expect(overPace(AWARIO, '/projects', now + 60_000)).toBe(0)
  })

  it('never counts people, Google, Bing, other search engines, AI answers, link previews or our own readers', () => {
    const now = 60_000 * 2000
    for (const ua of [CHROME, '', 'Mozilla/5.0 (compatible; Googlebot/2.1)', 'Mozilla/5.0 (compatible; bingbot/2.0)', 'GoogleOther', 'AdsBot-Google',
      'Amzn-SearchBot/0.1', 'AzureAI-SearchBot/1.0', 'ExaSearchBot/1.0',
      'Mozilla/5.0 (compatible; YandexBot/3.0)', 'DuckDuckBot/1.1', 'Mozilla/5.0 (Macintosh) Safari/605.1.15 (Applebot/0.1)', 'ChatGPT-User/1.0',
      'OAI-SearchBot/1.4', 'PerplexityBot/1.0', 'Claude-User/1.0', 'WhatsApp/2.23', 'facebookexternalhit/1.1', 'avasetu-rebuild',
      'Mozilla/5.0 (compatible; AvasetuSeoAudit-Google)', 'Mozilla/5.0 (Linux; Android 11; Cubot X30) Chrome/120 Mobile Safari/537.36']) {
      expect([ua, Math.max(...read(ua, 50, now))]).toEqual([ua, 0])
    }
  })

  it('answers 429 with when to come back', async () => {
    const event = { waitUntil: () => undefined } as unknown as NextFetchEvent
    global.fetch = jest.fn(async () => ({ ok: true })) as unknown as typeof fetch
    const visit = () => proxy(req('https://avasetu.in/projects', { 'user-agent': 'LoneBot/1.0', host: 'avasetu.in' }), event) as unknown as Promise<{ status?: number, headers?: Record<string, string> }>
    let last: Awaited<ReturnType<typeof visit>> = {}
    for (let i = 0; i < 2 * ROBOT_READS_A_MINUTE + 1; i++) last = await visit()   // twice: the minute may turn on the way
    expect(last.status).toBe(429)
    expect(Number(last.headers?.['Retry-After'])).toBeGreaterThan(0)
  })
})
