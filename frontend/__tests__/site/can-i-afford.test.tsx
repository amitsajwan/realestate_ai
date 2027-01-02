import { fireEvent, render, screen } from '@testing-library/react'
import React from 'react'
import CanIAfford from '@/components/site/CanIAfford'

const HOME = { from: 7_800_000, emi: 54_000, cash: 2_100_000, rate: 8.5, years: 20 }
const type = (id: string, value: string) => fireEvent.change(screen.getByTestId(id), { target: { value } })

it('says the income this EMI needs before anything is typed', () => {
  render(<CanIAfford {...HOME} />)
  expect(screen.getByTestId('can-i-afford')).toHaveTextContent('needs about ₹1.08 L a month')
  expect(screen.queryByTestId('afford-result')).not.toBeInTheDocument()
})

it('sets all EMIs against the take-home typed, and says when banks would not allow it', () => {
  render(<CanIAfford {...HOME} />)
  type('afford-income', '2,00,000')
  expect(screen.getByTestId('afford-result')).toHaveTextContent('27% of your take-home. Banks usually lend at this level')
  type('afford-other', '40000')
  expect(screen.getByTestId('afford-result')).toHaveTextContent('47% of your take-home. That is close to the most')
  type('afford-income', '120000')
  expect(screen.getByTestId('afford-result')).toHaveTextContent('78% of your take-home. That is more than banks usually allow')
})
