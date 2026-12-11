import React from 'react'
import { fireEvent, render, screen } from '@testing-library/react'
import ThenNowSlider from '@/components/site/ThenNowSlider'

const frame = (year: number) => ({ year, day: `${year}-01-15`, src: `/uploads/from_above/sky/${year}.webp`, width: 600, height: 600 })

it('wipes between the first and the newest year, and says what the satellite cannot see', () => {
  render(<ThenNowSlider then={frame(2022)} now={frame(2026)} name="Sky One" />)
  expect(screen.getByAltText('Sky One from space, 2022')).toHaveAttribute('src', '/uploads/from_above/sky/2022.webp')
  expect(screen.getByAltText('Sky One from space, 2026')).toBeInTheDocument()
  const top = screen.getByAltText('Sky One from space, 2022').parentElement as HTMLElement
  expect(top.style.clipPath).toBe('inset(0 50% 0 0)')
  fireEvent.change(screen.getByLabelText('Then and now'), { target: { value: '80' } })
  expect(top.style.clipPath).toBe('inset(0 20% 0 0)')
  expect(screen.getByTestId('then-now')).toHaveTextContent('about 10 m a pixel')
})
