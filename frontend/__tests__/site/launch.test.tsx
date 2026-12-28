// A new launch's own domain (lib/site/launch.ts, docs/plan/launch-pages.md): nothing is served until MahaRERA has registered
// the project, and what the page says of it comes from that registration.
jest.mock('next/server', () => ({
  NextResponse: {
    next: () => ['next'],
    rewrite: (u: URL) => ['rewrite', u.pathname + u.search],
    redirect: (u: URL, status: number) => ['redirect', u.pathname + u.search, status],
  },
}))
jest.mock('next/navigation', () => ({ usePathname: () => '/', notFound: () => { throw new Error('NOT_FOUND') } }))
jest.mock('@/components/site/TrackingBeacon', () => () => null)
import React from 'react'
import { render, screen } from '@testing-library/react'
import type { NextRequest } from 'next/server'
import { route } from '@/proxy'
import LaunchPage, { registrationFacts } from '@/components/site/LaunchPage'
import { godrejUk2, isLive, launchForHost } from '@/lib/site/launch'
import type { RegisterProject } from '@/lib/site/register'

const LIVE = godrejUk2({ LAUNCH_UK2_PROJECT: 'godrej-new-kharadi', LAUNCH_UK2_HOSTS: 'uk2.example, Second.example' })

const PROJECT = {
  slug: 'godrej-new-kharadi', name: 'GODREJ NEW', marketed_name: 'Godrej New Kharadi', regno: 'PR1260000000000',
  promoter: 'Some Housing LLP', completion_now: '2033-03-31', units_total: 900, units_booked: null, maharera_url: null,
} as unknown as RegisterProject

const go = (url: string, host: string) => route({ nextUrl: new URL(url), headers: new Headers({ host }) } as unknown as NextRequest)

afterEach(() => {
  delete process.env.LAUNCH_UK2_PROJECT
  delete process.env.LAUNCH_UK2_HOSTS
})

describe('when a launch is served', () => {
  it('is not live until a registered project is named, whatever the domains', () => {
    expect(godrejUk2({}).hosts).toEqual(['godrejuk2.in', 'godrejuk2kharadi.in'])
    expect(isLive(godrejUk2({}))).toBe(false)
    expect(isLive(godrejUk2({ LAUNCH_UK2_HOSTS: 'uk2.example' }))).toBe(false)
    expect(isLive({ ...godrejUk2({ LAUNCH_UK2_PROJECT: 'x' }), hosts: [] })).toBe(false)
    expect(isLive(LIVE)).toBe(true)
  })

  it('answers for its domains with or without www, and for no other host', () => {
    expect(launchForHost('uk2.example', [LIVE])).toBe(LIVE)
    expect(launchForHost('www.second.example:443', [LIVE])).toBe(LIVE)
    expect(launchForHost('avasetu.in', [LIVE])).toBeNull()
    expect(launchForHost('uk2.example', [godrejUk2({ LAUNCH_UK2_HOSTS: 'uk2.example' })])).toBeNull()
  })

  it('shows its one page at the front of its domain and sends every other address there', async () => {
    process.env.LAUNCH_UK2_PROJECT = 'godrej-new-kharadi'
    process.env.LAUNCH_UK2_HOSTS = 'uk2.example'
    expect(await go('https://uk2.example/?utm_source=google', 'uk2.example')).toEqual(['rewrite', '/launch/godrej-upper-kharadi?utm_source=google'])
    expect(await go('https://uk2.example/pune/kharadi', 'uk2.example')).toEqual(['redirect', '/', 307])
    expect(await go('https://uk2.example/privacy', 'uk2.example')).toEqual(['next'])
  })

  it('leaves the domain alone while the project is not registered', async () => {
    process.env.LAUNCH_UK2_HOSTS = 'uk2.example'
    expect(await go('https://uk2.example/', 'uk2.example')).toEqual(['next'])
  })
})

describe('what the page says', () => {
  it('takes the project figures from the registration, and names the agent with their number', () => {
    render(<LaunchPage launch={LIVE} project={PROJECT} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Godrej New Kharadi')
    expect(screen.getAllByText(/PR1260000000000/).length).toBeGreaterThan(0)
    expect(screen.getByText('31 Mar 2033')).toBeTruthy()
    expect(screen.getAllByText(/A031262502865/).length).toBeGreaterThan(0)
    expect(screen.getByText(/not the website of\s+Godrej Properties/i)).toBeTruthy()
    expect(screen.queryByText(/Preview, not published/)).toBeNull()
    expect(document.body.textContent).not.toMatch(/₹/)
  })

  it('opts out of the old phone styles, which paint headings dark and unpicked buttons white', () => {
    const { container } = render(<LaunchPage launch={LIVE} project={PROJECT} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect((container.firstElementChild as HTMLElement).dataset.surface).toBe('v2')
  })

  it('in a preview says it is unpublished and guesses no figure', () => {
    render(<LaunchPage launch={godrejUk2({ LAUNCH_UK2_PREVIEW: '1' })} project={null} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect(screen.getByRole('status').textContent).toMatch(/not published/)
    expect(registrationFacts(null).every(([, value]) => value === 'Shown once registered')).toBe(true)
  })
})
