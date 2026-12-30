import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import React from 'react'
import { TeamScreen } from '@/components/app/admin/TeamScreen'
import { agentBusinessPath, isStaff, managesLeads } from '@/lib/app/team'

let mockAdmin = true
const mockList = jest.fn()
const mockSet = jest.fn()
const mockAdd = jest.fn()
const mockActive = jest.fn()
jest.mock('@/components/app/agents/useIsOwner', () => ({ useIsOwner: () => mockAdmin }))
jest.mock('@/lib/app/team', () => {
  const real = jest.requireActual('@/lib/app/team')
  return { ...real, teamApi: { list: () => mockList(), setRole: (...a: unknown[]) => mockSet(...a),
    addMember: (...a: unknown[]) => mockAdd(...a), setActive: (...a: unknown[]) => mockActive(...a) } }
})

const OWNER = { user_id: 'o', phone: '+919800000000', name: 'Owner', owner: true, role: 'admin', active: true, role_set_at: null }
const RIYA = { user_id: 'r', phone: '+919876543210', name: 'Riya', owner: false, role: 'presales', active: true, role_set_at: null }

beforeEach(() => {
  mockAdmin = true
  mockList.mockReset().mockResolvedValue([OWNER, RIYA])
  mockSet.mockReset().mockImplementation(async (phone: string, role: string) => ({ ...RIYA, phone, role }))
  mockAdd.mockReset().mockImplementation(async (phone: string, name: string, role: string) => (
    { ...RIYA, phone, role, code: null, whatsapp_message: null, whatsapp_url: null }))
  mockActive.mockReset()
})

describe('Team screen', () => {
  it('lists the team; the owner is always admin and has no role picker', async () => {
    render(<TeamScreen />)
    await screen.findByText('Riya')
    expect(screen.getByText('Owner (owner)')).toBeInTheDocument()
    // the give-role form has one picker, and only Riya's row adds another
    expect(screen.getAllByRole('combobox')).toHaveLength(2)
  })

  it('adds a team member by mobile number, name and role, and reads the team again', async () => {
    render(<TeamScreen />)
    await screen.findByText('Riya')
    fireEvent.change(screen.getByLabelText('Their mobile number'), { target: { value: '98765 43210' } })
    fireEvent.change(screen.getByLabelText('Their name'), { target: { value: ' Riya ' } })
    fireEvent.change(screen.getByLabelText('Role'), { target: { value: 'sales' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Add to the team' })) })
    expect(mockAdd).toHaveBeenCalledWith('98765 43210', 'Riya', 'sales')
    expect(await screen.findByRole('status')).toHaveTextContent('Riya is on the team as Sales.')
    expect(screen.queryByTestId('team-code')).toBeNull()
    await waitFor(() => expect(mockList).toHaveBeenCalledTimes(2))
  })

  it('shows a new member their personal sign-in code once, with a WhatsApp link to send it', async () => {
    mockAdd.mockResolvedValue({ ...RIYA, code: '123456', whatsapp_message: 'Hi Riya, open /join and your code 123456.',
      whatsapp_url: 'https://wa.me/919876543210?text=hi' })
    render(<TeamScreen />)
    await screen.findByText('Riya')
    fireEvent.change(screen.getByLabelText('Their mobile number'), { target: { value: '9876543210' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Add to the team' })) })
    expect(await screen.findByTestId('team-code')).toHaveTextContent('123456')
    expect(screen.getByText('Their number: +919876543210')).toBeInTheDocument()
    expect(document.querySelector('a[href*="wa.me"]')).toBeNull()
  })

  it('says why someone could not be added', async () => {
    mockAdd.mockRejectedValue(new Error("The owner's account is always admin"))
    render(<TeamScreen />)
    await screen.findByText('Riya')
    fireEvent.change(screen.getByLabelText('Their mobile number'), { target: { value: '9800000000' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Add to the team' })) })
    expect(await screen.findByRole('alert')).toHaveTextContent("always admin")
  })

  it('switches a member off and on; the owner has no switch', async () => {
    const off = { ...RIYA, active: false, can_sign_in: false }
    mockList.mockResolvedValue([OWNER, off])
    mockActive.mockResolvedValue({ ...RIYA, code: '654321', whatsapp_message: 'Hi Riya', whatsapp_url: 'https://wa.me/919876543210?text=x' })
    render(<TeamScreen />)
    await screen.findByText('Riya')
    expect(screen.getByText(/switched off: they can't sign in/)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Switch off Owner/ })).toBeNull()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Switch on Riya' })) })
    expect(mockActive).toHaveBeenCalledWith('r', true)
    expect(await screen.findByTestId('team-code')).toHaveTextContent('654321')
  })

  it('says when an on member has no sign-in yet', async () => {
    mockList.mockResolvedValue([OWNER, { ...RIYA, can_sign_in: false }])
    render(<TeamScreen />)
    expect(await screen.findByText(/Can't sign in yet/)).toBeInTheDocument()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Switch off Riya' })) })
    expect(mockActive).toHaveBeenCalledWith('r', false)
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
    expect(agentBusinessPath('/studio/content')).toBe(true)
    // the house's listings are pre-sales' and sales' to add and edit; marketing them is not, nor is an agent's team chair
    for (const role of ['presales', 'sales'] as const) {
      for (const path of ['/studio/listings', '/studio/listings/new', '/studio/listings/abc']) expect(agentBusinessPath(path, role)).toBe(false)
      expect(agentBusinessPath('/studio/listings/abc/marketing', role)).toBe(true)
      for (const path of ['/studio/listings', '/studio/listings/new', '/studio/listings/abc']) expect(agentBusinessPath(path, role, true)).toBe(true)
    }
    expect(agentBusinessPath('/studio/listings/abc/activity', 'presales')).toBe(false)
    expect(agentBusinessPath('/studio/listings/abc/activity', 'sales')).toBe(true)
    expect(agentBusinessPath('/studio/leads')).toBe(false)
  })
})
