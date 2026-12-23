import { dontCacheThisRender } from '@/lib/site/noCacheOnError'
import { fixturesForced, serverApiBase } from '@/lib/site/api'
import { FIXTURE_NEWS } from './fixtures'
import { BRAND_NAME, TEAM } from '@/lib/brand'

/** One approved news item, as returned by GET /api/v1/public/news (list) and /public/news/{id} (detail adds the long parts). */
/** An area the item is about: `key` is the backend's area key (app/core/areas.py), `slug` its page: /localities/<slug>. */
export interface NewsArea { key?: string; slug: string; name: string }
export interface NewsItem {
  /** The item's address: a readable slug for a story ("lohegaon-hospital-opd-awaiting-approval-f5ddee"), the digest's own id
   *  ("digest-2026-w40"). /news/<old id> still answers with this id, and the page redirects there. */
  id: string
  kind: 'story' | 'digest'
  headline: string
  summary: string
  pillar: string
  pillar_label: string
  areas: NewsArea[]
  source_name: string
  /** The original article link. May be a Google redirect: never print it, only link it as "Read the original at <source>". */
  source_url: string | null
  as_of: string | null
  /** The square (1080) social card. */
  image_url: string | null
  /** The 1200x675 card drawn for the site: the page's picture, link previews and Google Discover (which needs 1200 px or
   *  wider for a large card). Null for stories drawn before it existed, until the newsroom draws it. */
  image_wide_url: string | null
  permalinks: Array<{ channel: 'facebook' | 'instagram'; url: string }>
  published_at: string | null
  our_view: string
  what_to_check: string
  /** The fixed 'Worth checking: ...' line the social captions carry (chosen by the backend from a fixed list per pillar), or null when the
   *  item has none (education and digest items). */
  buyer_line: string | null
  /** A researched article's paragraphs after `summary` (its standfirst); [] for a short note. */
  body: string[]
  /** Context from our own area guide, labelled as ours; '' when the article has none. */
  background: string
  /** Every report the item was written from, in order. `url` may be a Google redirect (`is_redirect`): link it, never print it. */
  sources: Array<{ name: string; url: string | null; is_redirect: boolean }>
  disclaimer: string
  /** A digest's entries; `linked` is false for one with no page of its own (a MahaRERA project in a roundup). */
  items: Array<{ id: string; headline: string; source_name: string; line: string; linked: boolean }>
  tip: string
  /** The full story in sections (detail only); empty when the source gave too little for more than the short version. */
  article: Array<{ heading: string; paragraphs: string[] }>
  /** The projects the story clearly names (by MahaRERA number, or full name in a story about their area), detail only: the page
   *  links their project pages. Absent from older replies and fixtures. */
  projects?: Array<{ regno: string; slug: string }>
  /** What kind of story it is (a story only; a digest has none). 'report': our summary of another outlet's report, as every story
   *  was before 2026-11-28; 'analysis': that report plus facts we checked ourselves (`our_check`); 'data': our own records (a
   *  weekly table), based on no outlet. The API sends it as `kind` ("report" | "analysis" | "data" | "digest"); older replies say
   *  "story" or nothing, which reads as 'report'. */
  story_kind?: StoryKind
  /** Facts we added to an outside report ourselves (analysis); absent when there are none. */
  our_check?: OurCheck
  /** A data story's table; absent otherwise. */
  table?: NewsTable
  /** The official records the story was read from (MahaRERA pages, PMC/PMRDA/MahaMetro documents): https links only. */
  records?: NewsRecord[]
  /** Corrections made after publishing, oldest first. */
  corrections?: NewsCorrection[]
}

export type StoryKind = 'report' | 'analysis' | 'data'
/** A story's kind as the pages treat it: a digest has none, and a story the API did not label is a report. */
export const storyKind = (item: Pick<NewsItem, 'kind' | 'story_kind'>): StoryKind | null => (item.kind === 'digest' ? null : item.story_kind ?? 'report')

