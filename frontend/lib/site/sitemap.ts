import type { MetadataRoute } from 'next'
import { NRI_PATH } from '@/lib/site/nri'
import { STAMP_DUTY_PATH } from '@/lib/site/stampDuty'
import { INSIGHTS } from '@/lib/marketing/insights'
import { LOCALITIES, getLocality, localitySlug } from '@/lib/marketing/localities'
import { getMarketingConfig } from '@/lib/marketing/config'
import { fetchNews } from '@/lib/news/data'
import { newsDates } from '@/lib/news/seo'
import { POLICIES_UPDATED_ISO, POLICY_LINKS } from '@/lib/news/policies'
import { LEGAL_LAST_UPDATED_ISO, PATHS } from '@/lib/marketing/strings'
import { fetchTrackers, trackerPath } from '@/lib/news/trackers'
import { getCatalog, getSitemapEntries } from '@/lib/site/api'
import { getFacets, withoutMovedSizePages } from '@/lib/site/facets'
import { fetchTopics, topicPath } from '@/lib/site/topics'
import { AREA_GUIDES } from '@/lib/site/areaGuide'
import { foldedInto } from '@/lib/site/placeHub'
import { livePages } from '@/lib/site/filters'
import { getBuilders } from '@/lib/site/hubs'
import { getRegisterProjects, getRegisterPlaces, placePath, projectPageOfListing, regnoKey } from '@/lib/site/register'
import { DETAILS_COMING_PATH } from '@/lib/site/detailsComing'
import { agentPath } from '@/lib/site/slug'
import { projectForListing } from '@/lib/site/listingProject'
import { isHouseAgent } from '@/lib/brand'
import { comparePath, getAreaPairs } from '@/lib/site/compare'
import { getHubs, getResearchPages } from '@/lib/site/research'
import { researchSitemap } from '@/lib/site/researchPages'
import { projectPath } from '@/lib/site/paths'
import { getReportMonths, reportPath } from '@/lib/site/monthlyReport'

const day = (d?: string | null): Date | undefined => {
  const t = d ? new Date(d) : null
  return t && !isNaN(t.getTime()) ? t : undefined
}

export type SitemapEntry = MetadataRoute.Sitemap[number]
/** Which sitemap a page is listed in: 'core', 'agents', 'builders', 'projects' (shared pages whose area we can't place) or
 *  'area-<place slug>', one per Pune place in the register, so Search Console shows how much of each area is indexed. */
export type Grouped = { group: string; entry: SitemapEntry }[]

/** A list for the sitemap that comes back empty keeps the last one read. The news, guides, trackers and builders reads have no
 *  retry, so a build while the backend restarts (every deploy) got none of them and still counted as good (it has the area
 *  sitemaps): Google was then given a sitemap without the guides, the 8 trackers, the news and builders.xml (2026-10-31). A
 *  list that really empties stays until the server restarts. Right after a deploy nothing is kept yet (the site restarts with
 *  the backend), so a list still empty marks the build short (`__avasetuSitemapShort`): it is built again after THIN_MS, not
 *  FRESH_MS (the first sitemap after the 2026-10-31 deploy had no guides, trackers or builders.xml). */
function lastGood<T>(key: string, list: T[]): T[] {
  const kept = (holder.__avasetuSitemapLists ??= {})
  if (list.length) kept[key] = list
  const out = list.length ? list : ((kept[key] as T[] | undefined) ?? list)
  if (!out.length) holder.__avasetuSitemapShort = true
  return out
}

/** Pages that are public and worth indexing: the fixed pages, then news stories and the agent pages that have real content
 *  (the backend leaves out the demo agent, unpublished previews and sample listings), Avasetu's shared project pages and the
 *  2 BHK / budget pages that have enough projects. Built when Google asks for it, so new
 *  stories, listings and projects are listed without a deploy. Left out since the site-wide drop of 2026-10-26 (pages made in
 *  bulk from one template or written by a model): neighbourhood articles, locality pages without a guide of their own, and
 *  our social posts' pages. They stay up for visitors, noindex. */
