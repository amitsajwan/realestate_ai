/** The Budget and Possession filters of a size list (/pune/<place>/<n>-bhk?budget=1cr&possession=2027): plain rules, so the
 *  component and its test read the same ones. The list's page is kept as one file for everyone, so they are applied in the browser;
 *  the address stays the plain list's in the page's canonical. */
import { formatPrice } from './format'

export interface RowKey { name: string; price: number | null; from: string | null; to: string | null }

/** "up to" budgets, all inclusive */
export const BUDGET_STEPS: { value: string; max: number }[] = [
  { value: '50l', max: 5_000_000 }, { value: '75l', max: 7_500_000 }, { value: '1cr', max: 10_000_000 },
  { value: '1.5cr', max: 15_000_000 }, { value: '2cr', max: 20_000_000 }, { value: '3cr', max: 30_000_000 },
]
export const budgetLabel = (v: string) => { const b = BUDGET_STEPS.find((x) => x.value === v); return b ? `up to ${formatPrice(b.max)}` : '' }

export interface Picked { budget: string; possession: string }

/** The filters an address asks for; anything it does not know is no filter. */
export function readFilters(search: string): Picked {
  const q = new URLSearchParams(search)
  const budget = (q.get('budget') ?? '').toLowerCase(), possession = q.get('possession') ?? ''
  return { budget: BUDGET_STEPS.some((b) => b.value === budget) ? budget : '', possession: /^20\d\d$/.test(possession) ? possession : '' }
}

/** A row stays when its price is within the budget and its first filed date is in that year or before; a row that lacks the fact
 *  asked about is left out, since we cannot say it fits. */
export function fits(r: RowKey, f: Picked): boolean {
  const max = BUDGET_STEPS.find((b) => b.value === f.budget)?.max
  if (max && (r.price == null || r.price > max)) return false
  return !f.possession || (!!r.from && r.from.slice(0, 4) <= f.possession)
}

/** The choices worth offering: a budget that keeps some rows but not all, and the years the rows' dates fall in but the last. */
export function choices(rows: RowKey[]): { budgets: string[]; years: string[] } {
  const some = (f: Picked) => { const k = rows.filter((r) => fits(r, f)).length; return k > 0 && k < rows.length }
  const years = [...new Set(rows.map((r) => r.from?.slice(0, 4)).filter((y): y is string => !!y))].sort()
  return { budgets: BUDGET_STEPS.map((b) => b.value).filter((budget) => some({ budget, possession: '' })), years: years.filter((possession) => some({ budget: '', possession })) }
}

/** The filters on, in the words of a message, and the address that shows the same list. */
function asked(url: string, f: Picked): { words: string; address: string } {
  const words = [f.budget && `budget ${budgetLabel(f.budget)} all inclusive`, f.possession && `possession by ${f.possession}`].filter(Boolean)
  const q = new URLSearchParams(Object.entries(f).filter(([, v]) => v))
  return { words: words.length ? ` (${words.join(', ')})` : '', address: `${url}${q.size ? `?${q}` : ''}` }
}

/** The shortlist asked for on WhatsApp: the list, the filters on, and the first few names it shows now. */
export function shortlistMessage(what: string, url: string, f: Picked, names: string[]): string {
  const { words, address } = asked(url, f)
  return `Hi Avasetu, please send me this shortlist: ${what}${words}.`
    + `${names.length ? ` ${names.slice(0, 5).join(', ')}${names.length > 5 ? ` and ${names.length - 5} more` : ''}.` : ''} ${address}`
}

/** The phone bar's ask on a size or budget list (components/site/ListAskBar). It asks for prices only, which the list holds: no
 *  floor plan or price sheet, which we may not. `what` is the list ("2 BHK flats in Kharadi"); the bot reads the size, budget and
 *  area out of these words. */
export function priceAskMessage(what: string, url: string, f: Picked = { budget: '', possession: '' }): string {
  const { words, address } = asked(url, f)
  return `Hi Avasetu, please send me prices of ${what}${words}. ${address}`
}
