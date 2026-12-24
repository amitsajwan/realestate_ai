import { act, fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import { PassBox } from '@/components/app/PassBox'

// Pre-sales move a lead from one agent straight to another (owner, 25 Dec 2026).
const mockReassign = jest.fn()
const mockInbox = { agents: jest.fn(), handover: jest.fn(), passLead: jest.fn(), pass: jest.fn() }
jest.mock('@/lib/app/leadDesk', () => ({ deskApi: { reassign: (...a: unknown[]) => mockReassign(...a) } }))
jest.mock('@/lib/app/inbox', () => ({ ...jest.requireActual('@/lib/app/inbox'),
  inboxApi: new Proxy({}, { get: (_t, k: keyof typeof mockInbox) => (...a: unknown[]) => mockInbox[k](...a) }) }))

beforeEach(() => {
  mockReassign.mockReset()
  Object.values(mockInbox).forEach((f) => f.mockReset())
  mockInbox.agents.mockResolvedValue([{ agent_id: 'A', name: 'House Deal', has_whatsapp: true }, { agent_id: 'B', name: 'Best Homes', has_whatsapp: true }])
})

async function move(onPassed = jest.fn()) {
  render(<PassBox leadId="L1" from="House Deal" startOpen onPassed={onPassed} />)
  fireEvent.change(await screen.findByLabelText('Move this buyer to'), { target: { value: 'B' } })
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Move' })) })
  return onPassed
}

it('moves the lead to the agent picked and says so', async () => {
  mockReassign.mockResolvedValue({ moved: ['L1'], failed: [] })
  const done = await move()
  expect(mockReassign).toHaveBeenCalledWith(['L1'], 'B')
  expect(mockInbox.passLead).not.toHaveBeenCalled()
  expect(screen.getByRole('status')).toHaveTextContent('Moved from House Deal to Best Homes')
  expect(done).toHaveBeenCalled()
})

it('says why when it could not move', async () => {
  mockReassign.mockResolvedValue({ moved: [], failed: [{ lead_id: 'L1', why: 'Only a lead you passed can come back to you' }] })
  const done = await move()
  expect(screen.getByRole('alert')).toHaveTextContent('Only a lead you passed can come back to you')
  expect(done).not.toHaveBeenCalled()
})
