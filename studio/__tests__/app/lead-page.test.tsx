/** The one page for a lead (docs/plan/agent-teams.md, 22 Dec 2026): tabs, writing without leaving, follow-ups, not interested, nearby. */
import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { LeadDetailView } from '@/components/app/LeadDetailView'
import { createFixtureApi } from '@/lib/app/fixtures'
import type { InboxThreadFull } from '@/lib/app/inbox'
import type { AppApi, LeadDetail, Nearby } from '@/lib/app/types'

let fx: AppApi
let over: Partial<LeadDetail> = {}
let briefView: unknown = null
const updateLead = jest.fn()
const getNearby = jest.fn()
jest.mock('@/lib/app/client', () => ({
  api: {
    getLead: async (id: string) => ({ ...(await fx.getLead(id)), ...over }),
    listListings: () => fx.listListings(),
    createFollowupDraft: (id: string, l: 'en' | 'hi' | 'mr') => fx.createFollowupDraft(id, l),
    updateLead: (...a: unknown[]) => { updateLead(...a); return (fx.updateLead as (...x: unknown[]) => unknown)(...a) },
    getNearby: (...a: unknown[]) => getNearby(...a),
  },
  errorMessage: (e: Error) => e.message,
  isFixtureMode: () => false,
}))
jest.mock('@/lib/app/buyerMind', () => ({
  ...jest.requireActual('@/lib/app/buyerMind'),
  buyerMindApi: { brief: async () => briefView ?? jest.requireActual('@/lib/app/buyerMind').EMPTY_VIEW, think: jest.fn() },
}))
const forLead = jest.fn()
const start = jest.fn()
const opening = jest.fn()
const suggestForLead = jest.fn()
const reply = jest.fn()
const done = jest.fn()
jest.mock('@/lib/app/inbox', () => ({
  ...jest.requireActual('@/lib/app/inbox'),
  inboxApi: { forLead: (id: string) => forLead(id), startWithLead: (id: string) => start(id), opening: (id: string) => opening(id), suggestForLead: (...a: unknown[]) => suggestForLead(...a), reply: (...a: unknown[]) => reply(...a), done: (id: string) => done(id) },
}))
const mockPush = jest.fn()
jest.mock('next/navigation', () => ({ useRouter: () => ({ push: mockPush, replace: mockPush }) }))
const turnOn = jest.fn()
let alerts: 'on' | 'off' = 'off'
jest.mock('@/lib/app/phone', () => ({
  ...jest.requireActual('@/lib/app/phone'),
  getPushStatus: async () => ({ enabled: true, public_key: 'k', phones: 0 }), alertsOn: async () => alerts === 'on', pushSupported: () => true,
  turnOnAlerts: () => turnOn(),
}))

const chat = (o: Partial<InboxThreadFull> = {}): InboxThreadFull => ({
  id: 'wa-1', channel: 'whatsapp', name: 'Rohit', phone: '', role: 'buyer', last_text: 'hi', last_from: 'them', last_at: new Date().toISOString(), needs_you: true, lead_id: 'c1',
  lead_saved: true, window_open: true, opted_out: false, can_reply: true, summary: '', messages: 1, passed: null, passed_at: null, bot_paused_until: null, passed_to_name: null,
  thread: [{ from: 'them', text: 'Is it still there?', at: new Date().toISOString(), status: null, error: null }], ...o,
})
const near = (o: Partial<Nearby> = {}): Nearby => ({
  km: 2, from: { kind: 'project', name: 'Baner Heights' }, total: 3,
  items: [{ slug: 'a', name: 'Green Courtyard', url: '/pune/baner/green-courtyard', area: 'Baner', km: 0.42, bhk: '2, 3 BHK', price_label: 'From ₹85 L', possession: 'Dec 2028', sold_out: false },
    { slug: 'b', name: 'Palm Enclave', url: '/pune/baner/palm', area: 'Baner', km: 1.13, bhk: null, price_label: null, possession: null, sold_out: true }],
  same_area: [{ slug: 'c', name: 'Sunrise Homes', url: 'https://avasetu.in/pune/baner/sunrise', area: 'Baner', km: null, bhk: '1', price_label: null, possession: null, sold_out: false }], ...o,
})
const tab = (name: RegExp | string) => screen.getByRole('tab', { name })
const bar = () => within(screen.getByTestId('contact-bar'))
async function openLead(id = 'c1') {
  const view = render(<LeadDetailView id={id} />)
  await screen.findByTestId('contact-bar')
  return view
}

