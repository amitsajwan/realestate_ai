import React from 'react'
import { act, fireEvent, render, screen } from '@testing-library/react'
import ChatWidget, { OPEN_CHAT_EVENT } from '@/components/site/ChatWidget'
import { MAX_CHARS, takeBatch, waitLeft } from '@/lib/site/chatWait'

jest.mock('@/lib/site/tracking', () => ({
  readAttribution: () => ({ source: 'chat' }), getAnonId: () => 'anon12345', readVisitPages: () => ({ path: window.location.pathname }), trackEvent: () => undefined,
}))

type Body = { message: string; context?: { project?: string } }
let sent: Body[]
let answer: Array<(text: string, quick?: string[]) => Promise<void>>

const box = () => screen.getByRole('textbox', { name: 'Your message' })
const tick = (ms: number) => act(async () => { jest.advanceTimersByTime(ms) })
async function say(text: string) {
  await act(async () => { fireEvent.change(box(), { target: { value: text } }) })
  await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Send' })) })
}

/** The chat open, with its own "hi" answered; every later request waits for `answer[n]`. */
async function opened() {
  const view = render(<ChatWidget agentSlug="avasetu" />)
  await act(async () => { fireEvent.click(screen.getByTestId('chat-open')) })
  await answer[0]('Hello!')
  return view
}

beforeEach(() => {
  jest.useFakeTimers()
  window.localStorage.clear()
  window.history.pushState({}, '', '/projects/lodha-camelot')
  sent = []
  answer = []
  global.fetch = jest.fn((url: string, init?: RequestInit) => {
    if (!String(url).endsWith('/chat/message')) return Promise.resolve({ ok: true, json: () => Promise.resolve({}) })
    sent.push(JSON.parse(String(init?.body)))
    return new Promise((done) => {
      answer.push((reply, quick_replies = []) => act(async () => { done({ ok: true, json: () => Promise.resolve({ reply, quick_replies }) }) }))
    })
  }) as unknown as typeof fetch
})
afterEach(() => { jest.useRealTimers() })

describe('the five quiet seconds', () => {
  it("answers a visitor's message after five seconds and not before; the chat's own opening does not wait", async () => {
    await opened()
    expect(sent.map((b) => b.message)).toEqual(['hi'])
    await say('hi')
    expect(screen.getByRole('log')).toHaveTextContent('hi')
    await tick(4900)
    expect(sent).toHaveLength(1)
    await tick(100)
    expect(sent.map((b) => b.message)).toEqual(['hi', 'hi'])
  })

  it('sends messages written seconds apart as one, and gives one reply', async () => {
    await opened()
    await say('2 bhk price')
    await tick(3000)
    await say('Location?')
    await tick(4900)
    expect(sent).toHaveLength(1)
    await tick(100)
    expect(sent[1].message).toBe('2 bhk price\nLocation?')
    await answer[1]('Both answered.')
    await tick(20000)
    expect(sent).toHaveLength(2)
  })

  it('does not reply while they are typing the next one, but not past fifteen seconds', async () => {
    await opened()
    await say('2 bhk price')
    for (const part of ['a', 'an', 'and']) { await tick(4000); await act(async () => { fireEvent.change(box(), { target: { value: part } }) }) }
    expect(sent).toHaveLength(1)
    await tick(3000)
    expect(sent[1].message).toBe('2 bhk price')
    expect(box()).toHaveValue('and')
  })

  it('a message sent while the reply is being written is kept, and answered after it', async () => {
    await opened()
    await say('2 bhk price')
    await tick(5000)
    await say('And possession?')
    await tick(8000)
    expect(sent).toHaveLength(2)
    await answer[1]('From ₹80 Lakh.', ['Yes, call me'])
    expect(screen.queryByRole('button', { name: 'Yes, call me' })).toBeNull()   // it would answer before their question is
    await tick(1)
    expect(sent[2].message).toBe('And possession?')
  })

  it('a tapped button waits too, but goes as its own message: the server knows it by its exact words', async () => {
    await opened()
    await say('2 bhk price')
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'मराठी' })) })
    await tick(4900)
    expect(sent).toHaveLength(1)
    await tick(100)
    expect(sent[1].message).toBe('2 bhk price')
    await answer[1]('From ₹80 Lakh.')
    await tick(1)
    expect(sent[2].message).toBe('मराठी')
  })

  it('a question asked by a page button waits like any other', async () => {
    render(<ChatWidget agentSlug="avasetu" />)
    await act(async () => { window.dispatchEvent(new CustomEvent(OPEN_CHAT_EVENT, { detail: { message: 'Is the price fixed?' } })) })
    expect(sent).toHaveLength(0)
    await tick(5000)
    expect(sent[0].message).toBe('Is the price fixed?')
  })
})

describe('nothing is lost by leaving inside the five seconds', () => {
  it('closing the page sends what is waiting, in a request that outlives it', async () => {
    await opened()
    await say('Call me on 98765 00000')
    await act(async () => { window.dispatchEvent(new Event('pagehide')) })
    expect(sent[1].message).toBe('Call me on 98765 00000')
    const calls = (global.fetch as jest.Mock).mock.calls
    expect(calls[calls.length - 1][1].keepalive).toBe(true)
    await tick(10000)
    expect(sent).toHaveLength(2)   // once
  })

  it('moving to another page sends it about the page they asked from, and the reply shows in the chat there', async () => {
    const first = await opened()
    await say('Possession?')
    window.history.pushState({}, '', '/projects')
    first.unmount()
    expect(sent[1]).toMatchObject({ message: 'Possession?', context: { project: 'lodha-camelot' } })
    render(<ChatWidget agentSlug="avasetu" />)
    await act(async () => { fireEvent.click(screen.getByTestId('chat-open')) })
    await answer[1]('December 2027.')
    expect(screen.getByRole('log')).toHaveTextContent('Possession?December 2027.')
  })

  it('with no chat on the next page, the reply is there when one is opened', async () => {
    const first = await opened()
    await say('Possession?')
    first.unmount()
    await answer[1]('December 2027.')
    render(<ChatWidget agentSlug="avasetu" />)
    await act(async () => { fireEvent.click(screen.getByTestId('chat-open')) })
    expect(screen.getByRole('log')).toHaveTextContent('December 2027.')
  })
})

describe('the wait and the batch', () => {
  it('counts five seconds from the last thing they did, fifteen from the first message', () => {
    expect(waitLeft(0, 0, 0)).toBe(5000)
    expect(waitLeft(0, 12000, 13000)).toBe(2000)
    expect(waitLeft(0, 60000, 60000)).toBe(0)
  })
  it('never makes a message longer than the server takes', () => {
    const [long, a, b] = [{ text: 'a'.repeat(300) }, { text: 'a' }, { text: 'b' }]
    expect(takeBatch([long, long, b])).toEqual({ message: long.text, rest: [long, b] })
    expect(takeBatch([a, b])).toEqual({ message: 'a\nb', rest: [] })
    expect(takeBatch([{ text: 'x'.repeat(249) }, { text: 'y'.repeat(250) }]).message).toHaveLength(MAX_CHARS)
  })
  it('keeps a tap apart, except when they are leaving and one request must carry it all', () => {
    const [a, tap] = [{ text: 'a' }, { text: 'Price sheet', tap: true }]
    expect(takeBatch([a, tap])).toEqual({ message: 'a', rest: [tap] })
    expect(takeBatch([tap, a])).toEqual({ message: 'Price sheet', rest: [a] })
    expect(takeBatch([a, tap], true)).toEqual({ message: 'a\nPrice sheet', rest: [] })
  })
})
