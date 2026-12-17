// The project page's section bar points only at sections that are there and hold something (2026-12-17 page review: "Floor plans"
// led to "We have not found the builder's floor plans yet", "Photos" to an empty block). One photo count for the hero and gallery.
import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'

jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: () => <div data-testid="enquiry-form" /> }))

const P = {
  slug: 'splendour-asterra-wagholi', name: 'Splendour Asterra', regno: 'P52100077777', promoter: 'B', pincode: '412207',
  area: { key: 'wagholi', slug: 'wagholi', name: 'Wagholi' }, completion_now: '2029-04-30', completion_at_registration: '2029-04-30',
  units_total: 200, units_booked: 50, details_read_at: '2026-11-27', status_read_at: null, listed_or_updated: '2026-11-13', completion_passed: false,
  maharera_url: null, paragraph: 'A project in Wagholi.', indexable: true, finished: false, source: 'MahaRERA public records', same_area: [],
} as unknown as RegisterProject

const pic = (i: number) => ({ url: `/uploads/p/${i}.webp`, width: 1200, height: 800, alt: `photo ${i}`, site: 'builder.example', page_url: null, source: 'builder' })
const nav = () => within(screen.getByRole('navigation', { name: 'Project sections' })).getAllByRole('link').map((a) => a.getAttribute('href'))

test('a project with no photos and no plans has neither in the section bar, nor an empty plans section', () => {
  const { container } = render(<RegisterProjectPage p={P} siteUrl="https://avasetu.in" facts={null} />)
  expect(nav()).not.toContain('#project-photos')
  expect(nav()).not.toContain('#project-floor-plans')
  expect(container).not.toHaveTextContent("not found the builder's floor plans")
})

test('every section the bar names is on the page', () => {
  const { container } = render(<RegisterProjectPage p={{ ...P, profile: { read_at: null, highlights: [], plans: [], photos: [pic(1), pic(2)] } } as never}
    siteUrl="https://avasetu.in" facts={null} />)
  for (const href of nav()) expect([href, !!container.querySelector(href!)]).toEqual([href, true])
  expect(nav()).toContain('#project-photos')
})

test('the hero and the gallery say the same photo count', () => {
  const photos = [1, 2, 3, 4, 5, 6, 7, 8].map(pic)
  render(<RegisterProjectPage p={{ ...P, profile: { read_at: null, highlights: [], plans: [], photos } } as never} siteUrl="https://avasetu.in" facts={null} />)
  expect(screen.getByText(/1 \/ 8 photos/)).toBeInTheDocument()
  expect(screen.getByText('See all 8 photos')).toBeInTheDocument()
})
