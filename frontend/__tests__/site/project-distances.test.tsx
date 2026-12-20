import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'
import type { ProjectResearch } from '@/lib/site/research'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => null }))

// Pristine O2 World read EON IT Park as 1.6 km (Nearby), 4 km (Commute) and 1.7 km (Work nearby): one place, three answers.
const P: RegisterProject = {
  slug: 'pristine-o2-world-kharadi', name: 'Pristine O2 World', regno: 'P52100099999', promoter: 'Pristine', pincode: '411014',
  area: { key: 'kharadi', slug: 'kharadi', name: 'Kharadi' }, completion_now: '2029-10-30', completion_at_registration: '2028-12-31',
  units_total: 416, units_booked: 244, details_read_at: '2026-10-03', listed_or_updated: '2026-09-28',
  maharera_url: 'https://maharerait.maharashtra.gov.in/public/project/view/99999', paragraph: 'Pristine O2 World, Kharadi.',
  indexable: true, same_area: [], source: 'MahaRERA public records', map: { lat: 18.55, lon: 73.94 },
}
const NEARBY = [{ label: 'Industrial area', name: 'EON IT Park', km: 1.6 }, { label: 'Hospital', name: 'Columbia Asia', km: 1.4 }]
const facts = { nearby: NEARBY, nearby_sources: [] } as never
const BLOCKS: ProjectResearch['blocks'] = {
  commute: { sources: [], updated: '2026-12-01', rows: [{ hub: 'EON IT Park', hub_slug: 'eon-it-park', km: 4, am: [12, 18] as [number, number], pm: [15, 25] as [number, number] }] },
  jobs: { sources: [], updated: '2026-12-01', hubs: [{ hub: 'EON IT Park', hub_slug: 'eon-it-park', km: 1.7, companies: ['Barclays'] }] },
}
const research = (blocks: ProjectResearch['blocks']): ProjectResearch => ({ slug: 'x', place: 'kharadi', pinned: true, blocks, changes: [] })
const text = (c: HTMLElement) => c.textContent ?? ''

describe('one list of distances on a project page', () => {
  it('names a place once, with its road km, and has no "Work nearby" heading', () => {
    const { container } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={facts}
      around={{ project: research(BLOCKS), pages: { schools: false, commute: true, rent: false } }} />)
    const loc = container.querySelector('#project-location') as HTMLElement
    expect(within(loc).getByRole('heading', { name: 'By road, 9 am' })).toBeInTheDocument()
    expect(within(loc).getByTestId('research-commute')).toHaveTextContent('EON IT Park')
    expect(text(container).match(/EON IT Park/g)).toHaveLength(1)
    expect(text(container)).not.toContain('1.6 km')
    expect(text(container)).not.toContain('1.7 km')
    expect(screen.queryByRole('heading', { name: 'Work nearby' })).toBeNull()
    // what the table lacks stays, said as straight line
    expect(within(loc).getByTestId('nearby')).toHaveTextContent('Columbia Asia')
    expect(within(loc).getByRole('heading', { name: /Nearby/ })).toHaveTextContent('straight line')
    expect(screen.getByRole('link', { name: 'Commute from Kharadi' })).toHaveAttribute('href', '/pune/kharadi/commute')
  })

  it('keeps today\'s Nearby list whole, and the work list, for a project with no commute research', () => {
    const { container } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={facts}
      around={{ project: research({ jobs: BLOCKS!.jobs }) }} />)
    expect(screen.queryByTestId('research-commute')).toBeNull()
    expect(screen.getByTestId('nearby')).toHaveTextContent('EON IT Park')
    expect(screen.getByTestId('nearby')).toHaveTextContent('1.6 km')
    expect(within(container.querySelector('#project-location') as HTMLElement).getByRole('heading', { name: 'Nearby' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Work nearby' })).toBeInTheDocument()
  })
})
