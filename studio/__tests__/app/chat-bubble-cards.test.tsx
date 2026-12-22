import { render, screen, waitFor } from '@testing-library/react'
import React from 'react'
import { Bubble, ChatLog } from '@/components/app/ChatBubble'
import { inboxApi, type InboxMessage } from '@/lib/app/inbox'

// a real chat (2026-11-30): the bot said "the cards below" and the Inbox showed only the text
test('a bot message shows the cards the visitor saw, each a link to its page', () => {
  render(<ul><Bubble m={{ from: 'bot', text: 'You will see their details in the cards below.', at: null, status: null, error: null,
    cards: [{ title: 'AMCO Equa', url: '/projects/amco-equa-wagholi', price: null }, { title: '2 BHK in Kharadi', url: null, price: '₹78 Lakh' }] }} /></ul>)
  expect(screen.getByRole('link', { name: 'AMCO Equa' })).toHaveAttribute('href', '/projects/amco-equa-wagholi')
  expect(screen.getByText(/₹78 Lakh/)).toBeInTheDocument()
})

test('a message without cards shows no card list', () => {
  render(<ul><Bubble m={{ from: 'them', text: 'Hot projects in Wagholi', at: null, status: null, error: null }} /></ul>)
  expect(screen.queryByRole('list', { name: 'Cards shown' })).toBeNull()
})

// 15 Dec 2026: "Pick a day below" showed with no days, and the map pin as the project's bare name
test('a WhatsApp reply shows the buttons the buyer saw under it', () => {
  render(<ul><Bubble m={{ from: 'bot', text: 'Would you like to see My Home in person? Pick a day below.', at: null, status: null, error: null,
    buttons: ['Sat 11 am', 'Sun 11 am', 'Another day'] }} /></ul>)
  const shown = screen.getByRole('list', { name: 'Buttons shown' })
  expect(shown).toHaveTextContent('Sat 11 am')
  expect(shown).toHaveTextContent('Another day')
})

test('a map pin says it is a pin and links to the map', () => {
  render(<ul><Bubble m={{ from: 'bot', text: 'My Home Upper Kharadi', at: null, status: null, error: null, kind: 'location',
    map: 'https://www.google.com/maps?q=18.58,73.98' }} /></ul>)
  expect(screen.getByText('📍 Map pin')).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'My Home Upper Kharadi' })).toHaveAttribute('href', 'https://www.google.com/maps?q=18.58,73.98')
})

test('a plain message shows no buttons', () => {
  render(<ul><Bubble m={{ from: 'them', text: '2 BHK', at: null, status: null, error: null }} /></ul>)
  expect(screen.queryByRole('list', { name: 'Buttons shown' })).toBeNull()
})

// owner review, 18 Dec 2026: the buyer's bubble showed "[unsupported]" and our "(page x, src chatgpt, v 3)" tag
test("a buyer's bubble leaves out our tracking tag and says a sticker in words", () => {
  render(<ul>
    <Bubble m={{ from: 'them', text: 'Hi, I am looking at AMCO Equa (page amco-equa, src chatgpt, v 3)', at: null, status: null, error: null }} />
    <Bubble m={{ from: 'them', text: '[sticker]', at: null, status: null, error: null }} />
  </ul>)
  expect(screen.getByText('Hi, I am looking at AMCO Equa')).toBeInTheDocument()
  expect(screen.queryByText(/src chatgpt/)).toBeNull()
  expect(screen.getByText('Sent a sticker')).toBeInTheDocument()
})

// owner, 22 Dec 2026: "whatsapp needs to look like whatsapp, we also do not see photos"
const msg = (over: Partial<InboxMessage>): InboxMessage => ({ from: 'bot', text: '', at: null, status: null, error: null, ...over })

test('a photo we sent shows as the photo with its words, and opens full size', () => {
  render(<ul><Bubble m={msg({ kind: 'image', link: 'https://avasetu.in/plan.jpg', text: '2 BHK plan', status: 'read' })} /></ul>)
  expect(screen.getByRole('img', { name: 'Photo we sent' })).toHaveAttribute('src', 'https://avasetu.in/plan.jpg')
  expect(screen.getByRole('link', { name: 'Photo we sent' })).toHaveAttribute('href', 'https://avasetu.in/plan.jpg')
  expect(screen.getByText('2 BHK plan')).toBeInTheDocument()
  expect(screen.getByRole('img', { name: 'Read' })).toHaveTextContent('✓✓')
})

test("a buyer's photo is read through our server; one that is gone says so, and one hidden with the number is not asked for", async () => {
  URL.revokeObjectURL = jest.fn()
  const photo = jest.spyOn(inboxApi, 'photo').mockResolvedValueOnce('blob:1').mockRejectedValueOnce(new Error('gone'))
  const theirs = msg({ from: 'them', kind: 'image', text: '[image]', file: 'k1' })
  const { unmount } = render(<ul><Bubble m={theirs} threadId="wa-1" /></ul>)
  await waitFor(() => expect(screen.getByRole('img', { name: 'Photo from the buyer' })).toHaveAttribute('src', 'blob:1'))
  expect(photo).toHaveBeenCalledWith('wa-1', 'k1')
  expect(screen.queryByText(/image\]|Sent a photo/)).toBeNull()
  unmount()
  expect(URL.revokeObjectURL).toHaveBeenCalledWith('blob:1')
  render(<ul><Bubble m={theirs} threadId="wa-1" /><Bubble m={msg({ from: 'them', kind: 'image', text: '[image]', file_hidden: true })} threadId="wa-1" /></ul>)
  expect(await screen.findByText(/Photo not available here/)).toBeInTheDocument()
  expect(screen.getByText(/hidden with their number/)).toBeInTheDocument()
  expect(photo).toHaveBeenCalledTimes(2)
})

test("WhatsApp's bold and links show as the buyer sees them, and sums are left alone", () => {
  const { container } = render(<ul><Bubble m={msg({ text: 'From *₹85 L*, 2*3*4, see https://avasetu.in/pune/a_b_c.' })} /></ul>)
  expect(container.querySelector('strong')).toHaveTextContent('₹85 L')
  expect(container.querySelectorAll('strong, em')).toHaveLength(1)
  expect(screen.getByRole('link')).toHaveAttribute('href', 'https://avasetu.in/pune/a_b_c')
})

test('the day is said once, where it changes', () => {
  const now = new Date()
  const old = new Date(now.getTime() - 5 * 86_400_000).toISOString()
  render(<ChatLog whatsapp label="Messages" messages={[msg({ text: 'a', at: old }), msg({ text: 'b', at: old }), msg({ text: 'c', at: now.toISOString() })]} />)
  expect(screen.getAllByText('Today')).toHaveLength(1)
  expect(screen.getAllByRole('listitem')).toHaveLength(5)
})
