import { NRI_PATH } from '@/lib/site/nri'
import { STAMP_DUTY_PATH } from '@/lib/site/stampDuty'
import { getAreaLandmarks, metroAnswer } from '@/components/localities/AreaLandmarks'
import { LOCALITIES } from '@/lib/marketing/localities'
import { getMarketingConfig } from '@/lib/marketing/config'
import { getCatalog } from '@/lib/site/api'
import { getFacets } from '@/lib/site/facets'
import { formatPrice } from '@/lib/site/format'
import { priceRange } from '@/lib/site/projects'
import { displayName, getRegisterPlaces, getRegisterProjects, placePath, projectSummary } from '@/lib/site/register'
import { areaGuidePath } from '@/lib/site/areaGuide'
import { getHubs, getResearchPages, hubPath, HUBS_PATH, researchPath } from '@/lib/site/research'
import { projectPath } from '@/lib/site/paths'

/** /llms.txt (llmstxt.org): a short map of the site for AI assistants, written from the same lists as the sitemap. It is a hint
 *  some assistants read, not a ranking signal; the pages themselves are what they quote (docs/plan/seo-system.md "AI search"). */
export const revalidate = 3600

const PLACES_LISTED = 40
// project pages in our areas: the ones agents sell first, then the register's being built, priced ones and the newest changes first
const PROJECTS_LISTED = 60
// place research pages (schools, commute, rent) in search, our areas first
const RESEARCH_LISTED = 40

