import { fireEvent, render, screen, within } from '@testing-library/react'
import ProjectProfile from '@/components/site/ProjectProfile'
import { isPlan, planGroup, showsPlans } from '@/lib/site/floorPlans'
import { registerProjectJsonLd, templateDescription, templateTitle } from '@/lib/site/projectSeo'
import type { ProfilePicture } from '@/lib/site/profile'
import type { RegisterProject } from '@/lib/site/register'

// plans the owner added in Studio's photo tool (backend projectphotos.public_plans, owner 2026-12-24)
const base = { width: 1600, height: 1200, site: null, page_url: null, source: 'manual' as const, credit: 'Sample Builders' }
const plan: ProfilePicture = { ...base, url: '/uploads/project_manual/P1/plan.webp', small_url: '/uploads/project_manual/P1/plan-small.webp',
  alt: '2 BHK floor plan, 680 sq ft, Tower A', label: '2 BHK, 680 sq ft, Tower A', source_url: 'https://builder.example/plans',
  photo_kind: 'floor_plan', plan_type: 'unit', unit_type: '2 BHK', bhk: 2, tower: 'Tower A', size_sqft: 680 }
const master: ProfilePicture = { ...base, url: '/uploads/project_manual/P1/master.webp', alt: 'Master plan', label: 'Master plan', photo_kind: 'master_plan' }
const three: ProfilePicture = { ...base, source: 'builder', credit: null, url: '/uploads/p/three.webp', alt: '3 BHK with study floor plan' }
const photo: ProfilePicture = { ...base, url: '/uploads/project_manual/P1/tower.webp', alt: 'Tower A', photo_kind: 'real' }
const profile = (plans: ProfilePicture[], photos: ProfilePicture[] = []) => ({ read_at: null, highlights: [], photos, plans })
const cards = () => screen.getAllByTestId('plan-card').map((c) => within(c).getByRole('img').getAttribute('alt'))

describe("the owner's floor plans", () => {
  it('shows each with what it draws, its credit, the project in its alt text, and the small copy only', () => {
    render(<ProjectProfile profile={profile([plan], [photo])} name="Sample Homes" part="plans" />)
    expect(screen.getByTestId('plan-card')).toHaveTextContent('2 BHK, 680 sq ft, Tower A')
    const img = screen.getByAltText('Sample Homes 2 BHK floor plan, 680 sq ft, Tower A')
    expect(img).toHaveAttribute('src', plan.small_url)
    expect(img).not.toHaveAttribute('srcset')
    expect(img).toHaveAttribute('loading', 'lazy')
    expect(screen.getByText('Plan: Sample Builders')).toHaveAttribute('href', 'https://builder.example/plans')
    expect(screen.queryByTestId('plan-chips')).toBeNull()   // one home type needs no chips
  })

  it('groups the plans by home, the master plan last, and a chip shows one group', () => {
    render(<ProjectProfile profile={profile([master, three, plan])} name="Sample Homes" part="plans" />)
    const chips = within(screen.getByTestId('plan-chips'))
    expect(chips.getAllByRole('button').map((b) => b.textContent)).toEqual(['All', '2 BHK', '3 BHK', 'Master plan'])
    expect(cards()).toEqual(['Sample Homes 2 BHK floor plan, 680 sq ft, Tower A', 'Sample Homes 3 BHK with study floor plan', 'Sample Homes master plan'])
    fireEvent.click(chips.getByText('3 BHK'))
    expect(cards()).toEqual(['Sample Homes 3 BHK with study floor plan'])
    expect(chips.getByText('3 BHK')).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(chips.getByText('All'))
    expect(cards()).toHaveLength(3)
  })

  it('puts the 3D drawing after the plans of the home it draws', () => {
    const drawing = { url: '/uploads/3d.webp', width: 1, height: 1, label: '2 BHK, 680 sq ft', title: null, site: null, kind: null, rooms: [] }
    render(<ProjectProfile profile={profile([plan, three])} name="Sample Homes" part="plans" plans3d={[drawing]} />)
    expect(within(screen.getByTestId('plan-cards')).getAllByRole('img').map((i) => i.getAttribute('alt')))
      .toEqual(['Sample Homes 2 BHK floor plan, 680 sq ft, Tower A', '3D view of the 2 BHK, 680 sq ft at Sample Homes', 'Sample Homes 3 BHK with study floor plan'])
  })

  it('opens the full picture on a tap, zooms it and closes', () => {
    render(<ProjectProfile profile={profile([plan])} name="Sample Homes" part="plans" />)
    expect(screen.queryByTestId('plan-viewer')).toBeNull()
    fireEvent.click(screen.getByLabelText('Open full screen: 2 BHK, 680 sq ft, Tower A'))
    const viewer = within(screen.getByTestId('plan-viewer'))
    expect(viewer.getByRole('img')).toHaveAttribute('src', plan.url)
    expect(viewer.getByLabelText('Zoom out')).toBeDisabled()
    fireEvent.click(viewer.getByLabelText('Zoom in'))
    expect(viewer.getByRole('img').parentElement).toHaveStyle({ width: '200%' })
    fireEvent.click(viewer.getByText('Close'))
    expect(screen.queryByTestId('plan-viewer')).toBeNull()
  })

  it('names the registration of a plan that belongs to one part of the project', () => {
    render(<ProjectProfile profile={profile([{ ...plan, regno_part: 'P52100000002' }])} name="Sample Homes" part="plans" />)
    expect(screen.getByTestId('plan-card')).toHaveTextContent('For MahaRERA registration P52100000002, one part of this project.')
  })

  it('never shows a plan in the gallery, even if one reaches the photos', () => {
    render(<ProjectProfile profile={profile([], [plan, master, photo])} name="Sample Homes" part="photos" />)
    expect(within(screen.getByTestId('photos')).getAllByRole('img').map((i) => i.getAttribute('alt'))).toEqual(['Tower A'])
  })

  it('a project with a brochure and no plan has a Brochure section, not an empty Floor plans one', () => {
    render(<ProjectProfile profile={{ ...profile([]), brochure: { url: '/uploads/b.pdf', pages: 24 } }} name="Sample Homes" part="plans" />)
    expect(screen.getByRole('heading')).toHaveTextContent(/^Brochure$/)
    expect(screen.queryByText(/not found the builder/)).toBeNull()
  })
})

