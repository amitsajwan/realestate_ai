import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { EditBuyerSheet, editFrom } from '@/components/app/EditBuyerSheet'
import { createFixtureApi } from '@/lib/app/fixtures'
import type { AppApi, LeadDetail } from '@/lib/app/types'

let fx: AppApi
const calls = { edit: jest.fn(), merge: jest.fn() }
jest.mock('@/lib/app/client', () => ({
  api: {
    listLeads: () => fx.listLeads(),
    editLead: (...a: unknown[]) => { calls.edit(...a); return (fx.editLead as (...x: unknown[]) => unknown)(...a) },
    mergeLeads: (...a: unknown[]) => { calls.merge(...a); return (fx.mergeLeads as (...x: unknown[]) => unknown)(...a) },
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))

const mem = () => ({ getItem: () => null, setItem: () => undefined })
let sunita: LeadDetail
let amit: LeadDetail

beforeEach(async () => {
  fx = createFixtureApi(mem())
  calls.edit.mockClear()
  calls.merge.mockClear()
  sunita = await fx.getLead((await fx.addLead({ name: 'Sunita Kulkarni', phone: '9822011223', source: 'walk_in', consent: true,
    bhk: 2, budget_max_inr: 9_000_000, locality: 'Baner' })).id)
  amit = await fx.getLead((await fx.addLead({ name: 'Amit Joshi', phone: '9876500011', source: 'referral', consent: true, note: 'Met at expo' })).id)
})

const form = (l: LeadDetail) => ({ name: l.name, phone: l.phone, other: '', bhk: l.requirement?.bhk ?? null, budget: '90 L',
  areas: (l.requirement?.localities ?? []).join(', '), when: l.requirement?.timeline ?? null })

describe('editFrom', () => {
  it('sends only what changed', () => {
    expect(editFrom(sunita, form(sunita))).toEqual({ edit: {} })
    expect(editFrom(sunita, { ...form(sunita), name: ' Sunita  K ', budget: '1.1 cr', areas: 'Wakad, Baner', bhk: null })).toEqual({ edit: {
      name: 'Sunita K', budget_max_inr: 11_000_000, localities: ['Wakad', 'Baner'], bhk: null } })
    expect(editFrom(sunita, { ...form(sunita), phone: '098220 99887', other: '9822011223' })).toEqual({ edit: {
      phone: '+919822099887', other_phones: ['+919822011223'] } })
  })

  it('names the first thing to fix', () => {
    expect(editFrom(sunita, { ...form(sunita), name: 'S' }).error).toMatch(/name/)
    expect(editFrom(sunita, { ...form(sunita), phone: '12345' }).error).toMatch(/mobile/)
    expect(editFrom(sunita, { ...form(sunita), other: '555' }).error).toMatch(/other number/)
    expect(editFrom(sunita, { ...form(sunita), budget: 'about a crore' }).error).toMatch(/budget/)
  })
})

it('saves an edit and says so', async () => {
  const onSaved = jest.fn()
  render(<EditBuyerSheet lead={sunita} onDismiss={jest.fn()} onSaved={onSaved} />)
  expect(screen.getByLabelText('Budget up to')).toHaveValue('90 L')
  fireEvent.change(screen.getByLabelText('Name'), { target: { value: 'Sunita Kulkarni-Rao' } })
  fireEvent.change(screen.getByLabelText('Other number (optional)'), { target: { value: '98220 99887' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  await waitFor(() => expect(onSaved).toHaveBeenCalledWith('Buyer details saved.'))
  expect(calls.edit).toHaveBeenCalledWith(sunita.id, { name: 'Sunita Kulkarni-Rao', other_phones: ['+919822099887'] })
  const after = await fx.getLead(sunita.id)
  expect(after.name).toBe('Sunita Kulkarni-Rao')
  expect(after.other_phones).toEqual(['+919822099887'])
})

it('offers to merge when the new number is already another lead, and merges on yes', async () => {
  const onSaved = jest.fn()
  render(<EditBuyerSheet lead={sunita} onDismiss={jest.fn()} onSaved={onSaved} />)
  fireEvent.change(screen.getByLabelText('Mobile'), { target: { value: '98765 00011' } })
  fireEvent.click(screen.getByRole('button', { name: 'Save' }))
  const dialog = await screen.findByRole('dialog', { name: 'Merge into this lead?' })
  expect(within(dialog).getByText('+91 98765 00011 is already the number of Amit Joshi.')).toBeInTheDocument()
  expect((await fx.getLead(sunita.id)).phone).toBe('+919822011223')
  fireEvent.click(within(dialog).getByRole('button', { name: 'Merge' }))
  await waitFor(() => expect(onSaved).toHaveBeenCalledWith('Merged: Amit Joshi’s notes, calls and chats are on this lead now.'))
  expect(calls.merge).toHaveBeenCalledWith(sunita.id, amit.id)
  const kept = await fx.getLead(sunita.id)
  expect(kept.notes.map((n) => n.text)).toContain('Met at expo')
  expect(kept.other_phones).toContain('+919876500011')
  expect((await fx.listLeads()).some((l) => l.id === amit.id)).toBe(false)
})

it('finds the other lead by name or number and merges it after a confirm', async () => {
  const onSaved = jest.fn()
  render(<EditBuyerSheet lead={sunita} onDismiss={jest.fn()} onSaved={onSaved} />)
  fireEvent.click(screen.getByRole('button', { name: 'Same buyer as another lead? Merge them' }))
  fireEvent.change(await screen.findByLabelText('Search leads'), { target: { value: 'Amit' } })
  const list = await screen.findByRole('list', { name: 'Other leads' })
  expect(within(list).queryByText('Sunita Kulkarni')).not.toBeInTheDocument()
  fireEvent.click(within(list).getByText('Amit Joshi'))
  const dialog = await screen.findByRole('dialog', { name: 'Merge into this lead?' })
  fireEvent.click(within(dialog).getByRole('button', { name: 'Back' }))
  expect(calls.merge).not.toHaveBeenCalled()
  fireEvent.click(within(await screen.findByRole('list', { name: 'Other leads' })).getByText('Amit Joshi'))
  fireEvent.click(within(await screen.findByRole('dialog', { name: 'Merge into this lead?' })).getByRole('button', { name: 'Merge' }))
  await waitFor(() => expect(calls.merge).toHaveBeenCalledWith(sunita.id, amit.id))
})
