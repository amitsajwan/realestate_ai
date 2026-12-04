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
