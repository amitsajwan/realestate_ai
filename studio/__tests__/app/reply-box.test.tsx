import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import React from 'react'
import { Bubble } from '@/components/app/ChatBubble'
import { LeadConversations } from '@/components/app/LeadConversations'
import { ReplyBox, replyNote } from '@/components/app/ReplyBox'
import type { InboxThreadFull } from '@/lib/app/inbox'

const reply = jest.fn()
const suggest = jest.fn()
jest.mock('@/lib/app/inbox', () => ({
  ...jest.requireActual('@/lib/app/inbox'),
  inboxApi: { reply: (id: string, text: string) => reply(id, text), suggest: (id: string, steer?: unknown) => (steer === undefined ? suggest(id) : suggest(id, steer)) },
}))

const NOW = new Date('2026-12-18T09:00:00Z')
const minsAgo = (m: number) => new Date(NOW.getTime() - m * 60_000).toISOString()

const web = (over: Partial<InboxThreadFull> = {}): InboxThreadFull => ({
  id: 'web-1', channel: 'website', name: null, phone: '', role: 'buyer', last_text: 'My number 98765', last_from: 'bot', last_at: minsAgo(60),
  needs_you: false, lead_id: 'L1', lead_saved: true, window_open: false, opted_out: false, can_reply: true, summary: '', messages: 2,
  passed: null, passed_at: null, bot_paused_until: null, passed_to_name: null,
  thread: [{ from: 'them', text: 'Is the 2 BHK still there? My number 98765', at: minsAgo(61), status: null, error: null }],
  visitor: { here: false, seen_at: null, since_reply: false }, ...over,
})

beforeAll(() => { jest.useFakeTimers({ now: NOW, doNotFake: ['setTimeout', 'setInterval', 'queueMicrotask', 'nextTick', 'setImmediate'] }) })
afterAll(() => { jest.useRealTimers() })
beforeEach(() => { reply.mockReset(); suggest.mockReset() })

