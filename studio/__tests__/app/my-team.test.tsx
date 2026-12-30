import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { AssignBox } from '@/components/app/team/AssignBox'
import { ChairNotice, ChairSwitch } from '@/components/app/team/ChairSwitch'
import { MyTeamScreen } from '@/components/app/team/MyTeamScreen'
import { TeamNumberBox } from '@/components/app/team/TeamNumberBox'
import { chosenTeam, leaveNotice, page } from '@/lib/app/chair'
import type { LeadTeam } from '@/lib/app/team'
import type { LeadDetail } from '@/lib/app/types'

const TEAM = '6650aa11bb22cc33dd44ee55'
const AGENT = { team: 'own', role: 'agent', sales_chair: false, runs_team: true, chairs: [{ team: 'own', name: 'House Deal', role: 'agent' }] }
const TWO = { team: 'own', role: 'presales', sales_chair: false, runs_team: false,
  chairs: [{ team: 'own', name: 'Avasetu', role: 'presales' }, { team: TEAM, name: 'House Deal', role: 'sales' }] }
let mockChair: unknown = AGENT
jest.mock('@/components/app/agents/useIsOwner', () => ({ useChair: () => mockChair }))
const mockApi = { mine: jest.fn(), addMine: jest.fn(), setMineActive: jest.fn(), setAreas: jest.fn(), places: jest.fn(), assign: jest.fn(), showNumber: jest.fn() }
jest.mock('@/lib/app/team', () => ({ ...jest.requireActual('@/lib/app/team'), teamApi: new Proxy({}, { get: (_t, k: keyof typeof mockApi) => (...a: unknown[]) => mockApi[k](...a) }) }))

const RAHUL = { user_id: 'r1', name: 'Rahul Patil', phone: '+919822011223', active: true, added_at: null, open_leads: 3 }
const SONAL = { user_id: 's1', name: 'Sonal Kale', phone: '+919822044556', active: true, added_at: null, open_leads: 1 }
const VIKAS = { user_id: 'v1', name: 'Vikas More', phone: '+919822077889', active: false, added_at: null, open_leads: 0 }
const lead = (over: Record<string, unknown> = {}) => ({ id: 'L1', name: 'Asha', assigned: null, number_shown_to_assigned: false, ...over }) as unknown as LeadDetail & LeadTeam
const withRahul = { assigned: { id: 'r1', name: 'Rahul Patil', at: null } }

beforeEach(() => {
  mockChair = AGENT
  window.localStorage.clear()
  window.sessionStorage.clear()
  window.localStorage.setItem('app_token', 'tok')
  Object.values(mockApi).forEach((f) => f.mockReset())
  mockApi.mine.mockResolvedValue([RAHUL, SONAL, VIKAS])
  mockApi.places.mockResolvedValue([{ key: 'kharadi', name: 'Kharadi', zone: 'East Pune' }, { key: 'wagholi', name: 'Wagholi', zone: 'East Pune' },
    { key: 'baner', name: 'Baner', zone: 'West Pune' }])
})

