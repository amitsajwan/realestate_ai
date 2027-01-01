/** Leads sharing a number are listed for the owner, and merged only on a press (owner, 1 Jan 2027: "Merge older if there"). */
import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'

const mockList = jest.fn()
const mockMerge = jest.fn()
const mockUndo = jest.fn()
jest.mock('@/lib/app/client', () => ({
  isFixtureMode: () => false,
  errorMessage: (e: unknown) => String(e),
  api: { duplicates: () => mockList(), mergeDuplicates: (...a: unknown[]) => mockMerge(...a), undoMerge: (...a: unknown[]) => mockUndo(...a) },
}))

// eslint-disable-next-line import/first
import { Duplicates } from '@/components/app/leads/Duplicates'

const lead = (id: string, name: string) => ({ id, name, phone: '+919876543210', stage: 'contacted' as const, holder: null,
  created_at: '2026-12-01T05:00:00', source: 'website', notes: 1, calls: 0 })
const found = { groups: [{ keep_id: 'A', two_people: false, leads: [lead('A', 'Priya Sharma'), lead('B', 'WhatsApp buyer')] }],
  merged: [{ removed_id: 'Z', into: 'Y', name: 'Old Buyer', phone: '+919800000001', at: '2026-12-31T05:00:00' }] }

beforeEach(() => {
  mockList.mockReset().mockResolvedValue(found)
  mockMerge.mockReset().mockResolvedValue({})
  mockUndo.mockReset().mockResolvedValue({})
})

it('merges a group only after a second press, into the lead that stays', async () => {
  render(<Duplicates />)
  const group = within(await screen.findByRole('region', { name: /98765/ }))
  expect(group.getByText('Stays')).toBeTruthy()
  fireEvent.click(group.getByRole('button', { name: 'Merge' }))
  expect(mockMerge).not.toHaveBeenCalled()
  fireEvent.click(group.getByRole('button', { name: 'Yes, merge' }))
  expect(await screen.findByText('Merged into Priya Sharma.')).toBeTruthy()
  expect(mockMerge).toHaveBeenCalledWith('A', ['B'])
})

it('undoes a merge', async () => {
  render(<Duplicates />)
  fireEvent.click(within(await screen.findByRole('region', { name: 'Merged' })).getByRole('button', { name: 'Undo' }))
  expect(await screen.findByText('Old Buyer is back.')).toBeTruthy()
  expect(mockUndo).toHaveBeenCalledWith('Z')
})
