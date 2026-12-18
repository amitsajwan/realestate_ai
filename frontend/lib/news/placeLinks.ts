import { getLocality } from '@/lib/marketing/localities'
import { areaGuidePath } from '@/lib/site/areaGuide'
import { placePath } from '@/lib/site/register'

/** Where a story's place links. A story can be about any place in Pune (backend newsroom/places.py), and not every place has a
 *  page: one of our areas goes to its own page, another place to its project list when it has projects, else nowhere (named, not
 *  linked), so a story never links to a page that answers 404. */
export type AreaHref = (slug: string) => string | null

export function areaHrefs(places: { slug: string; projects: number }[]): AreaHref {
  const listed = new Set(places.filter((p) => p.projects > 0).map((p) => p.slug))
  return (slug) => (getLocality(slug) ? areaGuidePath(slug) : listed.has(slug) ? placePath(slug) : null)
}

/** Before the place list is read (and in tests): our areas' pages only. */
export const ourAreasOnly: AreaHref = areaHrefs([])
