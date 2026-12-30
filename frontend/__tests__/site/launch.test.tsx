// A new launch's own domain (lib/site/launch.ts, docs/plan/launch-pages.md): nothing is served until MahaRERA has registered
// the project, and what the page says of it comes from that registration.
jest.mock('next/server', () => ({
  NextResponse: {
    next: () => ['next'],
    rewrite: (u: URL) => ['rewrite', u.pathname + u.search],
    redirect: (u: URL, status: number) => ['redirect', u.pathname + u.search, status],
  },
}))
jest.mock('next/navigation', () => ({ usePathname: () => '/', redirect: jest.fn(), notFound: () => { throw new Error('NOT_FOUND') } }))
jest.mock('@/components/site/TrackingBeacon', () => () => null)
import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import type { NextRequest } from 'next/server'
import { route } from '@/proxy'
import LaunchPage, { registrationFacts } from '@/components/site/LaunchPage'
import LaunchInfoPage from '@/components/site/LaunchInfoPage'
import { generateMetadata } from '@/app/godrej-upper-kharadi/page'
import LaunchSite, { areaSrc, googleSrc } from '@/components/site/LaunchSite'
import LaunchCost, { monthlyPayment } from '@/components/site/LaunchCost'
import { areaOnly, briefFor, godrejUk2, isLive, launchForHost } from '@/lib/site/launch'
import type { RegisterListItem, RegisterProject } from '@/lib/site/register'
import { pickLaunchLists } from '@/lib/site/launchLists'
import type { ProfileBlock } from '@/lib/site/research'

const LIVE = godrejUk2({ LAUNCH_UK2_PROJECT: 'godrej-new-kharadi', LAUNCH_UK2_HOSTS: 'uk2.example, Second.example' })

const PROJECT = {
  slug: 'godrej-new-kharadi', name: 'GODREJ NEW', marketed_name: 'Godrej New Kharadi', regno: 'PR1260000000000',
  promoter: 'Some Housing LLP', completion_now: '2033-03-31', units_total: 900, units_booked: null, maharera_url: null,
} as unknown as RegisterProject

const item = (slug: string, more: Partial<RegisterListItem> = {}): RegisterListItem => ({
  slug, regno: 'P-' + slug, name: slug.toUpperCase(), area: 'upper_kharadi', place: 'upper_kharadi', completion_now: '2030-01-31',
  listed_or_updated: null, indexable: true, units_total: 100, units_booked: 10, homes: [{ bhk: '2 BHK', from_inr: 9000000 }], ...more,
})
const NONE = { builder: [], nearby: [] }
const LISTS = { builder: [item('godrej-other', { registrations: 3, possession_to: '2031-06-30' })], nearby: [item('near-one')] }

const go = (url: string, host: string) => route({ nextUrl: new URL(url), headers: new Headers({ host }) } as unknown as NextRequest)

afterEach(() => {
  delete process.env.LAUNCH_UK2_PROJECT
  delete process.env.LAUNCH_UK2_HOSTS
})

