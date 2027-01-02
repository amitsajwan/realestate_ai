import { render, screen, within } from '@testing-library/react'
import React from 'react'
import NriPage, { metadata } from '@/app/nri/page'
import { siteLinks } from '@/components/marketing/siteLinks'
import { NRI_FAQ, NRI_PATH, NRI_SOURCES, NRI_TOPIC } from '@/lib/site/nri'

const form = jest.fn()
jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: (props: Record<string, unknown>) => { form(props); return <div id="enquire" /> } }))
jest.mock('@/components/marketing/MarketingShell', () => ({ __esModule: true, default: ({ children }: { children: React.ReactNode }) => <main>{children}</main> }))

describe('the NRI buying page (app/nri)', () => {
  it('says what may not be bought, and gives each rule its source', () => {
    render(<NriPage />)
    const page = screen.getByTestId('nri-page')
    expect(within(page).getByRole('heading', { level: 1 })).toHaveTextContent('Buying a home in Pune from abroad')
    expect(page).toHaveTextContent('agricultural land, farmhouses and plantation property are the exceptions')
    const hrefs = within(page).getAllByRole('link').map((a) => a.getAttribute('href'))
    for (const s of NRI_SOURCES) expect(hrefs).toContain(s.href)
  })

  it('offers nothing nobody has agreed to do, and says what is not done', () => {
    render(<NriPage />)
    const page = screen.getByTestId('nri-page')
    expect(page).not.toHaveTextContent(/video (call|visit|tour)/i)
    expect(page).toHaveTextContent('We do not manage or rent out homes.')
    expect(page).toHaveTextContent('We do not give legal or tax advice.')
  })

  it('marks an enquiry as a buyer from outside India, and answers the questions in structured data too', () => {
    const { container } = render(<NriPage />)
    expect(form).toHaveBeenCalledWith(expect.objectContaining({ topic: NRI_TOPIC }))
    const ld = [...container.querySelectorAll('script[type="application/ld+json"]')].map((s) => JSON.parse(s.textContent || '{}'))
    expect(ld.find((x) => x['@type'] === 'FAQPage').mainEntity).toHaveLength(NRI_FAQ.length)
  })

  it('has a search title and description of a usable length, and a footer link', () => {
    expect(String(metadata.description).length).toBeLessThanOrEqual(160)
    expect(siteLinks().footerExplore.map((l) => l.href)).toContain(NRI_PATH)
  })
})