beforeAll(() => {
  Object.defineProperty(window, 'Notification', { configurable: true, value: { permission: 'default' } })
})
beforeEach(() => {
  window.history.replaceState(null, '', '/studio/leads/c1')
  fx = createFixtureApi({ getItem: () => null, setItem: () => undefined })
  over = {}
  briefView = null
  alerts = 'off'
  ;[updateLead, getNearby, forLead, start, opening, suggestForLead, reply, done, mockPush, turnOn].forEach((m) => m.mockReset())
  forLead.mockResolvedValue([])
  opening.mockResolvedValue({ can_write: false, text: 'Namaste, this is Avasetu.' })
  getNearby.mockResolvedValue(near())
})

describe('tabs', () => {
  it('opens on Details, or on Chat while the buyer waits, and keeps the open tab in the address', async () => {
    const { unmount } = await openLead()
    expect(tab('Details')).toHaveAttribute('aria-selected', 'true')
    unmount()
    forLead.mockResolvedValue([chat()])
    await openLead()
    expect(tab(/Chat/)).toHaveAttribute('aria-selected', 'true')
    expect(tab(/Chat/)).toHaveTextContent('1 waiting for you')
    expect(screen.queryByRole('tabpanel', { name: 'Details' })).toBeNull()
    fireEvent.click(tab('Activity'))
    expect(window.location.search).toBe('?view=activity')
    expect(screen.getByRole('tabpanel', { name: 'Activity' })).toBeInTheDocument()
  })

  it('opens the tab the address names, and goes back to the Inbox when it came from there', async () => {
    window.history.replaceState(null, '', '/studio/leads/c1?view=chat&back=inbox')
    await openLead()
    expect(tab('Chat')).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('link', { name: 'Back' })).toHaveAttribute('href', '/studio/inbox')
  })

  it('the name, project, price, stage, holder and follow-up stay on top of every tab', async () => {
    over = { assigned: { id: 'p', name: 'Priya Shah', at: null } }
    await openLead()
    for (const t of [/Chat/, /Details/, /Projects/, /Activity/]) {
      fireEvent.click(tab(t))
      expect(screen.getByRole('heading', { level: 1, name: 'Rohit Deshmukh' })).toBeInTheDocument()
      expect(screen.getByTestId('header-project')).toHaveTextContent('Baner Heights · ₹82–94 L (2 BHK)')
      expect(screen.getByTestId('lead-facts')).toHaveTextContent('NewWith PriyaNo follow-up')
    }
    await waitFor(() => expect(getNearby).toHaveBeenCalled())
  })

  it('a wide screen shows the chat beside the other three', async () => {
    const was = window.matchMedia
    window.matchMedia = ((q: string) => ({ matches: q.includes('1280'), addEventListener: () => undefined, removeEventListener: () => undefined })) as unknown as typeof window.matchMedia
    forLead.mockResolvedValue([chat()])
    await openLead()
    expect(screen.getByRole('region', { name: 'Chat' })).toBeInTheDocument()
    expect(screen.getAllByRole('tab').map((x) => x.textContent)).toEqual(['Details', 'Projects', 'Activity'])
    expect(screen.getByRole('tabpanel', { name: 'Details' })).toBeInTheDocument()
    fireEvent.click(tab('Activity'))
    expect(screen.getByRole('region', { name: 'Chat' })).toBeInTheDocument()
    window.matchMedia = was
  })
})