/** /news leads with what only we can print: stories from our own records and the weekly roundup, then the reports we retold
 *  (2026-12-04, search-trends-2026-12.md N7). Order inside each part is kept (newest first). */
export function ownFirst<T extends Pick<NewsItem, 'kind' | 'story_kind'>>(items: T[]): { ours: T[]; reports: T[] } {
  const isOurs = (i: T) => i.kind === 'digest' || storyKind(i) === 'data'
  return { ours: items.filter(isOurs), reports: items.filter((i) => !isOurs(i)) }
}
export interface NewsRecord { name: string; url: string | null }
export interface NewsCorrection { date: string; text: string }
/** One project near the place the story is about, as our check measured it. */
/** `path` is the project page's address as the newsroom sends it (backend newsroom/our_check). */
export interface CheckedProject { name: string; slug: string | null; path: string | null; distance_km: number | null; homes: number | null; possession: string | null }
export interface OurCheck { projects: CheckedProject[]; drive_time: string; maharera: string; lines: string[] }
export interface NewsTable { caption: string; columns: string[]; rows: string[][] }

export type NewsListResult = { ok: true; items: NewsItem[] } | { ok: false; items: [] }
/** `movedTo`: a story we took down; its address sends readers to this site path (its area's page, or /news). */
export type NewsItemResult = { ok: true; item: NewsItem } | { ok: false; notFound: boolean; movedTo?: string }

const https = (u: unknown): u is string => typeof u === 'string' && /^https:\/\//.test(u)
const str = (v: unknown): string => (typeof v === 'string' ? v : '')
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : typeof v === 'string' && v.trim() && Number.isFinite(Number(v)) ? Number(v) : null)
const lines = (v: unknown): string[] => (Array.isArray(v) ? v : []).flatMap((x) => (typeof x === 'string' && x.trim() ? [x.trim()] : []))
const cell = (v: unknown): string => (typeof v === 'string' ? v.trim() : typeof v === 'number' && Number.isFinite(v) ? v.toLocaleString('en-IN') : '')

/** The story's kind from the API's `kind` (or a `story_kind` some replies may carry); undefined when neither says, which pages
 *  read as a plain report (`storyKind`). */
function storyKindOf(r: Record<string, unknown>): StoryKind | undefined {
  if (r.kind === 'digest') return undefined
  const k = r.kind === 'analysis' || r.kind === 'data' || r.kind === 'report' ? r.kind : r.story_kind
  return k === 'analysis' || k === 'data' || k === 'report' ? k : undefined
}

/** Our own check of an outside report. Read defensively: an object with `projects` / `drive_time` / `maharera` / `lines` (other
 *  spellings the backend may use are taken too), or a plain list of sentences. Nothing usable gives undefined. */
