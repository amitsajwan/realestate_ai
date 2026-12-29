/** The project page a lead is about, as the server sends it (backend areastats/leadlinks.py): its name, its full address and the
 *  price range the page shows (owner, 2026-12-05: "in leads always show the full project url"; "if the project has the price,
 *  put the same on the lead header, the range, expected, even if we don't get it from the buyer"). */
import { formatInr } from './format'

export interface ProjectPrice {
  /** checked: the page's published asked prices; idea: the rounded band one site's price gives, as the page says it. */
  kind: 'checked' | 'idea'
  low: number
  high: number
  rows: { bhk: string; low: number; high: number }[]
}

export interface ProjectLink {
  name: string | null
  url: string
  price?: ProjectPrice | null
  /** The area the project is in, e.g. "Kharadi". */
  area?: string | null
  /** What it sells: homes, commercial (shops and offices only), mixed, unknown or plots (backend areastats.pages.use). */
  use?: string | null
}

/** "Shops and offices" for a project with no home in it, else "" : said beside its name, so nobody talks to its buyer of BHK. */
export function useLabel(p: ProjectLink | null | undefined): string {
  return p?.use === 'commercial' ? 'Shops and offices' : ''
}

/** "Shop", "Office" or "Shop or office" for a buyer not after a home; "" otherwise. */
export function unitLabel(kind: string | null | undefined): string {
  return kind === 'shop' ? 'Shop' : kind === 'office' ? 'Office' : kind === 'commercial' ? 'Shop or office' : ''
}

function range(low: number, high: number): string {
  if (high <= low) return `₹${formatInr(low)}`
  const [a, b] = [formatInr(low), formatInr(high)]
  // "₹62–88 L", "₹1.2–1.6 Cr", else both units ("₹85 L – ₹1.2 Cr")
  const unit = (s: string) => s.split(' ')[1]
  return unit(a) === unit(b) ? `₹${a.split(' ')[0]}–${b}` : `₹${a} – ₹${b}`
}

/** "Expected ₹62–69 L (2 BHK)" from the row of the buyer's size when the page prices it, else the whole project's range;
 *  "about" for a band, which is rounded, never a quoted price. Null without a price. */
export function expectedPrice(p: ProjectPrice | null | undefined, bhk?: string | number | null): string | null {
  if (!p) return null
  const size = typeof bhk === 'number' ? `${bhk} BHK` : (bhk ?? '').trim()
  const row = size ? p.rows.find((r) => r.bhk === size) : undefined
  // one size priced: said, so a 2 BHK buyer's lead does not read as the project's 4 BHK price
  const only = row ?? (p.rows.length === 1 ? p.rows[0] : undefined)
  const text = only ? `${range(only.low, only.high)} (${only.bhk})` : range(p.low, p.high)
  return `Expected ${p.kind === 'idea' ? 'about ' : ''}${text}`
}

/** The address without the scheme, for showing: "avasetu.in/pune/kharadi/meridian-business-bay". */
export function shownUrl(url: string): string {
  return url.replace(/^https?:\/\//, '')
}

/** "2 BHK" from a requirement line ("2 BHK · 80L-90L · Baner"), else null. */
export function bhkOfLine(line: string | null | undefined): string | null {
  const m = (line ?? '').match(/(\d(?:\.5)?) BHK/)
  return m ? `${m[1]} BHK` : null
}
