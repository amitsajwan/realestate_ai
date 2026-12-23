/**
 * The site's addresses for places and projects (backend app/core/paths.py says the same; owner 2026-12-04: "area/project").
 *
 * A Pune place's pages live under `/pune/<place>` (its lists `/pune/<place>/top`, `/pune/<place>/2-bhk`, its research
 * `/pune/<place>/schools`) and a project under its place, `/pune/<place>/<project slug>`. The old addresses (`/projects/area/...`,
 * `/projects/<slug>`) answer 308 to these (proxy.ts). The page code stays where it was: proxy.ts serves a new address from the old
 * route, so a page never needs to know which address it was asked by.
 *
 * A project's place is its Pune place (`pune_place`), else the area it was filed in; with neither it keeps `/projects/<slug>`.
 * Lists the backend sends carry each project's `path`; a link with neither path nor place goes to `/projects/<slug>`, which
 * proxy.ts moves on.
 */

import { foldedInto } from './placeHub'

export const PUNE_ROOT = '/pune'
export const OLD_PLACE_ROOT = '/projects/area'

const BUDGETS = ['under-50-lakh', '50-lakh-to-1-crore', '1-to-2-crore', 'above-2-crore']
const RESEARCH = ['schools', 'commute', 'rent']
/** The first segment of a list or research page under a place; anything else there is a project (backend paths.LIST_SEGMENT). */
export const LIST_SEGMENT = new RegExp(`^(?:new-launches|top|ready-to-move|all|[1-9]-bhk|possession-\\d{4}|by-[a-z0-9-]+|${[...BUDGETS, ...RESEARCH].join('|')})$`)
/** Pages under /projects that are not a project. */
export const NOT_PROJECTS = new Set(['area', 'upcoming', 'from-space', 'details-coming', 'all'])

/** An address in its current form: a place page's old address (`/projects/area/<place>/...`) as `/pune/<place>/...`, a page folded
 *  into a place hub (lib/site/placeHub.ts) as the hub's section, anything else as it is. For addresses the backend sends before it
 *  sends the new form, so a page never names a redirect as its canonical or links through one. */
export const siteAddress = (path: string): string => {
  const now = path.startsWith(OLD_PLACE_ROOT + '/') ? PUNE_ROOT + path.slice(OLD_PLACE_ROOT.length) : path
  return foldedInto(now) ?? now
}

/** A place key ("upper_kharadi") or slug as written in an address ("upper-kharadi"). */
export const placeSlug = (key: string): string => key.trim().toLowerCase().replace(/_/g, '-')

/** `/pune/<place>[/<segment>...]`. */
export function placePath(place: string, ...segments: (string | null | undefined)[]): string {
  return [PUNE_ROOT, placeSlug(place), ...segments.filter((s): s is string => !!s)].join('/')
}

/** A project's address from its slug and place (key or slug); `/projects/<slug>` without a place. */
export function projectPathFor(slug: string, place?: string | null): string {
  return place ? placePath(place, slug) : `/projects/${slug}`
}

export interface ProjectRef {
  slug: string | null | undefined
  /** the address the backend gives (core/paths.project_path) */
  path?: string | null
  /** a register record's place ({key}) */
  pune_place?: unknown
  /** a register record's area ({slug}); a plain string (a name or key on some lists) is not used */
  area?: unknown
}

const field = (o: unknown, k: string): string | null => {
  const v = o && typeof o === 'object' ? (o as Record<string, unknown>)[k] : null
  return typeof v === 'string' && /^[a-z0-9_-]+$/.test(v) ? v : null
}

type PlaceField = 'path' | 'pune_place' | 'area'

/** A project's address: the one the backend sent, else from its place, else `/projects/<slug>` (proxy.ts moves that on).
 *  What is passed must at least have a field for its address or place: an object cut down to {slug, name} on the way to a link
 *  loses both, and the link then goes to the old address and through a 308 (the home page's videos and the projects a news
 *  story names, until 2026-12-23). The build stops on such a call. */
export function projectPath<T extends ProjectRef>(p: T & (Extract<keyof T, PlaceField> extends never ? { path: string | null } : unknown)): string {
  if (p.path && (p.path.startsWith(PUNE_ROOT + '/') || p.path.startsWith('/projects/'))) return p.path
  return projectPathFor(p.slug ?? '', field(p.pune_place, 'key') ?? field(p.area, 'slug'))
}

/** The project slug an address names, in either form, sub-pages and query dropped; null for anything else. */
export function projectSlugOf(path: string): string | null {
  const p = path.split(/[?#]/)[0]
  let m = /^\/pune\/[a-z0-9-]+\/([a-z0-9-]+)(?:\/|$)/.exec(p)
  if (m) return LIST_SEGMENT.test(m[1]) ? null : m[1]
  m = /^\/projects\/([a-z0-9-]+)(?:\/|$)/.exec(p)
  return m && !NOT_PROJECTS.has(m[1]) ? m[1] : null
}

/** The place page a project's address sits under (`/pune/kharadi` for `/pune/kharadi/<slug>`), the breadcrumb's level above the
 *  project; null for a project with no place. */
export function projectParent(p: ProjectRef): string | null {
  const m = /^(\/pune\/[a-z0-9-]+)\/[a-z0-9-]+$/.exec(projectPath(p))
  return m ? m[1] : null
}
