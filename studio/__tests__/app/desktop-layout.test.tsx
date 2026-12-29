import { render, screen, within } from '@testing-library/react'
import React from 'react'
import { AppShell, pageWidth } from '@/components/app/AppShell'
import { SplitView } from '@/components/app/SplitView'

jest.mock('next/navigation', () => ({ usePathname: () => '/studio/leads/abc' }))
jest.mock('@/lib/app/client', () => ({ isFixtureMode: () => false, api: { listLeads: async () => [] } }))
jest.mock('@/components/app/agents/useIsOwner', () => ({ useIsOwner: () => true, useOwnerState: () => 'owner', useRole: () => 'admin', useChair: () => null, useNoChair: () => null }))
jest.mock('@/lib/app/content', () => ({ contentApi: { getUpcoming: async () => [] } }))
jest.mock('@/lib/app/newsroom', () => ({ newsroomApi: { getStatus: async () => ({ enabled: true, counts: { pending_review: 0 } }) } }))
jest.mock('@/lib/app/inbox', () => ({ inboxApi: { threads: async () => [] } }))

test('a computer gets each screen at its width: lists wide, dashboards medium, the rest a narrow column', () => {
  expect(pageWidth('/studio/leads/abc')).toContain('lg:max-w-[1440px]')
  expect(pageWidth('/studio/inbox')).toContain('lg:max-w-[1440px]')
  expect(pageWidth('/studio/lead-board')).toContain('lg:max-w-[1440px]')
  for (const p of ['/studio', '/studio/dashboard']) expect(pageWidth(p)).toContain('lg:max-w-[1440px]')
  expect(pageWidth('/studio/admin')).toContain('lg:max-w-5xl')
  expect(pageWidth('/studio/listings')).toBe('max-w-md lg:max-w-xl')
  expect(pageWidth('/studio/leadsx')).toBe('max-w-md lg:max-w-xl')
  for (const p of ['/studio', '/studio/leads', '/studio/listings']) expect(pageWidth(p).startsWith('max-w-md')).toBe(true)   // a phone column
})

test('the computer sidebar lists every place, the lead board too, and marks the open one', async () => {
  render(<AppShell><p>x</p></AppShell>)
  const side = within(screen.getByRole('navigation', { name: 'All sections' }))
  // hidden: the places used less often wait folded under their group
  const hrefs = side.getAllByRole('link', { hidden: true }).map((l) => l.getAttribute('href'))
  expect(hrefs).toEqual(expect.arrayContaining(['/studio', '/studio/inbox', '/studio/leads', '/studio/lead-board', '/studio/newsroom', '/studio/seo', '/studio/admin']))
  expect(side.getByRole('link', { name: /^Leads/ })).toHaveAttribute('aria-current', 'page')
  expect(side.getByRole('link', { name: /Lead board/, hidden: true })).not.toHaveAttribute('aria-current')
  await screen.findByText('x')
})

test('a split view shows the list and an empty note until an item is open; with one open a phone shows only the item', () => {
  const { rerender, container } = render(<SplitView list={<p>the list</p>} open={false} empty="Pick a lead">item</SplitView>)
  expect(screen.getByText('the list').parentElement!.className).not.toContain('hidden')
  expect(screen.getByText('Pick a lead')).toBeInTheDocument()
  expect(screen.queryByText('item')).toBeNull()
  rerender(<SplitView list={<p>the list</p>} open empty="Pick a lead">item</SplitView>)
  expect(screen.getByText('the list').parentElement!.className).toContain('hidden lg:block')
  expect(screen.getByText('item')).toBeInTheDocument()
  expect(container.textContent).not.toContain('Pick a lead')
})