export async function GET(): Promise<Response> {
  const site = getMarketingConfig().siteUrl
  const [places, facets, catalog, register, researchPages, hubs] = await Promise.all([getRegisterPlaces().catch(() => []), getFacets().catch(() => []),
    getCatalog().catch(() => []), getRegisterProjects().catch(() => []), getResearchPages().catch(() => []), getHubs().catch(() => [])])
  // each guide's dated metro line (nearest running station, a nearer one being built), the fact assistants are asked for most
  const metro = new Map(await Promise.all(LOCALITIES.map(async (l) => {
    const d = await getAreaLandmarks(l.slug).catch(() => null)
    return [l.slug, d ? metroAnswer(d) : null] as const
  })))
  const ours = new Set(LOCALITIES.map((l) => l.slug))
  const areaKeys = new Set(LOCALITIES.map((l) => l.key))
  const areaName = new Map(LOCALITIES.map((l) => [l.key, l.name]))
  const sold = catalog.filter((p) => p.agents.length)
  // an agent-listed project is listed once, at its register address (its catalog address answers 308 there, 2026-12-18)
  const soldRegnos = new Set(sold.flatMap((p) => [p.rera_no, ...(p.registrations ?? []).map((r) => r.regno)]))
  const registerByRegno = new Map(register.map((r) => [r.regno, r]))
  const pageOf = (p: (typeof sold)[number]) => {
    const row = [p.rera_no, ...(p.registrations ?? []).map((r) => r.regno)].map((n) => registerByRegno.get(n)).find(Boolean)
    return row ? projectPath(row) : projectPath(p)
  }
  const built = register.filter((r) => r.indexable && r.active !== false && !r.sold_out && r.area && areaKeys.has(r.area) && !soldRegnos.has(r.regno))
    .sort((a, b) => Number(!a.price_from) - Number(!b.price_from) || (b.page_updated ?? '').localeCompare(a.page_updated ?? ''))
  const projects = [
    ...sold.map((p) => `- [${p.name}, ${p.locality}, Pune](${site}${pageOf(p)}): by ${p.builder} · MahaRERA ${p.rera_no}${p.price_min ? ` · from ${priceRange(p)}` : ''}`),
    ...built.map((r) => `- [${displayName(r)}, ${areaName.get(r.area as string)}, Pune](${site}${projectPath(r)}): `
      + [projectSummary(r), `MahaRERA ${r.regno}`, r.price_from ? `from ${formatPrice(r.price_from)}` : ''].filter(Boolean).join(' · ')),
  ].slice(0, PROJECTS_LISTED)
  const listed = [...places].filter((p) => p.indexable > 0)
    .sort((a, b) => Number(!ours.has(a.slug)) - Number(!ours.has(b.slug)) || b.projects - a.projects).slice(0, PLACES_LISTED)
  const lists = facets.filter((f) => f.indexable && ours.has(f.place_slug) && !f.builder && !f.possession)
  const nameOf = new Map(places.map((p) => [p.slug, p.name]))
  // the research pages (docs/plan/pune-intelligence.md C): measured facts around each area, each with its source and date
  const KIND = { schools: 'Schools in', commute: 'Commute from', rent: 'Asked rent in' } as const
  const research = (): string[] => {
    const rows = [...researchPages].sort((a, b) => Number(!ours.has(a.place)) - Number(!ours.has(b.place))).slice(0, RESEARCH_LISTED)
    if (!rows.length && !hubs.length) return []
    return [
      '## Around each area: schools, drive times, asked rent, work hubs',
      "> Measured from data, never written by a model: schools from the boards' lists of affiliated schools (board, classes, "
        + "distance; no fees or ratings), drive times as Google's typical weekday traffic at 9 am and 6 pm, asked rent from rental "
        + 'listings (a range with the number of listings and the month, not rent paid), and the companies at each work hub. Each '
        + 'page shows its sources and the day it was measured.',
      ...rows.map((r) => `- [${KIND[r.kind]} ${nameOf.get(r.place) ?? r.place}, Pune](${site}${researchPath(r.place, r.kind)})`),
      ...(hubs.length ? [`- [Work hubs in Pune: IT parks and job centres](${site}${HUBS_PATH})`,
        ...hubs.map((h) => `- [${h.name}, ${nameOf.get(h.place) ?? h.place}: companies, drive times, homes nearby](${site}${hubPath(h.slug)})`)] : []),
      '',
    ]
  }
  const lines = [
    '# Avasetu',
    '',
    '> Avasetu lists every housing project in Pune registered with MahaRERA (the Maharashtra real estate regulator), with the facts '
      + 'from its public register: registration number, the completion (possession) date the builder filed and whether it moved, '
      + 'and how many homes are booked, each with the date it was read, and, where we have read MahaRERA\'s land sheet, the land, '
      + 'recreational open space a home and homes an acre. Prices come from the builder\'s own site or two property '
      + 'sites that agree. No builder pays to be listed or ranked.',
    '',
    '## Areas of Pune: projects and flats',
    ...listed.map((p) => `- [New projects and flats in ${p.name}, Pune](${site}${placePath(p.slug)}): ${p.projects} projects on MahaRERA`),
    '',
    '## Lists by area',
    ...lists.map((f) => `- [${f.label} in ${nameOf.get(f.place_slug) ?? f.place_slug}, Pune](${site}${f.path}): ${f.count} projects`),
    '',
    ...research(),
    ...(projects.length ? ['## Projects: MahaRERA number, possession date, homes booked, price', ...projects, ''] : []),
    '## Area guides',
    ...LOCALITIES.map((l) => `- [Living in ${l.name}, Pune: area guide](${site}${areaGuidePath(l.slug)})${metro.get(l.slug) ? `: ${metro.get(l.slug)}` : ''}`),
    '',
    '## Data',
    `- [Pune MahaRERA tracker](${site}/pune-maharera-tracker): projects registered, completion dates moved and homes booked across Pune`,
    `- [All Pune projects](${site}/projects)`,
    `- [East Pune home plan](${site}/home-plan): projects near EON IT Park, Magarpatta and the airport, and a free shortlist for a family's office, budget and size`,
    `- [Builders in Pune](${site}/builders)`,
    `- [Check a project on MahaRERA](${site}/check): possession date, whether it moved, homes booked`,
    `- [Stamp duty and registration charges in Pune](${site}${STAMP_DUTY_PATH}): rates, a calculator and a usual 2 BHK's all-in cost by area`,
    `- [NRI home buying in Pune](${site}${NRI_PATH}): new MahaRERA-registered launches, what NRIs and OCIs may buy, what to check from abroad`,
    `- [News](${site}/news)`,
    `- [Editorial policy](${site}/editorial-policy): how our news is sourced, checked and corrected, and how we make money`,
    `- [About Avasetu: how we check projects and rank the lists](${site}/about)`,
    '',
  ]
  return new Response(lines.join('\n'), { headers: { 'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'public, max-age=3600' } })
}
