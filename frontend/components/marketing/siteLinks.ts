/**
 * The public site's link map: one list the landing header, footer and the /for-agents page share, so every page links to
 * the same places. Instagram and Facebook come from lib/marketing/social (env overridable).
 * The sample agent page is not in the header, menu or footer (owner 2026-11-04: buyers saw it on every page); the agents' own
 * pitch pages (/agents, /for-agents, /trial) still show it as an example.
 */
import { socialLinks } from '@/lib/marketing/social'
import { NRI_PATH } from '@/lib/site/nri'
import { STAMP_DUTY_PATH } from '@/lib/site/stampDuty'

export interface SiteLink {
  href: string
  label: string
  external?: boolean
  /** Served by the Studio app (studio/, routed to it by Caddy): a plain <a>, since Next's client-side navigation stays inside one app. */
  otherApp?: boolean
}

export const FOR_AGENTS_PATH = '/for-agents'   // the printable one-page pitch (its QR code is on paper)
export const AGENTS_PATH = '/agents'           // the agents' home
/** Sections of the agents' page that lived on / until 2026-10-22 (#invite, #faq, ...): links people kept or shared to them are
 *  sent on to /agents with the same section (app/page.tsx). The part after # never reaches the server, so this is done on the page. */
export const AGENT_ANCHORS = ['invite', 'live', 'what-it-does', 'cost', 'faq', 'hero-ctas']
/** The script that does it: before anything paints, with history replaced so Back does not return to the wrong page. */
export const agentAnchorForward = (): string =>
  `(function(){var h=location.hash.slice(1);if(${JSON.stringify(AGENT_ANCHORS)}.indexOf(h)>-1||/^lp-/.test(h))location.replace('${AGENTS_PATH}#'+h)})()`
export const INVITE_PATH = '/trial'   // 'Join free' (WhatsApp TRIAL, the word the sign-up bot answers); the call-back form stays at /request-invite
/** Studio is the agent's app; it sends a signed-out visitor to the sign-in screen (/join). */
export const SIGN_IN_PATH = '/studio'
/** A buyer's 'tell us what you need': the enquiry page (app/enquire), whose form is on the first screen. */
export const buyerEnquirePath = (): string => '/enquire'

/** Who a page is for: buyer pages (home, area guides, insights, news, posts) get the buyer button in the header, agent pages the invite. */
export type Audience = 'buyer' | 'agent'

export function siteLinks() {
  const { instagram, facebook } = socialLinks()
  const forAgents: SiteLink = { href: AGENTS_PATH, label: 'For agents' }
  const news: SiteLink = { href: '/news', label: 'News' }
  const posts: SiteLink = { href: '/posts', label: 'Posts' }
  const areas: SiteLink = { href: '/localities', label: 'Area guides' }
  const projects: SiteLink = { href: '/projects', label: 'Projects' }
  // the East Pune home plan (docs/plan/home-plan.md): a buyer's shortlist for their family, in search and in every buyer menu
  const homePlan: SiteLink = { href: '/home-plan', label: 'Home plan' }
  const builders: SiteLink = { href: '/builders', label: 'Builders' }
  const check: SiteLink = { href: '/check', label: 'Check your project' }
  // stamp duty and registration (app/stamp-duty-pune): a guide buyers search for, linked from every page's footer
  const stampDuty: SiteLink = { href: STAMP_DUTY_PATH, label: 'Stamp duty in Pune' }
  // buying from abroad (app/nri): the rules and steps for NRI buyers, linked from every footer and each project page
  const nri: SiteLink = { href: NRI_PATH, label: 'Buying from abroad' }
  const insights: SiteLink = { href: '/insights', label: 'Insights' }
  // the satellite timelines, a feature no portal has, get their own place in the header (audit 2026-12-11)
  const fromSpace: SiteLink = { href: '/projects/from-space', label: 'From space' }
  // what Avasetu is and how the lists are ranked (app/about): in the footer and the phone menu, where people look for it
  const about: SiteLink = { href: '/about', label: 'About us' }
  // who answers and how to reach them (app/contact, lib/site/team)
  const contact: SiteLink = { href: '/contact', label: 'Contact' }
  const invite: SiteLink = { href: INVITE_PATH, label: 'Join free' }
  const signIn: SiteLink = { href: SIGN_IN_PATH, label: 'Sign in', otherApp: true }
  const need: SiteLink = { href: buyerEnquirePath(), label: 'Tell us what you need' }
  const ig: SiteLink = { href: instagram, label: 'Instagram', external: true }
  const fb: SiteLink = { href: facebook, label: 'Facebook', external: true }
  return {
    forAgents, about, contact, news, posts, areas, projects, homePlan, builders, check, insights, invite, signIn, need, instagram: ig, facebook: fb,
    /** Header, wide screens, by audience (the buyer or invite button sits next to these; 'For agents' is always there). */
    headerWide: { buyer: [projects, homePlan, builders, areas, fromSpace, forAgents], agent: [projects, forAgents, areas] } as Record<Audience, SiteLink[]>,
    /** Header menu on phones: everything. */
    // no Posts: each one repeats a Facebook or Instagram post and is out of search (seo-system.md), so buyers lose nothing
    menu: [projects, homePlan, builders, check, areas, fromSpace, news, insights, about, contact, forAgents, signIn, ig, fb],
    footerAgents: [forAgents, invite, signIn],
    footerExplore: [projects, homePlan, builders, check, stampDuty, nri, areas, fromSpace, news, insights, about, contact],
    footerFollow: [ig, fb],
  }
}
