import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { AddBuyerSheet, newLeadFrom } from '@/components/app/AddBuyerSheet'
import { LeadsWorkspace } from '@/components/app/leads/LeadsWorkspace'
import { createFixtureApi } from '@/lib/app/fixtures'
import { cameFromLine, channelLabel } from '@/lib/app/leads'
import type { AppApi } from '@/lib/app/types'
import { nav } from '@/test-utils/nav'

let fx: AppApi
const addLead = jest.fn()
jest.mock('@/lib/app/client', () => ({
  api: {
    listListings: () => fx.listListings(),
    listLeads: (...a: unknown[]) => (fx.listLeads as (...x: unknown[]) => unknown)(...a),
    getPipeline: () => fx.getPipeline(),
    getColumns: () => fx.getColumns(),
    getLead: (id: string) => fx.getLead(id),
    addLead: (...a: unknown[]) => { addLead(...a); return (fx.addLead as (...x: unknown[]) => unknown)(...a) },
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('@/lib/app/session', () => ({ useSession: () => ({ siteUrl: null, logout: jest.fn() }) }))
jest.mock('next/navigation', () => jest.requireActual('@/test-utils/nav').navigation)

const mem = () => ({ getItem: () => null, setItem: () => undefined })
const form = { name: 'Sunita K', phone: '98220 11223', source: 'walk_in' as const, bhk: null, budget: '', area: '', when: null, note: '', consent: true }

beforeEach(() => {
  fx = createFixtureApi(mem())
  addLead.mockClear()
  sessionStorage.clear()
  nav.reset('/studio/leads')
})

describe('newLeadFrom', () => {
  it('needs a name, an Indian mobile and the buyer’s consent', () => {
    expect(newLeadFrom({ ...form, name: ' S ' }).error).toMatch(/name/)
    expect(newLeadFrom({ ...form, phone: '12345' }).error).toMatch(/mobile/)
    expect(newLeadFrom({ ...form, consent: false }).error).toMatch(/agreed/)
    expect(newLeadFrom({ ...form, budget: 'about a crore' }).error).toMatch(/budget/)
  })

  it('sends only what was filled, the budget read as lakh or crore', () => {
    expect(newLeadFrom(form).lead).toEqual({ name: 'Sunita K', phone: '9822011223', source: 'walk_in', consent: true })
    expect(newLeadFrom({ ...form, bhk: 2, budget: '85 lakh', area: ' Baner ', when: 'now', note: 'Sunday visit' }).lead).toEqual({
      name: 'Sunita K', phone: '9822011223', source: 'walk_in', consent: true, bhk: 2, budget_max_inr: 8_500_000, locality: 'Baner',
      timeline: 'now', note: 'Sunday visit' })
  })
})

describe('a shop or office buyer', () => {
  it('is saved as one, with no BHK', () => {
    expect(newLeadFrom({ ...form, bhk: 2, kind: 'office' }).lead).toEqual({ name: 'Sunita K', phone: '9822011223', source: 'walk_in', consent: true,
      unit_kind: 'office' })
    expect(newLeadFrom({ ...form, bhk: 2, kind: 'home' }).lead).toMatchObject({ unit_kind: 'home', bhk: 2 })
  })
})

describe('fixture addLead', () => {
  it('adds a new lead, and the same number again only keeps the note', async () => {
    const a = await fx.addLead({ name: 'Sunita K', phone: '9822011223', source: 'referral', consent: true, bhk: 2, note: 'From Rohit' })
    expect(a.created).toBe(true)
    const l = await fx.getLead(a.id)
    expect(l).toMatchObject({ stage: 'new', source: 'referral', channel: 'studio', phone: '+919822011223' })
    expect(l.requirement?.bhk).toBe(2)
    const b = await fx.addLead({ name: 'Sunita', phone: '+91 98220 11223', source: 'walk_in', consent: true, note: 'Came to office' })
    expect(b).toEqual({ id: a.id, created: false })
    expect((await fx.getLead(a.id)).notes.map((n) => n.text)).toEqual(['From Rohit', 'Came to office'])
  })
})

describe('Add buyer on Leads', () => {
  it('opens the sheet, refuses without consent, then saves and opens the new lead', async () => {
    render(<LeadsWorkspace />)
    fireEvent.click(await screen.findByRole('button', { name: '+ Add buyer' }))
    const sheet = within(await screen.findByRole('dialog', { name: 'Add buyer' }))
    fireEvent.change(sheet.getByLabelText('Name'), { target: { value: 'Sunita K' } })
    fireEvent.change(sheet.getByLabelText('Mobile'), { target: { value: '98220 11223' } })
    fireEvent.click(sheet.getByRole('button', { name: 'Phone call' }))
    fireEvent.click(sheet.getByRole('button', { name: 'Save buyer' }))
    expect(await sheet.findByText('Tick that the buyer agreed to be contacted.')).toBeTruthy()
    expect(addLead).not.toHaveBeenCalled()
    fireEvent.click(sheet.getByRole('checkbox'))
    fireEvent.click(sheet.getByRole('button', { name: 'Save buyer' }))
    await waitFor(() => expect(nav.router.push).toHaveBeenCalledWith(expect.stringMatching(/^\/studio\/leads\/c\d+$/)))
    expect(addLead).toHaveBeenCalledWith({ name: 'Sunita K', phone: '9822011223', source: 'phone_call', consent: true })
    expect(await screen.findByRole('status')).toHaveProperty('textContent', 'Buyer added.')
    expect(screen.queryByRole('dialog', { name: 'Add buyer' })).toBeNull()
  })

  it('a sheet can be closed without saving', () => {
    const dismiss = jest.fn()
    render(<AddBuyerSheet onDismiss={dismiss} onSaved={jest.fn()} />)
    fireEvent.click(screen.getByTestId('sheet-backdrop'))
    expect(dismiss).toHaveBeenCalled()
  })
})

describe('labels', () => {
  it('names where a hand-added buyer came from', () => {
    expect(channelLabel('studio')).toBe('Added by hand')
    expect(cameFromLine({ source: 'walk_in', first_touch: null, channel: 'studio' })).toContain('Walk-in')
  })
})

it('points an agent with a whole list to Import buyers', () => {
  render(<AddBuyerSheet onDismiss={jest.fn()} onSaved={jest.fn()} />)
  expect(screen.getByRole('link', { name: 'Import them all at once' })).toHaveAttribute('href', '/studio/import')
})