export async function buildSitemap(): Promise<Grouped> {
  const base = getMarketingConfig().siteUrl
  const at = (path: string, priority: number, date?: string | null): SitemapEntry => ({ url: base + path, lastModified: day(date), priority })
  // the small lists first: started beside the register's 8.5 MB read, their 4-second timers ran out before they were even sent
  // (2026-10-31: no request reached the backend while the large reads did), and the sitemap lost them
  const [newsRead, buildersRead, topicsRead, trackersRead, pairsRead, researchRead, hubsRead, reportMonths] = await Promise.all([fetchNews(50), getBuilders(), fetchTopics(), fetchTrackers(), getAreaPairs(),
    getResearchPages().catch(() => []), getHubs().catch(() => []), getReportMonths()])
  const [agents, projects, register, placesRead, facets] = await Promise.all([getSitemapEntries(), getCatalog(), getRegisterProjects(undefined, true), getRegisterPlaces(), getFacets()])
  // Without the places every project page falls into projects.xml and the area pages drop out, while the lists still make
  // area sitemaps, so the build looked good: the coverage check of 2026-11-05 counted Kharadi as its 5 lists and every project
  // page under "projects" (612). The last places read stands in; with none, the build is not good (`sitemapGroups`).
  const places = lastGood('places', placesRead)
  if (!places.length) holder.__avasetuSitemapNoPlaces = true
  const news = { items: lastGood('news', newsRead.items) }
  const [builders, topics, trackers, pairs] = [lastGood('builders', buildersRead), lastGood('topics', topicsRead), lastGood('trackers', trackersRead), lastGood('pairs', pairsRead)]
  // the place research pages worth indexing (one list read, never one per place) and the work hub pages
  // (docs/plan/pune-intelligence.md C); not through lastGood, since an empty list is normal until the research has run
  const unsearched = new Set(places.filter((p) => p.unsearched).map((p) => `area-${p.slug}`))
  const research = researchSitemap(researchRead, hubsRead).filter((r) => !unsearched.has(r.group))
  const placeSlug = new Map(places.map((p) => [p.key, p.slug]))
  const placeByName = new Map(places.flatMap((p) => [[p.slug, p.slug], [localitySlug(p.name), p.slug]]))
  const area = (slug?: string | null) => (slug ? 'area-' + slug : 'projects')
  const areaOfLocality = (name?: string | null) => {
    const s = localitySlug(name)
    const key = getLocality(s)?.key
    return area((key && placeSlug.get(key)) || placeByName.get(s))
  }
  const listedRegnos = new Set(projects.map((p) => p.rera_no))   // those redirect to the shared agent page, listed above
  // a listing of a project with its own page in search shows that page and names it as canonical (2026-10-30): only the project
  // is listed, decided as the listing page does (projectPageOfListing). The register list holds each project's own number; a
  // tower merged into its project is not in it and is looked up (2026-11-01: two listings of such towers, Kohinoor Kaleido and
  // Yashwin Enchante, were in agents.xml while naming the project page). A listing of a project whose page is not in search
  // names itself, so it is listed.
  const registerByRegno = new Map(register.map((r) => [regnoKey(r.regno), r]))
  const registerBySlug = new Map(register.map((r) => [r.slug, r]))
  const placeUpdated = new Map<string, string>()
  for (const row of register) {
    if (!row.place || !row.page_updated) continue
    const have = placeUpdated.get(row.place)
    if (!have || row.page_updated > have) placeUpdated.set(row.place, row.page_updated)
  }
  const listingShowsProject = async (regno?: string | null): Promise<boolean> => {
    if (!regnoKey(regno)) return false
    const row = registerByRegno.get(regnoKey(regno))
    return row ? row.indexable : !!(await projectPageOfListing(regno))
  }
  // the number the listing page itself goes by: its own, else that of the project it matches by name
  const ownListings = (await Promise.all(agents.listings.map(async (l) => ((await listingShowsProject(l.rera_no || projectForListing(l, projects)?.rera_no)) ? null : l))))
    .filter((l): l is (typeof agents.listings)[number] => l !== null)
  const shared = new Set(projects.flatMap((p) => p.agents.map((a) => a.slug + '/' + a.project_slug)))
  // an agent's copy of a project names the shared page, or the project's own page in search, as canonical; only the others are listed
  const ownProjects = (await Promise.all(agents.projects.filter((p) => !shared.has(p.agent_slug + '/' + p.slug))
    .map(async (p) => ((await listingShowsProject(p.rera_no)) ? null : p))))
    .filter((p): p is (typeof agents.projects)[number] => p !== null)
  const latest = new Map<string, string | null | undefined>() // agent slug -> newest change on their site
  for (const e of [...agents.listings, ...agents.projects]) {
    const prev = latest.get(e.agent_slug)
    if (!latest.has(e.agent_slug) || (e.updated_at && (!prev || e.updated_at > prev))) latest.set(e.agent_slug, e.updated_at)
  }
  // an agent-listed project's page is its register page, at the register address (its catalog address answers 308 there, 1e); a
  // tower merged into its project is not on the register list and is looked up as the listing page does
  const listedPaths = await Promise.all(projects.map(async (p) => {
    const row = registerBySlug.get(p.slug) ?? registerByRegno.get(regnoKey(p.rera_no))
    return row ? projectPath(row) : (await projectPageOfListing(p.rera_no).catch(() => null)) ?? projectPath(p)
  }))
  const core = (entry: SitemapEntry) => ({ group: 'core', entry })
  const newest = (values: Array<string | null | undefined>) => values.filter((v): v is string => !!v).sort().pop()
  const all: Grouped = [
    core(at('/', 1)),
    core(at('/localities', 0.8)),
    core(at('/pune-maharera-tracker', 0.8, newest(register.map((r) => r.page_updated)))),
    // one dated report a month; its date is the month's last day, when its figures closed
    ...reportMonths.map((m) => core(at(reportPath(m), 0.6, new Date(Date.UTC(Number(m.slice(0, 4)), Number(m.slice(5)), 0)).toISOString().slice(0, 10)))),
    // the project check ("maharera project search") and the stamp duty guide: pages buyers search for before they pick a project
    core(at('/check', 0.8)),
    core(at(STAMP_DUTY_PATH, 0.8)),
    core(at(NRI_PATH, 0.7)),
    core(at('/about', 0.5)),
    core(at('/contact', 0.5)),
    // the newsroom's masthead and published policies (lib/news/policies, 2026-11-28)
    ...POLICY_LINKS.map((l) => core(at(l.href, 0.4, POLICIES_UPDATED_ISO))),
    // an area with its own guide redirects there, so only the guide is listed (AREA_GUIDES, not the topics read: a failed read
    // would list a redirect)
    ...LOCALITIES.filter((l) => !AREA_GUIDES.has(l.slug)).map((l) => core(at(`/localities/${l.slug}`, 0.8, l.updated))),
    // neighbouring areas side by side (lib/site/compare.ts): 13 pairs, each made of the two areas' own figures
    ...pairs.map((p) => core(at(comparePath(p.slug), 0.6, p.page_updated))),
    core(at('/news', 0.8)),
    ...(trackers.length ? [core(at('/news/track', 0.8, newest(trackers.map((t) => t.updated))))] : []),
    ...trackers.map((t) => core(at(trackerPath(t.slug), 0.8, [t.updated, t.as_of].filter(Boolean).sort().pop()))),
    ...news.items.map((n) => core(at(`/news/${n.id}`, 0.6, newsDates(n).modified))),
    core(at('/insights', 0.7)),
    ...INSIGHTS.map((a) => core(at(`/insights/${a.slug}`, 0.7, a.updated))),
    // a guide folded into its place hub (lib/site/placeHub.ts) redirects there: the hub is in its place's sitemap
    ...topics.filter((t) => !foldedInto(topicPath(t.slug))).map((t) => core(at(topicPath(t.slug), 0.8, t.checked_on))),
    // the team's own agent page names the home page as canonical (lib/site/seo agentMetadata), so it is not listed itself
    ...[...latest].filter(([slug]) => !isHouseAgent(slug)).map(([slug, d]) => ({ group: 'agents', entry: at(agentPath(slug), 0.7, d) })),
    core(at('/projects', 0.9)),
    // the East Pune home plan's questions and office counts (docs/plan/home-plan.md); each family's plan is noindex and left out
    core(at('/home-plan', 0.7)),
    // our areas' newly registered projects not yet in search, on one list that is (lib/site/detailsComing, owner 2026-11-19)
    core(at(DETAILS_COMING_PATH, 0.6)),
    // a shared page's address is its register page's (under its Pune place), so the sitemap never lists an address that 308s
    ...projects.map((p, i) => ({ group: areaOfLocality(p.locality), entry: at(listedPaths[i], 0.9, [p.rera?.checked_at, p.updated_at].filter(Boolean).sort().pop()) })),
    ...withoutMovedSizePages(livePages(projects), facets).map((f) => core(at(f.path, 0.7, placeUpdated.get(f.area.key)))),
    // Avasetu's own page for each MahaRERA project with real facts (thin ones are noindex and left out)
    // (dated by page_updated, when the page's facts last changed; no date when unknown; finished projects rank lower)
    // one page per Pune area listing its projects, once one of them has real facts
    ...places.filter((p) => p.indexable > 0).map((p) => ({ group: area(p.slug), entry: at(placePath(p.slug), 0.6, placeUpdated.get(p.key)) })),
    // each place's lists that grew from searches (docs/plan/area-intent-pages.md): live and with 3+ projects; dated by the newest
    // change among their projects, or the day the page went live
    ...facets.filter((f) => f.indexable).map((f) => ({ group: area(f.place_slug), entry: at(f.path, 0.7, f.page_updated) })),
    ...register.filter((r) => r.indexable && !listedRegnos.has(r.regno))
      .map((r) => ({ group: area(r.place ? placeSlug.get(r.place) : null),
        entry: at(projectPath(r), r.active === false ? 0.4 : 0.7, r.page_updated) })),   // our own page date only; MahaRERA's old dates never
    // each place's /schools, /commute and /rent once the backend says it has enough (pages.<kind>), and the work hub pages
    ...research.map((r) => ({ group: r.group, entry: at(r.path, 0.6, r.date) })),
    // one page per builder with two or more indexable projects (docs/plan/rank-loop.md R6)
    core(at('/builders', 0.6)),
    ...builders.filter((b) => b.indexable).map((b) => ({ group: 'builders', entry: at('/builders/' + b.slug, b.brand ? 0.8 : 0.6, b.page_updated) })),
    ...ownProjects.map((p) => ({ group: 'agents', entry: at(agentPath(p.agent_slug, 'projects/' + p.slug), 0.6, p.updated_at) })),
    ...ownListings
      .map((l) => ({ group: 'agents', entry: at(agentPath(l.agent_slug, 'listings/' + l.id), 0.6, l.updated_at) })),
    // the agents' one page in search; the trial, invite and printable pitch pages are reached from our own links and WhatsApp,
    // and are noindex so they never stand for the brand (owner 2026-10-29: buyers first)
    core(at('/agents', 0.7)),
    core(at(PATHS.privacy, 0.2, LEGAL_LAST_UPDATED_ISO)),
    core(at(PATHS.terms, 0.2, LEGAL_LAST_UPDATED_ISO)),
    core(at(PATHS.deletion, 0.2, LEGAL_LAST_UPDATED_ISO)),
  ]
  // addresses that answer 308 elsewhere: a register page's /projects/<slug> once it has a place, a listed project's catalog address
  const moved = new Set([
    ...register.filter((r) => projectPath(r) !== `/projects/${r.slug}`).map((r) => `/projects/${r.slug}`),
    ...projects.filter((p, i) => listedPaths[i] !== `/projects/${p.slug}`).map((p) => `/projects/${p.slug}`),
  ])
  return datedHubs(finalOnly(all, moved))
}

