import { BRAND_NAME, TEAM } from '@/lib/brand'

/** Copy for the public enquiry form's optional qualification block. */
export const QUALIFY_STRINGS = {
  // the block sits behind a closed disclosure so a phone reaches the send button right after name, mobile and consent
  more: 'Add budget, move-in or a note (optional)',
  hint: 'Skip anything you like. It only helps with better options.',
  message: 'Note',
  budget: 'Budget',
  timeline: 'Move in',
  financing: 'Payment',
  bhk: 'BHK',
  unit: 'Looking for',
  loan: 'Loan',
  want: 'What would you like?',
  savedNote: "Thanks - we've noted your preferences.",
  savedNoteBudgetTimeline: "Thanks - we've noted your budget and timeline.",
}

/** The one main action on a project page (design review 2026-10-25 found five names for it). The hero, the ask box, the form's
 *  heading and its send button all say it; `short` is for the phone's bottom bar, where the full label would wrap. */
export const PROJECT_CTA = {
  full: 'Get price sheet & floor plans',
  short: 'Get price & plans',
  formTitle: (name: string) => `Get the price sheet and floor plans for ${name}`,
  /** the register project page's main action: the price sheet is the day's, which is why a buyer asks rather than reads */
  today: "Get today's price sheet & floor plans",
  /** start a project-aware WhatsApp chat so the buyer can choose what they need */
  whatsapp: 'Ask about this project on WhatsApp',
  whatsappShort: 'Ask on WhatsApp',
  byForm: 'Or ask by form',
  /** a page 90% or more booked: its first button asks for similar projects instead of its price sheet */
  similar: 'Similar options on WhatsApp',
  similarIn: (area: string | null) => `Send me similar options in ${area || 'this area'}`,
  /** its second action, and the site-visit form it opens */
  visit: 'Book a site visit',
  visitTitle: (name: string) => `Book a site visit to ${name}`,
  /** the two asks as the one form's choice chips */
  pricesChoice: 'Price sheet & floor plans',
  visitChoice: 'Site visit',
  /** expression of interest (owner, 30 Dec 2026): free and not a booking, on a registered project still on sale */
  interestChoice: 'Express interest',
  interestTitle: (name: string) => `Express your interest in ${name}`,
  interestSubmit: 'Register my interest',
  interestNote: 'Free. It is not a booking and you pay nothing.',
  interestDone: (name: string) => `Your interest in ${name} is registered.`,
  /** under the published prices: they are the sites', the offer of the day is the builder's */
  offer: 'Ask for the current offer',
  /** the contact redesign's buttons (owner approved 2026-12-18): short enough to sit side by side on a phone */
  sheetOnWhatsApp: 'Price sheet on WhatsApp',
  askThis: 'Ask about this project',
  similarHomes: 'Similar homes',
  /** the same ask on a page that sells shops and offices */
  similarProjects: 'Similar projects',
  call: 'Call',
  visitShort: 'Visit',
}

/** The page's asks in words it can keep (the ranked plan of 2 Jan 2027, idea 2: buyers were asked to send for a price sheet and
 *  floor plans on pages with no plan, and most of those requests stayed open). With a plan on the page (lib/site/floorPlans
 *  showsPlans) the words are PROJECT_CTA's; with none, every ask is for prices. */
export function projectAsks(plans: boolean) {
  return plans ? {
    full: PROJECT_CTA.full, short: PROJECT_CTA.short, today: PROJECT_CTA.today, formTitle: PROJECT_CTA.formTitle, choice: PROJECT_CTA.pricesChoice,
    whatsapp: PROJECT_CTA.sheetOnWhatsApp, cardTitle: 'Get the price sheet', cardWhatsApp: 'Price sheet + plans on WhatsApp',
    formHeading: 'Get the price sheet or book a visit',
  } : {
    full: 'Ask for prices', short: 'Ask for prices', today: "Ask for today's price", formTitle: (name: string) => `Ask for today's price of ${name}`,
    choice: 'Prices', whatsapp: 'Ask for prices on WhatsApp', cardTitle: 'Ask for prices', cardWhatsApp: 'Ask for prices on WhatsApp',
    formHeading: 'Ask for prices or book a visit',
  }
}

/** Who the buyer is told will contact them. Enquiries to the house account are followed up by the team, and messages to leads are
 *  signed "Avasetu team" with no personal names, so the form says the same. An agent's own name is used as it is. */
export function contactName(agentName: string): string {
  return agentName === BRAND_NAME ? `the ${TEAM}` : agentName
}

/** The same name at the start of a sentence. */
export function contactNameStart(agentName: string): string {
  const n = contactName(agentName)
  return n.charAt(0).toUpperCase() + n.slice(1)
}

/** The team's own enquiries are taken up by a property consultant, and the lines say so; an agent's own name stays as it is (owner
 *  2026-12-29: "Put it live"). No time or hours are named (owner 2026-12-30: "don't give them a deadline"). */
export const isTeam = (agentName: string): boolean => agentName === BRAND_NAME

export const afterEnquiry = (agentName: string): string => isTeam(agentName)
  ? 'A property consultant will WhatsApp you shortly.'
  : `${contactNameStart(agentName)} will WhatsApp you soon.`

export const afterCallback = (agentName: string): string => isTeam(agentName)
  ? 'Our consultant will reach you shortly.'
  : `${contactNameStart(agentName)} will call you soon.`

/** Only what is true of us: the site takes no money from a buyer. It says nothing of what an agent charges (/about: an agent is
 *  usually paid by the builder), so it never shows on an agent's own pages. */
export const NO_BROKERAGE = `Price sheets are free. You pay ${BRAND_NAME} no brokerage.`

export function firstName(full: string): string {
  return (full || '').trim().split(/\s+/)[0] || 'the agent'
}
