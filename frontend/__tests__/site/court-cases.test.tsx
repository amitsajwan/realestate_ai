// Court cases on a project page: what MahaRERA lists, as a count and status with the date read; nothing when nothing was read, and
// never "no cases". And a plot figure the backend holds back as impossible is not said.
import { render, screen } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { courtCasesText, landOf } from '@/lib/site/register'
import type { CourtCases, MahaReraLand, RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" /> }))

const CASES: CourtCases = { registrations: 1, read: 1, regnos: ['P52100052582'], total: 5, ongoing: 3, closed: 2, not_stated: 0, read_on: '2026-12-26' }

const P = {
  slug: 'treasure-troves-wakad', name: 'TREASURE TROVES', marketed_name: 'Treasure Troves', regno: 'P52100052582', promoter: 'A BUILDER LLP',
  pincode: '411057', area: { key: 'wakad', slug: 'wakad', name: 'Wakad' }, completion_now: '2031-04-30', completion_at_registration: '2030-12-31',
  units_total: 490, units_booked: 360, details_read_at: '2026-12-15', listed_or_updated: '2026-12-01', maharera_url: null, paragraph: '',
  indexable: true, same_area: [], source: 'MahaRERA public records',
} as unknown as RegisterProject

const page = (p: Partial<RegisterProject>) => render(<RegisterProjectPage p={{ ...P, ...p } as RegisterProject} siteUrl="https://avasetu.in" facts={null} />)

describe('court cases', () => {
  it('says how many MahaRERA lists and their status, with the date read', () => {
    page({ court_cases: CASES })
    const block = screen.getByTestId('court-cases')
    expect(block).toHaveTextContent('MahaRERA lists 5 court cases for this project: 3 ongoing, 2 closed.')
    expect(block).toHaveTextContent('From MahaRERA, read 26 Dec 2026')
  })

  it('says nothing when nothing was read, never that there are none', () => {
    page({})
    expect(screen.queryByTestId('court-cases')).toBeNull()
    expect(document.body.textContent).not.toMatch(/no court cases?|litigation/i)
  })

  it('names the registration and says how many were read when the page stands for several', () => {
    expect(courtCasesText({ ...CASES, registrations: 3, read: 2, total: 1, ongoing: 1, closed: 0 }))
      .toBe("MahaRERA lists 1 court case for registration P52100052582, one of the project's 3: 1 ongoing. We have read 2 of its 3 registrations for this.")
  })

  it('gives no number when the list was not read whole', () => {
    expect(courtCasesText({ ...CASES, total: null, ongoing: null, closed: null, not_stated: null }))
      .toBe('MahaRERA lists litigation against this project.')
  })
})

describe('a land figure held back', () => {
  it('is no land block', () => {
    const held = { scope: 'project', land_sqm: null, land_acres: null, land_held: true } as unknown as MahaReraLand
    expect(landOf({ maharera_land: held })).toBeNull()
  })
})