/** Only final addresses, each once (Google: a sitemap lists the canonical URLs you want in results). Left out: an old place
 *  address (/projects/area/...), which always answers 308 to /pune/..., and any `moved` address (one the site sends on). A page
 *  listed twice (a listed project found by both its catalog and its register row) keeps its first entry. */
export function finalOnly(all: Grouped, moved: Set<string> = new Set()): Grouped {
  const seen = new Set<string>()
  return all.filter((g) => {
    let path: string
    try { path = new URL(g.entry.url).pathname.replace(/\/+$/, '') } catch { return true }   // not ours to judge: kept as before
    if (path.startsWith('/projects/area/') || moved.has(path) || seen.has(g.entry.url)) return false
    seen.add(g.entry.url)
    return true
  })
}

const HUB = /^\/(?:pune|projects\/area)\/[^/]+$/
const time = (d: SitemapEntry['lastModified']): number => (d ? new Date(d).getTime() : NaN)

/** A page that lists others changes when one of them does: it is dated by the newest of them, never by the clock. Before
 *  2026-11-05 these had no lastmod at all (12 of core.xml's 35 pages and every area page). /projects/area/<place> by its
 *  area sitemap's other pages, /projects by every project and area page, /localities, /news, /insights and /builders by their own items.
 *  Pages that list nothing that is dated (home, about, privacy) stay undated: no date is better than a wrong one. */
