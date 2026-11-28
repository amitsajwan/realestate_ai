import type { StoryKind } from './data'

/**
 * The newsroom's published policies: where they live and how they are linked. Google credits the outlets we summarise unless
 * it can see who stands behind our own reporting and by what rules (owner 2026-11-28), so every news article, the footer and
 * the publisher in the structured data point at the same four pages. The byline stays "Avasetu team": no person is named on
 * any of them (owner's rule: sign as the Avasetu team).
 */
export const POLICY_PATHS = {
  editorial: '/editorial-policy',
  corrections: '/corrections',
  howWeCheck: '/how-we-check',
  masthead: '/about/newsroom',
  /** where the policy says how Avasetu makes its money */
  funding: '/editorial-policy#independence',
} as const

/** The day the policy pages last changed, shown on each of them. */
export const POLICIES_UPDATED_ISO = '2026-11-28'
export const POLICIES_UPDATED = '28 November 2026'

/** The four pages, in the order the footer and the article box list them. */
export const POLICY_LINKS: { href: string; label: string }[] = [
  { href: POLICY_PATHS.masthead, label: 'Our newsroom' },
  { href: POLICY_PATHS.editorial, label: 'Editorial policy' },
  { href: POLICY_PATHS.howWeCheck, label: 'How we check facts' },
  { href: POLICY_PATHS.corrections, label: 'Corrections' },
]

/** The publisher's policy properties for schema.org, as full addresses. `masthead` is a NewsMediaOrganization property only,
 *  so the site-wide Organization (which is not a news outlet) leaves it out (`withMasthead` false). */
export function policyJsonLd(siteUrl: string, withMasthead = true): Record<string, string> {
  return {
    publishingPrinciples: siteUrl + POLICY_PATHS.editorial,
    correctionsPolicy: siteUrl + POLICY_PATHS.corrections,
    verificationFactCheckingPolicy: siteUrl + POLICY_PATHS.howWeCheck,
    ownershipFundingInfo: siteUrl + POLICY_PATHS.funding,
    ...(withMasthead ? { masthead: siteUrl + POLICY_PATHS.masthead } : {}),
  }
}

/** The "About our reporting" box's first line, by what the story is. */
export const REPORTING_LINE: Record<StoryKind | 'digest', string> = {
  report: 'This is our summary of a report by another outlet, which we name and link. We wrote it in our own words and checked its figures against that report.',
  analysis: 'This starts from a report by another outlet, which we name and link. The facts in the "Avasetu checked" box are our own: we read them from the MahaRERA register and measured drive times on Google Maps.',
  data: 'This story comes from our own records: we read the MahaRERA register and official documents and counted the figures ourselves. No other outlet is its source.',
  digest: 'This is our weekly round-up. Each entry names its source, and the full stories have their own pages.',
}