// owner, 22 Dec 2026: "Suggested reply is what we have in Details, whereas in WhatsApp it's different"
describe("the buyer brief's suggested reply", () => {
  const WORDS = 'Hi Rohit, shall we visit on Saturday?'
  const thought = (at: string) => ({
    at, outcome: 'done', lookups: [], profile: null,
    brief: { buyer: '2 BHK buyer', implied: [], unknown: [], asked_for: null, can_answer: 'yes', flags: [], alternatives: [], price_idea: null, next_step: null, when: 'today',
      temperature: 'warm', draft: WORDS, why: null, confidence: 'high', problems: [], by: 'mind' },
  })
  const ago = (min: number) => new Date(Date.now() - min * 60_000).toISOString()

  it('opens in the one message box from Details, and WhatsApp starts from the same words', async () => {
    briefView = thought(ago(5))
    const { unmount } = await openLead()
    fireEvent.click(await screen.findByRole('button', { name: 'Edit and send' }))
    expect(tab('Chat')).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByLabelText('Your message')).toHaveValue(WORDS)
    unmount()
    window.history.replaceState(null, '', '/studio/leads/c1')
    await openLead()
    await screen.findByRole('button', { name: 'Edit and send' })
    fireEvent.click(bar().getByRole('button', { name: 'WhatsApp' }))
    const sheet = within(screen.getByRole('dialog'))
    fireEvent.click(sheet.getByRole('button', { name: 'Write your own message' }))
    expect(sheet.getByLabelText('Your message')).toHaveValue(WORDS)
  })

  it('goes to the open chat, and a reply already half written is kept with the brief offered under it', async () => {
    briefView = thought(ago(-5))
    forLead.mockResolvedValue([chat()])
    await openLead()
    const box = screen.getByRole('textbox', { name: 'Reply on WhatsApp' })
    fireEvent.change(box, { target: { value: 'My own words' } })
    fireEvent.click(tab('Details'))
    fireEvent.click(await screen.findByRole('button', { name: 'Edit and send' }))
    expect(screen.getByRole('textbox', { name: 'Reply on WhatsApp' })).toHaveValue('My own words')
    fireEvent.click(screen.getByRole('button', { name: /From the buyer brief/ }))
    expect(screen.getByRole('textbox', { name: 'Reply on WhatsApp' })).toHaveValue(WORDS)
    expect(reply).not.toHaveBeenCalled()
  })

  it('is not offered in the chat once the buyer wrote after it, and Details says so', async () => {
    briefView = thought(ago(60))
    forLead.mockResolvedValue([chat()])
    await openLead()
    fireEvent.click(tab('Details'))
    expect(await screen.findByText(/They wrote after this/)).toBeInTheDocument()
    fireEvent.click(tab(/Chat/))
    expect(screen.queryByRole('button', { name: /From the buyer brief/ })).toBeNull()
  })
})

