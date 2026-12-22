import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'
import { InboxList as InboxPage } from '@/components/app/InboxList'
import InboxThreadPage from '@/app/studio/inbox/[id]/page'
import { QUICK_REPLIES, WEB_QUICK_REPLIES } from '@/lib/app/inbox'

const threads = jest.fn()
const thread = jest.fn()
const start = jest.fn()
jest.mock('@/lib/app/inbox', () => ({
  ...jest.requireActual('@/lib/app/inbox'),
  inboxApi: { threads: () => threads(), thread: (id: string) => thread(id), startWithLead: (id: string) => start(id), opening: async () => ({ can_write: false, text: 'Namaste, this is Avasetu.' }) },
}))
jest.mock('@/lib/app/whatsapp', () => ({ getNotifications: async () => ({ items: [], unread: 0 }), markNotificationRead: async () => undefined }))
jest.mock('next/navigation', () => ({ useParams: () => ({ id: 't1' }), useRouter: () => ({ push: mockPush }) }))
const mockPush = jest.fn()

const row = (id: string, needs_you: boolean) => ({
  id, channel: 'whatsapp', name: id, phone: '', role: 'buyer', last_text: 'hi', last_from: 'them', last_at: null, needs_you,
  lead_id: null, lead_saved: false, window_open: true, opted_out: false, can_reply: true, summary: '', messages: 1, passed: null, passed_at: null,
})

beforeAll(() => { Element.prototype.scrollIntoView = jest.fn() })   // jsdom has none; the thread scrolls to its last message

beforeEach(() => {
  window.history.replaceState(null, '', '/studio/inbox')
  threads.mockReset()
  thread.mockReset()
})

describe('Inbox', () => {
  it('opens on Needs you while someone waits for an answer', async () => {
    threads.mockResolvedValue([row('a', true), row('b', false)])
    render(<InboxPage />)
    const tab = await screen.findByRole('tab', { name: /Needs you/ })
    expect(tab).toHaveAttribute('aria-selected', 'true')
    expect(screen.getAllByTestId('inbox-row')).toHaveLength(1)
  })

  it('each conversation names its project, and the open one links its page', async () => {
    const project = { name: '7 Avenue', url: 'https://avasetu.in/pune/wagholi/7-avenue-wagholi' }
    threads.mockResolvedValue([{ ...row('a', true), project }, row('b', true)])
    render(<InboxPage />)
    expect(await screen.findByTestId('inbox-project')).toHaveTextContent('7 Avenue')
    expect(screen.getAllByTestId('inbox-project')).toHaveLength(1)
    thread.mockResolvedValue({ ...row('t1', true), project, thread: [], bot_paused_until: null, passed_to_name: null })
    render(<InboxThreadPage />)
    expect(await screen.findByRole('link', { name: '7 Avenue ↗' })).toHaveAttribute('href', project.url)
  })

  it('a website visitor who left without a number is out of Needs you, counted, and marked under All (18 Dec 2026)', async () => {
    const gone = { ...row('v', false), channel: 'website', name: null, last_from: 'bot', unreachable: true, last_at: new Date(Date.now() - 2 * 86400000).toISOString() }
    threads.mockResolvedValue([row('a', true), gone])
    render(<InboxPage />)
    expect(await screen.findByTestId('left-note')).toHaveTextContent('1 website visitor left the site this week without a number')
    expect(screen.getAllByTestId('inbox-row')).toHaveLength(1)
    fireEvent.click(screen.getByRole('tab', { name: /All/ }))
    expect(screen.getByText('Left, no number')).toBeInTheDocument()
  })

  it('a website visitor with no number gets ready lines that ask for one, not a promise to call', async () => {
    thread.mockResolvedValue({ ...row('t1', true), channel: 'website', thread: [], bot_paused_until: null, passed_to_name: null })
    render(<InboxThreadPage />)
    const box = await screen.findByRole('region', { name: 'Reply' })
    expect(within(box).getByRole('button', { name: WEB_QUICK_REPLIES[0] })).toBeInTheDocument()
    expect(within(box).queryByRole('button', { name: QUICK_REPLIES[0] })).toBeNull()
  })

  it('opens on All when nobody waits', async () => {
    threads.mockResolvedValue([row('b', false)])
    render(<InboxPage />)
    expect(await screen.findByRole('tab', { name: /All/ })).toHaveAttribute('aria-selected', 'true')
  })

  it('a quick reply fills the reply box and is not sent by itself', async () => {
    thread.mockResolvedValue({ ...row('t1', true), thread: [], bot_paused_until: null, passed_to_name: null })
    render(<InboxThreadPage />)
    const box = await screen.findByRole('region', { name: 'Reply' })
    fireEvent.click(within(box).getByRole('button', { name: QUICK_REPLIES[1] }))
    expect(within(box).getByRole('textbox', { name: 'Reply on WhatsApp' })).toHaveValue(QUICK_REPLIES[1])
  })

  it('a website chat whose buyer left a WhatsApp number carries on on WhatsApp from our number, even with the number hidden', async () => {
    thread.mockResolvedValue({ ...row('t1', false), channel: 'website', lead_id: 'L9', can_reply: true, lead_whatsapp: true, number_hidden: true,
      thread: [], bot_paused_until: null, passed_to_name: null })
    start.mockResolvedValue({ id: 'wa-123', sent: true })
    render(<InboxThreadPage />)
    const box = await screen.findByTestId('to-whatsapp')
    expect(box).toHaveTextContent('hidden from you')
    fireEvent.click(within(box).getByRole('button', { name: 'Message them on WhatsApp' }))
    expect(await within(box).findByText('Namaste, this is Avasetu.')).toBeInTheDocument()
    expect(start).not.toHaveBeenCalled()
    fireEvent.click(within(box).getByRole('button', { name: 'Send this message' }))
    await screen.findByTestId('to-whatsapp')
    await new Promise((r) => setTimeout(r, 0))
    expect(start).toHaveBeenCalledWith('L9')
    expect(mockPush).toHaveBeenCalledWith('/studio/inbox/wa-123')
  })

  it('a website chat with no WhatsApp number offers no WhatsApp button', async () => {
    thread.mockResolvedValue({ ...row('t1', false), channel: 'website', lead_id: 'L9', can_reply: true, lead_whatsapp: false,
      thread: [], bot_paused_until: null, passed_to_name: null })
    render(<InboxThreadPage />)
    await screen.findByRole('region', { name: 'Reply' })
    expect(screen.queryByTestId('to-whatsapp')).toBeNull()
  })
})
