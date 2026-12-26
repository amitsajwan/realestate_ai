// The facts read off the MahaRERA sheets (court cases first): said as the backend words them, with the date read and the MahaRERA
// link; nothing when there is none. And a plot figure the backend holds back as impossible is no land block.
import { render, screen } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { landOf } from '@/lib/site/register'
import type { MahaReraLand, RegisterProject, SheetFact } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" /> }))

const CASES: SheetFact = { key: 'court_cases', title: 'Court cases', text: 'MahaRERA lists 5 court cases for this project: 3 ongoing, 2 closed.',
  read_on: '2026-12-26', url: 'https://maharerait.maharashtra.gov.in/public/project/view/41324' }

const P = {
  slug: 'treasure-troves-wakad', name: 'TREASURE TROVES', marketed_name: 'Treasure Troves', regno: 'P52100052582', promoter: 'A BUILDER LLP',
  pincode: '411057', area: { key: 'wakad', slug: 'wakad', name: 'Wakad' }, completion_now: '2031-04-30', completion_at_registration: '2030-12-31',
  units_total: 490, units_booked: 360, details_read_at: '2026-12-15', listed_or_updated: '2026-12-01', maharera_url: null, paragraph: '',
  indexable: true, same_area: [], source: 'MahaRERA public records',
} as unknown as RegisterProject

const page = (p: Partial<RegisterProject>) => render(<RegisterProjectPage p={{ ...P, ...p } as RegisterProject} siteUrl="https://avasetu.in" facts={null} />)

describe('facts from the MahaRERA sheets', () => {
  it('says each with its title, the date read and the MahaRERA link', () => {
    page({ sheet_facts: [CASES] })
    const block = screen.getByTestId('fact-court_cases')
    expect(block).toHaveTextContent('Court cases')
    expect(block).toHaveTextContent(CASES.text)
    expect(block).toHaveTextContent('From MahaRERA, read 26 Dec 2026')
    expect(block.querySelector('a')?.getAttribute('href')).toBe(CASES.url)
  })

  it('says nothing when the backend sends none', () => {
    page({})
    expect(screen.queryByTestId('fact-court_cases')).toBeNull()
    expect(document.body.textContent).not.toMatch(/court case|litigation/i)
  })
})

describe('a land figure held back', () => {
  it('is no land block', () => {
    const held = { scope: 'project', land_sqm: null, land_acres: null, land_held: true } as unknown as MahaReraLand
    expect(landOf({ maharera_land: held })).toBeNull()
  })
})