describe('what counts as a plan', () => {
  it('reads the home from the caption and never guesses one', () => {
    const of = (alt: string) => planGroup({ alt }).label
    expect([of('Studio unit plan'), of('2.5 BHK plan'), of('Typical floor plan'), of('Master Layout Plan'), of('Site plan'), of('Sample Homes floor plan')])
      .toEqual(['Studio', '2.5 BHK', 'Typical floor', 'Master plan', 'Site plan', 'Other plans'])
    expect([plan, master, photo, three].map(isPlan)).toEqual([true, true, false, false])
  })
})

const P = { slug: 'sample-homes-pune', regno: 'P52100012345', name: 'Sample Homes', area: { slug: 'wakad', name: 'Wakad' }, promoter: 'B', units_total: 100,
  units_booked: 10, completion_now: '2028-06-30', homes: true, same_area: [], towers: null,
  prices: { rows: [{ bhk: '2 BHK', from_inr: 8000000, to_inr: null, sources: [] }] } } as unknown as RegisterProject
const withPlans = (plans: ProfilePicture[], more = {}) => ({ ...P, profile: profile(plans), ...more }) as RegisterProject

describe('the title and description promise plans only where the page shows one', () => {
  it('with a floor plan', () => {
    expect(templateTitle(withPlans([plan]))).toMatch(/Price list & plans$/)
    expect(templateDescription(withPlans([plan]))).toContain('Get the price sheet and floor plans on WhatsApp.')
  })
  it('with none, with a master plan alone, and on a finished project', () => {
    for (const p of [P, withPlans([]), withPlans([master]), withPlans([plan], { finished: true })]) {
      expect(showsPlans(p)).toBe(false)
      expect(templateTitle(p)).toMatch(/Price list$/)
      expect(templateTitle(p) + templateDescription(p)).not.toMatch(/plans/i)
    }
    expect(templateTitle({ ...P, prices: null, completion_now: null, units_total: null } as unknown as RegisterProject)).not.toMatch(/plans/i)
  })
})

it("the structured data's pictures are photos only", () => {
  const [complex] = registerProjectJsonLd({ p: P, siteUrl: 'https://avasetu.in', photos: [plan, master, photo] })
  expect(complex.image).toEqual(['https://avasetu.in' + photo.url])
})
