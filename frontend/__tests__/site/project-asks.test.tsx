import { render, screen, within } from '@testing-library/react'
import React from 'react'
import RegisterProjectPage from '@/components/site/RegisterProjectPage'
import type { RegisterProject } from '@/lib/site/register'

// A project page asks only for what it holds (2 Jan 2027): with no floor plan it asks for prices, and says nothing of plans.
jest.mock('@/components/site/EnquiryForm', () => ({ __esModule: true, default: (p: { choices?: { title: string; label: string; submitLabel: string }[] }) => (
  <section id="enquire" data-testid="form"><h3>{p.choices?.[0].title}</h3><span>{p.choices?.[0].label}</span><button>{p.choices?.[0].submitLabel}</button></section>
) }))

const WA = 'https://wa.me/919834256406'
const P = {
  slug: 'vj-indilife-wakad', name: 'VJ IndiLife', regno: 'P52100012345', promoter: 'VJ Group', pincode: '411057',
  area: { key: 'wakad', slug: 'wakad', name: 'Wakad' }, completion_now: '2027-06-30', completion_at_registration: '2027-06-30',
  units_total: 475, units_booked: 200, details_read_at: '2026-12-01', listed_or_updated: '2026-11-28', maharera_url: null,
  paragraph: '', indexable: true, same_area: [], source: 'MahaRERA public records',
  prices: { read_at: '2026-12-01', rows: [{ bhk: '2 BHK', from_inr: 8_000_000, to_inr: null, official: true, sources: [] }] },
} as unknown as RegisterProject
const master = { url: '/uploads/m.webp', alt: 'Master plan', photo_kind: 'master_plan', source: 'manual' }
const said = (el: HTMLElement) => decodeURIComponent((el.getAttribute('href') ?? '').split('text=')[1] ?? '')

it.each([
  ['no plan', P],
  ['a master plan alone', { ...P, profile: { read_at: null, highlights: [], photos: [], plans: [master] } } as unknown as RegisterProject],
])('asks for prices only on a page with %s', (_, p) => {
  render(<RegisterProjectPage p={p} siteUrl="https://avasetu.in" facts={null} whatsappUrl={WA} />)
  const hero = screen.getByTestId('hero-whatsapp')
  expect(hero).toHaveTextContent('Ask for prices on WhatsApp')
  expect(said(hero)).toContain("please send today's prices for VJ IndiLife (all sizes).")
  expect(said(hero)).not.toMatch(/floor plan|price sheet/i)
  expect(screen.getByTestId('sticky-whatsapp-price-sheet')).toHaveTextContent('Ask for prices on WhatsApp')
  expect(within(screen.getByTestId('ask-prompt-side')).getByRole('link', { name: 'Ask for prices on WhatsApp' })).toBeInTheDocument()
  const form = screen.getByTestId('form')
  expect(form).toHaveTextContent("Ask for today's price of VJ IndiLife")
  expect(form).not.toHaveTextContent(/floor plan|price sheet/i)
  expect(screen.getByTestId('prefer-a-call')).toHaveTextContent('Ask for prices or book a visit')
})
