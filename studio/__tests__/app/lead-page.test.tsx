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
  lead_saved: true, window_open: true, opted_out: false, can_reply: true, summary: '', messages: 1, passed: null, passed_at: null, passed_to_name: null,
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

  it('opens the tab the address names', async () => {
    window.history.replaceState(null, '', '/studio/leads/c1?view=chat&back=inbox')
    await openLead()
    expect(tab('Chat')).toHaveAttribute('aria-selected', 'true')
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

  it('one scroll for the page: a long chat shows its newest and brings the earlier ones on a tap', async () => {
    const thread = Array.from({ length: 12 }, (_, i) => ({ from: 'them' as const, text: `Message ${i + 1}`, at: new Date(Date.now() - (12 - i) * 60_000).toISOString(), status: null, error: null }))
    forLead.mockResolvedValue([chat({ thread })])
    await openLead()
    fireEvent.click(tab(/Chat/))
    const line = screen.getByRole('list', { name: 'Chats and notes' })
    expect(line.className).not.toMatch(/overflow-y-auto|max-h-\[/)
    expect(line).not.toHaveTextContent('Message 4')
    expect(line).toHaveTextContent('Message 12')
    fireEvent.click(screen.getByRole('button', { name: 'Show 4 earlier' }))
    expect(line).toHaveTextContent('Message 1')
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

// owner, 2 Jan 2027: "Scroll bar for both chat and details, desktops. Ai summary can be links popup"
describe('a computer', () => {
  let was: typeof window.matchMedia
  beforeEach(() => {
    was = window.matchMedia
    window.matchMedia = ((q: string) => ({ matches: q.includes('1280'), addEventListener: () => undefined, removeEventListener: () => undefined })) as unknown as typeof window.matchMedia
  })
  afterEach(() => { window.matchMedia = was })

  it('scrolls the chat and the details each by itself', async () => {
    forLead.mockResolvedValue([chat()])
    await openLead()
    const column = screen.getByRole('region', { name: 'Chat' })
    expect(column).toHaveClass('overflow-y-auto')
    expect(column).toHaveAttribute('data-lead-scroll')   // the newest message is brought into sight inside it
    const side = screen.getByRole('tabpanel', { name: 'Details' }).parentElement!
    expect(side).toHaveClass('overflow-y-auto')
    expect(column).not.toContainElement(side)
    side.scrollTop = 200
    fireEvent.click(tab('Projects'))
    expect(side.scrollTop).toBe(0)
  })

  it('keeps the AI to one line, and opens the summary and brief over the page', async () => {
    forLead.mockResolvedValue([chat()])
    await openLead()
    expect(screen.queryByRole('region', { name: 'AI summary' })).toBeNull()
    expect(screen.queryByRole('region', { name: 'Buyer brief' })).toBeNull()
    expect(screen.queryByRole('region', { name: 'AI suggestion' })).toBeNull()
    fireEvent.click(within(screen.getByTestId('ai-line')).getByRole('button', { name: 'Summary' }))
    const popup = within(screen.getByRole('dialog', { name: 'AI summary' }))
    expect(popup.getByRole('region', { name: 'AI summary' })).toBeInTheDocument()
    expect(popup.getByRole('region', { name: 'Buyer brief' })).toBeInTheDocument()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(screen.queryByRole('dialog', { name: 'AI summary' })).toBeNull()
  })

  it('says the next step on the line, and closes the popup when its reply goes to the box', async () => {
    briefView = { at: new Date().toISOString(), outcome: 'done', lookups: [], profile: null,
      brief: { buyer: '2 BHK buyer', implied: [], unknown: [], asked_for: null, can_answer: 'yes', flags: [], alternatives: [], price_idea: null, next_step: 'Offer Sunday 11', when: 'today',
        temperature: 'warm', draft: 'Shall we say Sunday?', why: null, confidence: 'high', problems: [], by: 'mind' } }
    forLead.mockResolvedValue([chat({ thread: [{ from: 'them', text: 'Sunday?', at: new Date(Date.now() - 3_600_000).toISOString(), status: null, error: null }] })])
    over = { notes: [] }
    await openLead()
    await waitFor(() => expect(screen.getByTestId('ai-line')).toHaveTextContent('AI: Offer Sunday 11'))
    fireEvent.click(screen.getByRole('button', { name: 'Summary' }))
    fireEvent.click(screen.getByRole('button', { name: 'Edit and send' }))
    expect(screen.queryByRole('dialog', { name: 'AI summary' })).toBeNull()
    expect(screen.getByRole('textbox', { name: 'Reply on WhatsApp' })).toHaveValue('Shall we say Sunday?')
    expect(reply).not.toHaveBeenCalled()
  })
})

it('a long note shows two lines until More is tapped; a short one has no button', async () => {
  over = { notes: [{ text: 'Rang, no answer.', ts: new Date(Date.now() - 120_000).toISOString() }, { text: 'Wife will join the visit. '.repeat(8), ts: new Date().toISOString() }] }
  forLead.mockResolvedValue([chat()])
  await openLead()
  const [short, long] = screen.getAllByTestId('timeline-note')
  expect(within(short).queryByRole('button')).toBeNull()
  expect(long.querySelector('p')).toHaveClass('line-clamp-2')
  fireEvent.click(within(long).getByRole('button', { name: 'More' }))
  expect(long.querySelector('p')).not.toHaveClass('line-clamp-2')
  expect(within(long).getByRole('button', { name: 'Less' })).toBeInTheDocument()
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

  it('opens in the one message box from Details; with no chat to write in, our approved message is offered instead', async () => {
    briefView = thought(ago(5))
    await openLead()
    fireEvent.click(await screen.findByRole('button', { name: 'Edit and send' }))
    expect(within(screen.getByRole('dialog', { name: 'WhatsApp Rohit' })).getByText(/only our approved message until they do/)).toBeInTheDocument()
    expect(start).not.toHaveBeenCalled()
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
    fireEvent.click(screen.getByRole('button', { name: /Help me write \(a reply is ready\)/ }))   // the help waits behind it, so the chat keeps the screen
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
    fireEvent.click(bar().getByRole('button', { name: 'WhatsApp' }))   // the sheet shows our message straight away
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

  it('the chat tab holds the chats and the notes, each with its own tick box, and Turn bot on gives the buyer back to it', async () => {
    over = { notes: [{ text: 'Budget is firm', ts: new Date(Date.now() - 1000).toISOString(), by_name: 'Sonal' }], bot_off: { why: 'note', at: new Date().toISOString() } }
    forLead.mockResolvedValue([chat({ thread: [{ from: 'them', text: 'Is it still there?', at: new Date(Date.now() - 60_000).toISOString(), status: null, error: null }] })])
    await openLead()
    fireEvent.click(tab(/Chat/))
    const line = () => screen.getByRole('list', { name: 'Chats and notes' })
    expect(line().textContent).toMatch(/Is it still there\?.*Budget is firm/)
    fireEvent.click(screen.getByRole('checkbox', { name: 'Chats' }))
    expect(line()).not.toHaveTextContent('Is it still there?')
    expect(line()).toHaveTextContent('Budget is firm')
    fireEvent.click(screen.getByRole('checkbox', { name: 'Chats' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Notes' }))
    expect(line()).toHaveTextContent('Is it still there?')
    expect(line()).not.toHaveTextContent('Budget is firm')
    expect(screen.getByRole('note', { name: 'Bot' })).toHaveTextContent('Bot is off. Replies are yours. The team added a note')
    fireEvent.click(screen.getByRole('button', { name: 'Turn bot on' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c1', { bot: 'on' }))
    expect(reply).not.toHaveBeenCalled()
  })

  it('says why when our WhatsApp did not go out', async () => {
    start.mockRejectedValue(new Error('WhatsApp is not connected'))
    await openLead()
    fireEvent.click(bar().getByRole('button', { name: 'WhatsApp' }))   // the sheet shows our message straight away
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
  const pick = async () => {
    await openLead()
    fireEvent.click(within(screen.getByRole('group', { name: 'Closed' })).getByRole('button', { name: 'Not interested' }))
    return within(screen.getByRole('dialog', { name: 'Why are they not interested?' }))
  }

  it('is a state of its own, apart from Lost: one tap asks why, one saves it, and it can be reopened', async () => {
    const sheet = await pick()
    expect(updateLead).not.toHaveBeenCalled()
    expect(sheet.queryByRole('button', { name: 'Price' })).toBeNull()   // price talk makes it Lost
    fireEvent.click(sheet.getByRole('button', { name: 'Wrong number' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c1', { stage: 'not_interested', outcome: { lost_reason: 'wrong_number' } }))
    expect(await screen.findByTestId('outcome-summary')).toHaveTextContent('Not interested: wrong number')
    expect(bar().queryByRole('button', { name: 'Follow-up' })).toBeNull()
    fireEvent.click(bar().getByRole('button', { name: 'Reopen this lead' }))
    expect(screen.getByRole('dialog', { name: 'Move Rohit Deshmukh to Contacted' })).toBeInTheDocument()
  })

  it('can be saved without a reason', async () => {
    fireEvent.click((await pick()).getByRole('button', { name: 'Skip' }))
    await waitFor(() => expect(updateLead).toHaveBeenCalledWith('c1', { stage: 'not_interested' }))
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

  it('with no chat to answer it waits for the buyer to write, and then is in the reply box', async () => {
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
    window.history.replaceState(null, '', `/studio/leads/c1?do=${what}`)
    render(<LeadDetailView id="c1" doing={what} />)
    await screen.findByTestId('contact-bar')
  }

  it('Call asks how it went; the address forgets the button', async () => {
    await openOn('call')
    expect(await screen.findByText(/How did the call go/)).toBeInTheDocument()
    expect(window.location.search).toBe('')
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
