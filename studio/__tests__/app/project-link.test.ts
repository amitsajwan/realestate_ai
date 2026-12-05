import { bhkOfLine, expectedPrice, shownUrl } from '@/lib/app/projectLink'
import { sortCards, type BoardCard } from '@/lib/app/leadBoard'

const price = { kind: 'checked' as const, low: 6_200_000, high: 12_500_000,
  rows: [{ bhk: '2 BHK', low: 6_200_000, high: 6_900_000 }, { bhk: '3 BHK', low: 8_800_000, high: 12_500_000 }] }

test('the expected price is the buyer size row when the page prices it, else the whole range', () => {
  expect(expectedPrice(price, '2 BHK')).toBe('Expected ₹62–69 L (2 BHK)')
  expect(expectedPrice(price, 3)).toBe('Expected ₹88 L – ₹1.25 Cr (3 BHK)')
  expect(expectedPrice(price, null)).toBe('Expected ₹62 L – ₹1.25 Cr')
  expect(expectedPrice(price, '4 BHK')).toBe('Expected ₹62 L – ₹1.25 Cr')
  expect(expectedPrice({ ...price, kind: 'idea' }, '2 BHK')).toBe('Expected about ₹62–69 L (2 BHK)')
  expect(expectedPrice(null, '2 BHK')).toBeNull()
})

test('the link shows without its scheme, and the BHK is read off a requirement line', () => {
  expect(shownUrl('https://avasetu.in/pune/kharadi/meridian-business-bay')).toBe('avasetu.in/pune/kharadi/meridian-business-bay')
  expect(bhkOfLine('2 BHK · 80L-90L · Baner')).toBe('2 BHK')
  expect(bhkOfLine('2.5 BHK')).toBe('2.5 BHK')
  expect(bhkOfLine('80L-90L · Baner')).toBeNull()
})

test('the board sorts by longest waiting, newest, oldest or hottest', () => {
  const at = (h: number) => new Date(Date.parse('2026-12-05T07:00:00Z') - h * 3600_000).toISOString()
  const req = (h: number) => ({ kind: 'callback', label: '', what: '', at: at(h), action: 'Call', broken: false }) as const
  const rows = [
    { id: 'a', request: req(2), created_at: at(2), temperature: 'cold' },
    { id: 'b', request: req(50), created_at: at(60), temperature: 'warm' },
    { id: 'c', request: null, created_at: at(1), temperature: 'hot' },
  ] as unknown as (BoardCard & { id: string })[]
  expect(sortCards(rows, 'wait').map((r) => r.id)).toEqual(['b', 'a', 'c'])
  expect(sortCards(rows, 'newest').map((r) => r.id)).toEqual(['c', 'a', 'b'])
  expect(sortCards(rows, 'oldest').map((r) => r.id)).toEqual(['b', 'a', 'c'])
  expect(sortCards(rows, 'hot').map((r) => r.id)).toEqual(['c', 'b', 'a'])
})