describe('when a launch is served', () => {
  it('is not live until a registered project is named, whatever the domains', () => {
    expect(godrejUk2({}).hosts).toEqual(['godrejuk2kharadi.in', 'godrejuk2.in'])
    expect(isLive(godrejUk2({}))).toBe(false)
    expect(isLive(godrejUk2({ LAUNCH_UK2_HOSTS: 'uk2.example' }))).toBe(false)
    expect(isLive({ ...godrejUk2({ LAUNCH_UK2_PROJECT: 'x' }), hosts: [] })).toBe(false)
    expect(isLive(LIVE)).toBe(true)
  })

  it('answers for its domains with or without www, registered or not, and for no other host', () => {
    expect(launchForHost('uk2.example', [LIVE])).toBe(LIVE)
    expect(launchForHost('www.second.example:443', [LIVE])).toBe(LIVE)
    expect(launchForHost('avasetu.in', [LIVE])).toBeNull()
    expect(launchForHost('www.godrejuk2kharadi.in', [godrejUk2({})])?.info.path).toBe('/godrej-upper-kharadi')
    expect(launchForHost('avasetu.in', [godrejUk2({})])).toBeNull()
  })

  it('shows its one page at the front of its domain and sends every other address there', async () => {
    process.env.LAUNCH_UK2_PROJECT = 'godrej-new-kharadi'
    process.env.LAUNCH_UK2_HOSTS = 'uk2.example'
    expect(await go('https://uk2.example/?utm_source=google', 'uk2.example')).toEqual(['rewrite', '/launch/godrej-upper-kharadi?utm_source=google'])
    expect(await go('https://uk2.example/pune/kharadi', 'uk2.example')).toEqual(['redirect', '/', 307])
    expect(await go('https://uk2.example/privacy', 'uk2.example')).toEqual(['next'])
  })

  // owner, 2026-12-30: "I want it 200 not 302". The domains serve the information page themselves, never the lead form
  it('before registration, serves the information page itself at the front of each domain', async () => {
    for (const host of ['godrejuk2.in', 'www.godrejuk2.in', 'godrejuk2kharadi.in', 'www.godrejuk2kharadi.in']) {
      expect(await go(`https://${host}/`, host)).toEqual(['rewrite', '/godrej-upper-kharadi'])
    }
    expect(await go('https://godrejuk2.in/launch/godrej-upper-kharadi', 'godrejuk2.in')).toEqual(['redirect', '/', 307])
    expect(await go('https://godrejuk2.in/godrej-upper-kharadi', 'godrejuk2.in')).toEqual(['redirect', '/', 307])
    expect(await go('https://godrejuk2.in/privacy', 'godrejuk2.in')).toEqual(['next'])
  })
})

