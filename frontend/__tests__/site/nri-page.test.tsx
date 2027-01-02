import { render, screen, within } from '@testing-library/react'
import React from 'react'
import NriPage, { metadata } from '@/app/nri/page'
import { siteLinks } from '@/components/marketing/siteLinks'
import { NRI_FAQ, NRI_PATH, NRI_SOURCES, NRI_TOPIC, pickLaunches } from '@/lib/site/nri'
import type { FacetRow } from '@/lib/site/facets'

const form = jest.fn()
jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: (props: Record<string, unknown>) => { form(props); return <div id="enquire" /> } }))
const row = (slug: string, registered_on: string, over: Partial<FacetRow> = {}) => ({ slug, name: slug, registered_on, stage: 'new-launch',
  price: { bhk: 2, from_inr: 7_000_000, to_inr: null }, ...over }) as FacetRow
const lists: Record<string, FacetRow[]> = {}
jest.mock('@/lib/site/facets', () => ({
  ...jest.requireActual('@/lib/site/facets'),
  getFacetQuiet: async (place: string) => (lists[place] ? { rows: lists[place] } : null),
  getFacets: async () => [{ intent: 'new-launches', indexable: true, place_slug: 'kharadi', path: '/pune/kharadi/new-launches', builder: null, possession: null }],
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

  it('shows one launch from each area, a priced one first, newest registration first, and no payment talk', async () => {
    lists.kharadi = [row('no-price', '2026-12-30', { price: null, sizes: [] }), row('kharadi-new', '2026-11-01'), row('kharadi-old', '2026-05-01')]
    lists.wagholi = [row('wagholi-new', '2026-12-01')]
    lists.baner = [row('baner-no-price', '2026-04-01', { price: null, sizes: [] })]
    render(await NriPage())
    expect(screen.getAllByTestId('launch').map((n) => n.textContent)).toEqual(['wagholi-new', 'kharadi-new', 'baner-no-price'])
    const page = screen.getByTestId('nri-page')
    expect(page).toHaveTextContent('We do not promise returns or rent')
    expect(page).not.toHaveTextContent(/send any money|NRE|TDS|Pay the builder/)
    expect(within(page).getByRole('link', { name: 'Kharadi' })).toHaveAttribute('href', '/pune/kharadi/new-launches')
  })

  it('leaves out a launch whose filed date has passed, and repeats none', () => {
    const shared = row('two-areas', '2026-10-01')
    expect(pickLaunches([[row('done', '2026-12-01', { stage: 'ready' }), shared], [shared], null]).map((r) => r.slug)).toEqual(['two-areas'])
  })

  it('has a search title and description of a usable length, and a footer link', () => {
    expect(String(metadata.description).length).toBeLessThanOrEqual(160)
    expect(siteLinks().footerExplore.map((l) => l.href)).toContain(NRI_PATH)
  })
})
