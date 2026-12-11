import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import ProjectProfile from '@/components/site/ProjectProfile'
import { submitInquiry } from '@/lib/site/tracking'

jest.mock('@/lib/site/tracking', () => ({ submitInquiry: jest.fn(async () => true) }))

const lead = { agentSlug: 'avasetu', agentName: 'Avasetu team', agentPhone: null, topic: 'Aurum Heights (MahaRERA P52100012345)', waMessage: 'Hi' }
const plan = { url: '/uploads/project_media/p1-brochure/i16.webp', width: 1200, height: 900, alt: 'Aurum Heights 3 BHK floor plan (page 16 of the builder\'s brochure)', site: null, page_url: null, source: 'brochure' as const }
const profile = {
  read_at: '2026-12-11', highlights: [], photos: [], plans: [plan],
  brochure: { url: '/uploads/project_media/p1-brochure/aurum-heights-brochure-144c1a01.pdf', pages: 24 },
  brochure_facts: { carpet: [{ bhk: '3 BHK', low: 1336, high: 1400, page: 16 }], amenities: { items: ['Infinity pool', 'Gym'], page: 11 }, specs: null },
}

beforeEach(() => localStorage.clear())

describe("the builder's brochure", () => {
  // owner 2026-12-11: "download button should get us the number"
  it('is downloaded only after the name and mobile form, which makes an enquiry naming the brochure', async () => {
    render(<ProjectProfile profile={profile as never} name="Aurum Heights" part="plans" lead={lead} />)
    expect(screen.queryByTestId('brochure-download')).toBeNull()
    fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Asha' } })
    fireEvent.change(screen.getByLabelText('Mobile number'), { target: { value: '9876543210' } })
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: 'Show the floor plans' }))
    const link = await screen.findByTestId('brochure-download')
    expect(link.getAttribute('href')).toBe(profile.brochure.url)
    expect(link.textContent).toContain('24 pages')
    await waitFor(() => expect(submitInquiry).toHaveBeenCalled())
    expect((submitInquiry as jest.Mock).mock.calls[0][2].message).toBe(`Floor plans and brochure of ${lead.topic}`)
  })

  it("says what the brochure prints, with its page", () => {
    render(<ProjectProfile profile={profile as never} name="Aurum Heights" part="highlights" />)
    expect(screen.getByRole('heading', { name: "From the builder's brochure" })).toBeTruthy()
    expect(screen.getByText(/3 BHK: 1,336 to 1,400 sq ft carpet/)).toBeTruthy()
    expect(screen.getByText(/Infinity pool, Gym/)).toBeTruthy()
  })

  it('gives our project sheet after the form when we hold no brochure', async () => {
    const sheet = '/api/v1/public/register/sheet/aurum-heights.pdf'
    render(<ProjectProfile profile={{ ...profile, brochure: undefined } as never} name="Aurum Heights" part="plans" lead={{ ...lead, sheet }} />)
    expect(screen.queryByTestId('sheet-download')).toBeNull()
    fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Asha' } })
    fireEvent.change(screen.getByLabelText('Mobile number'), { target: { value: '9876543210' } })
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', { name: 'Show the floor plans' }))
    expect((await screen.findByTestId('sheet-download')).getAttribute('href')).toBe(sheet)
    expect(screen.queryByTestId('brochure-download')).toBeNull()
  })

  it('gives no sheet when we hold none of the builder\'s plans', async () => {
    // owner 2026-12-11: "without floor plans sheet makes no sense"
    const sheet = '/api/v1/public/register/sheet/aurum-heights.pdf'
    render(<ProjectProfile profile={{ ...profile, plans: [], brochure: undefined } as never} name="Aurum Heights" part="plans" lead={{ ...lead, sheet }} />)
    fireEvent.change(screen.getByLabelText('Your name'), { target: { value: 'Asha' } })
    fireEvent.change(screen.getByLabelText('Mobile number'), { target: { value: '9876543210' } })
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button'))
    await waitFor(() => expect(submitInquiry).toHaveBeenCalled())
    expect(screen.queryByTestId('sheet-download')).toBeNull()
  })
})
