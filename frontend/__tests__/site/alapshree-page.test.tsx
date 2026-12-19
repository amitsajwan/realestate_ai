// Alapshree, Kothrud (owner review 2026-12-19): a three-home registration whose page said "Near completion" by dates, ranked one
// sale in 3 homes as "faster than 170 of 201" projects, answered "nearest school" from Kothrud's centre as if from the project, and
// marked the dates and bookings it stated as "Not checked yet".
import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import { STAGE_LABEL, starPill } from '@/lib/site/register'
import type { CompareStar, RegisterProject } from '@/lib/site/register'
import type { ProjectResearch } from '@/lib/site/research'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <section id="enquire" /> }))

const P = {
  slug: 'alapshree-kothrud', name: 'ALAPSHREE', regno: 'P52100078630', promoter: 'SONIGARA VENTURES', pincode: '411038',
  area: { key: 'kothrud', slug: 'kothrud', name: 'Kothrud' }, pune_place: { key: 'kothrud', name: 'Kothrud' },
  registered_on: '2024-12-30', completion_now: '2027-03-30', completion_at_registration: '2027-03-30', units_total: 3, units_booked: 1,
  details_read_at: '2026-12-11', listed_or_updated: '2025-10-06', stage: 'advanced', indexable: true, same_area: [],
  source: 'MahaRERA public records', paragraph: '',
} as unknown as RegisterProject

const school = { name: 'Late Shri P.B. Jog English Medium Primary School', board: 'CBSE', km: 0.8 }
const research = (pinned: boolean): ProjectResearch => ({
  slug: P.slug, place: 'kothrud', place_name: 'Kothrud', pinned, changes: [],
  blocks: { schools: { sources: [], updated: '2026-12-18', schools: [school], total_within_km: { km: 3, count: 7, by_board: { CBSE: 6, ICSE: 1 } } } },
} as unknown as ProjectResearch)

describe('a small project measured by dates and from its area', () => {
  it('names a late stage by its filed date, never as a building nearly built', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    expect(screen.getByTestId('stage')).toHaveTextContent('Completion date near')
    expect(screen.queryByText('Near completion')).toBeNull()
    expect(Object.values(STAGE_LABEL)).not.toContain('Near completion')
  })

  it('a selling pace of too few homes shows the count and says why there are no stars', () => {
    const r: CompareStar = { key: 'selling_pace', label: 'Selling pace', stars: null, value: null, value_text: '1 of 3 homes booked so far',
      rule: 'booked_share_per_year', better: 'higher', peers: 201, better_than: 0, same_as: 0, area_median_text: null, reason: 'few_homes' }
    expect(starPill(r)).toBe('Too few homes to compare')
  })

  it('answers "nearest school" only when measured from the project\'s own pin', () => {
    const { unmount } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} around={{ project: research(false) }} />)
    expect(screen.queryByText(/Which school is nearest to/)).toBeNull()
    unmount()
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} around={{ project: research(true) }} />)
    expect(screen.getAllByText(/Which school is nearest to/).length).toBeGreaterThan(0)
  })

  it('dates and homes booked read from MahaRERA are said as MahaRERA\'s, not "Not checked yet"', () => {
    render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
    const checks = screen.getByTestId('checks')
    const row = within(checks).getByText('Dates and homes booked').closest('li') as HTMLElement
    expect(row).toHaveTextContent('From MahaRERA')
    expect(row).toHaveTextContent('MahaRERA record, read 11 Dec 2026')
    expect(row).not.toHaveTextContent('Not checked yet')
  })
})
