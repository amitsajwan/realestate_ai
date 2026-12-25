import React from 'react'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import '@testing-library/jest-dom'
import { BrochureChecksReview } from '@/components/app/admin/BrochureChecksReview'
import { createFixtureBrochureChecksApi } from '@/lib/app/brochureChecks'

test('the owner sees every brochure item waiting, and approving needs a note of what the page prints', async () => {
  const client = createFixtureBrochureChecksApi()
  render(<BrochureChecksReview client={client} />)
  expect(await screen.findByText('3 BHK: 1336 sq ft')).toBeInTheDocument()
  const approve = screen.getAllByRole('button', { name: 'Approve for the page' })
  expect(approve).toHaveLength(2)
  expect(approve[1]).toBeDisabled()
  fireEvent.change(screen.getAllByLabelText(/What page 5 prints/)[1], { target: { value: '3 BHK 1336 SQ.FT. CARPET' } })
  expect(approve[1]).toBeEnabled()
  fireEvent.click(approve[1])
  expect(await screen.findByRole('status')).toHaveTextContent('Carpet area, Godrej Green Cove, put on the page')
  await waitFor(() => expect(screen.queryByText('3 BHK: 1336 sq ft')).toBeNull())
})

test('an approval can be undone and the item waits again', async () => {
  const client = createFixtureBrochureChecksApi()
  render(<BrochureChecksReview client={client} />)
  fireEvent.click((await screen.findAllByRole('button', { name: 'Keep off' }))[0])
  expect(await screen.findByRole('status')).toHaveTextContent('kept off')
  fireEvent.click(screen.getByRole('button', { name: 'Undo' }))
  await waitFor(() => expect(screen.getAllByRole('button', { name: 'Keep off' })).toHaveLength(2))
})
