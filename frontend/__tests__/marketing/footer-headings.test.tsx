import { render } from '@testing-library/react'
import React from 'react'
import SiteFooter from '@/components/marketing/SiteFooter'
import { buildMarketingConfig } from '@/lib/marketing/config'

// five footer H2s on every project page stood beside "Price" and "Floor plans" (project-page-leads change 6, 2026-12-05)
it('the footer has no headings, only labelled columns', () => {
  const { container } = render(<SiteFooter cfg={buildMarketingConfig({})} />)
  expect(container.querySelectorAll('h1, h2, h3')).toHaveLength(0)
  for (const label of ['Explore', 'The team']) expect(container.textContent).toContain(label)
})
