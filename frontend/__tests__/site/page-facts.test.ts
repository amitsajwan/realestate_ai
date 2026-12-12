// The figures a page tags for the audit's check across pages (lib/site/facts, backend seo/audit.facts_in)
import { factAttrs } from '@/lib/site/facts'

describe('a tagged fact', () => {
  it('names the place and the fact, the value as text and the day it was worked out', () => {
    expect(factAttrs('wagholi', 'bhk2.projects', 42, '2026-12-12T05:00:00Z')).toEqual({
      'data-fact': 'wagholi.bhk2.projects', 'data-value': '42', 'data-asof': '2026-12-12' })
  })
})
