import { render, screen } from '@testing-library/react'
import React from 'react'
import { InterestTag } from '@/components/app/InterestTag'
import { ALL_OPEN, filterLeads } from '@/lib/app/leadsView'
import type { Lead } from '@/lib/app/types'

test('the tag names the newest project and counts the rest', () => {
  render(<InterestTag eoi={[{ slug: 'b', name: 'Sunrise', bhk: 2 }, { slug: 'a', name: 'Meadows' }]} />)
  expect(screen.getByTestId('interest-tag')).toHaveTextContent('Interest Sunrise (2 BHK) +1')
})

test('the expressed interest filter keeps only those leads', () => {
  const lead = (id: string, eoi: Lead['eoi']) => ({ id, name: id, stage: 'new', eoi, last_activity_at: new Date().toISOString(), created_at: new Date().toISOString() }) as unknown as Lead
  const kept = filterLeads([lead('a', [{ slug: 's', name: 'Sunrise' }]), lead('b', [])], { ...ALL_OPEN, need: 'interest' })
  expect(kept.map((l) => l.id)).toEqual(['a'])
})
