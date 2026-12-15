import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import React from 'react'
import { TeamScreen } from '@/components/app/admin/TeamScreen'
import { agentBusinessPath, isStaff, managesLeads } from '@/lib/app/team'

let mockAdmin = true
const mockList = jest.fn()
const mockSet = jest.fn()
jest.mock('@/components/app/agents/useIsOwner', () => ({ useIsOwner: () => mockAdmin }))
jest.mock('@/lib/app/team', () => {
  const real = jest.requireActual('@/lib/app/team')
  return { ...real, teamApi: { list: () => mockList(), setRole: (...a: unknown[]) => mockSet(...a) } }
})

const OWNER = { user_id: 'o', phone: '+919800000000', name: 'Owner', owner: true, role: 'admin', active: true, role_set_at: null }
const RIYA = { user_id: 'r', phone: '+919876543210', name: 'Riya', owner: false, role: 'presales', active: true, role_set_at: null }

beforeEach(() => {
  mockAdmin = true
  mockList.mockReset().mockResolvedValue([OWNER, RIYA])
  mockSet.mockReset().mockImplementation(async (phone: string, role: string) => ({ ...RIYA, phone, role }))
})

describe('Team screen', () => {
  it('lists the team; the owner is always admin and has no role picker', async () => {
    render(<TeamScreen />)
    await screen.findByText('Riya')
    expect(screen.getByText('Owner (owner)')).toBeInTheDocument()
    // the give-role form has one picker, and only Riya's row adds another
    expect(screen.getAllByRole('combobox')).toHaveLength(2)
  })

  it('gives a role to a mobile number and reads the team again', async () => {
    render(<TeamScreen />)
    await screen.findByText('Riya')
    fireEvent.change(screen.getByLabelText('Their mobile number'), { target: { value: '98765 43210' } })
    fireEvent.change(screen.getByLabelText('Role'), { target: { value: 'sales' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Give role' })) })
    expect(mockSet).toHaveBeenCalledWith('98765 43210', 'sales')
    expect(await screen.findByRole('status')).toHaveTextContent('Riya is now Sales.')
    await waitFor(() => expect(mockList).toHaveBeenCalledTimes(2))
  })

  it('says why a role could not be given', async () => {
    mockSet.mockRejectedValue(new Error('No Studio account on +919123456789 yet.'))
    render(<TeamScreen />)
    await screen.findByText('Riya')
    fireEvent.change(screen.getByLabelText('Their mobile number'), { target: { value: '9123456789' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Give role' })) })
    expect(await screen.findByRole('alert')).toHaveTextContent('No Studio account')
  })

  it('is shut to anyone but an admin', () => {
    mockAdmin = false
    render(<TeamScreen />)
    expect(screen.getByText('Only an admin sees and changes the team.')).toBeInTheDocument()
    expect(mockList).not.toHaveBeenCalled()
  })
})

describe('role rules', () => {
  it('admin and pre-sales manage leads; pre-sales and sales are staff; staff skip the agent business screens', () => {
    expect(['admin', 'presales', 'sales', 'agent', null].map((r) => managesLeads(r as never))).toEqual([true, true, false, false, false])
    expect(['admin', 'presales', 'sales', 'agent'].map((r) => isStaff(r as never))).toEqual([false, true, true, false])
    expect(agentBusinessPath('/studio/listings/abc')).toBe(true)
    expect(agentBusinessPath('/studio/leads')).toBe(false)
  })
})
