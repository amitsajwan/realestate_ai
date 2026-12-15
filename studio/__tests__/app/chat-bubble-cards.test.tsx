import { render, screen } from '@testing-library/react'
import React from 'react'
import { Bubble } from '@/components/app/ChatBubble'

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
