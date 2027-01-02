import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { LeadDetailView } from '@/components/app/LeadDetailView'
import { createFixtureApi } from '@/lib/app/fixtures'
import { deskApi } from '@/lib/app/leadDesk'
import type { AppApi } from '@/lib/app/types'

let fx: AppApi
const spy = { updateLead: jest.fn(), createFollowupDraft: jest.fn() }
jest.mock('@/lib/app/client', () => ({
  api: {
    getLead: (id: string) => fx.getLead(id),
    listListings: () => fx.listListings(),
    updateLead: (...a: unknown[]) => { spy.updateLead(...a); return (fx.updateLead as (...x: unknown[]) => unknown)(...a) },
    createFollowupDraft: (...a: unknown[]) => { spy.createFollowupDraft(...a); return (fx.createFollowupDraft as (...x: unknown[]) => unknown)(...a) },
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))

jest.mock('@/lib/app/buyerMind', () => ({
  ...jest.requireActual('@/lib/app/buyerMind'),
  buyerMindApi: { brief: async () => jest.requireActual('@/lib/app/buyerMind').EMPTY_VIEW, think: jest.fn() },
}))

const askNumber = jest.fn()
jest.mock('@/lib/app/inbox', () => ({
  ...jest.requireActual('@/lib/app/inbox'),
  inboxApi: { ...jest.requireActual('@/lib/app/inbox').inboxApi, forLead: async () => [], askNumber: (...a: unknown[]) => askNumber(...a) },
}))

const fresh = () => createFixtureApi({ getItem: () => null, setItem: () => undefined })

/** Chat, Details, Projects and Activity are tabs of the one page (22 Dec 2026). */
const openTab = (name: RegExp | string) => fireEvent.click(screen.getByRole('tab', { name }))

beforeEach(() => {
  window.history.replaceState(null, '', '/studio/leads/x')   // the open tab is kept in the address
  fx = fresh()
  spy.updateLead.mockClear()
  spy.createFollowupDraft.mockClear()
})

describe('LeadDetailView', () => {
  it('renders summary, requirement chips, matches and follow-up sections', async () => {
    render(<LeadDetailView id="c1" />)
    const summary = await screen.findByRole('region', { name: 'AI summary' })
    expect(within(summary).getByText(/Wants a 2 BHK/)).toBeInTheDocument()
    expect(within(summary).getByRole('button', { name: 'Schedule a site visit' })).toBeInTheDocument()

    const want = screen.getByRole('region', { name: 'What they want' })
    ;['2 BHK', '₹80 L - ₹90 L', 'Baner', 'In 1-3 months', 'Home loan'].forEach((c) => expect(within(want).getByText(c)).toBeInTheDocument())
    expect(within(want).getByTestId('req-source')).toHaveTextContent('Stated by the buyer')

    expect(screen.getByTestId('followup-line')).toHaveTextContent('No follow-up set')

    openTab('Projects')
    const matches = screen.getByRole('region', { name: 'Matching properties' })
    const first = within(matches).getAllByRole('link')[0]
    expect(first).toHaveAttribute('href', '/studio/listings/l1')
    expect(first).toHaveTextContent('₹85 L')
    expect(first).toHaveTextContent('Inside budget')
    expect(within(first).getByRole('progressbar')).toBeInTheDocument()
  })

  it('primary next action schedules a site visit via PATCH stage, saved with its note', async () => {
    render(<LeadDetailView id="c1" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Schedule a site visit' }))
    const form = screen.getByRole('dialog', { name: 'Move Rohit Deshmukh to Site visit' })
    expect(within(form).getByRole('button', { name: 'Save' })).toBeDisabled()   // nothing changes on one tap
    expect(spy.updateLead).not.toHaveBeenCalled()
    fireEvent.change(within(form).getByRole('textbox', { name: 'Note' }), { target: { value: 'Visit booked for Sunday' } })
    fireEvent.click(within(form).getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(spy.updateLead).toHaveBeenCalledWith('c1', { stage: 'site_visit', note: 'Visit booked for Sunday' }))
    expect(await screen.findByRole('button', { name: 'Site visit', pressed: true })).toBeInTheDocument()
  })

  it('a call next action is named in the summary and called from the bar on top, and empty requirement/matches show plain messages', async () => {
    render(<LeadDetailView id="c3" />)
    const summary = await screen.findByRole('region', { name: 'AI summary' })
    expect(summary).toHaveTextContent('Best next step')
    expect(within(summary).queryByRole('link', { name: 'Call now' })).toBeNull()
    expect(within(screen.getByTestId('contact-bar')).getByRole('link', { name: /Call/ })).toHaveAttribute('href', 'tel:+919767654321')
    expect(screen.getByText('They have not shared what they want yet.')).toBeInTheDocument()
    expect(screen.getByText('No matching listings yet.')).toBeInTheDocument()
  })

  it('puts Call and WhatsApp first, then the stage and follow-up, then the assistant', async () => {
    render(<LeadDetailView id="c1" />)
    const bar = await screen.findByTestId('contact-bar')
    expect(bar.closest('.sticky')).not.toBeNull()   // with the name, the facts and the tabs around it
    const stage = screen.getByRole('heading', { name: 'Move to' })
    const follow = screen.getByRole('region', { name: 'Follow-up' })
    const later = (a: Element, b: Element) => !!(a.compareDocumentPosition(b) & Node.DOCUMENT_POSITION_FOLLOWING)
    expect(later(bar, stage)).toBe(true)
    expect(later(stage, follow)).toBe(true)
    const summary = screen.queryByRole('region', { name: 'AI summary' })
    if (summary) expect(later(follow, summary)).toBe(true)
    expect(later(follow, screen.getByRole('region', { name: 'Buyer brief' }))).toBe(true)
  })

  it('a quick follow-up time PATCHes reminder_at and shows on the lead', async () => {
    render(<LeadDetailView id="c1" />)
    fireEvent.click(within(await screen.findByTestId('contact-bar')).getByRole('button', { name: 'Follow-up' }))
    expect(spy.updateLead).not.toHaveBeenCalled()
    fireEvent.click(within(screen.getByRole('dialog', { name: 'Follow up when?' })).getByRole('button', { name: /^Tomorrow/ }))
    await waitFor(() => expect(spy.updateLead).toHaveBeenCalledWith('c1', { reminder_at: expect.stringMatching(/^\d{4}-\d\d-\d\dT/) }))
    await waitFor(() => expect(screen.getByTestId('followup-line')).toHaveTextContent('Alert tomorrow, 10:00 am'))
    expect(screen.getByTestId('header-followup')).toHaveTextContent('tomorrow 10:00 am')
  })

  it('opens no WhatsApp on the person\u2019s own phone: with no chat to write in, only our approved message is offered', async () => {
    render(<LeadDetailView id="c1" />)
    fireEvent.click(within(await screen.findByTestId('contact-bar')).getByRole('button', { name: 'WhatsApp' }))
    const sheet = within(screen.getByRole('dialog', { name: 'WhatsApp Rohit' }))
    expect(sheet.getByText(/only our approved message until they do/)).toBeInTheDocument()
    expect(sheet.queryByRole('link')).toBeNull()
    expect(document.querySelector('a[href*="wa.me"]')).toBeNull()
  })

  it('follow up next action opens our approved message when there is no chat (site_visit stage lead)', async () => {
    render(<LeadDetailView id="c4" />)
    fireEvent.click(await screen.findByRole('button', { name: 'Follow up' }))
    expect(await screen.findByRole('dialog', { name: /^WhatsApp / })).toBeInTheDocument()
  })
})

let desk = false
jest.mock('@/components/app/agents/useIsOwner', () => ({ ...jest.requireActual('@/components/app/agents/useIsOwner'), useManagesLeads: () => desk }))

describe('LeadDetailView, a lead the owner passed', () => {
  const passTo = (extra: object = {}) => {
    const real = fx.getLead.bind(fx)
    fx.getLead = async (id: string) => ({ ...(await real(id)), passed_to: 'House Deal', ...extra })
  }
  const asDesk = async (work: () => Promise<void>) => {
    desk = true
    try { await work() } finally { desk = false }
  }

  it('shows the same four tabs as any other lead (owner, 25 Dec 2026: all the tabs every time)', async () => {
    passTo()
    render(<LeadDetailView id="c1" />)
    await screen.findByText(/Passed to House Deal\. They work this lead now/)
    expect(screen.getAllByRole('tab').map((t) => t.textContent)).toEqual(['Chat', 'Details', 'Projects', 'Activity'])
    openTab('Activity')
    expect(screen.getByRole('tabpanel', { name: 'Activity' })).toBeVisible()
    openTab('Projects')
    expect(screen.getByRole('tabpanel', { name: 'Projects' })).toBeVisible()
  })

  it('gives the desk every action on top and on Details (owner, 25 Dec 2026: all tabs and functionality)', async () => {
    passTo()
    await asDesk(async () => {
      render(<LeadDetailView id="c1" />)
      await screen.findByText(/Passed to House Deal/)
      const bar = within(screen.getByTestId('contact-bar'))
      expect(bar.getByRole('link', { name: 'Call' })).toBeInTheDocument()
      expect(bar.getByRole('button', { name: 'WhatsApp' })).toBeInTheDocument()
      expect(bar.getByRole('button', { name: 'Follow-up' })).toBeInTheDocument()
      expect(screen.getByRole('button', { name: 'Edit' })).toBeInTheDocument()
      openTab('Details')
      expect(screen.getByRole('region', { name: 'Follow-up' })).toBeInTheDocument()
      expect(screen.getByRole('heading', { name: 'Move to' })).toBeInTheDocument()
      fireEvent.click(bar.getByRole('link', { name: 'Call' }))
      expect(await screen.findByRole('button', { name: 'Answered' })).toBeInTheDocument()
    })
  })

  it('sets the desk’s own follow-up on a passed lead, and says the alert comes to them', async () => {
    passTo({ assigned: { id: 's1', name: 'Rahul Patil', at: null } })
    await asDesk(async () => {
      render(<LeadDetailView id="c1" />)
      await screen.findByText(/Passed to House Deal/)
      fireEvent.click(within(screen.getByTestId('contact-bar')).getByRole('button', { name: 'Follow-up' }))
      const sheet = within(screen.getByRole('dialog'))
      expect(sheet.getByText('You get an alert when the time comes.')).toBeInTheDocument()
      expect(sheet.queryByText(/Rahul gets/)).toBeNull()
    })
  })

  it('leaves the actions out for someone on the desk who cannot move it: they only look', async () => {
    passTo()
    render(<LeadDetailView id="c1" />)
    await screen.findByText(/Passed to House Deal/)
    expect(screen.queryByTestId('contact-bar')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Answered' })).toBeNull()
    expect(screen.queryByRole('region', { name: 'Follow-up' })).toBeNull()
    expect(within(screen.getByTestId('lead-facts')).getByText('With House Deal')).toBeInTheDocument()
    openTab('Chat')
    expect(screen.getByText('No chats with us. House Deal writes to them now.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /own WhatsApp|follow-up/i })).toBeNull()
  })

  it('lets the desk change its stage or take it back, and nobody else', async () => {
    passTo()
    const { unmount } = render(<LeadDetailView id="c1" />)
    await screen.findByText(/Passed to House Deal/)
    expect(screen.queryByRole('button', { name: 'Change stage or take back' })).not.toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Move to' })).not.toBeInTheDocument()
    unmount()
    await asDesk(async () => {
      render(<LeadDetailView id="c1" />)
      fireEvent.click(await screen.findByRole('button', { name: 'Change stage or take back' }))
      const sheet = within(screen.getByRole('dialog'))
      expect(sheet.getByRole('button', { name: 'Take back from House Deal' })).toBeInTheDocument()
      fireEvent.click(sheet.getByRole('button', { name: 'Contacted' }))
      fireEvent.change(screen.getByLabelText('Note'), { target: { value: 'House Deal spoke to them' } })
      fireEvent.click(screen.getByRole('button', { name: 'Save' }))
      await waitFor(() => expect(spy.updateLead).toHaveBeenCalledWith('c1', { stage: 'contacted', note: 'House Deal spoke to them' }))
    })
  })

  it('lets the desk add a note with the chat, and nobody else', async () => {
    passTo()
    const { unmount } = render(<LeadDetailView id="c1" />)
    await screen.findByText(/Passed to House Deal/)
    openTab('Chat')
    expect(screen.queryByRole('button', { name: 'Add a note' })).toBeNull()
    unmount()
    await asDesk(async () => {
      render(<LeadDetailView id="c1" />)
      await screen.findByText(/Passed to House Deal/)
      openTab('Chat')
      const panel = within(screen.getByRole('tabpanel', { name: 'Chat' }))
      fireEvent.click(panel.getByRole('button', { name: 'Add a note' }))
      fireEvent.change(panel.getByLabelText('Add a note'), { target: { value: 'Asked House Deal for an update' } })
      fireEvent.click(panel.getByRole('button', { name: 'Save note' }))
      await waitFor(() => expect(spy.updateLead).toHaveBeenCalledWith('c1', { note: 'Asked House Deal for an update' }))
    })
  })

  it('shows the card the agent got on Details', async () => {
    passTo({ handover: { text: 'New buyer for you from Avasetu\nProject: Mansha Phase-II', at: null } })
    render(<LeadDetailView id="c1" />)
    await screen.findByText(/Passed to House Deal\. They work this lead now/)
    openTab('Details')
    const card = screen.getByRole('region', { name: 'What the agent got' })
    expect(within(card).getByRole('heading', { name: 'What House Deal got' })).toBeInTheDocument()
    expect(within(card).getByText(/Project: Mansha Phase-II/)).toBeInTheDocument()
  })
})

describe('LeadDetailView, a lead from the website chat', () => {
  it('shows the pages they read in that visit, in order', async () => {
    const real = fx.getLead.bind(fx)
    fx.getLead = async (id: string) => ({
      ...(await real(id)),
      pages_read: [{ label: 'Godrej Ivara', path: '/projects/godrej-ivara-kharadi' }, { label: 'Lodha Camelot', path: '/projects/lodha-camelot' },
        { label: 'Kharadi top list', path: '/projects/area/kharadi/top' }],
    })
    render(<LeadDetailView id="c1" />)
    expect(await screen.findByTestId('pages-read')).toHaveTextContent('Read: Godrej Ivara → Lodha Camelot → Kharadi top list')
  })

  it('shows no reading line for a lead without one', async () => {
    render(<LeadDetailView id="c1" />)
    await screen.findByRole('region', { name: 'AI summary' })
    expect(screen.queryByTestId('pages-read')).not.toBeInTheDocument()
  })
})

describe('who wrote each note', () => {
  it('names the person who wrote a note, and leaves out a name an older note does not have', async () => {
    const real = fx.getLead.bind(fx)
    fx.getLead = async (id: string) => ({
      ...(await real(id)),
      notes: [
        { text: 'Old note', ts: new Date(Date.now() - 86_400_000).toISOString() },
        { text: 'Wants a Sunday visit', ts: new Date().toISOString(), by_name: 'Sonal Kale' },
      ],
    })
    render(<LeadDetailView id="c1" />)
    await screen.findByTestId('contact-bar')
    openTab('Chat')
    const notes = await screen.findAllByTestId('timeline-note')
    expect(notes.map((n) => n.textContent)).toEqual([expect.stringContaining('Old note'), expect.stringContaining('Wants a Sunday visit')])   // oldest first
    expect(notes[1]).toHaveTextContent('Team note by Sonal Kale ·')
    expect(notes[1]).toHaveTextContent('buyer can\u2019t see it'.replace('\u2019', "'"))
    expect(notes[0].textContent).not.toMatch(/ by /)
  })
})

it('shows the buyer’s other numbers and an Edit button', async () => {
  await fx.editLead('c1', { other_phones: ['9822099887'] })
  render(<LeadDetailView id="c1" />)
  expect(await screen.findByTestId('other-phones')).toHaveTextContent('Also: +91 98220 99887')
  expect(within(screen.getByTestId('other-phones')).getByRole('link')).toHaveAttribute('href', 'tel:+919822099887')
  fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
  expect(screen.getByRole('dialog', { name: 'Edit buyer' })).toBeInTheDocument()
})

describe('LeadDetailView, a lead whose number is hidden from this person', () => {
  const hiddenLead = async (real: (id: string) => ReturnType<AppApi['getLead']>, id: string, extra: object = {}) => ({
    ...(await real(id)), phone: '', phone_locked: true, can_whatsapp: true, other_phones: [],
    number: { hidden: true, hidden_from: 'me', buyer_asked: null, request: null }, ...extra,
  })

  it('shows no number, Call, Log call, Edit or own-WhatsApp drafts, and keeps Studio WhatsApp and the stage', async () => {
    const real = fx.getLead.bind(fx)
    fx.getLead = (id: string) => hiddenLead(real, id)
    render(<LeadDetailView id="c1" />)
    expect(await screen.findByTestId('number-hidden')).toHaveTextContent('Message them from Studio')
    // the actions stay (WhatsApp from Studio, Follow-up, Not interested) but nothing on them calls or opens the buyer's number
    expect(within(screen.getByTestId('contact-bar')).queryByRole('link')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Answered' })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Edit' })).toBeNull()
    expect(screen.queryByRole('link', { name: /Call/ })).toBeNull()
    expect(screen.getByRole('button', { name: 'Contacted' })).toBeInTheDocument()
    openTab('Chat')
    expect(screen.getByRole('button', { name: /Message from .* WhatsApp/ })).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Draft follow-up' })).toBeNull()
  })

  it('asks the team for the number with a reason, and says the request is waiting', async () => {
    const real = fx.getLead.bind(fx)
    fx.getLead = (id: string) => hiddenLead(real, id, { number: { hidden: true, hidden_from: 'me', buyer_asked: 'buyer_visit', request: null } })
    askNumber.mockResolvedValue({ hidden: true, hidden_from: 'me', buyer_asked: 'buyer_visit',
      request: { status: 'waiting', why: 'asked', why_text: '', note: 'Call after 6', asked_at: new Date().toISOString(), asked_by: 'me',
        decided_at: null, decided_by: null, decided_note: null } })
    render(<LeadDetailView id="c1" />)
    const panel = await screen.findByTestId('number-hidden')
    expect(panel).toHaveTextContent('The buyer asked for a site visit.')
    fireEvent.change(within(panel).getByRole('textbox', { name: 'Why you need the number' }), { target: { value: 'Call after 6' } })
    fireEvent.click(within(panel).getByRole('button', { name: 'Ask for the number' }))
    await waitFor(() => expect(askNumber).toHaveBeenCalledWith('c1', 'Call after 6'))
    expect(await within(panel).findByRole('status')).toHaveTextContent('You asked for the number')
    expect(within(panel).getByRole('button', { name: 'Update my request' })).toBeInTheDocument()
  })
})

describe('a note on a buyer still waiting', () => {
  it('asks whether the request is finished, and marks it done only on yes', async () => {
    const request = jest.spyOn(deskApi, 'request').mockResolvedValue({ request: { kind: 'floor_plans', label: 'Floor plans', at: '2026-12-12T05:30:00Z' } })
    const done = jest.spyOn(deskApi, 'done').mockResolvedValue({ ok: true })
    render(<LeadDetailView id="c1" />)
    await screen.findByRole('region', { name: 'AI summary' })
    openTab('Chat')
    fireEvent.click(await screen.findByRole('button', { name: 'Add a note' }))
    fireEvent.change(screen.getByLabelText('Add a note'), { target: { value: 'Sent from my phone' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save note' }))
    const ask = await screen.findByTestId('finished-ask')
    expect(ask).toHaveTextContent('Is this request finished? Floor plans')
    expect(request).toHaveBeenCalledWith('c1')
    expect(done).not.toHaveBeenCalled()
    fireEvent.click(within(ask).getByRole('button', { name: "Yes, it's finished" }))
    await waitFor(() => expect(done).toHaveBeenCalledWith('c1', 'Confirmed finished'))
    expect(await screen.findByText('Marked done.')).toBeInTheDocument()
    expect(screen.queryByTestId('finished-ask')).toBeNull()
    request.mockRestore()
    done.mockRestore()
  })
})
