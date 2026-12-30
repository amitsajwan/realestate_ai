/** A lead opened from any other screen is a pop-up over it, and closing it is that screen again (owner, 30 Dec 2026). */
import { act, fireEvent, render, screen, within } from '@testing-library/react'
import Link from 'next/link'
import React from 'react'
import { LeadPop } from '@/components/app/leads/LeadPop'
import { LEAD_CLOSED, noteScreenBehind, overScreen, withoutLead } from '@/lib/app/leadPop'
import { nav } from '@/test-utils/nav'

jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)
jest.mock('@/lib/app/client', () => ({ api: { getColumns: async () => [] }, errorMessage: (e: Error) => e.message, isFixtureMode: () => false }))
// the lead itself has tests of its own (lead-page, lead-detail)
jest.mock('@/components/app/LeadDetailView', () => ({
  LeadDetailView: ({ id, doing, top }: { id: string; doing: string | null; top: React.ReactNode }) => <div>{top}<h1>Lead {id}</h1><p>{doing ?? 'just open'}</p></div>,
}))

const at = (path: string, search = '') => ({ origin: 'http://localhost', pathname: path, search })
const panel = () => screen.queryByRole('region', { name: 'Open lead' })
/** A screen with a plain link to a lead, as Home, Act now and the rest draw them. */
const Screen = ({ href = '/studio/leads/L1' }: { href?: string }) => (
  <>
    {/* eslint-disable-next-line @next/next/no-html-link-for-pages */}
    <a href={href}>Sneha</a>
    <LeadPop />
  </>
)

beforeEach(() => {
  nav.reset('/studio')
  noteScreenBehind(false)
})

describe('where a lead link goes', () => {
  it('stays on the screen it was tapped on, keeping what that screen had in its address', () => {
    expect(overScreen('/studio/leads/L1', at('/studio'))).toBe('/studio?lead=L1')
    expect(overScreen('/studio/leads/L1?do=reply', at('/studio/act'))).toBe('/studio/act?lead=L1&do=reply')
    expect(overScreen('/studio/leads/L2', at('/studio/listings/a1/activity', '?tab=people&lead=L1&view=chat'))).toBe('/studio/listings/a1/activity?tab=people&lead=L2')
    expect(withoutLead(at('/studio/inbox', '?tab=all&lead=L1&view=chat'))).toBe('/studio/inbox?tab=all')
    expect(withoutLead(at('/studio', '?lead=L1&do=call'))).toBe('/studio')
  })

  it.each([
    ['Leads draws its own', '/studio/leads/L1', at('/studio/leads')],
    ['so does the Pipeline', '/studio/leads/L1', at('/studio/pipeline')],
    ['so does a lead opened from an alert', '/studio/leads/L2', at('/studio/leads/L1')],
    ['another team opens afresh', '/studio/leads/L1?team=t1', at('/studio')],
    ['not a lead', '/studio/leads?tab=all', at('/studio')],
    ['the phone’s dialler', 'tel:+919800000000', at('/studio')],
    ['another site', 'https://example.com/studio/leads/L1', at('/studio')],
  ])('is followed as it is: %s', (_why, href, here) => {
    expect(overScreen(href, here)).toBeNull()
  })
})

describe('the pop-up', () => {
  it('opens over the screen, and ✕ goes back to it', async () => {
    render(<Screen />)
    expect(panel()).toBeNull()
    expect(fireEvent.click(screen.getByRole('link', { name: 'Sneha' }))).toBe(false)   // the link itself does not navigate
    await act(async () => undefined)
    expect(nav.at).toBe('/studio?lead=L1')
    expect(within(panel()!).getByRole('heading', { name: 'Lead L1' })).toBeInTheDocument()
    fireEvent.click(within(panel()!).getByRole('button', { name: 'Close' }))
    expect(nav.router.back).toHaveBeenCalledTimes(1)
  })

  it('tells the screen under it to read again once it closes', async () => {
    const closed = jest.fn()
    window.addEventListener(LEAD_CLOSED, closed)
    render(<Screen href="/studio/leads/L1?do=call" />)
    fireEvent.click(screen.getByRole('link', { name: 'Sneha' }))
    await act(async () => undefined)
    expect(within(panel()!).getByText('call')).toBeInTheDocument()
    nav.go('/studio')   // the phone's Back
    expect(panel()).toBeNull()
    expect(closed).toHaveBeenCalledTimes(1)
    window.removeEventListener(LEAD_CLOSED, closed)
  })

  it('a next link is caught too, before it navigates', async () => {
    render(<><Link href="/studio/leads/L3">Asha</Link><LeadPop /></>)
    fireEvent.click(screen.getByRole('link', { name: 'Asha' }))
    await act(async () => undefined)
    expect(nav.router.push).toHaveBeenCalledTimes(1)
    expect(nav.at).toBe('/studio?lead=L3')
  })

  it('leaves a new tab a new tab', () => {
    render(<Screen />)
    fireEvent.click(screen.getByRole('link', { name: 'Sneha' }), { ctrlKey: true })
    expect(nav.router.push).not.toHaveBeenCalled()
  })

  it('on an address that arrived with the lead already open, closing drops it from the address', async () => {
    nav.reset('/studio/inbox?tab=all&lead=L1')
    render(<LeadPop />)
    await act(async () => undefined)
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(nav.router.back).not.toHaveBeenCalled()
    expect(nav.at).toBe('/studio/inbox?tab=all')
    expect(panel()).toBeNull()
  })
})
