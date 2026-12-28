// The information page about a coming launch MahaRERA has not registered (lib/site/launch.ts, docs/plan/launch-pages.md):
// it says what the developer announced and asks for nothing.
jest.mock('@/components/site/TrackingBeacon', () => () => null)
import React from 'react'
import { render, screen } from '@testing-library/react'
import LaunchInfoPage from '@/components/site/LaunchInfoPage'
import { godrejUk2 } from '@/lib/site/launch'
import { pickBuilderProjects } from '@/lib/site/launchLists'
import type { RegisterListItem } from '@/lib/site/register'

const item = (slug: string, more: Partial<RegisterListItem> = {}): RegisterListItem => ({
  slug, regno: 'P-' + slug, name: slug.toUpperCase(), area: 'upper_kharadi', place: 'upper_kharadi', completion_now: '2030-01-31',
  listed_or_updated: null, indexable: true, units_total: 100, units_booked: 10, homes: [{ bhk: '2 BHK', from_inr: 9000000 }], ...more,
})
const PROJECTS = [item('godrej-other', { registrations: 3, possession_to: '2031-06-30' })]

describe('the builder projects it names', () => {
  it('are those in the launch places, nearest first, leaving out finished, sold-out and other builders', () => {
    const all = [item('far', { area: null, place: 'baner' }), item('close', { area: null, place: 'mundhwa' }), item('here'),
      item('gone', { active: false }), item('full', { units_booked: 100 }), item('another')]
    const mine = new Set(['far', 'close', 'here', 'gone', 'full'])
    expect(pickBuilderProjects(all, mine, godrejUk2().near).map((p) => p.slug)).toEqual(['here', 'close'])
  })
})

describe('the information page before registration', () => {
  const schools = { schools: [{ name: 'A School', board: 'CBSE' as const, km: 0.8 }], total_within_km: { km: 3, count: 1, by_board: {} },
    sources: [{ name: 'CBSE list', read_on: '2026-11-28' }], updated: '2026-12-28' }
  const commute = { rows: [{ hub: 'An IT Park', km: 4, am: [11, 18] as [number, number], pm: [13, 13] as [number, number] }],
    sources: [{ name: 'Google Maps', read_on: '2026-11-28' }], updated: '2026-11-28' }

  it('asks for nothing and links to no page that takes an enquiry', () => {
    const { container } = render(<LaunchInfoPage launch={godrejUk2()} projects={PROJECTS} schools={schools} commute={commute} />)
    expect(container.querySelector('form, input, textarea, select, button, img')).toBeNull()
    const links = [...container.querySelectorAll('a')].map((a) => a.getAttribute('href') || '')
    expect(links.filter((h) => /wa\.me|^tel:|enquir|\/pune\/|\/projects|\/builders/.test(h))).toEqual([])
    expect(container.textContent).not.toMatch(/₹|price|floor plan|carpet|notify/i)
  })

  // owner, 2026-12-28: "godrej builder logo". Small, on the list of its registered projects, as project pages show it
  it('shows the builder logo beside its list of projects only, and no other picture', () => {
    const logo = { url: '/uploads/builder_logos/godrej-properties.png', width: 480, height: 99, tone: 'dark' as const, site: 'godrejproperties.com' }
    const { container } = render(<LaunchInfoPage launch={godrejUk2()} projects={PROJECTS} logo={logo} schools={schools} commute={commute} />)
    const pictures = [...container.querySelectorAll('img')]
    expect(pictures.map((i) => i.getAttribute('alt'))).toEqual(['Godrej logo'])
    expect(pictures[0].closest('section')?.getAttribute('aria-labelledby')).toBe('registered-title')
    expect(screen.getByText(/This is not Godrej Properties' website/)).toBeTruthy()
  })

  it('says it is not registered and not the builder\'s site, and gives each project its MahaRERA number', () => {
    render(<LaunchInfoPage launch={godrejUk2()} projects={PROJECTS} schools={schools} commute={commute} />)
    expect(screen.getByText('Not yet registered on MahaRERA (searched 28 Dec 2026)')).toBeTruthy()
    expect(screen.getByText(/This is not Godrej Properties' website/)).toBeTruthy()
    expect(screen.getByText('MahaRERA P-godrej-other + 2 more')).toBeTruthy()
    expect(screen.getByText('4 km · 11 to 18 min at 9 am · 13 min back at 6 pm')).toBeTruthy()
  })

  // Godrej announced two parcels in June 2025 and named a project for neither
  it('places it in Upper Kharadi and gives both announced land purchases with their sources', () => {
    render(<LaunchInfoPage launch={godrejUk2()} projects={PROJECTS} schools={schools} commute={commute} />)
    expect(screen.getByText('Upper Kharadi, Pune')).toBeTruthy()
    expect(screen.getByText(/about 14 acres .* about 16 acres .* Neither announcement names a project\./)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Business Standard, 2 June 2025' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Business Standard, 17 June 2025' })).toBeTruthy()
  })
})
