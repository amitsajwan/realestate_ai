/**
 * Where a visitor found us, added to the WhatsApp message they send (spec, 6 Dec 2026: 13 of 19 leads read "WhatsApp" as their
 * source, which is how they reached us, not where they found us). The project page's button ends "(page <slug>)"; this makes it
 * "(page <slug>, src google)", and any other WhatsApp ask gets "(src google)" at the end. The backend reads it into the lead's
 * source and keeps "whatsapp" as its channel (backend whatsapp/adapters.src_of, brain.PAGE_ASK).
 *
 * The names follow the backend's (tracking/origin.py source_key) for the sources that matter: a src= tag wins, then an ad's or an AI
 * assistant's utm tags, then the referring site, else direct.
 */
import { getAnonId, readAttribution, readVisitPages } from './tracking'

const AI_HOSTS: [string, string][] = [
  ['chatgpt.com', 'chatgpt'], ['chat.openai.com', 'chatgpt'], ['perplexity.ai', 'perplexity'], ['copilot.microsoft.com', 'copilot'],
  ['gemini.google.com', 'gemini'], ['claude.ai', 'claude'], ['meta.ai', 'meta_ai'], ['grok.com', 'grok'],
]
const AI_UTM: Record<string, string> = {
  'chatgpt.com': 'chatgpt', chatgpt: 'chatgpt', openai: 'chatgpt', perplexity: 'perplexity', 'perplexity.ai': 'perplexity',
  copilot: 'copilot', gemini: 'gemini', claude: 'claude', 'claude.ai': 'claude',
}
const SITES: [string, string][] = [
  ['google', 'google'], ['bing', 'bing'], ['duckduckgo', 'duckduckgo'], ['yahoo', 'yahoo'], ['instagram', 'instagram'],
  ['facebook', 'facebook'], ['fb', 'facebook'], ['youtube', 'youtube'], ['linkedin', 'linkedin'], ['reddit', 'reddit'],
]
const PAID_MEDIUMS = new Set(['cpc', 'ppc', 'paid', 'paidsearch', 'paid_search', 'paidsocial', 'paid_social', 'cpm', 'display'])

const clean = (s: string) => s.toLowerCase().replace(/[^a-z0-9_.-]/g, '').slice(0, 40)

/** The source key from what the visit knows. Pure: the tests call it without a browser. */
export function sourceKey(src: string | undefined, utm: Record<string, string> | undefined, referrer: string | undefined): string {
  if (src && clean(src)) return clean(src)
  const u = utm || {}
  if (u.gclid || u.gbraid || u.wbraid) return 'google_ads'
  const medium = (u.utm_medium || '').toLowerCase()
  const usrc = (u.utm_source || '').toLowerCase()
  if (PAID_MEDIUMS.has(medium)) return ['facebook', 'fb', 'instagram', 'ig', 'meta'].includes(usrc) ? 'meta_ads' : usrc === 'google' ? 'google_ads' : 'paid_ads'
  if (AI_UTM[usrc]) return AI_UTM[usrc]
  if (usrc && ['facebook', 'fb', 'instagram', 'ig'].includes(usrc)) return usrc.startsWith('i') ? 'instagram' : 'facebook'
  if (referrer) {
    let host = ''
    try { host = new URL(referrer).hostname.toLowerCase() } catch { host = '' }
    if (host) {
      const ai = AI_HOSTS.find(([h]) => host === h || host.endsWith('.' + h))
      if (ai) return ai[1]
      const labels = host.split('.')
      const site = SITES.find(([name]) => labels.slice(0, -1).includes(name))
      if (site) return site[1]
      return clean(host.replace(/^www\./, ''))
    }
  }
  return 'direct'
}

/** This visit's source, from the session's first page (tracking.ts keeps it per tab). */
export function visitSource(): string {
  try {
    const a = readAttribution()
    return sourceKey(a.source, a.utm, readVisitPages().referrer)
  } catch {
    return 'direct'
  }
}

const PAGE_TAG = /\(page ([a-z0-9][a-z0-9-]*)((?:, ?[a-z]+)*)\)/i

/** The message with the source added once: inside the page tag when there is one, else at the end. */
/** The first 12 characters of this browser's visitor id: enough to find its visits for the lead (backend tracking/taps.link_visitor),
 *  short enough not to clutter the buyer's message (6 Dec 2026: a buyer who asked about three projects showed 0 pages read). */
export function visitorTag(): string {
  try { return getAnonId().replace(/[^0-9a-f]/gi, '').slice(0, 12).toLowerCase() } catch { return '' }
}

/** The message with the source (and the visitor) added once: inside the page tag when there is one, else at the end. */
export function tagMessage(text: string, key: string, visitor = ''): string {
  if (!key || /\bsrc [a-z0-9_.-]+[,)]/i.test(text)) return text
  const v = /^[0-9a-f]{8,32}$/.test(visitor) ? `, v ${visitor}` : ''
  if (PAGE_TAG.test(text)) return text.replace(PAGE_TAG, (_m, slug: string, rest: string) => `(page ${slug}${rest || ''}, src ${key}${v})`)
  return `${text} (src ${key}${v})`
}

/** A WhatsApp link (wa.me or api.whatsapp.com) with its message tagged; any other link, or one with no message, as it was. */
export function withSource(href: string, key: string, visitor = ''): string {
  let url: URL
  try { url = new URL(href) } catch { return href }
  const host = url.hostname.toLowerCase()
  if (host !== 'wa.me' && host !== 'api.whatsapp.com') return href
  const text = url.searchParams.get('text')
  if (!text) return href
  const tagged = tagMessage(text, key, visitor)
  if (tagged === text) return href
  url.searchParams.set('text', tagged)
  return url.toString().replace(/\+/g, '%20')
}

let installed = false

/**
 * Once per tab: a tap on any WhatsApp link gets this visit's source added to its message just before it opens. Captures before the
 * link's own handlers, never stops the tap, and fails silently (tracking must never break the page).
 */
export function tagWhatsAppTaps(): void {
  if (installed || typeof document === 'undefined') return
  installed = true
  try {
    document.addEventListener('click', (ev) => {
      try {
        const a = (ev.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null
        if (!a) return
        const next = withSource(a.href, visitSource(), visitorTag())
        if (next !== a.href) a.href = next
      } catch {
        /* ignore */
      }
    }, true)
  } catch {
    /* ignore */
  }
}