describe('what the page says', () => {
  it('takes the project figures from the registration, and names the agent with their number', () => {
    render(<LaunchPage launch={LIVE} project={PROJECT} lists={LISTS} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Godrej New Kharadi')
    expect(screen.getAllByText(/PR1260000000000/).length).toBeGreaterThan(0)
    expect(screen.getByText('31 Mar 2033')).toBeTruthy()
    expect(screen.getAllByText(/A031262502865/).length).toBeGreaterThan(0)
    expect(screen.getByText(/not the website of\s+Godrej Properties/i)).toBeTruthy()
    expect(screen.queryByText(/Preview, not published/)).toBeNull()
    expect(document.body.textContent).not.toMatch(/₹/)
  })

  it('opts out of the old phone styles, which paint headings dark and unpicked buttons white', () => {
    const { container } = render(<LaunchPage launch={LIVE} project={PROJECT} lists={LISTS} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect((container.firstElementChild as HTMLElement).dataset.surface).toBe('v2')
  })

  it('in a preview says it is unpublished and guesses no figure', () => {
    render(<LaunchPage launch={godrejUk2({ LAUNCH_UK2_PREVIEW: '1' })} project={null} lists={NONE} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect(screen.getByRole('status').textContent).toMatch(/not published/)
    expect(registrationFacts(null).every(([, value]) => value === 'Shown once registered')).toBe(true)
  })
})

describe('what sellers\' sites say of it', () => {
  it('is shown in a preview with its sources, and never to the public until the builder confirms it', () => {
    const { container, unmount } = render(<LaunchPage launch={godrejUk2({})} project={null} lists={NONE} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect(container.textContent).toMatch(/3 BHK and 4\.5 BHK from ₹2\.35 Cr/)
    expect(screen.getByRole('link', { name: 'HomeBazaar' })).toBeTruthy()
    unmount()
    render(<LaunchPage launch={LIVE} project={PROJECT} lists={NONE} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect(document.body.textContent).not.toMatch(/₹|forest|14 to 16 acres/)
    expect(briefFor({ ...LIVE, brief: { ...LIVE.brief, confirmed: 'Godrej sales, 2027-01-05' } }, true)).not.toBeNull()
  })

  it('gives the cost with taxes, and says so when a price may already hold them', () => {
    render(<LaunchCost homes={[{ label: '3 BHK', sqft: 1163, from_inr: 23500000, all_in: null }]} />)
    const box = screen.getByTestId('launch-cost').textContent
    expect(box).toMatch(/Total with taxes₹2\.63 Cr/)      // 2.35 Cr + 5% GST + 7% stamp duty + 30,000
    expect(box).toMatch(/If they are, the total is ₹2\.35 Cr/)
  })

  it('works out the monthly payment on the reducing balance', () => {
    expect(Math.round(monthlyPayment(1e7, 8.5, 20))).toBe(86782)
    expect(monthlyPayment(1200000, 0, 10)).toBe(10000)
  })
})

describe('where it is', () => {
  const { site } = godrejUk2({})
  it('shows the newest picture first, another year on a tap, and calls the pin the sales office', () => {
    const { container } = render(<LaunchSite site={site} name="Godrej UK2" />)
    expect(container.querySelector('img')!.getAttribute('src')).toContain('/12718/17/')
    fireEvent.click(screen.getByRole('button', { name: 'Nov 2022' }))
    expect(container.querySelector('img')!.getAttribute('src')).toContain('/39767/17/')
    expect(screen.getByText(/The pin is the sales office, not the edge of the project's land/)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Directions in Google Maps' }).getAttribute('href')).toBe(site.mapsUrl)
  })

  it('loads no map frame before a tap, and Google\'s own when there is a key', () => {
    const { container } = render(<LaunchSite site={site} name="Godrej UK2" />)
    expect(container.querySelector('iframe')).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Tap to open the map' }))
    expect(container.querySelector('iframe')).toBeTruthy()
    expect(googleSrc(site.lat, site.lon, 'satellite', 'k')).toBe('https://www.google.com/maps/embed/v1/place?key=k&q=18.562738,73.963484&zoom=17&maptype=satellite')
  })
})

describe('the ways to express interest', () => {
  it('offers the form, WhatsApp and a call, and says whose page it is before any of them', () => {
    const { container } = render(<LaunchPage launch={LIVE} project={PROJECT} lists={NONE} whatsappDigits={null} siteUrl="https://avasetu.in"
      whatsappUrl="https://wa.me/910000000000" callUrl="tel:+910000000000" />)
    expect(screen.getByRole('button', { name: 'Express interest', pressed: true })).toBeTruthy()
    const wa = container.querySelector('a[href^="https://wa.me/"]')
    expect(decodeURIComponent(wa!.getAttribute('href')!)).toContain('(page godrej-new-kharadi)')
    expect(container.querySelector('a[href^="tel:"]')).toBeTruthy()
    const text = container.textContent || ''
    expect(text.indexOf("not Godrej Properties' website")).toBeLessThan(text.indexOf('Express interest'))
  })

  it('draws no WhatsApp or call button without a number', () => {
    const { container } = render(<LaunchPage launch={LIVE} project={PROJECT} lists={NONE} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect(container.querySelector('a[href*="wa.me"], a[href^="tel:"]')).toBeNull()
  })

  it('has no preview on the production server: the page takes enquiries', () => {
    expect(godrejUk2({ LAUNCH_UK2_PREVIEW: '1', NODE_ENV: 'production' }).preview).toBe(false)
    expect(godrejUk2({ LAUNCH_UK2_PREVIEW: '1' }).preview).toBe(true)
  })
})

describe('the other projects it names', () => {
  const all = [item('godrej-new-kharadi'), item('far', { area: null, place: 'baner' }), item('close', { area: null, place: 'mundhwa' }),
    item('gone', { active: false }), item('full', { units_booked: 100 }), item('small', { units_total: 20 }), item('big', { units_total: 900 }),
    item('elsewhere', { area: 'wakad' }), item('offices', { homes: [{ bhk: 'All homes', from_inr: 4500000 }] })]

  it('lists the builder by closeness and the area by size, leaving out the launch, finished, sold-out and non-flat projects', () => {
    const got = pickLaunchLists(all, new Set(['godrej-new-kharadi', 'far', 'close', 'gone', 'full']), LIVE)
    expect(got.builder.map((p) => p.slug)).toEqual(['close', 'far'])
    expect(got.nearby.map((p) => p.slug)).toEqual(['big', 'small'])
  })

  it('gives each its MahaRERA number, and keeps the line that this is not the builder\'s site', () => {
    render(<LaunchPage launch={LIVE} project={PROJECT} lists={LISTS} whatsappDigits={null} siteUrl="https://avasetu.in" />)
    expect(screen.getByText('MahaRERA P-godrej-other + 2 more')).toBeTruthy()
    expect(screen.getByText('MahaRERA P-near-one')).toBeTruthy()
    expect(screen.getByText(/This is not Godrej Properties' website/)).toBeTruthy()
    // the area's own pictures only: no builder logo, and no other project's render
    const pictures = [...document.querySelectorAll('img')].map((i) => i.getAttribute('src') || '')
    expect(pictures.filter((src) => !/^\/area\/|^https:\/\/wayback\.maptiles\.arcgis\.com\//.test(src))).toEqual([])
  })
})

describe('the information page before registration', () => {
  const schools = { schools: [{ name: 'A School', board: 'CBSE' as const, km: 0.8 }], total_within_km: { km: 3, count: 1, by_board: {} },
    sources: [{ name: 'CBSE list', read_on: '2026-11-28' }], updated: '2026-12-28' }
  const commute = { rows: [{ hub: 'An IT Park', km: 4, am: [11, 18] as [number, number], pm: [13, 13] as [number, number] }],
    sources: [{ name: 'Google Maps', read_on: '2026-11-28' }], updated: '2026-11-28' }

  it('asks for nothing itself', () => {
    const { container } = render(<LaunchInfoPage launch={godrejUk2({})} lists={LISTS} siteUrl="https://avasetu.in" schools={schools} commute={commute} />)
    expect(container.querySelector('form, input, textarea, select')).toBeNull()
    // the only buttons change the picture or open the map
    expect([...container.querySelectorAll('button')].filter((b) => !b.closest('[data-testid="launch-site"]'))).toEqual([])
    expect(screen.queryByText(/Directions/)).toBeNull()
    const links = [...container.querySelectorAll('a')].map((a) => a.getAttribute('href') || '')
    expect(links.filter((h) => /wa\.me|maps\.app|^tel:|enquir/.test(h))).toEqual([])
    expect(container.textContent).not.toMatch(/₹|price|floor plan|notify|express|book a site visit/i)
  })

  // owner, 2026-12-30: "we make this page which can derive no issues from maharera or builder"
  it('shows no builder logo, sends nobody to the sales office, and says whose page it is not', () => {
    const logo = { url: '/uploads/builder_logos/godrej-properties.png', width: 480, height: 99, tone: 'dark' as const, site: 'godrejproperties.com' }
    const { container } = render(<LaunchInfoPage launch={godrejUk2({})} lists={{ ...LISTS, logo }} siteUrl="https://avasetu.in" schools={schools} commute={commute} />)
    const pictures = [...container.querySelectorAll('img')].filter((i) => !i.closest('[data-testid="launch-site"]'))
    expect(pictures.map((i) => i.getAttribute('src'))).toEqual(['/area/kharadi-skyline.jpg'])
    expect(container.innerHTML).not.toMatch(/experience centre|sales office|plus code/i)
    // nor in the source: the map's part is handed no office to carry
    expect(JSON.stringify(areaOnly(godrejUk2({}).site))).not.toMatch(/experience centre|HX77|maps\.app/i)
    fireEvent.click(screen.getByRole('button', { name: 'Tap to open the map' }))
    expect(container.querySelector('iframe')!.getAttribute('src')).not.toMatch(/marker|place/)
    expect(areaSrc(1, 2, 'roadmap', 'k')).toBe('https://www.google.com/maps/embed/v1/view?key=k&center=1,2&zoom=14&maptype=roadmap')
    expect(screen.getByText(/Not Godrej Properties' website/).closest('header')).toBeTruthy()
    expect(screen.getByText(/not run, approved or paid for by Godrej Properties/).closest('footer')).toBeTruthy()
    expect(screen.getByText(/not an advertisement, an\s+offer or an invitation to book/)).toBeTruthy()
  })

  // owner, 2026-12-30: "lets not sell it yet", "as per guidelines"
  it('gives none of the homes, sizes or amenities sellers describe, and says nobody should pay for it yet', () => {
    const launch = godrejUk2({})
    const { container } = render(<LaunchInfoPage launch={launch} lists={LISTS} siteUrl="https://avasetu.in" schools={schools} commute={commute} />)
    const text = container.textContent || ''
    // the project cards below say nothing of this one
    for (const said of [...launch.brief.homes.map((h) => h.sqft!.toLocaleString('en-IN')), ...launch.brief.features.map((f) => f.name), 'BHK', 'sq ft']) expect(text).not.toContain(said)
    expect(text).not.toMatch(/seller|godrejshomes|homebazaar/i)
    expect(screen.getByRole('heading', { name: 'Not known yet' })).toBeTruthy()
    expect(screen.getByText(/Do not pay anyone a token or a booking amount/)).toBeTruthy()
    expect(`${generateMetadata().title} ${generateMetadata().description}`).not.toMatch(/BHK|sizes/)
  })

  it('tells of the area as measured, and names no source that names the register', () => {
    const base = { sources: [{ name: 'MahaRERA project register', read_on: '2026-12-26' }], updated: '2026-12-26' }
    const near = (kind: string, name: string, km: number) => ({ kind, name, km })
    const { container } = render(<LaunchInfoPage launch={godrejUk2({})} lists={NONE} siteUrl="https://avasetu.in" schools={null} commute={null}
      profile={{ ...base, home_mix: [], finished_by_year: [], lines: [], nearby: [near('office', 'Far Offices', 6), near('office', 'Near Offices', 2), near('office', 'Mid Offices', 5), near('hospital', 'A Hospital', 3.8)] } as unknown as ProfileBlock}
      beingBuilt={{ ...base, within_km: 2, projects: 46, homes: 20535, due_from: 2026, due_to: 2033, biggest: [] }} />)
    expect(container.textContent).toMatch(/46 projects with 20,535 homes are being built in\s+and around Upper Kharadi, due from 2026 to 2033/)
    expect(screen.getByText('Near Offices')).toBeTruthy()
    expect(screen.queryByText('Far Offices')).toBeNull()   // two of a kind
    expect(container.textContent).not.toMatch(/rera|registr/i)
  })

  // owner, 2026-12-30: "yes we need it index"
  // owner, 2026-12-30: "We will index actual domain and not avasetu one so they don't fight"
  it('is open to search under the launch\'s main domain, and says in the result that it is not launched', () => {
    const meta = generateMetadata()
    expect(meta.robots).toBeUndefined()
    expect(meta.alternates?.canonical).toBe('https://godrejuk2kharadi.in/')
    expect(meta.title).toContain('Godrej UK2')
    expect(meta.description).toContain('not launched yet')
    expect(`${meta.title} ${meta.description} ${meta.applicationName}`).not.toMatch(/avasetu|rera/i)
    // the tab's icon is not the site's own mark
    expect(meta.icons).toEqual({ icon: '/launch-icon.svg' })
  })

  // owner, 2026-12-30: "link godrej other launches and link with avasetu", after "information purpose only, not launch yet"
  it('says it is for information and not the developer\'s own, and links the registered projects to Avasetu', () => {
    const { container } = render(<LaunchInfoPage launch={godrejUk2({})} lists={LISTS} siteUrl="https://avasetu.in" schools={schools} commute={commute} />)
    expect(screen.getByText('For information only. Not launched yet. We will keep you updated.')).toBeTruthy()
    expect(screen.getByText(/Not the developer's own website/).closest('footer')).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Avasetu' }).getAttribute('href')).toBe('https://avasetu.in')
    // whole addresses: on the launch's own domain a bare path comes back to this page
    const links = [...container.querySelectorAll('#projects a')].map((a) => a.getAttribute('href') || '')
    expect(links).toHaveLength(4)
    expect(links.every((h) => h.startsWith('https://avasetu.in/'))).toBe(true)
    expect(links).toContain('https://avasetu.in/builders/godrej-properties')
    expect(links).toContain('https://avasetu.in/pune/upper-kharadi')
    // each with its number, and none given to this project
    expect(screen.getByText('MahaRERA P-godrej-other + 2 more')).toBeTruthy()
    expect(screen.getByText('MahaRERA P-near-one')).toBeTruthy()
    expect(screen.getByText(/Godrej UK2 is not one of them/)).toBeTruthy()
    expect(screen.getByText('11 to 18 min, 4 km')).toBeTruthy()
  })

  // Godrej announced two parcels in June 2025 and named a project for neither
  it('places it in Upper Kharadi and gives both announced land purchases with their sources', () => {
    render(<LaunchInfoPage launch={godrejUk2({})} lists={LISTS} siteUrl="https://avasetu.in" schools={schools} commute={commute} />)
    expect(screen.getByText('Upper Kharadi, Pune')).toBeTruthy()
    expect(screen.getByText(/about 14 acres .* about 16 acres .* Neither announcement names a project\./)).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Business Standard, 2 June 2025' })).toBeTruthy()
    expect(screen.getByRole('link', { name: 'Business Standard, 17 June 2025' })).toBeTruthy()
  })
})
