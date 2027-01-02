import { render, screen, within } from '@testing-library/react'
import React from 'react'
import NriPage, { metadata } from '@/app/nri/page'
import { siteLinks } from '@/components/marketing/siteLinks'
import { NRI_FAQ, NRI_PATH, NRI_SOURCES, NRI_TOPIC } from '@/lib/site/nri'
import type { FacetRow } from '@/lib/site/facets'

const form = jest.fn()
jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: (props: Record<string, unknown>) => { form(props); return <div id="enquire" /> } }))
const launches: FacetRow[] = []
jest.mock('@/lib/site/facets', () => ({
  ...jest.requireActual('@/lib/site/facets'),
  getLuxuryLaunches: async () => launches,
}))
jest.mock('@/components/site/ListCard', () => ({ __esModule: true, RailCard: ({ r }: { r: FacetRow }) => <div data-testid="launch">{r.slug}</div> }))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <main>{children}</main> }))

describe('the NRI buying page (app/nri)', () => {
  it('says what may not be bought, and gives each rule its source', async () => {
    render(await NriPage())
    const page = screen.getByTestId('nri-page')
    expect(within(page).getByRole('heading', { level: 1 })).toHaveTextContent('Buying a home in Pune from abroad')
    expect(page).toHaveTextContent('agricultural land, farmhouses and plantation property are the exceptions')
    const hrefs = within(page).getAllByRole('link').map((a) => a.getAttribute('href'))
    for (const s of NRI_SOURCES) expect(hrefs).toContain(s.href)
  })

  it('offers nothing nobody has agreed to do, and says what is not done', async () => {
    render(await NriPage())
    const page = screen.getByTestId('nri-page')
    expect(page).not.toHaveTextContent(/video (call|visit|tour)/i)
    expect(page).toHaveTextContent('We do not manage or rent out homes.')
    expect(page).toHaveTextContent('We do not give legal or tax advice.')
  })

  it('marks an enquiry as a buyer from outside India, and answers the questions in structured data too', async () => {
    const { container } = render(await NriPage())
    expect(form).toHaveBeenCalledWith(expect.objectContaining({ topic: NRI_TOPIC }))
    const ld = [...container.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent || '{}'))
    expect(ld.find((x) => x['@type'] === 'FAQPage').mainEntity).toHaveLength(NRI_FAQ.length)
  })

  it('shows the launches the backend picks, says how they were picked, and talks no payment', async () => {
    launches.push({ slug: 'first', name: 'first' } as FacetRow, { slug: 'second', name: 'second' } as FacetRow)
    render(await NriPage())
    expect(screen.getAllByTestId('launch').map((n) => n.textContent)).toEqual(['first', 'second'])
    const page = screen.getByTestId('nri-page')
    expect(page).toHaveTextContent('major builders, with 3 BHK and larger homes from ₹1.5 crore')
    expect(page).toHaveTextContent('We do not promise returns or rent')
    expect(page).not.toHaveTextContent(/send any money|NRE|TDS|Pay the builder/)
    launches.length = 0
  })

  it('leaves the launches out when none pass', async () => {
    render(await NriPage())
    expect(screen.queryByTestId('nri-launches')).toBeNull()
  })

  it('has a search title and description of a usable length, and a footer link', () => {
    expect(String(metadata.description).length).toBeLessThanOrEqual(160)
    expect(siteLinks().footerExplore.map((l) => l.href)).toContain(NRI_PATH)
  })
})