describe('Replying from Studio', () => {
  it('says plainly when the website visitor has left and the message only waits for their return', () => {
    expect(replyNote(web())).toMatch(/They have left the site\. Your message waits in their chat and shows only if they come back/)
    expect(replyNote(web({ visitor: { here: false, seen_at: minsAgo(30), since_reply: false } }))).toMatch(/last on the site 30m ago/)
    expect(replyNote(web({ visitor: { here: true, seen_at: minsAgo(0), since_reply: true } }))).toBe(
      'They are on the site now. Your message shows in their chat within a minute.')
    const after = web({ thread: [...web().thread, { from: 'you', text: 'Hi', at: minsAgo(5), status: 'posted', error: null }] })
    expect(replyNote(after)).toMatch(/They have not seen your last message yet\./)
  })

  it('a suggested reply goes into the box to edit and is sent only when Send is pressed', async () => {
    suggest.mockResolvedValue({ replies: [{ text: 'Could you send all 10 digits of your mobile number?', why: 'Ready line' }], about: null, language: 'en' })
    reply.mockImplementation(async (_id: string, text: string) => web({ thread: [...web().thread, { from: 'you', text, at: minsAgo(0), status: 'posted', error: null, by_name: 'Amit S' }] }))
    const onSent = jest.fn()
    render(<ReplyBox thread={web()} onSent={onSent} />)
    expect(screen.getByText('Reply in the website chat')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Suggest reply' }))
    const list = await screen.findByRole('list', { name: 'Suggested replies' })
    fireEvent.click(within(list).getByRole('button', { name: /Could you send all 10 digits/ }))
    expect(reply).not.toHaveBeenCalled()
    const box = screen.getByRole('textbox', { name: 'Reply in the website chat' })
    expect(box).toHaveValue('Could you send all 10 digits of your mobile number?')
    fireEvent.change(box, { target: { value: 'Hi, could you send all 10 digits of your mobile number?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(onSent).toHaveBeenCalled())
    expect(reply).toHaveBeenCalledWith('web-1', 'Hi, could you send all 10 digits of your mobile number?')
    expect(box).toHaveValue('')
  })

  it('a one-tap change and a rough note send the box to the AI, and the result only fills the box', async () => {
    suggest.mockResolvedValue({ replies: [{ text: 'Hi Ravi, the visit is on Saturday at 11. Will your parents join?', why: 'From your note' }], about: null, language: 'en' })
    render(<ReplyBox thread={web()} onSent={() => undefined} />)
    fireEvent.change(screen.getByRole('textbox', { name: 'Reply in the website chat' }), { target: { value: 'Hi Ravi.' } })
    fireEvent.click(screen.getByRole('button', { name: 'More formal' }))
    const box = screen.getByRole('textbox', { name: 'Reply in the website chat' })
    await waitFor(() => expect(box).toHaveValue('Hi Ravi, the visit is on Saturday at 11. Will your parents join?'))   // straight into the box
    expect(suggest).toHaveBeenLastCalledWith('web-1', { draft: 'Hi Ravi.', steer: 'formal' })
    fireEvent.click(screen.getByRole('button', { name: /^Undo/ }))
    expect(box).toHaveValue('Hi Ravi.')
    fireEvent.change(screen.getByRole('textbox', { name: 'Tell the AI what to say' }), { target: { value: 'visit sat 11, ask if parents come' } })
    fireEvent.click(screen.getByRole('button', { name: 'Write it' }))
    await waitFor(() => expect(suggest).toHaveBeenLastCalledWith('web-1', { draft: 'Hi Ravi.', note: 'visit sat 11, ask if parents come' }))
    await waitFor(() => expect(box).toHaveValue('Hi Ravi, the visit is on Saturday at 11. Will your parents join?'))
    expect(reply).not.toHaveBeenCalled()
  })

  it('what they typed while the AI was working is not written over', async () => {
    let answer: (v: unknown) => void = () => undefined
    suggest.mockReturnValue(new Promise((r) => { answer = r }))
    render(<ReplyBox thread={web()} onSent={() => undefined} />)
    const box = screen.getByRole('textbox', { name: 'Reply in the website chat' })
    fireEvent.change(box, { target: { value: 'Hi Ravi.' } })
    fireEvent.click(screen.getByRole('button', { name: 'More formal' }))
    fireEvent.change(box, { target: { value: 'Hi Ravi. Call me.' } })
    await act(async () => { answer({ replies: [{ text: 'Dear Ravi,', why: 'More formal' }], about: null, language: 'en' }) })
    expect(box).toHaveValue('Hi Ravi. Call me.')
    fireEvent.click(screen.getByRole('button', { name: /Dear Ravi/ }))
    expect(box).toHaveValue('Dear Ravi,')
  })

  it('says so when the AI had no version that passed the checks', async () => {
    suggest.mockResolvedValue({ replies: [], about: null, language: 'en' })
    render(<ReplyBox thread={web()} onSent={() => undefined} />)
    fireEvent.click(screen.getByRole('button', { name: 'Add the price' }))
    expect(await screen.findByText(/no version that passed the fact checks/)).toBeInTheDocument()
  })

  it('a WhatsApp chat says the reply goes on WhatsApp', () => {
    render(<ReplyBox thread={web({ id: 'wa-1', channel: 'whatsapp', window_open: true })} onSent={() => undefined} />)
    expect(screen.getByText('Reply on WhatsApp')).toBeInTheDocument()
    expect(screen.queryByTestId('visitor-note')).toBeNull()
  })

  it('a message our team sent carries who sent it', () => {
    render(<ol><Bubble m={{ from: 'you', text: 'Hello', at: null, status: 'posted', error: null, by_name: 'Amit S' }} /></ol>)
    expect(screen.getByText('Amit S')).toBeInTheDocument()
  })

  it('the lead page answers a chat in place, and says when Studio cannot reach the buyer at all', () => {
    const { unmount } = render(<LeadConversations threads={[web()]} whatsapp={false} />)
    expect(screen.getByRole('region', { name: 'Reply' })).toBeInTheDocument()
    expect(screen.queryByTestId('unreachable')).toBeNull()
    unmount()
    render(<LeadConversations threads={[]} whatsapp={false} />)
    expect(screen.getByTestId('unreachable')).toHaveTextContent('not a full 10-digit mobile number')
  })
})
