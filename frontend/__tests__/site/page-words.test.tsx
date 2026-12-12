// Words the place page and its finder show, read as a buyer reads them (review of /pune/wagholi, 2026-12-12)
import React from 'react'
import { render } from '@testing-library/react'
import CheckBadge from '@/components/site/CheckBadge'
import { afterNoun, describe as askWords, lookingFor } from '@/lib/site/finder'
import { finderCount } from '@/lib/site/placeFacts'

describe('the finder says what was asked in plain words', () => {
  it('reads "in Wagholi" after a count when only the area is asked, never "for in wagholi"', () => {
    const words = askWords({ area: 'wagholi' }, 'Wagholi')
    expect(`105 projects ${afterNoun(words)}`).toBe('105 projects in Wagholi')
    expect(lookingFor(words)).toBe('a home in Wagholi')
  })

  it('keeps "for" before a size or a budget', () => {
    const words = askWords({ area: 'kharadi', bhk: '2' }, 'Kharadi')
    expect(afterNoun(words)).toBe(`for ${words}`)
    expect(lookingFor(words)).toBe(words)
  })
})

describe('the place page says why its finder holds fewer projects than are on sale', () => {
  it('names both counts and where the rest are', () => {
    expect(finderCount(105, 131)).toBe('105 projects of the 131 on sale here: those whose pages we have written up, with prices, '
      + 'pictures or checked facts of their own. Every project on sale is in the list by stage below.')
  })
})

describe('the check badge', () => {
  it('says checks in words, not as a score', () => {
    const { container } = render(<CheckBadge checked={3} total={4} compact />)
    expect(container.textContent).toContain('3 of 4 checks')
    expect(container.textContent).not.toContain('3/4')
  })
})

describe('builder names in a place FAQ', () => {
  it('are said in normal case, as MahaRERA files many in capitals', () => {
    const { placeFaq } = jest.requireActual('@/lib/site/placeFacts')
    const row = (i: number, promoter: string) => ({ slug: `p${i}`, regno: `P${i}`, name: `P ${i}`, promoter, completion_now: '2029-01-01',
      units_total: 10, units_booked: 1, months_later: 0, stage: 'mid', indexable: true })
    const rows = [row(1, 'ANUMIT BUILDCON PRIVATE LIMITED'), row(2, 'ANUMIT BUILDCON PRIVATE LIMITED'), row(3, 'Gera Developments')]
    const faq = placeFaq({ key: 'wagholi', slug: 'wagholi', name: 'Wagholi', projects: 3 }, rows, [], '2026-12-12', null)
      .find((f: { q: string }) => f.q === 'Which builders have the most projects in Wagholi?')
    expect(faq.a).toContain('Anumit Buildcon Private Limited (2)')
    expect(faq.a).not.toContain('ANUMIT')
  })
})
