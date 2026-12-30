import { bhkOfLine, expectedPrice, shownUrl } from '@/lib/app/projectLink'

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
