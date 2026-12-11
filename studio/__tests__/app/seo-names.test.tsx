/** SEO → Names: the placeholder name beside the one buyers use, an editable field, and Accept / Skip / Undo reach the server. */
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import '@testing-library/jest-dom'
import NamesTab from '@/app/studio/seo/NamesTab'
import type { NameRow, NamesView } from '@/lib/app/insights'

const mockGet = jest.fn()
const mockAccept = jest.fn()
const mockSkip = jest.fn()
const mockUndo = jest.fn()
jest.mock('@/lib/app/insights', () => ({
  getNames: (...a: unknown[]) => mockGet(...a),
  acceptName: (...a: unknown[]) => mockAccept(...a),
  skipName: (...a: unknown[]) => mockSkip(...a),
  undoName: (...a: unknown[]) => mockUndo(...a),
}))

const row: NameRow = {
  regno: 'P51700001', page_slug: 'hinjewadi-phase-3-tower-15', shown: 'Hinjewadi Phase 3 - Tower 15', proposed: 'Lodha Sylvan', brand: 'Lodha',
  state: 'confirmed', name_sites: 8, sites: 9, rival: null, impressions: 40, hot_score: 60,
  evidence: [{ site: 'housiey.com', url: 'https://housiey.com/lodha-sylvan', title: 'Lodha Sylvan Hinjewadi' }],
}
const view = (over: Partial<NamesView> = {}): NamesView => ({ items: [row], accepted: [], ...over })

beforeEach(() => {
  ;[mockGet, mockAccept, mockSkip, mockUndo].forEach((m) => m.mockReset())
  mockAccept.mockResolvedValue({}); mockSkip.mockResolvedValue({}); mockUndo.mockResolvedValue({})
})

it('shows the registered name, the proposed name in a field, how many sites use it and the evidence', async () => {
  mockGet.mockResolvedValue(view())
  render(<NamesTab />)
  expect(await screen.findByText(/Hinjewadi Phase 3 - Tower 15/)).toBeInTheDocument()
  expect((screen.getByLabelText(/Name for the page/) as HTMLInputElement).value).toBe('Lodha Sylvan')
  expect(screen.getByText(/8 of 9 sites/)).toBeInTheDocument()
  expect(screen.getByText('Lodha Sylvan Hinjewadi').closest('a')).toHaveAttribute('href', 'https://housiey.com/lodha-sylvan')
})

it('accepts the name as edited, and skips a row', async () => {
  mockGet.mockResolvedValue(view())
  render(<NamesTab />)
  const input = await screen.findByLabelText(/Name for the page/)
  fireEvent.change(input, { target: { value: 'Lodha Sylvan Hinjewadi' } })
  fireEvent.click(screen.getByText('Accept'))
  await waitFor(() => expect(mockAccept).toHaveBeenCalledWith('P51700001', 'Lodha Sylvan Hinjewadi'))
  await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(2))
  fireEvent.click(await screen.findByText('Skip'))
  await waitFor(() => expect(mockSkip).toHaveBeenCalledWith('P51700001'))
})

it('lists accepted names with Undo', async () => {
  mockGet.mockResolvedValue(view({ items: [], accepted: [{ ...row, name: 'Lodha Sylvan', at: '2026-12-11T09:00:00Z' }] }))
  render(<NamesTab />)
  expect(await screen.findByText('No page waits for a name.')).toBeInTheDocument()
  fireEvent.click(screen.getByText('Undo'))
  await waitFor(() => expect(mockUndo).toHaveBeenCalledWith('P51700001'))
})
