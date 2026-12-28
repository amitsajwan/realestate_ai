/**
 * A project's own homes in one line, "Studio · 232–485 sq ft": what a page with no price of its own says where the price would be,
 * and what its search title leads with (docs/plan/seo-system.md section 11, 2026-12-24: VJ Indilife's title promised a price the
 * page does not have, and never said every home is a studio).
 *
 * Read only from facts the page already shows: the home sizes the builder's site or two sites agree on (confirmedSize), then the
 * asked price rows, then the "homes" highlight held to the same rule. MahaRERA publishes neither home types nor sizes, so nothing
 * here is said to come from it.
 *
 * A size is said only when its source calls it carpet area. Pavilion 2, Kharadi led its page, its title and its price section with
 * "206-288 sq ft" and then "It does not say whether the size is carpet area: ask before you compare" (owner 2026-12-27: "why we
 * need to show [what] we are not sure"); its builder's page lists three kinds of home from 206 to 433. The home types stay.
 */
import { confirmedHighlight, confirmedSize } from './confirmed'
import type { RegisterProject } from './register'

export interface HomeLine {
  /** "Studio", "2 & 3 BHK", "1 RK, 1 & 2 BHK"; '' when only the sizes are known */
  types: string
  low: number | null
  high: number | null
  /** the sizes are carpet area, as the source says */
  carpet: boolean
}

type Facts = Pick<RegisterProject, 'home_sizes' | 'prices' | 'profile'>
const NONE: HomeLine = { types: '', low: null, high: null, carpet: false }

/** The home types a text names, as words: "Studio", "1 RK", then the BHK numbers together ("2 & 3 BHK"). */
export function typesIn(texts: string[]): string {
  const all = texts.join(' ; ')
  const bhk = new Set<string>()
  for (const run of all.match(/\d(?:\.5)?(?:\s*(?:,|\/|&|\band\b|\bor\b|-)+\s*\d(?:\.5)?)*\s*-?\s*BHK/gi) ?? [])
    for (const x of run.match(/\d(?:\.5)?/g) ?? []) bhk.add(x)
  const nums = [...bhk].sort((a, b) => Number(a) - Number(b))
  const out: string[] = []
  if (/\bstudios?\b/i.test(all)) out.push('Studio')
  if (/\b1\s*-?\s*RK\b/i.test(all)) out.push('1 RK')
  if (nums.length) out.push(`${nums.length > 1 ? `${nums.slice(0, -1).join(', ')} & ${nums[nums.length - 1]}` : nums[0]} BHK`)
  return out.join(', ')
}

const SQFT = /(\d[\d,]*(?:\.\d+)?)(?:\s*(?:sq\.?\s*ft\.?|square\s*feet|sft))?\s*(?:to|-|–|and)\s*(\d[\d,]*(?:\.\d+)?)\s*(?:sq\.?\s*ft|square\s*feet|sft)|(\d[\d,]*(?:\.\d+)?)\s*(?:sq\.?\s*ft|square\s*feet|sft)/gi
const num = (s: string) => Math.round(Number(s.replace(/,/g, '')))

/** The home areas a sentence states in sq ft; numbers no flat has (an amenity's 20,000 sq ft) are left out. */
function sizesIn(text: string): number[] {
  const out: number[] = []
  for (const m of text.matchAll(SQFT)) for (const g of [m[1], m[2], m[3]]) if (g) out.push(num(g))
  return out.filter((n) => n >= 150 && n <= 10_000)
}

/** A sentence that gives a home's size without saying it is carpet area: no page repeats it. */
export const unclearSize = (text: string) => sizesIn(text).length > 0 && !/carpet/i.test(text)

export function homeLine(p: Facts): HomeLine | null {
  const sizes = (p.home_sizes ?? []).filter(confirmedSize)
  const rows = p.prices?.rows ?? []
  const said = (p.profile?.highlights ?? []).filter((h) => h.topic === 'homes' && confirmedHighlight(h))
  const types = typesIn([...sizes.map((x) => x.bhk), ...rows.map((r) => r.bhk || '')]) || typesIn(said.map((h) => h.text))
  if (sizes.length) {
    // sizes of two kinds (carpet and saleable) are not one range: they differ by 30-40%
    const kinds = new Set(sizes.map((x) => x.kind))
    const one = kinds.size === 1 && /carpet/i.test(sizes[0].kind) ? sizes : []
    if (!types && !one.length) return null
    return { types, low: one.length ? Math.min(...one.map((x) => x.low)) : null, high: one.length ? Math.max(...one.map((x) => x.high)) : null,
      carpet: one.length > 0 }
  }
  const sized = said.filter((h) => sizesIn(h.text).length)
  const areas = sized.some((h) => unclearSize(h.text)) ? [] : sized.flatMap((h) => sizesIn(h.text))
  if (!types && !areas.length) return null
  return { ...NONE, types, low: areas.length ? Math.min(...areas) : null, high: areas.length ? Math.max(...areas) : null,
    carpet: areas.length > 0 }
}

const n = (x: number) => x.toLocaleString('en-IN')

/** "232-485 sq ft"; '' when no size is known. */
export function sizeText(h: HomeLine, carpet = false): string {
  if (h.low == null || h.high == null) return ''
  return `${h.low === h.high ? n(h.low) : `${n(h.low)}-${n(h.high)}`} sq ft${carpet && h.carpet ? ' carpet' : ''}`
}
