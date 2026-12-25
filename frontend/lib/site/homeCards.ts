import type { ProfilePicture } from './profile'
import { isSiteGroup, planGroup } from './floorPlans'

/** One home on the agent's price sheet (Offer.homes), with its place in the sheet. */
export interface SheetHome { bhk: number; label: string; carpet_sqft?: number | null; price_inr?: number | null }
export interface CardHome extends SheetHome { i: number; odd: boolean; plan: ProfilePicture | null }

/** One home type on the Homes block (owner 2026-12-25: "you decide"; docs/plan/project-pages.md, "Homes and prices"): its sizes and
 *  prices from the sheet, each with the floor plan that draws it when we hold one. */
export interface HomeType { key: string; label: string; homes: CardHome[] }

/** The plans of a home type, matched to its sizes: a plan whose printed size is within 3% of a home's carpet draws that home; else
 *  as many plans as sizes go one to each, in order; else the first plan draws them all. A plan is never moved to another type. */
function matchPlans(homes: SheetHome[], plans: ProfilePicture[]): (ProfilePicture | null)[] {
  if (!plans.length) return homes.map(() => null)
  return homes.map((h, i) => {
    const near = h.carpet_sqft ? plans.find((p) => p.size_sqft && Math.abs(p.size_sqft - h.carpet_sqft!) <= 0.03 * h.carpet_sqft!) : undefined
    if (near) return near
    if (plans.length === homes.length) return plans[i]
    return plans[0]
  })
}

/** A size priced far above the others per sq ft is most often a typo in the agent's sheet (Pristine O2 World: the 3.5 BHK at
 *  ₹2.8 Cr above the 4 BHK's ₹2.49 Cr). The price stays as listed, with a note to confirm it, never silently changed. */
export function oddRates(homes: SheetHome[]): boolean[] {
  const rates = homes.map((h) => (h.price_inr && h.carpet_sqft ? h.price_inr / h.carpet_sqft : null))
  return rates.map((mine, i) => {
    const rest = rates.filter((r, j): r is number => j !== i && r != null).sort((a, b) => a - b)
    if (mine == null || rest.length < 2) return false
    const mid = rest.length % 2 ? rest[(rest.length - 1) / 2] : (rest[rest.length / 2 - 1] + rest[rest.length / 2]) / 2
    return mine > 1.3 * mid
  })
}

/** The sheet's homes grouped by type in the sheet's order, each size with its plan, and the plans no card shows (`rest`: typical
 *  floors, a home type the sheet does not sell, a second plan of one size) and the master and site plans (`site`), which the page
 *  shows elsewhere so no plan is lost. */
export function homeTypes(sheet: SheetHome[], plans: ProfilePicture[]): { types: HomeType[]; rest: ProfilePicture[]; site: ProfilePicture[] } {
  const odd = oddRates(sheet)
  const site = plans.filter((p) => isSiteGroup(planGroup(p)))
  const unit = plans.filter((p) => !isSiteGroup(planGroup(p)))
  const types: HomeType[] = []
  sheet.forEach((h, i) => {
    const key = planGroup({ bhk: h.bhk, label: h.label, photo_kind: 'floor_plan' }).key
    const label = h.label || `${h.bhk} BHK`
    let t = types.find((x) => x.label === label)
    if (!t) types.push((t = { key, label, homes: [] }))
    t.homes.push({ ...h, label, i, odd: odd[i], plan: null })
  })
  const used = new Set<string>()
  for (const t of types) {
    // a type's plans are the ones that name its home type; two types with one BHK count ("3 BHK" and "3 BHK + study") share them
    const mine = unit.filter((p) => planGroup(p).key === t.key)
    matchPlans(t.homes, mine).forEach((p, j) => { t.homes[j].plan = p; if (p) used.add(p.url) })
  }
  return { types, rest: unit.filter((p) => !used.has(p.url)), site }
}