export function datedHubs(all: Grouped): Grouped {
  const newest = (keep: (g: Grouped[number]) => boolean): Date | undefined => {
    const t = Math.max(...all.filter(keep).map((g) => time(g.entry.lastModified)).filter((n) => !isNaN(n)))
    return isFinite(t) ? new Date(t) : undefined
  }
  const path = (g: Grouped[number]) => new URL(g.entry.url).pathname
  const under = (prefix: string) => (g: Grouped[number]) => path(g).startsWith(prefix)
  const lists: Record<string, (g: Grouped[number]) => boolean> = {
    '/projects': (g) => g.group.startsWith('area-') || g.group === 'projects',
    '/localities': under('/localities/'),
    '/news': under('/news/'),
    '/insights': under('/insights/'),
    '/builders': (g) => g.group === 'builders',
    '/work-hubs': under('/work-hubs/'),
  }
  return all.map((g) => {
    if (g.entry.lastModified) return g
    const p = path(g)
    const keep = HUB.test(p) ? (o: Grouped[number]) => o.group === g.group && o !== g : lists[p]
    const d = keep && newest(keep)
    return d ? { group: g.group, entry: { ...g.entry, lastModified: d } } : g
  })
}

/** Every page, in one list (what the sitemap files hold between them). */
export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  return (await buildSitemap()).map((g) => g.entry)
}