describe('My team', () => {
  it('lists who works the leads, with their open leads, and who is switched off', async () => {
    render(<MyTeamScreen />)
    const on = within(await screen.findByRole('region', { name: 'Working your leads' }))
    expect(on.getAllByTestId('team-person').map((x) => x.textContent)).toEqual([
      expect.stringContaining('3 open leads'), expect.stringContaining('1 open lead')])
    expect(within(screen.getByRole('region', { name: 'Switched off' })).getByText('Vikas More')).toBeInTheDocument()
  })

  it('explains itself while empty, with the form to add someone right there', async () => {
    mockApi.mine.mockResolvedValue([])
    render(<MyTeamScreen />)
    expect(await screen.findByText('Nobody in your team yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Add to my team' })).toBeDisabled()
  })

  it('adds a sales person and shows their code once, with the WhatsApp message; the code stays if the list cannot be read again', async () => {
    mockApi.addMine.mockResolvedValue({ name: 'Rahul Patil', code: '482913', whatsapp_message: 'Hi Rahul, your code is 482913', whatsapp_url: 'https://wa.me/919822011223?text=hi' })
    mockApi.mine.mockResolvedValueOnce([]).mockRejectedValue(new Error('No internet'))
    render(<MyTeamScreen />)
    await screen.findByText('Nobody in your team yet')
    fireEvent.change(screen.getByLabelText('Their name'), { target: { value: ' Rahul Patil ' } })
    fireEvent.change(screen.getByLabelText('Their mobile number'), { target: { value: '98220 11223' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Add to my team' })) })
    expect(mockApi.addMine).toHaveBeenCalledWith('98220 11223', 'Rahul Patil', undefined)
    expect(screen.getByRole('alert')).toHaveTextContent('No internet')
    expect(screen.getByTestId('team-code')).toHaveTextContent('482913')
    expect(screen.getByRole('button', { name: 'Copy the message' })).toBeInTheDocument()
    expect(screen.getByText('Their number: +919822011223')).toBeInTheDocument()
    expect(document.querySelector('a[href*="wa.me"]')).toBeNull()
    expect(screen.getByRole('status')).toHaveTextContent('Rahul Patil is in your team')
  })

  it('adds a sales person with the areas they handle, and says whose leads go to them', async () => {
    mockApi.addMine.mockResolvedValue({ name: 'Rahul Patil', code: null })
    mockApi.mine.mockResolvedValue([])
    render(<MyTeamScreen />)
    fireEvent.change(await screen.findByLabelText('Their name'), { target: { value: 'Rahul Patil' } })
    fireEvent.change(screen.getByLabelText('Their mobile number'), { target: { value: '98220 11223' } })
    fireEvent.click(await screen.findByLabelText('Kharadi'))
    fireEvent.click(screen.getByLabelText('Wagholi'))
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Add to my team' })) })
    expect(mockApi.addMine).toHaveBeenCalledWith('98220 11223', 'Rahul Patil', ['kharadi', 'wagholi'])
    expect(screen.getByRole('status')).toHaveTextContent('New leads in Kharadi, Wagholi go to them by themselves.')
  })

  it('changes the areas of someone in the team, and gives them the open leads only when asked', async () => {
    mockApi.mine.mockResolvedValue([{ ...RAHUL, areas: ['wagholi'], area_names: ['Wagholi'] }, SONAL])
    mockApi.setAreas.mockResolvedValue({})
    render(<MyTeamScreen />)
    fireEvent.click(await screen.findByRole('button', { name: 'Change areas for Rahul Patil' }))
    expect(screen.getByRole('button', { name: 'Pick areas for Sonal Kale' })).toBeInTheDocument()
    const rahul = within(screen.getAllByTestId('team-person')[0])
    fireEvent.click(rahul.getByLabelText('Baner'))
    await act(async () => { fireEvent.click(rahul.getByRole('button', { name: 'Save areas' })) })
    expect(mockApi.setAreas).toHaveBeenLastCalledWith('r1', ['wagholi', 'baner'], false)
    fireEvent.click(await screen.findByRole('button', { name: 'Change areas for Rahul Patil' }))
    fireEvent.click(screen.getByLabelText('Also give them my open leads there that nobody has'))
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Save areas' })) })
    expect(mockApi.setAreas).toHaveBeenLastCalledWith('r1', ['wagholi'], true)
  })

  it("shows the agent's own areas, and says so when they were given none", async () => {
    const { unmount } = render(<MyTeamScreen />)
    expect(await screen.findByTestId('own-areas')).toHaveTextContent('Your areas: Kharadi, Wagholi, Baner')
    unmount()
    mockApi.places.mockResolvedValue([])
    render(<MyTeamScreen />)
    expect(await screen.findByTestId('own-areas')).toHaveTextContent('Avasetu has not given you any areas yet')
    expect(screen.queryByTestId('areas-pick')).toBeNull()
  })

  it('keeps showing the areas a person has when the list of places does not load, and says it did not', async () => {
    mockApi.mine.mockResolvedValue([{ ...RAHUL, areas: ['wagholi'], area_names: ['Wagholi'] }])
    mockApi.places.mockRejectedValue(new Error('No internet'))
    render(<MyTeamScreen />)
    expect(await screen.findByText('Your areas did not load: No internet')).toBeInTheDocument()
    expect(screen.getByTestId('team-person')).toHaveTextContent('Gets new leads in Wagholi')
  })

  it('an area a colleague has says whose it is and cannot be ticked', async () => {
    mockApi.mine.mockResolvedValue([{ ...RAHUL, areas: ['wagholi'], area_names: ['Wagholi'] }, SONAL, { ...VIKAS, areas: ['baner'], area_names: ['Baner'] }])
    render(<MyTeamScreen />)
    expect(await screen.findByLabelText('Wagholi · Rahul has it')).toBeDisabled()       // for someone new
    expect(screen.getByLabelText('Baner')).toBeEnabled()                                // whoever had it is switched off
    fireEvent.click(screen.getByRole('button', { name: 'Pick areas for Sonal Kale' }))
    expect(within(screen.getAllByTestId('team-person')[1]).getByLabelText('Wagholi · Rahul has it')).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Change areas for Rahul Patil' }))
    expect(within(screen.getAllByTestId('team-person')[0]).getByLabelText('Wagholi')).toBeEnabled()
  })

  it('says why someone could not be added and keeps what was typed', async () => {
    mockApi.addMine.mockRejectedValue(new Error('Enter a valid Indian mobile number'))
    render(<MyTeamScreen />)
    fireEvent.change(await screen.findByLabelText('Their name'), { target: { value: 'Rahul' } })
    fireEvent.change(screen.getByLabelText('Their mobile number'), { target: { value: '1234567890' } })
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Add to my team' })) })
    expect(screen.getByRole('alert')).toHaveTextContent('Enter a valid Indian mobile number')
    expect(screen.getByLabelText('Their mobile number')).toHaveValue('1234567890')
  })

  it('switching off asks first and says what happens to their leads', async () => {
    mockApi.setMineActive.mockResolvedValue(null)
    render(<MyTeamScreen />)
    fireEvent.click(await screen.findByRole('button', { name: 'Switch off Rahul Patil' }))
    const ask = within(screen.getByRole('dialog', { name: 'Switch off Rahul Patil?' }))
    expect(ask.getByText('Their 3 leads come back to you as not assigned.')).toBeInTheDocument()
    fireEvent.click(ask.getByRole('button', { name: 'Cancel' }))
    expect(mockApi.setMineActive).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Switch off Sonal Kale' }))
    expect(screen.getByText('Their 1 lead comes back to you as not assigned.')).toBeInTheDocument()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Switch off' })) })
    expect(mockApi.setMineActive).toHaveBeenCalledWith('s1', false)
    await waitFor(() => expect(mockApi.mine).toHaveBeenCalledTimes(2))
    expect(screen.queryByRole('dialog')).toBeNull()
  })

  it('switches someone on again, with a fresh code when the server makes one', async () => {
    mockApi.setMineActive.mockResolvedValue({ code: '111222', whatsapp_message: null, whatsapp_url: null })
    render(<MyTeamScreen />)
    const on = await screen.findByRole('button', { name: 'Switch on Vikas More' })
    await act(async () => { fireEvent.click(on) })
    expect(mockApi.setMineActive).toHaveBeenCalledWith('v1', true)
    expect(screen.getByTestId('team-code')).toHaveTextContent('111222')
  })

  it('is shut to anyone who does not run a team', () => {
    mockChair = TWO
    render(<MyTeamScreen />)
    expect(screen.getByTestId('my-team-shut')).toBeInTheDocument()
    expect(mockApi.mine).not.toHaveBeenCalled()
  })
})

describe('AssignBox on the lead', () => {
  it('gives the lead to a sales person in two taps and hands back the lead the server returns', async () => {
    const updated = lead(withRahul)
    mockApi.assign.mockResolvedValue(updated)
    const onChanged = jest.fn()
    render(<AssignBox lead={lead()} onChanged={onChanged} />)
    expect(screen.getByText('Not assigned')).toBeInTheDocument()
    expect(mockApi.mine).not.toHaveBeenCalled()   // asked only when opened
    fireEvent.click(screen.getByRole('button', { name: 'Assign' }))
    const list = within(await screen.findByRole('list', { name: 'Your sales people' }))
    expect(list.getAllByRole('button')).toHaveLength(2)   // nobody who is switched off
    expect(list.getByRole('button', { name: /Rahul Patil/ })).toHaveTextContent('3 open leads')
    await act(async () => { fireEvent.click(list.getByRole('button', { name: /Rahul Patil/ })) })
    expect(mockApi.assign).toHaveBeenCalledWith('L1', 'r1')
    expect(onChanged).toHaveBeenCalledWith(updated)
  })

  it('says who has it, and takes it back', async () => {
    mockApi.assign.mockResolvedValue(lead())
    render(<AssignBox lead={lead(withRahul)} onChanged={jest.fn()} />)
    expect(screen.getByText('Rahul Patil has this lead')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Change' }))
    expect(await screen.findByRole('button', { name: /Rahul Patil/ })).toBeDisabled()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Take it back from Rahul' })) })
    expect(mockApi.assign).toHaveBeenCalledWith('L1', null)
  })

  it('keeps the list open and says why when it did not work', async () => {
    mockApi.assign.mockRejectedValue(new Error('Rahul is not in your team any more'))
    const onChanged = jest.fn()
    render(<AssignBox lead={lead()} onChanged={onChanged} />)
    fireEvent.click(screen.getByRole('button', { name: 'Assign' }))
    const rahul = await screen.findByRole('button', { name: /Rahul Patil/ })
    await act(async () => { fireEvent.click(rahul) })
    expect(screen.getByRole('alert')).toHaveTextContent('Rahul is not in your team any more')
    expect(onChanged).not.toHaveBeenCalled()
  })

  it('with nobody in the team, links to My team', async () => {
    mockApi.mine.mockResolvedValue([VIKAS])
    render(<AssignBox lead={lead()} onChanged={jest.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Assign' }))
    expect(await screen.findByRole('link', { name: 'Add them in My team' })).toHaveAttribute('href', '/studio/my-team')
  })

  it('shows nothing to a sales person, our staff, or before Studio knows', () => {
    for (const c of [TWO, null, { ...AGENT, runs_team: false }]) {
      mockChair = c
      const { container, unmount } = render(<><AssignBox lead={lead(withRahul)} onChanged={jest.fn()} /><TeamNumberBox lead={lead(withRahul)} onChanged={jest.fn()} /></>)
      expect(container).toBeEmptyDOMElement()
      unmount()
    }
  })
})

describe('TeamNumberBox on the lead', () => {
  it('shows the number to the person who has the lead, and hides it again', async () => {
    const shown = lead({ ...withRahul, number_shown_to_assigned: true })
    mockApi.showNumber.mockResolvedValueOnce(shown)
    const onChanged = jest.fn()
    const { rerender } = render(<TeamNumberBox lead={lead(withRahul)} onChanged={onChanged} />)
    expect(screen.getByText("Rahul can't see the number")).toBeInTheDocument()
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Show it' })) })
    expect(mockApi.showNumber).toHaveBeenCalledWith('L1', true)
    expect(onChanged).toHaveBeenCalledWith(shown)
    rerender(<TeamNumberBox lead={shown} onChanged={onChanged} />)
    expect(screen.getByText("Rahul can see the number")).toBeInTheDocument()
    mockApi.showNumber.mockRejectedValueOnce(new Error('Try again'))
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Hide it' })) })
    expect(mockApi.showNumber).toHaveBeenLastCalledWith('L1', false)
    expect(screen.getByRole('alert')).toHaveTextContent('Try again')
  })

  it('explains that the agent must see the number first, and offers no button that would be refused', () => {
    render(<TeamNumberBox lead={lead({ ...withRahul, number_shown_to_assigned: true, number: { hidden: true } })} onChanged={jest.fn()} />)
    expect(screen.getByText(/It is hidden from you too/)).toBeInTheDocument()
    expect(screen.getByText("Rahul can't see the number")).toBeInTheDocument()
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('shows nothing while nobody in the team has the lead', () => {
    const { container } = render(<TeamNumberBox lead={lead()} onChanged={jest.fn()} />)
    expect(container).toBeEmptyDOMElement()
  })
})

describe('the chair switch', () => {
  it('shows only with two or more chairs, names the one in use and opens the other on Home', () => {
    const open = jest.spyOn(page, 'open').mockImplementation(() => undefined)
    const { container, rerender } = render(<ChairSwitch place="header" />)
    expect(container).toBeEmptyDOMElement()
    mockChair = TWO
    rerender(<ChairSwitch place="header" />)
    const button = screen.getByRole('button', { name: /Avasetu · Pre-sales/ })
    fireEvent.click(button)
    fireEvent.keyDown(document, { key: 'Escape' })
    expect(screen.queryByRole('list')).toBeNull()
    fireEvent.click(button)
    fireEvent.click(within(screen.getByRole('list', { name: 'Where you work' })).getByRole('button', { name: /Avasetu · Pre-sales/ }))
    expect(open).not.toHaveBeenCalled()   // already there
    fireEvent.click(button)
    fireEvent.click(screen.getByRole('button', { name: 'House Deal · Sales' }))
    expect(chosenTeam()).toBe(TEAM)
    expect(open).toHaveBeenCalledWith('/studio')
  })

  it('says once why Studio left a chair by itself', () => {
    leaveNotice("You are no longer in House Deal's team, so its leads are not shown any more.")
    const { unmount } = render(<ChairNotice />)
    expect(screen.getByRole('status')).toHaveTextContent("no longer in House Deal's team")
    fireEvent.click(screen.getByRole('button', { name: 'Close' }))
    expect(screen.queryByRole('status')).toBeNull()
    unmount()
    render(<ChairNotice />)
    expect(screen.queryByRole('status')).toBeNull()
  })
})