describe('writing without leaving the page', () => {
  it('our WhatsApp goes out, the page stays, and the message shows in Chat', async () => {
    forLead.mockResolvedValueOnce([])
    forLead.mockResolvedValue([chat({ can_reply: false, window_open: false, needs_you: false, follow_up_sent_at: new Date().toISOString(),
      thread: [{ from: 'you', text: 'Hello from Avasetu', at: new Date().toISOString(), status: 'sent', error: null }] })])
    start.mockResolvedValue({ id: 'wa-1', sent: true })
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'WhatsApp' }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: /Message from .* WhatsApp/ }))
    expect(await screen.findByText('Namaste, this is Avasetu.')).toBeInTheDocument()
    expect(start).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Send this message' }))
    await waitFor(() => expect(within(screen.getByRole('tabpanel', { name: /Chat/ })).getByText('Hello from Avasetu')).toBeInTheDocument())
    expect(start).toHaveBeenCalledWith('c1')
    expect(screen.getByRole('status')).toHaveTextContent('Our WhatsApp message went out')
    expect(screen.queryByRole('dialog')).toBeNull()
    expect(mockPush).not.toHaveBeenCalled()
    // one follow-up a day: it is not offered again
    expect(screen.queryByRole('button', { name: /Message from .* WhatsApp/ })).toBeNull()
  })

  it('the WhatsApp in Chat shows our message to read first too, and sends nothing on that tap', async () => {
    forLead.mockResolvedValue([])
    await openLead()
    fireEvent.click(tab('Chat'))
    fireEvent.click(within(screen.getByRole('tabpanel', { name: /Chat/ })).getByRole('button', { name: /Message from .* WhatsApp/ }))
    expect(await within(screen.getByRole('dialog')).findByText('Namaste, this is Avasetu.')).toBeInTheDocument()
    expect(start).not.toHaveBeenCalled()
  })

  it('WhatsApp offers a message of your own first: the AI drafts it, you change it, your phone sends it', async () => {
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'WhatsApp' }))
    const sheet = within(screen.getByRole('dialog'))
    fireEvent.click(sheet.getByRole('button', { name: 'Write your own message' }))
    const box = await sheet.findByLabelText('Your message')
    fireEvent.change(box, { target: { value: 'Can we meet on Sunday?' } })
    expect(sheet.getByRole('link', { name: 'Send on WhatsApp' })).toHaveAttribute('href', expect.stringContaining(encodeURIComponent('Can we meet on Sunday?')))
    expect(start).not.toHaveBeenCalled()
  })

  it('Draft follow-up has the reply box\'s AI help: other messages, one-tap changes and a note written up, in the language picked', async () => {
    suggestForLead.mockResolvedValueOnce({ replies: [{ text: 'Shall we visit on Sunday?', why: 'AI draft' }], about: null, language: 'en' })
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'WhatsApp' }))
    const sheet = within(screen.getByRole('dialog'))
    fireEvent.click(sheet.getByRole('button', { name: 'Write your own message' }))
    const box = await sheet.findByLabelText('Your message')
    fireEvent.click(sheet.getByRole('button', { name: 'Suggest message' }))
    fireEvent.click(await sheet.findByRole('button', { name: /Shall we visit on Sunday/ }))
    expect(box).toHaveValue('Shall we visit on Sunday?')
    expect(suggestForLead).toHaveBeenLastCalledWith('c1', 'en', undefined)

    suggestForLead.mockResolvedValueOnce({ replies: [], about: null, language: 'en' })
    fireEvent.click(sheet.getByRole('button', { name: 'Shorter' }))
    expect(await sheet.findByText(/no version that passed the fact checks/)).toBeInTheDocument()
    expect(suggestForLead).toHaveBeenLastCalledWith('c1', 'en', { draft: 'Shall we visit on Sunday?', steer: 'shorter' })
    expect(box).toHaveValue('Shall we visit on Sunday?')

    fireEvent.click(sheet.getByRole('button', { name: 'MR' }))
    await sheet.findByLabelText('Your message')
    suggestForLead.mockRejectedValueOnce(new Error('The AI is busy'))
    fireEvent.change(sheet.getByLabelText('Tell the AI what to say'), { target: { value: 'visit sat 11' } })
    fireEvent.click(sheet.getByRole('button', { name: 'Write it' }))
    expect(await sheet.findByText('The AI is busy')).toBeInTheDocument()
    expect(suggestForLead).toHaveBeenLastCalledWith('c1', 'mr', expect.objectContaining({ note: 'visit sat 11' }))
    expect(sheet.getByLabelText('Tell the AI what to say')).toHaveValue('visit sat 11')
    expect(start).not.toHaveBeenCalled()
  })

  it('says why when our WhatsApp did not go out', async () => {
    start.mockRejectedValue(new Error('WhatsApp is not connected'))
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'WhatsApp' }))
    fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: /Message from .* WhatsApp/ }))
    expect(await screen.findByText('Namaste, this is Avasetu.')).toBeInTheDocument()
    expect(start).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Send this message' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('WhatsApp is not connected')
  })

  it('a half-written reply is there after looking at another tab and after the chats are read again', async () => {
    forLead.mockImplementation(async () => [chat()])
    await openLead()
    const box = () => screen.getByRole('textbox', { name: 'Reply on WhatsApp' })
    fireEvent.change(box(), { target: { value: 'Yes, come on Sun' } })
    fireEvent.click(tab('Details'))
    expect(screen.queryByRole('textbox', { name: 'Reply on WhatsApp' })).toBeNull()
    await act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
    expect(forLead).toHaveBeenCalledTimes(2)
    fireEvent.click(tab(/Chat/))
    expect(box()).toHaveValue('Yes, come on Sun')
  })

  it('a reply shows in the chat and does not turn the page to another tab', async () => {
    const after = chat({ needs_you: false, thread: [...chat().thread, { from: 'you', text: 'Yes it is', at: new Date().toISOString(), status: 'sent', error: null }] })
    forLead.mockResolvedValueOnce([chat()])
    forLead.mockResolvedValue([after])
    reply.mockResolvedValue(after)
    await openLead()
    fireEvent.change(screen.getByRole('textbox', { name: 'Reply on WhatsApp' }), { target: { value: 'Yes it is' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    expect(await screen.findByText('Yes it is')).toBeInTheDocument()
    await waitFor(() => expect(forLead).toHaveBeenCalledTimes(2))
    expect(tab('Chat')).toHaveAttribute('aria-selected', 'true')
  })

  it('a buyer who said STOP is not offered WhatsApp anywhere on the page', async () => {
    forLead.mockResolvedValue([chat({ opted_out: true, can_reply: false, needs_you: false })])
    await openLead()
    fireEvent.click(tab('Chat'))
    expect(screen.getByText('They replied STOP. Do not message them on WhatsApp.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Message from .* WhatsApp/ })).toBeNull()
    fireEvent.click(bar().getByRole('button', { name: 'WhatsApp' }))
    const sheet = within(screen.getByRole('dialog'))
    expect(sheet.queryByRole('button', { name: /Message from/ })).toBeNull()
    expect(sheet.queryByRole('link')).toBeNull()
  })

  it('a comment links its post and is marked done here, as in the Inbox; nothing sends the person to the Inbox', async () => {
    const c = chat({ id: 'cm-1', channel: 'instagram_comment', can_reply: false, window_open: false, post_url: 'https://instagram.com/p/1', reason: 'they asked for the price' })
    forLead.mockResolvedValue([c])
    done.mockResolvedValue({ ...c, needs_you: false })
    await openLead()
    expect(screen.getByRole('link', { name: 'Open the post on Instagram' })).toHaveAttribute('href', 'https://instagram.com/p/1')
    expect(screen.queryByRole('link', { name: /Open this chat/ })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    await waitFor(() => expect(done).toHaveBeenCalledWith('cm-1'))
  })
})

describe('after Call', () => {
  it('asks how the call went on the tab they are on, and saves the answer with its note', async () => {
    forLead.mockResolvedValue([chat()])
    await openLead()
    const call = bar().getByRole('link', { name: 'Call' })
    call.addEventListener('click', (e) => e.preventDefault())
    fireEvent.click(call)
    expect(screen.getByText('How did the call go?')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Answered' }))
    fireEvent.change(screen.getByRole('textbox', { name: 'Note' }), { target: { value: 'Visit on Sunday' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c1', { call: 'answered', note: 'Visit on Sunday' }))
    await waitFor(() => expect(screen.queryByText('How did the call go?')).toBeNull())
  })
})

describe('follow-up', () => {
  const sheet = () => within(screen.getByRole('dialog', { name: 'Follow up when?' }))

  it('sends the date and time picked, converted from this phone’s clock, and says when the alert comes', async () => {
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'Follow-up' }))
    const at = new Date(Date.now() + 3 * 86400000)
    at.setHours(17, 30, 0, 0)
    const two = (n: number) => String(n).padStart(2, '0')
    fireEvent.change(sheet().getByLabelText('Or pick a date and time'), { target: { value: `${at.getFullYear()}-${two(at.getMonth() + 1)}-${two(at.getDate())}T17:30` } })
    fireEvent.click(sheet().getByRole('button', { name: /^Alert me .*5:30 pm$/ }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c1', { reminder_at: at.toISOString() }))
    expect(await screen.findByRole('status')).toHaveTextContent(/you get an alert .*5:30 pm/)
  })

  it('refuses a time that has passed', async () => {
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'Follow-up' }))
    fireEvent.change(sheet().getByLabelText('Or pick a date and time'), { target: { value: '2020-01-01T10:00' } })
    expect(sheet().getByRole('alert')).toHaveTextContent('That time has passed')
    expect(sheet().getByRole('button', { name: 'Set the alert' })).toBeDisabled()
  })

  it('Remove sends null', async () => {
    over = { reminder_at: new Date(Date.now() + 86400000).toISOString() }
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'Follow-up' }))
    fireEvent.click(sheet().getByRole('button', { name: 'Remove' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c1', { reminder_at: null }))
  })

  it('says alerts are off on this phone and turns them on there', async () => {
    turnOn.mockResolvedValue('granted')
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'Follow-up' }))
    expect(await sheet().findByTestId('alerts-state')).toHaveTextContent('Alerts are off on this phone')
    fireEvent.click(sheet().getByRole('button', { name: 'Turn on alerts' }))
    await waitFor(() => expect(sheet().getByTestId('alerts-state')).toHaveTextContent('Alerts are on for this phone'))
  })

  it('is there for a hidden number too, and names the sales person who gets the alert', async () => {
    over = { phone: '', phone_locked: true, can_whatsapp: true, assigned: { id: 'p', name: 'Priya Shah', at: null } }
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'Follow-up' }))
    expect(sheet().getByText('Priya gets an alert when the time comes.')).toBeInTheDocument()
    expect(bar().getByRole('button', { name: 'Ask number' })).toBeInTheDocument()
  })
})