export function cleanOurCheck(v: unknown): OurCheck | undefined {
  if (Array.isArray(v)) { const l = lines(v); return l.length ? { projects: [], drive_time: '', maharera: '', lines: l } : undefined }
  if (!v || typeof v !== 'object') return undefined
  const o = v as Record<string, unknown>
  const project = (x: unknown): CheckedProject[] => {
    const p = x as Record<string, unknown>
    if (!p || typeof p !== 'object' || !str(p.name).trim()) return []
    const slug = str(p.slug)
    return [{ name: str(p.name).trim(), slug: /^[a-z0-9-]+$/.test(slug) ? slug : null, path: /^\/pune\/[a-z0-9-]+\/[a-z0-9-]+$/.test(str(p.path)) ? str(p.path) : null, distance_km: num(p.distance_km ?? p.km),
      homes: num(p.homes ?? p.units_total), possession: str(p.possession ?? p.completion).trim() || null }]
  }
  // the newsroom (backend newsroom/our_check) sends `places`: [{name, nearest: [...], drive: {from, rows: [{hub, am, pm}]}}]
  const places = (Array.isArray(o.places) ? o.places : []) as Array<Record<string, unknown>>
  const flat = Array.isArray(o.projects) ? o.projects : Array.isArray(o.nearby) ? o.nearby
    : places.flatMap((pl) => (pl && Array.isArray(pl.nearest) ? pl.nearest : []))
  const projects = flat.flatMap(project).slice(0, 6)
  let drive = typeof o.drive_time === 'string' ? o.drive_time.trim() : typeof o.drive === 'string' ? o.drive.trim() : ''
  if (!drive) {
    const d = places.map((pl) => pl?.drive as Record<string, unknown> | undefined).find((x) => x && Array.isArray(x.rows) && x.rows.length)
    if (d) {
      const span = (r: unknown) => (Array.isArray(r) && r.length === 2 ? (r[0] === r[1] ? `${r[0]}` : `${r[0]} to ${r[1]}`) : '')
      const rows = (d.rows as Array<Record<string, unknown>>).slice(0, 3)
        .flatMap((r) => (str(r.hub) && span(r.am) ? [`${str(r.hub)} ${span(r.am)} min at 9 am`] : []))
      drive = rows.length ? `From ${str(d.from) || 'the place centre'}: ${rows.join('; ')} (Google, typical traffic).` : ''
    }
  }
  let maharera = typeof o.maharera === 'string' ? o.maharera.trim() : typeof o.maharera_check === 'string' ? o.maharera_check.trim() : ''
  if (!maharera && Array.isArray(o.maharera) && o.maharera.length) {
    const named = o.maharera as Array<Record<string, unknown>>
    const on = named.filter((m) => m && m.on_record === true).length
    maharera = `${on} of ${named.length} project${named.length === 1 ? '' : 's'} named in the report ${on === 1 ? 'is' : 'are'} on the MahaRERA record.`
  }
  const out = { projects, drive_time: drive, maharera, lines: lines(o.lines) }
  return out.projects.length || out.drive_time || out.maharera || out.lines.length ? out : undefined
}

/** A data story's table: `columns` + `rows` (lists of cells), or rows as objects whose keys become the columns. */
export function cleanTable(v: unknown): NewsTable | undefined {
  if (!v || typeof v !== 'object') return undefined
  const o = v as Record<string, unknown>
  const raw = Array.isArray(o.rows) ? o.rows : Array.isArray(v) ? v : []
  // columns as names, or as {key, label} (the newsroom's data stories): headers show the label, cells are read by the key
  const colObjs = (Array.isArray(o.columns) ? o.columns : []).filter((c): c is Record<string, unknown> => !!c && typeof c === 'object' && !Array.isArray(c))
  const keys = colObjs.map((c) => str(c.key)).filter(Boolean)
  let columns = keys.length ? keys : lines(o.columns ?? o.headers)
  if (!columns.length) {
    const first = raw.find((r) => r && typeof r === 'object' && !Array.isArray(r)) as Record<string, unknown> | undefined
    columns = first ? Object.keys(first) : []
  }
  if (!columns.length) return undefined
  const rows = raw.flatMap((r): string[][] => {
    const cells = Array.isArray(r) ? r.map(cell) : r && typeof r === 'object' ? columns.map((c) => cell((r as Record<string, unknown>)[c])) : []
    return cells.some(Boolean) ? [columns.map((_, i) => cells[i] ?? '')] : []
  })
  const headers = keys.length ? colObjs.map((c) => str(c.label) || str(c.key)) : columns
  return rows.length ? { caption: str(o.caption ?? o.title).trim(), columns: headers, rows } : undefined
}

export function cleanRecords(v: unknown): NewsRecord[] | undefined {
  const out = (Array.isArray(v) ? v : []).flatMap((x): NewsRecord[] => {
    const o = x as Record<string, unknown>
    return o && typeof o === 'object' && str(o.name).trim() ? [{ name: str(o.name).trim(), url: https(o.url) ? o.url : null }] : []
  })
  return out.length ? out : undefined
}

