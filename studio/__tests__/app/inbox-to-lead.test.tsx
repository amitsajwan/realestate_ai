/** An Inbox chat whose buyer has a lead opens the lead's page on Chat, only when that page can show it (docs/plan/agent-teams.md). */
import { render, screen, waitFor } from '@testing-library/react'
import React from 'react'
import InboxThreadPage from '@/app/studio/inbox/[id]/page'

const thread = jest.fn()
const forLead = jest.fn()
const getLead = jest.fn()
const mockPush = jest.fn()
const mockReplace = jest.fn()
jest.mock('@/lib/app/client', () => ({ api: { getLead: (id: string) => getLead(id) }, errorMessage: (e: Error) => e.message, isFixtureMode: () => false }))
jest.mock('@/lib/app/inbox', () => ({
  ...jest.requireActual('@/lib/app/inbox'),
  inboxApi: { thread: (id: string) => thread(id), forLead: (id: string) => forLead(id) },
}))
jest.mock('next/navigation', () => ({ useParams: () => ({ id: 't1' }), useRouter: () => ({ push: mockPush, replace: mockReplace }) }))

const doc = (o = {}) => ({
  id: 't1', channel: 'whatsapp', name: 'Rohit', phone: '', role: 'buyer', last_text: 'hi', last_from: 'them', last_at: null, needs_you: true, lead_id: 'L9', lead_saved: true,
  window_open: true, opted_out: false, can_reply: true, summary: '', messages: 1, passed: null, passed_at: null, thread: [], bot_paused_until: null, passed_to_name: null, ...o,
})

beforeAll(() => { Element.prototype.scrollIntoView = jest.fn() })
beforeEach(() => {
  ;[thread, forLead, getLead, mockPush, mockReplace].forEach((m) => m.mockReset())
  getLead.mockResolvedValue({ id: 'L9' })
  forLead.mockResolvedValue([doc()])
})

it('opens the lead on Chat, replacing this address so Back returns to the Inbox', async () => {
  thread.mockResolvedValue(doc())
  render(<InboxThreadPage />)
  await waitFor(() => expect(mockReplace).toHaveBeenCalledWith('/studio/leads/L9?view=chat&back=inbox'))
  expect(mockPush).not.toHaveBeenCalled()
  expect(screen.queryByRole('region', { name: 'Reply' })).toBeNull()
})

it.each([
  ['no lead', doc({ lead_id: null })],
  ['an agent’s chat', doc({ role: 'agent' })],
  ['a comment', doc({ channel: 'instagram_comment' })],
  ['a chat passed to someone else', doc({ passed: 'out', passed_to_name: 'House Deal' })],
])('%s stays in the Inbox without asking for the lead', async (_what, d) => {
  thread.mockResolvedValue(d)
  render(<InboxThreadPage />)
  expect(await screen.findByRole('heading', { name: 'Rohit' })).toBeInTheDocument()
  expect(getLead).not.toHaveBeenCalled()
  expect(mockReplace).not.toHaveBeenCalled()
})

it.each([
  ['the lead does not open for this person', () => getLead.mockRejectedValue(new Error('Lead not found'))],
  ['the lead was passed on and is read only', () => getLead.mockResolvedValue({ id: 'L9', passed_to: 'House Deal' })],
  ['the lead page would not list this chat', () => forLead.mockResolvedValue([])],
])('stays in the Inbox when %s', async (_what, setUp) => {
  setUp()
  thread.mockResolvedValue(doc())
  render(<InboxThreadPage />)
  expect(await screen.findByRole('region', { name: 'Reply' })).toBeInTheDocument()
  expect(mockReplace).not.toHaveBeenCalled()
})
