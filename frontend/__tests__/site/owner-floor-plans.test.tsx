import { render, screen } from '@testing-library/react'
import ProjectProfile from '@/components/site/ProjectProfile'

// a floor plan the owner added in Studio's photo tool (backend projectphotos.public_floor_plans, owner 2026-12-24)
const plan = { url: '/uploads/project_manual/P1/plan.webp', small_url: null, width: 1200, height: 900, alt: '2 BHK, 680 sq ft: Tower A',
  site: null, page_url: null, source: 'manual' as const, credit: 'Sample Builders', source_url: 'https://builder.example/plans',
  photo_kind: 'floor_plan' as const, unit_type: '2 BHK', size_sqft: 680 }
const photo = { url: '/uploads/project_manual/P1/tower.webp', small_url: null, width: 1200, height: 800, alt: 'Tower A',
  site: null, page_url: null, source: 'manual' as const, credit: 'Sample Builders', photo_kind: 'real' as const }

describe("the owner's floor plans", () => {
  it('shows in Floor plans with its unit type, size and credit', () => {
    render(<ProjectProfile profile={{ read_at: null, highlights: [], photos: [photo], plans: [plan] }} name="Sample Homes" part="plans" />)
    expect(screen.getByTestId('plans')).toHaveTextContent('2 BHK, 680 sq ft: Tower A')
    expect(screen.getByAltText('2 BHK, 680 sq ft: Tower A')).toBeTruthy()
    expect(screen.getByText('Photo: Sample Builders')).toBeTruthy()
  })

  it('never shows in the gallery, even if one reaches the photos', () => {
    render(<ProjectProfile profile={{ read_at: null, highlights: [], photos: [plan, photo], plans: [] }} name="Sample Homes" part="photos" />)
    expect(screen.getByTestId('photos')).toBeTruthy()
    expect(screen.queryByAltText('2 BHK, 680 sq ft: Tower A')).toBeNull()
    expect(screen.getByAltText('Tower A')).toBeTruthy()
  })
})