export function cleanCorrections(v: unknown): NewsCorrection[] | undefined {
  const out = (Array.isArray(v) ? v : []).flatMap((x): NewsCorrection[] => {
    const o = x as Record<string, unknown>
    return o && typeof o === 'object' && str(o.text).trim() ? [{ date: str(o.date ?? o.at).trim(), text: str(o.text).trim() }] : []
  })
  return out.length ? out : undefined
}

/** Keep only well-formed rows; unsafe or non-https links are dropped, so a bad row can never become a broken or unsafe link. */
export function cleanNewsItem(raw: unknown): NewsItem | null {
  if (!raw || typeof raw !== 'object') return null
  const r = raw as Record<string, unknown>
  if (typeof r.id !== 'string' || !r.id || typeof r.headline !== 'string' || !r.headline.trim()) return null
  const areas = (Array.isArray(r.areas) ? r.areas : []).flatMap((a): NewsArea[] => {
    const o = a as Record<string, unknown>
    if (!o || typeof o.slug !== 'string' || typeof o.name !== 'string') return []
    return [typeof o.key === 'string' ? { key: o.key, slug: o.slug, name: o.name } : { slug: o.slug, name: o.name }]
  })
  const links = (Array.isArray(r.permalinks) ? r.permalinks : []).flatMap((l): NewsItem['permalinks'] => {
    const o = l as Record<string, unknown>
    return o && (o.channel === 'facebook' || o.channel === 'instagram') && https(o.url) ? [{ channel: o.channel, url: o.url }] : []
  })
  const items = (Array.isArray(r.items) ? r.items : []).flatMap((i): NewsItem['items'] => {
    const o = i as Record<string, unknown>
    return o && typeof o.id === 'string' && o.id
      ? [{ id: o.id, headline: str(o.headline), source_name: str(o.source_name), line: str(o.line), linked: o.linked !== false }] : []
  })
  const article = (Array.isArray(r.article) ? r.article : []).flatMap((x): NewsItem['article'] => {
    const o = x as Record<string, unknown>
    const paragraphs = (o && Array.isArray(o.paragraphs) ? o.paragraphs : []).map(str).filter((p) => p.trim())
    return o && str(o.heading).trim() && paragraphs.length ? [{ heading: str(o.heading).trim(), paragraphs }] : []
  })
  const extra: Partial<NewsItem> = {}
  const storyKind = storyKindOf(r)
  if (storyKind) extra.story_kind = storyKind
  const check = cleanOurCheck(r.our_check)
  if (check) extra.our_check = check
  const table = cleanTable(r.table)
  if (table) extra.table = table
  const records = cleanRecords(r.records)
  if (records) extra.records = records
  const corrections = cleanCorrections(r.corrections)
  if (corrections) extra.corrections = corrections
  return {
    id: r.id, kind: r.kind === 'digest' ? 'digest' : 'story', headline: r.headline.trim(), summary: str(r.summary),
    pillar: str(r.pillar), pillar_label: str(r.pillar_label) || 'News', areas,
    source_name: str(r.source_name), source_url: https(r.source_url) ? r.source_url : null,
    as_of: str(r.as_of) || null, image_url: https(r.image_url) ? r.image_url : null,
    image_wide_url: https(r.image_wide_url) ? r.image_wide_url : null, permalinks: links,
    published_at: str(r.published_at) || null, our_view: str(r.our_view), what_to_check: str(r.what_to_check),
    buyer_line: str(r.buyer_line).trim() || null,
    body: (Array.isArray(r.body) ? r.body : []).flatMap((p) => (typeof p === 'string' && p.trim() ? [p.trim()] : [])),
    background: str(r.background),
    sources: (Array.isArray(r.sources) ? r.sources : []).flatMap((s): NewsItem['sources'] => {
      const o = s as Record<string, unknown>
      return o && typeof o.name === 'string' && o.name.trim()
        ? [{ name: o.name.trim(), url: https(o.url) ? o.url : null, is_redirect: o.is_redirect === true }] : []
    }),
    disclaimer: str(r.disclaimer), items, tip: str(r.tip), article,
    projects: (Array.isArray(r.projects) ? r.projects : []).flatMap((x): NonNullable<NewsItem['projects']> => {
      const o = x as Record<string, unknown>
      return o && typeof o.regno === 'string' && typeof o.slug === 'string' && /^[a-z0-9-]+$/.test(o.slug) ? [{ regno: o.regno, slug: o.slug }] : []
    }),
    ...extra,
  }
}

