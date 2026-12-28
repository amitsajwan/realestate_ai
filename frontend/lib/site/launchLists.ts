/**
 * The builder's registered projects near a coming launch (docs/plan/launch-pages.md). All come from our MahaRERA register, so
 * each carries a registration number; nothing is taken from another property site. A project under a MahaRERA warning,
 * finished or sold out is left out.
 */
import { getBuilder } from './hubs'
import { getRegisterProject, getRegisterProjects, type BuilderLogo, type RegisterListItem } from './register'
import type { Launch } from './launch'

export const LAUNCH_CARDS = 6

export interface LaunchLists { builder: RegisterListItem[]; logo: BuilderLogo | null }

const onSale = (p: RegisterListItem): boolean =>
  p.active !== false && !p.sold_out && !(p.units_total && p.units_booked != null && p.units_booked >= p.units_total)

/** `mine` are the slugs on the builder's page: those in the launch's places, in that order of places (`near`), then the
 *  latest to finish. */
export function pickBuilderProjects(all: RegisterListItem[], mine: Set<string>, near: string[]): RegisterListItem[] {
  const rank = (p: RegisterListItem) => near.indexOf(p.place || p.area || '')
  return all.filter((p) => mine.has(p.slug) && onSale(p) && rank(p) >= 0)
    .sort((a, b) => rank(a) - rank(b) || (b.completion_now || '').localeCompare(a.completion_now || ''))
}

/** Drops those MahaRERA has deregistered, put in abeyance or let lapse (the list does not say; each project's page does), and
 *  any whose page cannot be read, up to `most`. */
async function unwarned(items: RegisterListItem[], most: number): Promise<RegisterListItem[]> {
  const some = items.slice(0, most + 4)
  const pages = await Promise.all(some.map((p) => getRegisterProject(p.slug).catch(() => null)))
  return some.filter((_, i) => pages[i] && !pages[i]!.maharera_status).slice(0, most)
}

/** Empty when the register cannot be read: the page still says what it knows. The logo is the builder page's. */
export async function getLaunchLists(launch: Launch): Promise<LaunchLists> {
  const [all, builder] = await Promise.all([getRegisterProjects(undefined, true), getBuilder(launch.builder).catch(() => null)])
  const page = builder && 'projects' in builder ? builder : null
  const picked = pickBuilderProjects(all, new Set(page?.projects.map((p) => p.slug) ?? []), launch.near)
  return { builder: await unwarned(picked, LAUNCH_CARDS), logo: page?.logo ?? null }
}
