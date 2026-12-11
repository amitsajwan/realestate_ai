import { contactName, PROJECT_CTA } from './strings'

/** What a project page may promise the buyer, from what stands behind it. The page's caution stays honest either way, but who does
 *  the checking changes: "confirm with the builder" sent a lead away from us, so the page says who will act (docs/plan/project-page-v2.md,
 *  "Seller voice"). sheet: an agent's price sheet; covered: every other open page, anywhere in Pune; closed: no enquiries.
 *  Until 2026-12-11 only six East Pune areas (the partner agent's) were covered and the rest said "Outside our main East Pune areas:
 *  the Avasetu team finds out what it can"; owner: "our project is for full Pune ... we have our own price and we will get the current
 *  one once asked", so the team gets the current price sheet for any project. */
export type Backing = 'sheet' | 'covered' | 'closed'

export function backing(page: { closed: boolean; offer: boolean }): Backing {
  if (page.closed) return 'closed'
  if (page.offer) return 'sheet'
  return 'covered'
}

const opening = (who: string) => who.charAt(0).toUpperCase() + who.slice(1)

export interface PriceHelpText { title: string; body: string; action: string }

/** The panel under a project's prices: what the buyer gets by asking. Nothing on a closed page. */
export function priceHelp(b: Backing, agentName: string): PriceHelpText | null {
  const who = contactName(agentName)
  if (b === 'sheet') return { title: "Want this at today's price?", body: `Prices change. ${opening(who)} confirms today's price, what is still available and the full cost.`, action: PROJECT_CTA.offer }
  if (b === 'covered') return { title: 'Get the exact price for your home', body: `${opening(who)} gets you the current price sheet for the size you want, with parking and all other charges.`, action: PROJECT_CTA.offer }
  return null
}

/** Under the home sizes: who confirms a carpet area, only where someone stands behind the page. */
export function sizeHelp(b: Backing, agentName: string): string | null {
  return b !== 'closed' ? `Tell us the home you like and ${contactName(agentName)} confirms its size.` : null
}