export function cleanNewsList(raw: unknown): NewsItem[] {
  return (Array.isArray(raw) ? raw : []).flatMap((r) => { const n = cleanNewsItem(r); return n ? [n] : [] })
}

async function getJson(path: string, timeoutMs = 4000): Promise<{ status: number; body: unknown } | null> {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), timeoutMs)
  try {
    const res = await fetch(`${serverApiBase()}/api/v1/public/news${path}`, { headers: { Accept: 'application/json' }, next: { revalidate: 60 }, signal: ctrl.signal })
    return { status: res.status, body: res.ok || res.status === 410 ? await res.json() : null }
  } catch {
    return null
  } finally {
    clearTimeout(timer)
  }
}

/** The site path of one item. */
export const newsPath = (id: string): string => `/news/${encodeURIComponent(id)}`

/** Server-side list, cached 60 s. An outage is reported as ok:false (shown honestly), never as fake content. `area` (an area key
 *  from app/core/areas.py, e.g. "upper_kharadi") keeps the stories about that area. */
export async function fetchNews(limit = 20, area?: string, timeoutMs?: number): Promise<NewsListResult> {
  if (fixturesForced()) {
    const items = area ? FIXTURE_NEWS.filter((n) => n.kind === 'story' && n.areas.some((a) => a.key === area || a.slug === area)) : FIXTURE_NEWS
    return { ok: true, items: items.slice(0, limit) }
  }
  const res = await getJson(`?limit=${limit}${area ? `&area=${encodeURIComponent(area)}` : ''}`, timeoutMs)
  if (!res || res.status >= 400) { await dontCacheThisRender(); return { ok: false, items: [] } }
  return { ok: true, items: cleanNewsList(res.body) }
}

export async function fetchNewsItem(id: string): Promise<NewsItemResult> {
  if (fixturesForced()) {
    // like the API: the address, or an older one of a story (its stored id or an older slug), found by the slug's last 6 characters
    const old = id.split('-').pop()?.slice(0, 6) ?? ''
    const item = FIXTURE_NEWS.find((n) => n.id === id) ?? FIXTURE_NEWS.find((n) => n.kind === 'story' && !!old && n.id.endsWith(`-${old}`))
    return item ? { ok: true, item } : { ok: false, notFound: true }
  }
  const res = await getJson(`/${encodeURIComponent(id)}`)
  if (!res) { await dontCacheThisRender(); return { ok: false, notFound: false } }
  if (res.status === 404) return { ok: false, notFound: true }
  if (res.status === 410) {
    const to = str((res.body as Record<string, unknown> | null)?.moved_to)
    return /^\/[a-z0-9/-]*$/.test(to) ? { ok: false, notFound: true, movedTo: to } : { ok: false, notFound: true }
  }
  const item = cleanNewsItem(res.body)
  return item ? { ok: true, item } : { ok: false, notFound: false }
}

export function formatNewsDate(iso: string | null): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  // Day, month and year in India time, written out here so the month is always 'Sep' (ICU data differs between Node and browsers: 'Sept').
  const p = Object.fromEntries(new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'numeric', year: 'numeric', timeZone: 'Asia/Kolkata' }).formatToParts(d).map((x) => [x.type, x.value]))
  return `${Number(p.day)} ${MONTHS[Number(p.month) - 1]} ${p.year}`
}

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** True when the original link is a Google News redirect (long, ugly, and previews Google): the site never shows it as text. */
export const isGoogleRedirect = (u: string | null): boolean => !!u && /news\.google\.com|google\.com\/rss/i.test(u)

