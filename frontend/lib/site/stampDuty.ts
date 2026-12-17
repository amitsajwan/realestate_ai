/** Stamp duty and registration in Pune (app/stamp-duty-pune): the rates the project pages already use (lib/site/allin.ts), said
 *  once on a page of their own, worked out for any price and for each of our areas' usual 2 BHK prices.
 *
 *  Only what the law fixes is worked out here: stamp duty, registration and GST on a home being built. Rates outside PMC and PCMC
 *  limits (gram panchayat and municipal council areas, much of Hinjawadi among them) differ between published guides, so they are
 *  not given as a figure: the page says to ask the sub-registrar rather than guess (docs/plan/seo-system.md section 9). */
import { GST_BUILDING, insideAllIn, REGISTRATION, REGISTRATION_CAP, STAMP_DUTY } from './allin'
import type { PriceBand } from './register'

/** 1% less when the home is bought in a woman's name (Maharashtra's concession since 1 April 2021). */
export const STAMP_DUTY_WOMAN = STAMP_DUTY - 0.01
export const STAMP_DUTY_PATH = '/stamp-duty-pune'

/** The parts of the 7% inside PMC and PCMC limits. */
export const STAMP_PARTS: { label: string; rate: number }[] = [
  { label: 'Stamp duty', rate: 0.05 },
  { label: 'Local body tax (LBT)', rate: 0.01 },
  { label: 'Metro cess', rate: 0.01 },
]

export interface StampCost {
  price: number
  stampRate: number
  stamp: number
  registration: number
  gst: number
  /** price + GST + stamp duty + registration; the builder's own charges come on top */
  total: number
}

/** `value` is the agreement value; stamp duty is charged on it or on the ready reckoner value, whichever is higher, so this is the
 *  least it can be. `gst`: 0.05 on a home being built, 0 once the builder has the occupancy certificate. */
export function stampCost(value: number, opts: { woman?: boolean; gst?: number } = {}): StampCost {
  const price = Math.max(0, Math.round(value))
  const stampRate = opts.woman ? STAMP_DUTY_WOMAN : STAMP_DUTY
  const stamp = Math.round(price * stampRate)
  const registration = Math.round(Math.min(price * REGISTRATION, REGISTRATION_CAP))
  const gst = Math.round(price * (opts.gst ?? GST_BUILDING))
  return { price, stampRate, stamp, registration, gst, total: price + gst + stamp + registration }
}

/** Which civic body an area of ours is in, for the stamp duty rate. Wagholi, Lohegaon and the villages around Kharadi joined PMC
 *  in 2017 and 2021; Hinjawadi's phases sit in gram panchayats under PMRDA, outside both corporations. */
export const AREA_BODY: Record<string, 'PMC' | 'PCMC' | null> = {
  kharadi: 'PMC', upper_kharadi: 'PMC', wagholi: 'PMC', lohegaon: 'PMC', keshav_nagar: 'PMC', baner: 'PMC', wakad: 'PCMC',
  hinjawadi: null,
}

export interface AreaCostRow {
  key: string
  slug: string
  name: string
  body: 'PMC' | 'PCMC' | null
  /** the usual 2 BHK band, rounded (backend areastats/priceidea.py), with the projects it is drawn from */
  band: PriceBand | null
  low: StampCost | null
  high: StampCost | null
}

/** One row per area: the usual 2 BHK band and the stamp duty inside its low and high ends. The bands are all inclusive (backend
 *  facets: prices.starts on the all-inclusive footing since 2026-11-30), so each end's agreement value is worked back out of it
 *  (insideAllIn at the 5% rate) and the duty is charged on that: adding the taxes to the band counted them twice, about ₹10 L on
 *  a ₹90 L flat (found 2026-12-11). No figure without a band, and none for an area outside PMC and PCMC (its rate is not known). */
export function areaCostRow(area: { key: string; slug: string; name: string }, usual: PriceBand[] | undefined | null): AreaCostRow {
  const band = (usual ?? []).find((b) => b.bhk === '2 BHK' && b.low > 0 && b.high >= b.low) ?? null
  const body = AREA_BODY[area.key] ?? null
  const priced = band && body
  const inside = (allIn: number) => stampCost(insideAllIn(allIn, 'building', null)?.lines[0]?.amount ?? allIn)
  return { ...area, body, band, low: priced ? inside(band.low) : null, high: priced ? inside(band.high) : null }
}

/** "₹5.95 L", "₹1.2 Cr", "₹30,000": how the page writes an amount. */
export function rupees(n: number): string {
  if (n >= 1e7) return `₹${trim((n / 1e7).toFixed(2))} Cr`
  if (n >= 1e5) return `₹${trim((n / 1e5).toFixed(2))} L`
  return `₹${Math.round(n).toLocaleString('en-IN')}`
}

const trim = (s: string) => s.replace(/\.?0+$/, '')

/** The questions the page answers, also its FAQPage data (the same words, so the structured data says what the page shows). */
export function stampFaq(example: StampCost): { q: string; a: string }[] {
  return [
    { q: 'What is the stamp duty in Pune?',
      a: 'Inside PMC and PCMC limits it is 7% of the agreement value: 5% stamp duty, 1% local body tax and 1% metro cess. It is 6% when the home is bought in a woman\'s name.' },
    { q: 'What are the registration charges in Pune?',
      a: `1% of the agreement value, at most ₹30,000. Any home priced above ₹30 L pays the full ₹30,000.` },
    { q: `How much stamp duty is paid on a ${rupees(example.price)} flat in Pune?`,
      a: `${rupees(example.stamp)} at 7% inside PMC and PCMC limits (${rupees(Math.round(example.price * STAMP_DUTY_WOMAN))} if a woman buys), plus ${rupees(example.registration)} registration. On a home being built, GST of ${rupees(example.gst)} (5%) comes on top: ${rupees(example.total)} in all, before the builder's own charges.` },
    { q: 'Is stamp duty charged on the agreement value or the ready reckoner rate?',
      a: 'On whichever is higher. A flat sold below its ready reckoner value pays stamp duty on the ready reckoner value.' },
    { q: 'Do women pay less stamp duty in Pune?',
      a: 'Yes, 1% less: 6% instead of 7% inside PMC and PCMC limits, when the home is in a woman\'s name. For a purchase in joint names with a man, ask the sub-registrar which rate applies.' },
    { q: 'What is the stamp duty in Hinjawadi and other areas outside PMC and PCMC?',
      a: 'Gram panchayat and municipal council areas have their own rates, and published guides disagree on them. Ask the sub-registrar for the property\'s survey number before you budget.' },
  ]
}
