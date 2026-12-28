/**
 * The one section for projects MahaRERA has not registered (app/upcoming). RERA bars advertising such a project or collecting
 * interest in it, so the section and its pages only say what is known: no form, chat, call button or price. Addresses:
 * /upcoming, /upcoming/<slug> (until 2026-12-28 under /projects/upcoming, which answers 308 here, next.config.js).
 */
import type { UpcomingBrief } from './hubs'
import { godrejUk2 } from './launch'

export const UPCOMING_PATH = '/upcoming'
export const upcomingPath = (slug: string) => `${UPCOMING_PATH}/${slug}`

export interface UpcomingItem { path: string; name: string; builder: string; logo: string; area_name: string; area_slug: string; note: string }
export interface UpcomingArea { slug: string; name: string; items: UpcomingItem[] }

/** Announced projects told on a page of their own, which has no record in the backend's list (lib/site/launch). */
function launchItems(): UpcomingItem[] {
  return [{ path: godrejUk2().info.path, name: 'Godrej land in Upper Kharadi', builder: 'Godrej Properties', logo: '',
    area_name: 'Upper Kharadi', area_slug: 'upper-kharadi', note: '' }]
}

/** Every unregistered project, grouped by the site's area names (areas in alphabetical order, projects by name). */
export function upcomingByArea(briefs: UpcomingBrief[]): UpcomingArea[] {
  const items: UpcomingItem[] = [
    ...briefs.map((u) => ({ path: upcomingPath(u.slug), name: u.name, builder: u.builder, logo: u.logo, area_name: u.area_name, area_slug: u.area_slug, note: u.note })),
    ...launchItems(),
  ]
  const areas = new Map<string, UpcomingArea>()
  for (const item of items.sort((a, b) => a.name.localeCompare(b.name))) {
    const area = areas.get(item.area_slug) ?? { slug: item.area_slug, name: item.area_name, items: [] }
    area.items.push(item)
    areas.set(item.area_slug, area)
  }
  return Array.from(areas.values()).sort((a, b) => a.name.localeCompare(b.name))
}