export const NEWS_TEXT = {
  kicker: `${BRAND_NAME} newsroom`,
  heading: 'Pune property news',
  lead: 'What is changing around the homes you are looking at, and where each thing really stands today. Every line names its source and its date.',
  reportsHeading: 'Our full reports',
  reportsLead: 'Written in our own words from two or more reports, when a story matters to buyers in the areas we cover.',
  homeHeading: 'Pune property news',
  homeLead: 'Roads, metro, approvals and rules, each with its source.',
  empty: 'No news yet',
  emptyLead: 'We publish a note when there is something worth knowing in the Pune areas we cover. Follow us on Facebook or Instagram to see it first.',
  error: 'News is not loading right now',
  errorLead: 'Please try again in a minute, or see our latest posts on Facebook or Instagram.',
  badge: 'Summary of a news report',
  articleBadge: (n: number) => (n > 1 ? `Written from ${n} news reports` : 'Written from a news report'),
  articleNote: 'Our article in our own words. The facts are from the reports named below.',
  backgroundHeading: 'Background',
  backgroundNote: 'From our own area guide, not from the reports.',
  sourcesHeading: (n: number) => (n > 1 ? 'Sources' : 'Source'),
  asOf: 'As of',
  readOriginal: (source: string) => `Read the original at ${source || 'the source'}`,
  weCheck: 'What to check',
  ourView: 'Our view',
  ourViewNote: 'This is our own reading, not a fact from the source.',
  summaryNote: 'Our summary in our own words. The facts are from the source named below.',
  how: 'How we write news',
  howLead: 'We read public reports, then write a short note in our own words. Every note names its source, the date its facts are true from, and what you should check yourself. We do not predict prices and we do not praise or criticise any builder. Approved is not the same as running: we say which one it is.',
  interestTitle: (area: string) => `Looking in ${area}?`,
  interestLead: `Tell us what you are looking for and the ${TEAM} will get back to you.`,
  interestCta: (area: string) => `I am interested in ${area}`,
  pageTitle: `Pune property news | ${BRAND_NAME}`,
  pageDescription: "Where the Pune projects and rules that change a home buyer's decision stand today: Purandar airport, Ring Road, HCMTR, Metro Line 3, Lohegaon hospital, water rules and home loan rates, each with its sources and date.",
  moreAbout: (area: string) => `More about ${area}`,
  projectsHeading: (n: number) => (n === 1 ? 'The project in this story' : 'Projects in this story'),
  all: 'All news',
  digestHeading: 'In this digest',
  tipHeading: 'Buyer tip',
  // 2026-11-28: stories of our own (data) and reports we added our own check to (analysis); corrections; how we report
  dataBadge: 'From our records',
  oursHeading: 'From our records',
  oursLead: 'Read by us from MahaRERA and our own pages: date moves, new registrations, the week in numbers. No outlet is behind these.',
  dataNote: 'Our own reporting from the official records listed below. No other outlet is its source.',
  analysisBadge: (source: string) => `Analysis of a news report${source ? ` by ${source}` : ''}, with our own check`,
  checkedHeading: 'Avasetu checked',
  checkedNote: "Our own facts, not from the report: projects from the MahaRERA register, measured from each project's map pin; drive times from Google Maps.",
  checkedProject: (km: number | null, homes: number | null, possession: string | null) =>
    [km !== null ? `${km.toLocaleString('en-IN', { maximumFractionDigits: 1 })} km away` : '', homes !== null ? `${homes.toLocaleString('en-IN')} homes` : '', possession ? `possession ${possession} (filed with MahaRERA)` : '']
      .filter(Boolean).join(', '),
  recordsHeading: 'Our records',
  officialHeading: 'Official records',
  correctionsHeading: 'Corrections',
  corrected: (date: string) => (date ? `Corrected ${date}: ` : 'Corrected: '),
  reportingHeading: 'About our reporting',
}