describe('not interested', () => {
  it('one tap asks, one saves the lead as lost with the reason, and it can be reopened', async () => {
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'Not interested' }))
    expect(updateLead).not.toHaveBeenCalled()
    fireEvent.click(within(screen.getByRole('dialog', { name: 'Rohit is not interested?' })).getByRole('button', { name: 'Not interested' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c1', { stage: 'lost', outcome: { lost_reason: 'not_interested' } }))
    expect(await screen.findByTestId('outcome-summary')).toHaveTextContent('Lost: not interested')
    expect(bar().queryByRole('button', { name: 'Follow-up' })).toBeNull()
    fireEvent.click(bar().getByRole('button', { name: 'Reopen this lead' }))
    expect(screen.getByRole('form', { name: /Move to Contacted/ })).toBeInTheDocument()
  })

  it('sends the note when one was written', async () => {
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'Not interested' }))
    const sheet = within(screen.getByRole('dialog'))
    fireEvent.change(sheet.getByRole('textbox'), { target: { value: 'Moving to Mumbai' } })
    fireEvent.click(sheet.getByRole('button', { name: 'Not interested' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c1', { stage: 'lost', outcome: { lost_reason: 'not_interested' }, note: 'Moving to Mumbai' }))
  })
})

describe('projects nearby', () => {
  const region = () => within(screen.getByRole('region', { name: 'Projects nearby' }))

  it('is read only once the tab is opened; lists distances, sold-out ones and the ones without a distance', async () => {
    await openLead()
    expect(getNearby).not.toHaveBeenCalled()
    fireEvent.click(tab('Projects'))
    expect(region().getByRole('status')).toBeInTheDocument()
    const first = await region().findByRole('link', { name: 'Green Courtyard' })
    expect(getNearby).toHaveBeenCalledWith('c1', 2)
    expect(first).toHaveAttribute('target', '_blank')
    const rows = region().getAllByTestId('nearby-row')
    expect(rows[0]).toHaveTextContent('400 m')
    expect(rows[0]).toHaveTextContent('2, 3 BHK · Dec 2028 · Baner')
    expect(rows[1]).toHaveTextContent('Sold out')
    expect(within(rows[1]).queryByRole('button')).toBeNull()
    expect(region().getByText(/we have not checked their exact place, so the distance is not known/)).toBeInTheDocument()
    fireEvent.click(tab('Details'))
    fireEvent.click(tab('Projects'))
    expect(getNearby).toHaveBeenCalledTimes(1)
    fireEvent.click(region().getByRole('button', { name: '5 km' }))
    await waitFor(() => expect(getNearby).toHaveBeenLastCalledWith('c1', 5))
    await region().findAllByTestId('nearby-row')
  })

  it('says when it measures from the middle of the area, not from the project', async () => {
    getNearby.mockResolvedValue(near({ from: { kind: 'area', name: 'Baner' } }))
    await openLead()
    fireEvent.click(tab('Projects'))
    expect(await region().findByText('2 within 2 km of the middle of Baner, nearest first.')).toBeInTheDocument()
  })

  it('Send to buyer adds the project to what is typed in the reply box and sends nothing', async () => {
    forLead.mockResolvedValue([chat()])
    await openLead()
    fireEvent.change(screen.getByRole('textbox', { name: 'Reply on WhatsApp' }), { target: { value: 'Hi Rohit' } })
    fireEvent.click(tab('Projects'))
    fireEvent.click(await region().findByRole('button', { name: 'Send Green Courtyard to buyer' }))
    expect(screen.getByRole('textbox', { name: 'Reply on WhatsApp' })).toHaveValue('Hi Rohit\n\nGreen Courtyard, Baner\nhttps://avasetu.in/pune/baner/green-courtyard')
    expect(reply).not.toHaveBeenCalled()
    expect(start).not.toHaveBeenCalled()
  })

  it('with no chat to answer it becomes a message for their own WhatsApp; with the number hidden it waits for the buyer', async () => {
    const { unmount } = await openLead()
    fireEvent.click(tab('Projects'))
    fireEvent.click(await region().findByRole('button', { name: 'Send Green Courtyard to buyer' }))
    expect((screen.getByLabelText('Your message') as HTMLTextAreaElement).value).toContain('/pune/baner/green-courtyard')
    unmount()
    window.history.replaceState(null, '', '/studio/leads/c1')
    over = { phone: '', phone_locked: true, can_whatsapp: true }
    await openLead()
    fireEvent.click(tab('Projects'))
    fireEvent.click(await region().findByRole('button', { name: 'Send Green Courtyard to buyer' }))
    expect(screen.getByTestId('waiting-text')).toHaveTextContent('Green Courtyard, Baner')
    // they answered: it is in the box now
    forLead.mockResolvedValue([chat()])
    await act(async () => { document.dispatchEvent(new Event('visibilitychange')) })
    expect(await screen.findByRole('textbox', { name: 'Reply on WhatsApp' })).toHaveValue('Green Courtyard, Baner\nhttps://avasetu.in/pune/baner/green-courtyard')
    expect(screen.queryByTestId('waiting-text')).toBeNull()
  })

  it('says what is missing: nothing within 2 km, no place known, and an error with a retry', async () => {
    getNearby.mockResolvedValueOnce(near({ items: [], same_area: [], total: 0 }))
    const { unmount } = await openLead()
    fireEvent.click(tab('Projects'))
    expect(await region().findByText('No other project we know of within 2 km.')).toBeInTheDocument()
    fireEvent.click(region().getByRole('button', { name: 'Look within 5 km' }))
    await region().findAllByTestId('nearby-row')
    unmount()
    getNearby.mockResolvedValueOnce(near({ from: null, items: [], same_area: [], total: 0 }))
    const second = await openLead()
    expect(await region().findByText(/do not know which project or area/)).toBeInTheDocument()
    second.unmount()
    getNearby.mockRejectedValueOnce(new Error('Cannot reach the server'))
    await openLead()
    expect(await region().findByRole('alert')).toHaveTextContent('Cannot reach the server')
    fireEvent.click(region().getByRole('button', { name: 'Try again' }))
    expect(await region().findAllByTestId('nearby-row')).toHaveLength(3)
  })
})

