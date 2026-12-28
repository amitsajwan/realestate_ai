/** @jest-environment jsdom */
// MarketingShell infoOnly: a page about a project MahaRERA has not registered carries no way to ask about it.
import React from 'react'
import { render, screen } from '@testing-library/react'
import MarketingShell from '@/components/marketing/MarketingShell'

jest.mock('@/components/site/ChatWidget', () => ({ __esModule: true, default: () => <div data-testid="chat" /> }))
jest.mock('@/components/site/PicksBar', () => ({ __esModule: true, default: () => <div data-testid="picks" /> }))
jest.mock('@/components/site/TrackingBeacon', () => ({ __esModule: true, default: () => null }))
jest.mock('@/components/site/HeaderSearch', () => ({ __esModule: true, default: () => <div data-testid="search" /> }))

test('an information-only page has no chat, header button, search, picks or invitation to ask', () => {
  const { rerender, container } = render(<MarketingShell><p>page</p></MarketingShell>)
  for (const id of ['chat', 'header-cta', 'search', 'picks', 'contact-block']) expect(screen.getByTestId(id)).toBeInTheDocument()
  rerender(<MarketingShell infoOnly><p>page</p></MarketingShell>)
  for (const id of ['chat', 'header-cta', 'search', 'picks', 'contact-block']) expect(screen.queryByTestId(id)).toBeNull()
  expect(container.querySelector('a[href*="wa.me"], a[href^="tel:"], a[href="/enquire"]')).toBeNull()
})
