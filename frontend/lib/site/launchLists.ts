/**
 * The other projects a launch page names (docs/plan/launch-pages.md): the builder's own in Pune and those being built near
 * the launch. All come from our MahaRERA register, so each card carries a registration number; nothing is taken from another
 * property site. A project under a MahaRERA warning, finished or sold out is not advertised.
 */
import { getBuilder } from './hubs'
import { getRegisterProject, getRegisterProjects, type BuilderLogo, type RegisterListItem } from './register'
import type { Launch } from './launch'

export const LAUNCH_CARDS = 6

export interface LaunchLists { builder: RegisterListItem[]; nearby: RegisterListItem[]; logo?: BuilderLogo | null }

const onSale = (p: RegisterListItem): boolean =>
  p.active !== false && !p.sold_out && !(p.units_total && p.units_booked != null && p.units_booked >= p.units_total)

/** Priced flats on the list: offices, shops and reserved housing, which the list also holds, are no neighbour to a home buyer. */
const sellsFlats = (p: RegisterListItem): boolean => !!p.homes?.some((h) => h.bhk.includes('BHK'))

/** `mine` are the slugs on the builder's page. The builder's projects near the launch come first (`near`, in that order of
 *  places), then the latest to finish; nearby ones are the area's biggest with priced flats, the builder's left to its own list. */
export function pickLaunchLists(all: RegisterListItem[], mine: Set<string>, launch: Pick<Launch, 'projectSlug' | 'areaKey' | 'near'>): Pick<LaunchLists, 'builder' | 'nearby'> {
  const open = all.filter((p) => p.slug !== launch.projectSlug && onSale(p))
  const rank = (p: RegisterListItem) => { const i = launch.near.indexOf(p.place || p.area || ''); return i < 0 ? launch.near.length : i }
  const builder = open.filter((p) => mine.has(p.slug))
    .sort((a, b) => rank(a) - rank(b) || (b.completion_now || '').localeCompare(a.completion_now || ''))
  const nearby = open.filter((p) => !mine.has(p.slug) && p.area === launch.areaKey && sellsFlats(p))
    .sort((a, b) => (b.units_total || 0) - (a.units_total || 0))
  return { builder, nearby }
}

/** Drops those MahaRERA has deregistered, put in abeyance or let lapse (the list does not say; each project's page does), and
 *  any whose page cannot be read, up to `most`. */
async function unwarned(items: RegisterListItem[], most: number): Promise<RegisterListItem[]> {
  const some = items.slice(0, most + 4)
  const pages = await Promise.all(some.map((p) => getRegisterProject(p.slug).catch(() => null)))
  return some.filter((_, i) => pages[i] && !pages[i]!.maharera_status).slice(0, most)
}

/** Both lists, empty when the register cannot be read: the launch page still shows its own facts and form. */
export async function getLaunchLists(launch: Launch): Promise<LaunchLists> {
  const [all, builder] = await Promise.all([getRegisterProjects(undefined, true), getBuilder(launch.builder).catch(() => null)])
  const mine = new Set(builder && 'projects' in builder ? builder.projects.map((p) => p.slug) : [])
  const picked = pickLaunchLists(all, mine, launch)
  const [own, nearby] = await Promise.all([unwarned(picked.builder, LAUNCH_CARDS), unwarned(picked.nearby, LAUNCH_CARDS)])
  // the builder's logo as its builder page has it, shown small beside its list
  return { builder: own, nearby, logo: builder && 'projects' in builder ? builder.logo ?? null : null }
}
