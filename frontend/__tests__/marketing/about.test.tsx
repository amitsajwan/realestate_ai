import React from 'react'
import { render, screen, within } from '@testing-library/react'
import AboutPage, { metadata } from '@/app/about/page'
import SiteFooter from '@/components/marketing/SiteFooter'
import { buildMarketingConfig, getMarketingConfig } from '@/lib/marketing/config'
import { organizationJsonLd } from '@/lib/marketing/seo'
import { HOW } from '@/lib/site/listRules'

jest.mock('next/navigation', () => ({ useRouter: () => ({ push: jest.fn() }), usePathname: () => '/about' }))

// /about answered 404 (2026-11-04): Google and AI assistants look for who runs a money-decision site and how its lists are made
describe('About page', () => {
  it('is in search with a title and description that say what it answers', () => {
    expect(String(metadata.title)).toBe('About Avasetu: how we check Pune\'s new projects')
    expect(String(metadata.title).length).toBeLessThanOrEqual(70)
    expect(String(metadata.description).length).toBeLessThanOrEqual(160)
    // who runs it is the Avasetu team, no agent (owner 2026-11-27: "we don't need a partner yet")
    expect(String(metadata.description)).toMatch(/^What Avasetu is, who runs it, where every fact comes from/)
    expect(metadata.alternates?.canonical).toMatch(/\/about$/)
    expect(metadata.robots).toBeUndefined()
  })

  it('publishes the same ranking rules the list pages show, and where the facts come from', () => {
    const { container } = render(<AboutPage />)
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('About Avasetu')
    expect(container.querySelector('#how-we-check')).toHaveTextContent('How we check every project')
    const rank = screen.getByRole('region', { name: 'How the lists are ranked' })
    for (const rule of [HOW.top, HOW['new-launches'], HOW['ready-to-move']]) expect(rank).toHaveTextContent(rule)
    expect(within(rank).getByRole('link', { name: 'Top projects' })).toHaveAttribute('href', '/pune/kharadi/top')
    expect(screen.getByRole('region', { name: 'What we never do' })).toHaveTextContent(/No builder pays to be on these lists/)
    // the phone and email are on the contact page and in the footer, not repeated in the article
    // our partner's MahaRERA number is a registration, not a phone number
    expect(container.querySelector('article')!.textContent!.replace('A031262502865', '')).not.toMatch(/(?:\+?\d[\s\-().]*){10,}|[a-z]@[a-z]+\./i)
  })

  it('says what happens to an enquiry, and that an agent who lists here is not the team', () => {
    render(<AboutPage />)
    const box = screen.getByTestId('about-enquiries')
    expect(box).toHaveTextContent('we may pass your enquiry to that agent')
    expect(box).toHaveTextContent('We do not sell your personal data.')
    expect(box).toHaveTextContent('House Deal is our partner, an agent in Pune that lists projects here; it is not part of the Avasetu team.')
    expect(box).toHaveTextContent('A listing never moves a project up our lists.')
  })

  it('describes the organisation as an AboutPage, and every page names it as our publishing principles', () => {
    const { container } = render(<AboutPage />)
    const ld = Array.from(container.querySelectorAll('script[type="application/ld+json"]')).map((s) => JSON.parse(s.innerHTML))
    const about = ld.find((x) => x['@type'] === 'AboutPage')
    expect(about.mainEntity['@type']).toBe('Organization')
    // Avasetu belongs to no agent (2026-11-27): no parent organisation, no office
    expect(about.mainEntity.parentOrganization).toBeUndefined()
    expect(about.mainEntity.member).toBeUndefined()
    expect(ld.find((x) => x['@type'] === 'BreadcrumbList')).toBeTruthy()
    const org = organizationJsonLd(buildMarketingConfig({}), 'd')
    // since 2026-11-28 the newsroom's published policies (lib/news/policies), no longer the About page's section
    const site = getMarketingConfig().siteUrl
    expect(org).toMatchObject({
      publishingPrinciples: site + '/editorial-policy', correctionsPolicy: site + '/corrections',
      verificationFactCheckingPolicy: site + '/how-we-check', ownershipFundingInfo: site + '/editorial-policy#independence',
    })
    // masthead is a news outlet's property: the site-wide Organization is not one
    expect(org.masthead).toBeUndefined()
  })

  it('says the Avasetu team runs the site, House Deal is its partner, and that a listing never moves a project up a list', () => {
    render(<AboutPage />)
    const team = screen.getByTestId('about-team')
    expect(within(team).getByRole('heading', { name: 'Who runs Avasetu' })).toBeInTheDocument()
    expect(team).toHaveTextContent('Avasetu is run by the Avasetu team in Pune')
    expect(team).toHaveTextContent("It is not an agent's or a builder's site")
    expect(team).toHaveTextContent('never moves a project up our lists')
    expect(within(team).getByRole('link', { name: 'Contact us' })).toHaveAttribute('href', '/contact')
    // House Deal is said as our partner, with its number (owner 2026-12-29), after who runs the site
    expect(team).toHaveTextContent('Our partner is House Deal')
    expect(team).toHaveTextContent('MahaRERA agent registration A031262502865')
    expect(within(team).getByRole('link', { name: 'Meet its team' })).toHaveAttribute('href', '/agent/house-deal#team')
  })

  it('is linked from the footer of every page', () => {
    render(<SiteFooter cfg={buildMarketingConfig({})} />)
    expect(within(screen.getByRole('contentinfo')).getByRole('link', { name: 'About us' })).toHaveAttribute('href', '/about')
  })
})
