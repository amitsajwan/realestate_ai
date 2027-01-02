import { formatPrice } from './format'
import { waNumber } from './phone'
import type { PublicListing } from './types'

/** Call/WhatsApp buttons show only when NEXT_PUBLIC_SHOW_AGENT_PHONE=true (read at call time; baked in at build). */
export function showDirectContact(): boolean {
  return process.env.NEXT_PUBLIC_SHOW_AGENT_PHONE === 'true'
}

export function whatsappLink(phone: string | null | undefined, message: string): string | null {
  const n = waNumber(phone)
  return n ? 'https://wa.me/' + n + '?text=' + encodeURIComponent(message) : null
}

/** The bot's WhatsApp chat link (`NEXT_PUBLIC_WHATSAPP_NUMBER`, the number the WhatsApp assistant answers), or null with none set.
 *  Not the legal pages' contact number (`NEXT_PUBLIC_CONTACT_WHATSAPP`), which production leaves empty: read from that, the project
 *  pages showed no WhatsApp at all until 2026-11-19. */
export function chatWhatsAppUrl(): string | null {
  const n = waNumber(process.env.NEXT_PUBLIC_WHATSAPP_NUMBER)
  return n ? 'https://wa.me/' + n : null
}

/** The project page's WhatsApp link: start a project-aware chat, then let the buyer choose what they need. The bot reads
 *  `(page <slug>)` to load the right project context (whatsapp/brain.py PAGE_ASK); no MahaRERA number, which starts a status check. */
export function pageWhatsApp(base: string | null | undefined, name: string, slug: string, pageUrl?: string, withPlans = true): string | null {
  if (!base) return null
  // a page or card with no floor plan asks for prices only, so the reply does not owe a plan we do not hold
  const want = withPlans ? 'the price sheet and floor plans' : "today's prices"
  const text = `Hi Avasetu, please send ${want} for ${name} (all sizes). ${pageUrl ?? ''} (page ${slug})`.replace(/\s+/g, ' ').trim()
  return base + (base.includes('?') ? '&' : '?') + 'text=' + encodeURIComponent(text)
}

/** The ask on one home of the Homes block: names the home and its size, so the team quotes the right one. With a plan on the
 *  card the buyer asks for today's price; without one, for the plan as well. Ends "(page <slug>)" like the page's own ask, so the
 *  bot loads the project (whatsapp/brain.py PAGE_ASK). */
export function homeWhatsApp(base: string | null | undefined, name: string, home: { label: string; carpet_sqft?: number | null },
  slug: string, pageUrl: string | undefined, withPlan: boolean): string | null {
  if (!base) return null
  const what = `the ${home.label}${home.carpet_sqft ? `, ${home.carpet_sqft.toLocaleString('en-IN')} sq ft carpet` : ''}`
  const want = withPlan ? `today's price and cost sheet for ${what}` : `the floor plan and today's price for ${what}`
  const text = `Hi Avasetu, please send ${want} at ${name}. ${pageUrl ?? ''} (page ${slug})`.replace(/\s+/g, ' ').trim()
  return base + (base.includes('?') ? '&' : '?') + 'text=' + encodeURIComponent(text)
}

/** The ask on a nearly sold-out project's page: similar options in its area. It ends "(page <slug>, alt)" so the team can tell
 *  these leads from the price-sheet asks (project-page-leads change 1). */
export function similarWhatsApp(base: string | null | undefined, name: string, area: string | null, slug: string): string | null {
  if (!base) return null
  const text = `Hi, ${name} is almost sold out. Please send similar options in ${area || 'the area'} (page ${slug}, alt)`
  return base + (base.includes('?') ? '&' : '?') + 'text=' + encodeURIComponent(text)
}

/** The project pages' Call button: a tel link to `NEXT_PUBLIC_PROJECT_CALL_NUMBER`, the number the team answers for project
 *  enquiries, or null with none set, in which case no Call button shows (owner approved the contact redesign 2026-12-18, number
 *  to follow). Separate from the agents' numbers, which stay behind NEXT_PUBLIC_SHOW_AGENT_PHONE. */
export function projectCallUrl(): string | null {
  return telLink(process.env.NEXT_PUBLIC_PROJECT_CALL_NUMBER)
}

export function telLink(phone: string | null | undefined): string | null {
  const n = waNumber(phone)
  return n ? 'tel:+' + n : null
}

type PhoneOwner = { phone?: string | null; branding_data?: { show_phone?: boolean; office_phone?: string | null } | null }

/** The number buyers should reach: the office line when the agent set one, else the profile (login) phone. */
export function agentPhone(agent: PhoneOwner): string | null {
  return (waNumber(agent.branding_data?.office_phone) ? agent.branding_data?.office_phone : agent.phone) || null
}

/** The agent's number for About and the footer, reversed for HiddenPhone (shown on a tap, never in the page as digits): when
 *  the call buttons are on, or the owner turned it on for this agent. */
export function shownPhone(agent: PhoneOwner): string | null {
  if (!showDirectContact() && !agent.branding_data?.show_phone) return null
  const n = waNumber(agentPhone(agent))
  return n ? n.split('').reverse().join('') : null
}

export function whatsappMessage(agentName: string, listing?: PublicListing | null, url?: string): string {
  if (!listing) return 'Hi ' + agentName + ', I found your website and I am interested in your properties.'
  const where = [listing.project_name, listing.locality].filter(Boolean).join(', ')
  return (
    'Hi ' + agentName + ', I am interested in "' + listing.title + '"' +
    (where ? ' (' + where + ')' : '') + ' listed at ' +
    formatPrice(listing.price_inr, listing.transaction) + '.' + (url ? ' ' + url : '')
  )
}

/** Append a query param to an absolute or relative URL (keeps any #hash). */
export function withParam(url: string, key: string, value: string): string {
  const parts = url.split('#')
  const base = parts[0]
  const sep = base.indexOf('?') >= 0 ? '&' : '?'
  return base + sep + encodeURIComponent(key) + '=' + encodeURIComponent(value) + (parts[1] ? '#' + parts[1] : '')
}
