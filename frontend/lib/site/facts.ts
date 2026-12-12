/** Facts a page tags so the weekly live-site audit can set every page's figures side by side (docs/plan/page-facts.md, "Checks
 *  across pages"; backend/app/modules/seo/audit.py `facts_in`). A tag says: this page states this fact, for this place, with
 *  this value, worked out on this day. Two pages that tag one fact on one day with two values fail the audit. Tag a figure only
 *  where it comes from the one source that every page stating it reads; a figure counted again on its own stays untagged until
 *  it reads that source (the plan's TARGET steps). */

export type FactName = `bhk${number}.projects` | `bhk${number}.from`

export function factAttrs(place: string, name: FactName, value: number | string, asOf: string): Record<string, string> {
  return { 'data-fact': `${place}.${name}`, 'data-value': String(value), 'data-asof': asOf.slice(0, 10) }
}
