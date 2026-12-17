import { render, screen } from '@testing-library/react'
import ProjectProfile from '@/components/site/ProjectProfile'
const plan = { url: '/uploads/project_media/p1-brochure/i16.webp', width: 1200, height: 900, alt: 'Aurum Heights 3 BHK floor plan (page 16 of the builder\'s brochure)', site: null, page_url: null, source: 'brochure' as const }
const profile = {
  read_at: '2026-12-11', highlights: [], photos: [], plans: [plan],
  brochure: { url: '/uploads/project_media/p1-brochure/aurum-heights-brochure-144c1a01.pdf', pages: 24 },
  brochure_facts: { carpet: [{ bhk: '3 BHK', low: 1336, high: 1400, page: 16 }], amenities: { items: ['Infinity pool', 'Gym'], page: 11 }, specs: null },
}

describe("the builder's brochure", () => {
  it('shows the verified floor plan and brochure download without an enquiry form', () => {
    render(<ProjectProfile profile={profile as never} name="Aurum Heights" part="plans" />)
    expect(screen.getByAltText(/3 BHK floor plan/)).toBeTruthy()
    const link = screen.getByTestId('brochure-download')
    expect(link.getAttribute('href')).toBe(profile.brochure.url)
    expect(link.textContent).toContain('24 pages')
  })

  it("says what the brochure prints, with its page", () => {
    render(<ProjectProfile profile={profile as never} name="Aurum Heights" part="highlights" />)
    expect(screen.getByRole('heading', { name: "From the builder's brochure" })).toBeTruthy()
    expect(screen.getByText(/3 BHK: 1,336 to 1,400 sq ft carpet/)).toBeTruthy()
    expect(screen.getByText(/Infinity pool, Gym/)).toBeTruthy()
  })

  it('does not expose a project sheet as an open download when we hold no brochure', () => {
    render(<ProjectProfile profile={{ ...profile, brochure: undefined } as never} name="Aurum Heights" part="plans" />)
    expect(screen.queryByTestId('sheet-download')).toBeNull()
    expect(screen.getByAltText(/3 BHK floor plan/)).toBeTruthy()
    expect(screen.queryByTestId('brochure-download')).toBeNull()
  })

  it('does not draw plans or link the project sheet when there are no plan sources', () => {
    render(<ProjectProfile profile={{ ...profile, plans: [], brochure: undefined } as never} name="Aurum Heights" part="plans" />)
    expect(screen.queryByTestId('sheet-download')).toBeNull()
    expect(screen.queryByTestId('brochure-download')).toBeNull()
  })
})
