import { fireEvent, render, screen, within } from '@testing-library/react'
import React from 'react'
import { OwnerLeadBoard } from '@/components/app/OwnerLeadBoard'
import { reachedShort, type BoardCard } from '@/lib/app/leadBoard'

jest.mock('@/components/app/PassBox', () => ({ PassBox: () => null }))

const NOW = Date.now()
const at = (h: number) => new Date(NOW - h * 3600_000).toISOString()
const card = (ref: string, waitH: number | null, createdH: number, temperature: 'hot' | 'warm' | 'cold', areas: string[]) => ({
  ref, project: null, project_name: null, areas, bhk: '2 BHK', budget: null, when: null, paying: null, wants: null, came_from: 'ChatGPT',
  age: '', created_at: at(createdH), last_active_at: at(1), temperature, genuine: 'number', signals: [], caution: null, fit: [], asked: 0,
  mine: null, given: null, lead_id: `id-${ref}`, stage: waitH == null ? 'open' : 'act', status: 'new', holder: null, new_today: false,
  reached: { by: 'auto', at: at(2) },
  request: waitH == null ? null : { kind: 'callback', label: 'Call back', what: '', at: at(waitH), action: 'Call', broken: false },
  activity: { pages: [], more_pages: 0, page_count: 0, projects_seen: 0, visits: 0, days: 0, read_min: 0, device: null, city: null, taps: [], enquiries: 0 },
}) as unknown as BoardCard

const items = [card('a', 3, 3, 'hot', ['Wagholi']), card('b', 50, 60, 'cold', ['Baner']), card('c', 20, 1, 'warm', ['Wagholi'])]
const rows = () => screen.getAllByRole('row').slice(1).map((r) => within(r).getAllByRole('cell')[0].textContent)

test('the sort opens four choices and re-sorts the table', () => {
  render(<OwnerLeadBoard items={items} onChange={() => undefined} />)
  const sort = screen.getByRole('button', { name: /Sort/ })
  fireEvent.click(sort)
  const opts = within(screen.getByRole('listbox', { name: 'Sort' })).getAllByRole('button')
  expect(opts.map((o) => o.textContent?.replace('✓', ''))).toEqual(['Longest waiting', 'Newest first', 'Oldest first', 'Hottest first'])
  expect(rows()[0]).toContain('Baner')            // waited 50 h
  fireEvent.click(within(screen.getByRole('listbox')).getByRole('button', { name: 'Newest first' }))
  expect(screen.queryByRole('listbox')).toBeNull()
  expect(rows()[0]).toContain('Wagholi')
  expect(screen.getByText(/sorted by newest first/)).toBeInTheDocument()
})

test('area buttons keep the leads of one area', () => {
  render(<OwnerLeadBoard items={items} onChange={() => undefined} />)
  fireEvent.click(screen.getByRole('button', { name: /^Baner/ }))
  expect(rows()).toHaveLength(1)
})

test('the table says in a few words whether a person reached them', () => {
  expect(reachedShort({ by: 'auto', at: at(2) }, NOW)?.text).toBe('Only automatic so far')
  expect(reachedShort({ by: null, at: null }, NOW)?.text).toBe('Nobody yet')
  expect(reachedShort({ by: 'call', at: at(2) }, NOW)?.text).toBe('Person called 2 h ago')
})

test('Act now and Waiting on us keep to the date range; All time shows the older ones', () => {
  const old = card('z', 41 * 24, 41 * 24, 'cold', ['Mundhwa'])
  const totals = { days: 7, waiting: { count: 4, oldest_at: null, oldest: null }, callbacks: { count: 0, assigned: 0 }, promises_broken: 0,
    new: { count: 0, need: 0, contact_only: 0, wrong_number: 0, per_day: [] } }
  render(<OwnerLeadBoard items={[...items, old]} totals={totals} onChange={() => undefined} />)
  expect(rows().some((r) => r?.includes('Mundhwa'))).toBe(false)
  expect(screen.getByText(/Waiting on us · 7 days/).nextSibling).toHaveTextContent('3')
  fireEvent.click(screen.getByRole('button', { name: 'All time' }))
  expect(rows()[0]).toContain('Mundhwa')
  expect(screen.getByText(/Waiting on us · all time/).nextSibling).toHaveTextContent('4')
})