const FRESH_MS = 10 * 60 * 1000   // the index and its sitemaps are read together; build the list once for all of them
const THIN_MS = 60 * 1000         // a list without any area sitemap means the API did not answer: try again soon
type Groups = Map<string, SitemapEntry[]>
type Cached = { at: number; ttl: number; groups: Promise<Groups> }
const holder = globalThis as unknown as { __avasetuSitemap?: Cached; __avasetuSitemapGood?: Groups; __avasetuSitemapLists?: Record<string, unknown[]>; __avasetuSitemapShort?: boolean; __avasetuSitemapNoPlaces?: boolean }

/** The pages per sitemap, shared by /sitemap.xml and /sitemaps/<name>.xml (one build per 10 minutes per server). A build that
 *  comes back without area sitemaps, or without the Pune places that sort project pages into them (the API was slow or
 *  restarting), never replaces the last good one: Google keeps seeing every page in its area, and the build is tried again a
 *  minute later. */
export function sitemapGroups(now = Date.now()): Promise<Groups> {
  const c = holder.__avasetuSitemap
  if (c && now - c.at < c.ttl) return c.groups
  const next: Cached = { at: now, ttl: FRESH_MS, groups: Promise.resolve(new Map()) }
  holder.__avasetuSitemapShort = false
  holder.__avasetuSitemapNoPlaces = false
  next.groups = buildSitemap().then((all) => {
    const m: Groups = new Map()
    for (const { group, entry } of all) m.set(group, [...(m.get(group) ?? []), entry])
    if ([...m.keys()].some((k) => k.startsWith('area-')) && !holder.__avasetuSitemapNoPlaces) {
      if (holder.__avasetuSitemapShort) next.ttl = THIN_MS   // a list came back empty with none kept: try again soon
      holder.__avasetuSitemapGood = m
      return m
    }
    next.ttl = THIN_MS
    return holder.__avasetuSitemapGood ?? m
  }, (e) => {
    holder.__avasetuSitemap = undefined
    if (holder.__avasetuSitemapGood) return holder.__avasetuSitemapGood
    throw e
  })
  holder.__avasetuSitemap = next
  return next.groups
}

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
const iso = (d: SitemapEntry['lastModified']) => {
  const t = d ? new Date(d) : null
  return t && !isNaN(t.getTime()) ? t.toISOString() : null
}
const HEAD = '<?xml version="1.0" encoding="UTF-8"?>\n'
const NS = 'http://www.sitemaps.org/schemas/sitemap/0.9'

export function urlsetXml(entries: SitemapEntry[]): string {
  const rows = entries.map((e) => {
    const m = iso(e.lastModified)
    return `<url><loc>${esc(e.url)}</loc>${m ? `<lastmod>${m}</lastmod>` : ''}${e.priority != null ? `<priority>${e.priority}</priority>` : ''}</url>`
  })
  return `${HEAD}<urlset xmlns="${NS}">\n${rows.join('\n')}\n</urlset>\n`
}

/** The sitemap index: one <sitemap> per group, dated by its newest page. */
export function indexXml(base: string, groups: Map<string, SitemapEntry[]>, extra: string[] = []): string {
  const rows = [...groups].sort(([a], [b]) => (a === 'core' ? -1 : b === 'core' ? 1 : a.localeCompare(b))).map(([name, entries]) => {
    const newest = entries.map((e) => iso(e.lastModified)).filter((d): d is string => !!d).sort().pop()
    return `<sitemap><loc>${esc(`${base}/sitemaps/${name}.xml`)}</loc>${newest ? `<lastmod>${newest}</lastmod>` : ''}</sitemap>`
  })
  // sitemaps of another kind served at their own address (the listing videos' video sitemap)
  for (const path of extra) rows.push(`<sitemap><loc>${esc(base + path)}</loc></sitemap>`)
  return `${HEAD}<sitemapindex xmlns="${NS}">\n${rows.join('\n')}\n</sitemapindex>\n`
}
