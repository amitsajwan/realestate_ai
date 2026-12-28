/** @jest-environment jsdom */
// The one section for projects MahaRERA has not registered (app/upcoming): grouped by area with counts, and it asks for nothing.
import React from 'react'
import { render, screen, within } from '@testing-library/react'
import UpcomingProjectsPage from '@/app/upcoming/page'
import UpcomingProjectPage from '@/app/upcoming/[slug]/page'
import { upcomingByArea } from '@/lib/site/upcoming'
import type { UpcomingBrief, UpcomingProject } from '@/lib/site/hubs'

const u = (slug: string, area_name: string): UpcomingBrief => ({
  slug, name: slug, builder: 'A builder', logo: '', area: area_name, area_name, area_slug: area_name.toLowerCase().replace(/ /g, '-'), note: '',
})
const BRIEFS = [u('two', 'Wagholi'), u('one', 'Wagholi'), u('vj', 'Upper Kharadi')]
const PROJECT = {
  ...u('one', 'Wagholi'), address: '', summary: 'Announced by the builder.', facts: [], homes: [], highlights: [], amenities: [],
  nearby: [], pictures: [], sources: [{ name: "Builder's site", url: '', read_on: '2026-10-23' }], builder_projects: [], registered: false,
} as unknown as UpcomingProject

jest.mock('@/lib/site/hubs', () => ({
  getUpcomingBriefs: jest.fn(async () => BRIEFS),
  getUpcoming: jest.fn(async () => PROJECT),
  getActive: jest.fn(async () => []),
}))
// the shell is checked for what it leaves out in marketing-shell below; here it only has to be asked for an information page
const shell = jest.fn()
jest.mock('@/components/marketing/MarketingShell', () => ({
  __esModule: true,
  default: (p: { children: React.ReactNode; infoOnly?: boolean }) => { shell(p.infoOnly); return <div>{p.children}</div> },
}))

test('groups every unregistered project by area, with the Godrej information page under Upper Kharadi', () => {
  const areas = upcomingByArea(BRIEFS)
  expect(areas.map((a) => [a.name, a.items.map((i) => i.path)])).toEqual([
    ['Upper Kharadi', ['/godrej-upper-kharadi', '/upcoming/vj']],
    ['Wagholi', ['/upcoming/one', '/upcoming/two']],
  ])
})

test('the section shows each area with its count and asks for nothing', async () => {
  const { container } = render(await UpcomingProjectsPage())
  expect(screen.getByRole('heading', { name: 'Wagholi (2)' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Upper Kharadi (2)' })).toBeInTheDocument()
  expect(shell).toHaveBeenLastCalledWith(true)
  expect(container.querySelector('form, input, button')).toBeNull()
  expect(container).not.toHaveTextContent(/₹|tell me|enquire/i)
  for (const a of within(container).getAllByRole('link')) expect(a.getAttribute('href')).not.toMatch(/enquire|wa\.me|^tel:/)
})

test('a project page asks for nothing either: no form, button or promise to message', async () => {
  const { container } = render(await UpcomingProjectPage({ params: Promise.resolve({ slug: 'one' }) }))
  expect(shell).toHaveBeenLastCalledWith(true)
  expect(screen.getByTestId('upcoming-warning')).toHaveTextContent('We take no enquiries for it')
  expect(container.querySelector('form, input, button')).toBeNull()
  expect(container).not.toHaveTextContent(/tell me|we will tell you|we message you/i)
})
