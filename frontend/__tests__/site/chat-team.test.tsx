import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import ChatWidget from '@/components/site/ChatWidget'
import { latestAt, parseTeam, TEAM_SEEN_KEY, teamQuery } from '@/lib/site/chatTeam'

jest.mock('@/lib/site/tracking', () => ({
  readAttribution: () => ({ source: 'chat' }), getAnonId: () => 'anon12345', readVisitPages: () => ({ path: '/', landing: '/' }), trackEvent: () => undefined,
}))

const SID = 'abcdef1234567890'

beforeEach(() => { window.localStorage.clear() })

describe("our team's replies in the website chat", () => {
  it('a browser that never chatted with us does not ask', () => {
    expect(teamQuery(window.localStorage, 'pp_chat_sid', 'pp_chat_log', 'avasetu')).toBeNull()
    window.localStorage.setItem('pp_chat_sid', SID)
    expect(teamQuery(window.localStorage, 'pp_chat_sid', 'pp_chat_log', 'avasetu')).toBeNull()
    window.localStorage.setItem('pp_chat_log', '[]')
    window.localStorage.setItem(TEAM_SEEN_KEY, '2026-12-18T09:00:00')
    expect(teamQuery(window.localStorage, 'pp_chat_sid', 'pp_chat_log', 'avasetu')).toBe(
      `session_id=${SID}&agent_slug=avasetu&after=2026-12-18T09%3A00%3A00`)
  })

  it('reads only plain messages and remembers the newest', () => {
    const got = parseTeam({ messages: [{ text: ' Hi ', at: '2026-12-18T09:00:00' }, { text: '', at: 'x' }, { at: 'y' }, { text: 'Later', at: '2026-12-18T09:05:00' }] })
    expect(got).toEqual([{ text: 'Hi', at: '2026-12-18T09:00:00' }, { text: 'Later', at: '2026-12-18T09:05:00' }])
    expect(latestAt(got, null)).toBe('2026-12-18T09:05:00')
    expect(parseTeam(null)).toEqual([]); expect(parseTeam({ detail: 'Not Found' })).toEqual([])
  })

  it('a returning visitor sees the team message by the closed bubble, and in the chat as from the team', async () => {
    window.localStorage.setItem('pp_chat_sid', SID)
    window.localStorage.setItem('pp_chat_log', JSON.stringify([{ role: 'you', text: 'My number 98765' }]))
    const fetchMock = jest.fn().mockResolvedValue({ ok: true, json: () => Promise.resolve({ messages: [{ text: 'Could you send all 10 digits?', at: '2026-12-18T09:00:00' }] }) })
    global.fetch = fetchMock as unknown as typeof fetch
    render(<ChatWidget agentSlug="avasetu" />)
    const note = await screen.findByTestId('chat-team-note')
    expect(note).toHaveTextContent('Could you send all 10 digits?')
    expect(fetchMock.mock.calls[0][0]).toContain('/api/v1/chat/team?session_id=' + SID)
    expect(window.localStorage.getItem(TEAM_SEEN_KEY)).toBe('2026-12-18T09:00:00')
    fireEvent.click(screen.getByTestId('chat-open'))
    await waitFor(() => expect(screen.queryByTestId('chat-team-note')).toBeNull())
    expect(screen.getByText('Avasetu team')).toBeInTheDocument()
    expect(screen.getByRole('log')).toHaveTextContent('Could you send all 10 digits?')
  })
  it('while a person answers the chat, the bot adds no empty message', async () => {
    window.localStorage.setItem('pp_chat_sid', SID)
    window.localStorage.setItem('pp_chat_log', JSON.stringify([{ role: 'you', text: 'Hello' }, { role: 'bot', text: 'Hi there' }]))
    global.fetch = jest.fn((url: string) => Promise.resolve({ ok: true, json: () => Promise.resolve(
      String(url).includes('/chat/team') ? { messages: [] } : { reply: '', quick_replies: [], cards: [] }) })) as unknown as typeof fetch
    render(<ChatWidget agentSlug="avasetu" />)
    fireEvent.click(screen.getByTestId('chat-open'))
    fireEvent.change(screen.getByRole('textbox', { name: 'Your message' }), { target: { value: 'Any update?' } })
    fireEvent.click(screen.getByRole('button', { name: 'Send' }))
    await waitFor(() => expect(screen.getByRole('log')).toHaveTextContent('Any update?'))
    await waitFor(() => expect(screen.queryByLabelText('typing')).toBeNull())
    expect(screen.getByRole('log').querySelectorAll('p.rounded-2xl')).toHaveLength(3)
  })
})