describe('opened from a card’s button', () => {
  const openOn = async (what: string) => {
    window.history.replaceState(null, '', `/studio/leads/c1?do=${what}&back=pipeline`)
    render(<LeadDetailView id="c1" doing={what} />)
    await screen.findByTestId('contact-bar')
  }

  it('Call asks how it went, and the arrow goes back to the Pipeline; the address forgets the button', async () => {
    await openOn('call')
    expect(await screen.findByText(/How did the call go/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back' })).toHaveAttribute('href', '/studio/pipeline')
    expect(window.location.search).toBe('?back=pipeline')
    expect(updateLead).not.toHaveBeenCalled()
  })

  it('WhatsApp opens the choices and sends nothing', async () => {
    await openOn('whatsapp')
    expect(await screen.findByRole('dialog', { name: 'WhatsApp Rohit' })).toBeInTheDocument()
    expect(start).not.toHaveBeenCalled()
  })

  it('Reply opens the chat they wrote in', async () => {
    forLead.mockResolvedValue([chat()])
    await openOn('reply')
    expect(tab(/Chat/)).toHaveAttribute('aria-selected', 'true')
    await waitFor(() => expect(document.activeElement?.id).toBe('reply-wa-1'))
    expect(reply).not.toHaveBeenCalled()
  })
})
